import json
import logging
from datetime import datetime, timezone

import redis as redis_lib
from fastapi import APIRouter

from app.config import settings

router = APIRouter()
logger = logging.getLogger(__name__)

REDIS_STATUS_KEY = "discord:status"
STALE_AFTER_SECONDS = 90


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/discord")
def discord_health() -> dict:
    """
    Return the Discord bot's last known connection state.

    Fields:
      connected              – true if the bot is logged in and intent was accepted
      intent_message_content – true when MESSAGE CONTENT INTENT is granted
      bot_user               – display name from Discord, or null
      reason                 – null when healthy; short error slug otherwise
      stale                  – true when the heartbeat is older than STALE_AFTER_SECONDS
    """
    try:
        client = redis_lib.from_url(settings.redis_url, decode_responses=True)
        raw = client.get(REDIS_STATUS_KEY)
    except Exception as exc:
        logger.warning("Redis unavailable in /health/discord: %s", exc)
        return {
            "connected": False,
            "intent_message_content": False,
            "bot_user": None,
            "reason": "unknown",
            "stale": True,
        }

    if raw is None:
        return {
            "connected": False,
            "intent_message_content": False,
            "bot_user": None,
            "reason": "no_heartbeat",
            "stale": True,
        }

    try:
        status = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {
            "connected": False,
            "intent_message_content": False,
            "bot_user": None,
            "reason": "invalid_payload",
            "stale": True,
        }

    stale = True
    updated_at_str = status.get("updated_at")
    if updated_at_str:
        try:
            updated_at = datetime.fromisoformat(updated_at_str)
            age_seconds = (datetime.now(timezone.utc) - updated_at).total_seconds()
            stale = age_seconds > STALE_AFTER_SECONDS
        except (ValueError, TypeError):
            pass

    return {
        "connected": bool(status.get("connected", False)) and not stale,
        "intent_message_content": bool(status.get("intent_message_content", False)),
        "bot_user": status.get("bot_user"),
        "reason": status.get("reason") or ("stale_heartbeat" if stale and status.get("connected") else None),
        "stale": stale,
    }
