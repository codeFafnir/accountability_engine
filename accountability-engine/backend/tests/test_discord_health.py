"""Tests for GET /health/discord endpoint with various Redis heartbeat states."""

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=False)

_HEADERS = {"X-API-Key": "dev-api-key-change-me"}


def _fresh_payload(*, connected: bool = True, intent: bool = True, bot_user: str = "Bot#0001", reason: str | None = None) -> str:
    return json.dumps({
        "connected": connected,
        "intent_message_content": intent,
        "bot_user": bot_user,
        "reason": reason,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    })


def _stale_payload(*, connected: bool = True, seconds_ago: int = 120) -> str:
    stale_time = datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)
    return json.dumps({
        "connected": connected,
        "intent_message_content": True,
        "bot_user": "Bot#0001",
        "reason": None,
        "updated_at": stale_time.isoformat(),
    })


@patch("app.api.routes.health.redis_lib")
def test_discord_health_connected(mock_redis_lib):
    mock_client = MagicMock()
    mock_redis_lib.from_url.return_value = mock_client
    mock_client.get.return_value = _fresh_payload()

    resp = client.get("/api/v1/health/discord", headers=_HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["connected"] is True
    assert data["intent_message_content"] is True
    assert data["stale"] is False
    assert data["reason"] is None


@patch("app.api.routes.health.redis_lib")
def test_discord_health_no_heartbeat(mock_redis_lib):
    mock_client = MagicMock()
    mock_redis_lib.from_url.return_value = mock_client
    mock_client.get.return_value = None

    resp = client.get("/api/v1/health/discord", headers=_HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["connected"] is False
    assert data["reason"] == "no_heartbeat"
    assert data["stale"] is True


@patch("app.api.routes.health.redis_lib")
def test_discord_health_stale(mock_redis_lib):
    mock_client = MagicMock()
    mock_redis_lib.from_url.return_value = mock_client
    mock_client.get.return_value = _stale_payload(seconds_ago=120)

    resp = client.get("/api/v1/health/discord", headers=_HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["connected"] is False
    assert data["stale"] is True
    assert data["reason"] == "stale_heartbeat"


@patch("app.api.routes.health.redis_lib")
def test_discord_health_intent_disabled(mock_redis_lib):
    mock_client = MagicMock()
    mock_redis_lib.from_url.return_value = mock_client
    mock_client.get.return_value = _fresh_payload(
        connected=False,
        intent=False,
        reason="message_content_intent_disabled",
    )

    resp = client.get("/api/v1/health/discord", headers=_HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["connected"] is False
    assert data["intent_message_content"] is False
    assert data["reason"] == "message_content_intent_disabled"


@patch("app.api.routes.health.redis_lib")
def test_discord_health_invalid_token(mock_redis_lib):
    mock_client = MagicMock()
    mock_redis_lib.from_url.return_value = mock_client
    mock_client.get.return_value = _fresh_payload(connected=False, intent=False, reason="invalid_token")

    resp = client.get("/api/v1/health/discord", headers=_HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["connected"] is False
    assert data["reason"] == "invalid_token"


@patch("app.api.routes.health.redis_lib")
def test_discord_health_redis_down(mock_redis_lib):
    mock_redis_lib.from_url.side_effect = Exception("Connection refused")

    resp = client.get("/api/v1/health/discord", headers=_HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["connected"] is False
    assert data["reason"] == "unknown"
    assert data["stale"] is True
