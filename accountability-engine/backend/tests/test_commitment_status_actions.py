"""Tests for PATCH /commitments/{id}/status — done/withdraw/reopen transitions."""

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.models.entities import CommitmentStatus
from app.services.ingest import ingest_vtt

FIXTURES = Path(__file__).parent / "fixtures"
_HEADERS = {"X-API-Key": "dev-api-key-change-me"}


@pytest.fixture()
def seeded_commitment_id(db_session, monkeypatch) -> str:
    """Ingest a sample VTT and return the first commitment ID."""
    monkeypatch.setattr(settings, "gemini_api_key", "")
    raw = (FIXTURES / "sample.vtt").read_bytes()
    result = ingest_vtt(db_session, raw, title="Status action test")
    assert result["commitment_count"] >= 1

    from app.db.repositories import commitments as repo
    comms = repo.list_commitments(db_session)
    return str(comms[0].id)


def _make_client(db_session):
    """Build a TestClient that injects the in-memory session."""
    from app.api.dependencies import get_db

    def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    client = TestClient(app, raise_server_exceptions=True)
    return client


def test_mark_as_done(db_session, monkeypatch, seeded_commitment_id):
    client = _make_client(db_session)
    resp = client.patch(
        f"/api/v1/commitments/{seeded_commitment_id}/status",
        json={"status": "completed", "note": "shipped"},
        headers=_HEADERS,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["new_status"] == "completed"
    assert data["note"] == "shipped"


def test_withdraw(db_session, monkeypatch, seeded_commitment_id):
    client = _make_client(db_session)
    resp = client.patch(
        f"/api/v1/commitments/{seeded_commitment_id}/status",
        json={"status": "withdrawn", "note": "no longer needed"},
        headers=_HEADERS,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["new_status"] == "withdrawn"


def test_reopen(db_session, monkeypatch, seeded_commitment_id):
    client = _make_client(db_session)
    # First complete it
    client.patch(
        f"/api/v1/commitments/{seeded_commitment_id}/status",
        json={"status": "completed", "note": None},
        headers=_HEADERS,
    )
    # Then reopen
    resp = client.patch(
        f"/api/v1/commitments/{seeded_commitment_id}/status",
        json={"status": "open", "note": "actually needs more work"},
        headers=_HEADERS,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["new_status"] == "open"
    assert data["previous_status"] == "completed"


def test_status_update_creates_history_row(db_session, monkeypatch, seeded_commitment_id):
    """Each transition must produce a status_updates row visible in the audit."""
    client = _make_client(db_session)
    cid = seeded_commitment_id

    client.patch(
        f"/api/v1/commitments/{cid}/status",
        json={"status": "completed", "note": "done"},
        headers=_HEADERS,
    )
    client.patch(
        f"/api/v1/commitments/{cid}/status",
        json={"status": "open", "note": "reopened"},
        headers=_HEADERS,
    )

    audit_resp = client.get(f"/api/v1/commitments/{cid}/audit", headers=_HEADERS)
    assert audit_resp.status_code == 200
    history = audit_resp.json()["status_updates"]
    assert len(history) >= 2

    statuses = [row["new_status"] for row in history]
    assert "completed" in statuses
    assert "open" in statuses


def test_invalid_commitment_id_returns_404(db_session):
    client = _make_client(db_session)
    bad_id = str(uuid.uuid4())
    resp = client.patch(
        f"/api/v1/commitments/{bad_id}/status",
        json={"status": "completed", "note": None},
        headers=_HEADERS,
    )
    assert resp.status_code == 404
