from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from shortship.persistence.models import (
    AuditLogRow,
    CaseRow,
    EventRow,
    MessageRow,
    OutboxRow,
)


def lock_and_get_case(session: Session, case_id: UUID) -> CaseRow:
    stmt = select(CaseRow).where(CaseRow.case_id == case_id).with_for_update()
    case = session.execute(stmt).scalar_one()
    return case


def record_inbound_message_idempotent(
    session: Session,
    case_id: UUID,
    supplier_id: str | None,
    external_id: str,
    raw_text: str,
    received_at: datetime,
) -> tuple[MessageRow, bool]:
    """Return (message, created). Duplicate external_id is stored once."""
    existing = session.execute(
        select(MessageRow).where(MessageRow.external_id == external_id)
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False

    msg = MessageRow(
        case_id=case_id,
        supplier_id=supplier_id,
        direction="inbound",
        external_id=external_id,
        raw_text=raw_text,
        received_at=received_at,
    )
    session.add(msg)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        dup = session.execute(
            select(MessageRow).where(MessageRow.external_id == external_id)
        ).scalar_one()
        return dup, False
    return msg, True


def enqueue_event_and_outbox(
    session: Session,
    case_id: UUID,
    event_type: str,
    due_at: datetime,
    event_payload: dict[str, Any],
    outbox_channel: str,
    outbox_payload: dict[str, Any],
    outbox_idempotency_key: str,
    next_version: int,
) -> EventRow:
    """Commit case version advance, event row, and outbox row in one transaction."""
    case = lock_and_get_case(session, case_id)
    case.version = next_version

    ev = EventRow(
        case_id=case_id,
        type=event_type,
        payload=event_payload,
        due_at=due_at,
    )
    session.add(ev)

    existing_outbox = session.execute(
        select(OutboxRow).where(OutboxRow.idempotency_key == outbox_idempotency_key)
    ).scalar_one_or_none()
    if existing_outbox is None:
        session.add(
            OutboxRow(
                case_id=case_id,
                channel=outbox_channel,
                payload=outbox_payload,
                idempotency_key=outbox_idempotency_key,
            )
        )

    session.add(
        AuditLogRow(
            case_id=case_id,
            actor="worker",
            action=f"enqueue:{event_type}",
            detail={"idempotency_key": outbox_idempotency_key, "version": next_version},
        )
    )
    session.flush()
    return ev


def claim_next_due_event(
    session: Session,
    now: datetime,
    lease_seconds: int = 30,
) -> EventRow | None:
    stmt = (
        select(EventRow)
        .where(
            EventRow.processed_at.is_(None),
            EventRow.due_at <= now,
            (EventRow.lease_until.is_(None)) | (EventRow.lease_until <= now),
        )
        .order_by(EventRow.due_at.asc(), EventRow.id.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    ev = session.execute(stmt).scalar_one_or_none()
    if ev is None:
        return None
    ev.lease_until = now + timedelta(seconds=lease_seconds)
    session.flush()
    return ev


def mark_event_processed(session: Session, event_id: int, processed_at: datetime) -> None:
    session.execute(
        update(EventRow)
        .where(EventRow.id == event_id)
        .values(processed_at=processed_at, lease_until=None)
    )