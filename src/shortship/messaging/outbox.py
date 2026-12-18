from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from shortship.persistence.models import AuditLogRow, OutboxRow


class DeliveryResult(BaseModel if False else object):  # replaced below
    pass


@dataclass(frozen=True)
class SendOutcome:
    status: str  # "sent" | "ambiguous" | "failed"
    provider_ref: str | None = None
    detail: str | None = None


class OutboxTransport(Protocol):
    def send(self, channel: str, idempotency_key: str, payload: dict[str, object]) -> SendOutcome: ...


def flush_outbox(
    session: Session,
    transport: OutboxTransport,
    now: datetime,
    max_attempts: int = 5,
    limit: int = 50,
) -> dict[str, int]:
    rows = (
        session.execute(
            select(OutboxRow)
            .where(OutboxRow.sent_at.is_(None), OutboxRow.attempts < max_attempts)
            .order_by(OutboxRow.id.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        .scalars()
        .all()
    )

    counts = {"sent": 0, "ambiguous": 0, "failed": 0}
    for row in rows:
        row.attempts += 1
        outcome = transport.send(row.channel, row.idempotency_key, row.payload)
        if outcome.status == "sent":
            row.sent_at = now
            session.add(
                AuditLogRow(
                    case_id=row.case_id,
                    actor="outbox_sender",
                    action="outbox_sent",
                    detail={
                        "outbox_id": row.id,
                        "idempotency_key": row.idempotency_key,
                        "attempts": row.attempts,
                        "provider_ref": outcome.provider_ref,
                    },
                )
            )
            counts["sent"] += 1
        elif outcome.status == "ambiguous":
            # Leave sent_at NULL so a manager verifies before any blind retry.
            session.add(
                AuditLogRow(
                    case_id=row.case_id,
                    actor="outbox_sender",
                    action="outbox_ambiguous_needs_review",
                    detail={
                        "outbox_id": row.id,
                        "idempotency_key": row.idempotency_key,
                        "attempts": row.attempts,
                        "detail": outcome.detail,
                    },
                )
            )
            counts["ambiguous"] += 1
        else:
            session.add(
                AuditLogRow(
                    case_id=row.case_id,
                    actor="outbox_sender",
                    action="outbox_send_failed",
                    detail={
                        "outbox_id": row.id,
                        "idempotency_key": row.idempotency_key,
                        "attempts": row.attempts,
                        "detail": outcome.detail,
                    },
                )
            )
            counts["failed"] += 1
    session.flush()
    return counts