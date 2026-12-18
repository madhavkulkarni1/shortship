from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from enum import Enum
from hashlib import sha256
from uuid import UUID

from pydantic import BaseModel, Field


class CaseStatus(str, Enum):
    ASSESS = "assess"
    DECIDE = "decide"
    WAITING = "waiting"
    APPROVAL = "approval"
    ORDERING = "ordering"
    CONFIRMING = "confirming"
    RECOVERED = "recovered"
    CLOSED = "closed"
    ESCALATED = "escalated"


class NoticeType(str, Enum):
    SHORT_DELIVERY = "short_delivery"
    FULL_CANCELLATION = "full_cancellation"
    DELAY = "delay"
    UNKNOWN = "unknown"


class Notice(BaseModel):
    type: NoticeType
    item: str
    quantity_kg: Decimal | None = None
    date: str | None = None
    evidence: str


class Offer(BaseModel):
    supplier_id: str
    item_id: str
    quantity_kg: Decimal | None = None
    unit_price_inr: Decimal | None = None
    min_order_kg: Decimal | None = None
    pack_kg: Decimal | None = None
    delivery_at: datetime | None = None
    valid_until: datetime | None = None
    evidence: list[str] = Field(default_factory=list)
    suspicious: bool = False


class Supplier(BaseModel):
    supplier_id: str
    name: str
    approved: bool
    items_supplied: dict[str, Decimal]  # item_id -> contract_price_inr
    allergens_by_item: dict[str, set[str]] = Field(default_factory=dict)


class Item(BaseModel):
    item_id: str
    name: str
    allergens: set[str] = Field(default_factory=set)
    allowed_substitutes: set[str] = Field(default_factory=set)


class PlanLine(BaseModel):
    supplier_id: str
    item_id: str
    quantity_kg: Decimal
    unit_price_inr: Decimal
    cost_inr: Decimal


class Plan(BaseModel):
    plan_id: str
    case_version: int
    lines: list[PlanLine]
    total_inr: Decimal
    covered_kg: Decimal
    earliest_expiry: datetime

    @property
    def plan_hash(self) -> str:
        payload = {
            "plan_id": self.plan_id,
            "case_version": self.case_version,
            "lines": [
                {
                    "supplier_id": line.supplier_id,
                    "item_id": line.item_id,
                    "quantity_kg": str(line.quantity_kg),
                    "unit_price_inr": str(line.unit_price_inr),
                    "cost_inr": str(line.cost_inr),
                }
                for line in sorted(self.lines, key=lambda l: (l.supplier_id, l.item_id))
            ],
            "total_inr": str(self.total_inr),
            "covered_kg": str(self.covered_kg),
            "earliest_expiry": self.earliest_expiry.isoformat(),
        }
        digest = sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
        return f"sha256:{digest}"


class CaseState(BaseModel):
    case_id: UUID
    version: int = 1
    item_id: str
    contract_price_inr: Decimal
    price_ceiling_pct: Decimal = Decimal("1.20")
    required_kg: Decimal
    usable_stock_kg: Decimal
    confirmed_incoming_kg: Decimal
    gap_kg: Decimal
    needed_by: datetime
    offers: list[Offer] = Field(default_factory=list)
    contacted: dict[str, int] = Field(default_factory=dict)  # messages per supplier
    plan: Plan | None = None
    steps_used: int = 0
    status: CaseStatus = CaseStatus.ASSESS