"""Send follow-ups and resolve speakers via Discord guild members."""

import logging
from dataclasses import dataclass

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

DISCORD_API = "https://discord.com/api/v10"


@dataclass(frozen=True)
class DiscordSendResult:
    ok: bool
    channel_id: str | None
    message_id: str | None
    thread_id: str | None
    mock: bool
    error: str | None = None


MOCK_DISCORD_DIRECTORY = [
    {
        "discord_user_id": "100001",
        "display_name": "Jake Smith",
        "username": "jake",
        "email": "jake@example.com",
    },
    {
        "discord_user_id": "100002",
        "display_name": "Priya Patel",
        "username": "priya",
        "email": "priya@example.com",
    },
    {
        "discord_user_id": "100003",
        "display_name": "Alex Chen",
        "username": "alex",
        "email": "alex@example.com",
    },
    {
        "discord_user_id": "100004",
        "display_name": "Jordan Lee",
        "username": "jordan",
        "email": "jordan@example.com",
    },
]


def _bot_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bot {settings.discord_bot_token}",
        "Content-Type": "application/json",
    }


def fetch_discord_directory() -> list[dict]:
    if not settings.discord_bot_token or not settings.discord_guild_id:
        logger.info(
            "Discord directory: using mock directory (%d entries); token or guild_id missing",
            len(MOCK_DISCORD_DIRECTORY),
        )
        return MOCK_DISCORD_DIRECTORY

    members: list[dict] = []
    after = "0"
    with httpx.Client(timeout=30.0) as client:
        while True:
            response = client.get(
                f"{DISCORD_API}/guilds/{settings.discord_guild_id}/members",
                headers=_bot_headers(),
                params={"limit": 1000, "after": after},
            )
            if response.status_code != 200:
                logger.warning(
                    "Discord directory fetch failed status=%s; falling back to mock (%d entries)",
                    response.status_code,
                    len(MOCK_DISCORD_DIRECTORY),
                )
                return MOCK_DISCORD_DIRECTORY
            batch = response.json()
            if not batch:
                break
            for member in batch:
                user = member.get("user", {})
                members.append(
                    {
                        "discord_user_id": user.get("id"),
                        "display_name": member.get("nick") or user.get("global_name") or user.get("username"),
                        "username": user.get("username"),
                        "email": None,
                    }
                )
            after = batch[-1]["user"]["id"]
            if len(batch) < 1000:
                break
    if not members:
        logger.warning(
            "Discord directory fetch returned no members; falling back to mock (%d entries)",
            len(MOCK_DISCORD_DIRECTORY),
        )
        return MOCK_DISCORD_DIRECTORY
    logger.info("Discord directory: fetched %d guild members", len(members))
    return members


def send_channel_follow_up(discord_user_id: str, text: str) -> DiscordSendResult:
    channel_id = settings.discord_commitments_channel_id
    if not settings.discord_bot_token or not channel_id:
        logger.info(
            "Discord send mock: user=%s channel=%s (token or channel_id missing)",
            discord_user_id,
            channel_id or "commitments",
        )
        effective_channel = channel_id or "mock-commitments"
        return DiscordSendResult(
            ok=True,
            channel_id=effective_channel,
            message_id="mock-msg-0001",
            thread_id="mock-thread-0001",
            mock=True,
        )

    mention = f"<@{discord_user_id}>"
    body = {"content": f"{mention}\n\n{text}"}
    logger.info(
        "Discord send attempt: user=%s channel=%s text_len=%d",
        discord_user_id,
        channel_id,
        len(text),
    )

    with httpx.Client(timeout=30.0) as client:
        msg_resp = client.post(
            f"{DISCORD_API}/channels/{channel_id}/messages",
            headers=_bot_headers(),
            json=body,
        )
        if msg_resp.status_code not in (200, 201):
            logger.error(
                "Discord message failed: user=%s channel=%s status=%s error=%s",
                discord_user_id,
                channel_id,
                msg_resp.status_code,
                msg_resp.text,
            )
            return DiscordSendResult(
                ok=False,
                channel_id=channel_id,
                message_id=None,
                thread_id=None,
                mock=False,
                error=msg_resp.text,
            )
        message = msg_resp.json()
        message_id = message["id"]

        thread_resp = client.post(
            f"{DISCORD_API}/channels/{channel_id}/messages/{message_id}/threads",
            headers=_bot_headers(),
            json={"name": f"follow-up-{message_id[:8]}", "auto_archive_duration": 1440},
        )
        if thread_resp.status_code not in (200, 201):
            logger.warning(
                "Discord thread creation failed: message_id=%s status=%s error=%s",
                message_id,
                thread_resp.status_code,
                thread_resp.text,
            )
            return DiscordSendResult(
                ok=True,
                channel_id=channel_id,
                message_id=message_id,
                thread_id=None,
                mock=False,
                error=thread_resp.text,
            )
        thread = thread_resp.json()
        logger.info(
            "Discord send success: user=%s channel=%s message_id=%s thread_id=%s",
            discord_user_id,
            channel_id,
            message_id,
            thread["id"],
        )
        return DiscordSendResult(
            ok=True,
            channel_id=channel_id,
            message_id=message_id,
            thread_id=thread["id"],
            mock=False,
        )


def post_channel_reply(
    channel_id: str,
    text: str,
    reply_to_message_id: str | None,
    mention_user_id: str | None,
) -> DiscordSendResult:
    """Post a reply to a Discord channel, optionally quoting a message and mentioning a user."""
    if not settings.discord_bot_token:
        logger.info("post_channel_reply: no bot token — returning mock result")
        return DiscordSendResult(
            ok=True,
            channel_id=channel_id,
            message_id=None,
            thread_id=None,
            mock=True,
        )

    prefix = f"<@{mention_user_id}> " if mention_user_id else ""
    max_text = settings.discord_rag_max_reply_chars - len(prefix)
    content = prefix + text[:max_text]

    body: dict = {"content": content}
    if reply_to_message_id:
        body["message_reference"] = {
            "message_id": reply_to_message_id,
            "channel_id": channel_id,
            "fail_if_not_exists": False,
        }
    if mention_user_id:
        body["allowed_mentions"] = {"parse": [], "users": [mention_user_id]}

    url = f"{DISCORD_API}/channels/{channel_id}/messages"
    try:
        with httpx.Client(timeout=10) as client:
            resp = client.post(url, headers=_bot_headers(), json=body)
            resp.raise_for_status()
            data = resp.json()
            return DiscordSendResult(
                ok=True,
                channel_id=channel_id,
                message_id=data.get("id"),
                thread_id=None,
                mock=False,
            )
    except httpx.HTTPError as exc:
        logger.error("post_channel_reply failed: %s", exc)
        return DiscordSendResult(
            ok=False,
            channel_id=channel_id,
            message_id=None,
            thread_id=None,
            mock=False,
            error=str(exc),
        )
