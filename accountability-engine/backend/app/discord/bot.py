"""Discord bot: listens for replies in follow-up threads."""

import json
import logging
import time
from datetime import datetime, timezone

import discord
import redis as redis_lib
from discord.ext import commands, tasks

from app.config import settings
from app.workers.tasks import process_discord_reply
from app.workers.tasks import process_discord_mention

logger = logging.getLogger(__name__)

REDIS_STATUS_KEY = "discord:status"
HEARTBEAT_INTERVAL = 30  # seconds


def _redis_client() -> redis_lib.Redis:
    return redis_lib.from_url(settings.redis_url, decode_responses=True)


def _write_status(payload: dict) -> None:
    """Write bot status to Redis. Silently swallowed on Redis error."""
    try:
        client = _redis_client()
        client.set(REDIS_STATUS_KEY, json.dumps(payload))
        # Key persists indefinitely; staleness is detected by updated_at age.
    except Exception as exc:
        logger.warning("Failed to write discord:status to Redis: %s", exc)


# Only message_content is required for reading thread replies.
# Speaker directory uses the REST API (separate from gateway member intents).
intents = discord.Intents.default()
intents.message_content = True
intents.guilds = True


class AccountabilityBot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(command_prefix="!", intents=intents)

    async def on_ready(self) -> None:
        logger.info("Discord bot connected as %s", self.user)
        _write_status({
            "connected": True,
            "intent_message_content": True,
            "bot_user": str(self.user),
            "reason": None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })
        if not self._heartbeat_task.is_running():
            self._heartbeat_task.start()

    @tasks.loop(seconds=HEARTBEAT_INTERVAL)
    async def _heartbeat_task(self) -> None:
        """Refresh the Redis status key so /health/discord can detect a dead bot."""
        _write_status({
            "connected": True,
            "intent_message_content": True,
            "bot_user": str(self.user) if self.user else None,
            "reason": None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot:
            return

        # @mention branch: answer RAG query in any channel, reply tagging asker
        if settings.discord_rag_enabled and self.user is not None and self.user in message.mentions:
            cleaned = message.content
            for token in (f"<@{self.user.id}>", f"<@!{self.user.id}>"):
                cleaned = cleaned.replace(token, "")
            cleaned = cleaned.strip()
            process_discord_mention.delay(
                {
                    "channel_id": str(message.channel.id),
                    "message_id": str(message.id),
                    "user_id": str(message.author.id),
                    "text": cleaned,
                }
            )
            return  # do not fall through to thread-reply handler

        # Existing thread-reply branch — unchanged
        if not isinstance(message.channel, discord.Thread):
            return
        if settings.discord_commitments_channel_id:
            parent_id = str(message.channel.parent_id)
            if parent_id != settings.discord_commitments_channel_id:
                return

        process_discord_reply.delay(
            {
                "channel_id": str(message.channel.id),
                "thread_id": str(message.channel.id),
                "parent_channel_id": str(message.channel.parent_id),
                "user_id": str(message.author.id),
                "text": message.content,
            }
        )


def _idle_forever(reason: str) -> None:
    logger.warning("%s — discord-bot container staying up but inactive", reason)
    while True:
        time.sleep(3600)


def run_bot() -> None:
    if not settings.discord_bot_token:
        _write_status({
            "connected": False,
            "intent_message_content": False,
            "bot_user": None,
            "reason": "no_token",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })
        _idle_forever("DISCORD_BOT_TOKEN is not set")
        return

    bot = AccountabilityBot()
    logger.info("Connecting to Discord gateway...")
    try:
        bot.run(settings.discord_bot_token, log_handler=None)
    except discord.PrivilegedIntentsRequired:
        logger.error(
            "Discord rejected the bot connection: MESSAGE CONTENT INTENT is not enabled.\n"
            "Fix: https://discord.com/developers/applications → your app → Bot → "
            "Privileged Gateway Intents → enable MESSAGE CONTENT INTENT → Save Changes, "
            "then run: docker compose restart discord-bot"
        )
        _write_status({
            "connected": False,
            "intent_message_content": False,
            "bot_user": None,
            "reason": "message_content_intent_disabled",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })
        _idle_forever("MESSAGE CONTENT INTENT disabled in Discord Developer Portal")
    except discord.LoginFailure:
        logger.error(
            "Discord rejected the bot token (401 Unauthorized).\n"
            "Fix: Developer Portal → Bot → Reset Token → paste the new token into "
            "DISCORD_BOT_TOKEN in .env (no quotes/spaces), then run: "
            "docker compose up -d --force-recreate discord-bot"
        )
        _write_status({
            "connected": False,
            "intent_message_content": False,
            "bot_user": None,
            "reason": "invalid_token",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })
        _idle_forever("DISCORD_BOT_TOKEN is invalid or was reset")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s - %(name)s - %(message)s",
        force=True,
    )
    logger.info("Starting accountability Discord bot")
    run_bot()
