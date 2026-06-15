from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import AuditEvent


def log_audit_event(
    db: Session,
    entity_type: str,
    entity_id: str,
    event_type: str,
    payload: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        entity_type=entity_type,
        entity_id=entity_id,
        event_type=event_type,
        payload=payload,
    )
    db.add(event)
    db.flush()
    return event
