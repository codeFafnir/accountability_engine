from datetime import datetime, timezone

from app.config import settings

_memory_counts: dict[str, int] = {}


def _day_key(stage: str) -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"gemini:{stage}:{today}"


def check_and_increment(stage: str, limit: int = 500) -> None:
    key = _day_key(stage)
    try:
        import redis

        client = redis.from_url(settings.redis_url)
        count = client.incr(key)
        if count == 1:
            client.expire(key, 86400)
        if count > limit:
            raise RuntimeError(f"Gemini rate limit exceeded for {stage} ({limit}/day)")
        return
    except RuntimeError:
        raise
    except Exception:
        current = _memory_counts.get(key, 0) + 1
        _memory_counts[key] = current
        if current > limit:
            raise RuntimeError(f"Gemini rate limit exceeded for {stage} ({limit}/day)")
