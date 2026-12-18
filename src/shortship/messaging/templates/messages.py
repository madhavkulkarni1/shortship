from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field


class ClarificationQuestion(str, Enum):
    EXACT_DELIVERY_TIME = "exact_delivery_time"
    QUANTITY_BASIS = "quantity_basis"
    PACK_AND_MIN_ORDER = "pack_and_min_order"
    VALIDITY_WINDOW = "validity_window"


class RfqSlots(BaseModel):
    supplier_id: str = Field(min_length=1)
    item: str = Field(min_length=1)
    quantity_kg: Decimal = Field(gt=0)
    needed_by: datetime


class ClarificationSlots(BaseModel):
    supplier_id: str = Field(min_length=1)
    item: str = Field(min_length=1)
    question_type: ClarificationQuestion


_CLARIFICATION_PROMPTS: dict[ClarificationQuestion, str] = {
    ClarificationQuestion.EXACT_DELIVERY_TIME: (
        "Please confirm exact delivery time (HH:MM) and quote validity time."
    ),
    ClarificationQuestion.QUANTITY_BASIS: (
        "Please confirm whether the quoted kg is total available or additional quantity."
    ),
    ClarificationQuestion.PACK_AND_MIN_ORDER: (
        "Please confirm pack size (kg), minimum order (kg), and unit price in INR/kg."
    ),
    ClarificationQuestion.VALIDITY_WINDOW: (
        "Please confirm until what time (IST) this quote remains valid."
    ),
}


def render_rfq_message(slots: RfqSlots) -> str:
    needed_str = slots.needed_by.isoformat()
    return (
        f"[RFQ supplier={slots.supplier_id}] Need {slots.quantity_kg} kg of {slots.item} "
        f"delivered by {needed_str}. Reply with available kg, INR/kg, pack/min kg, "
        f"delivery time, and validity."
    )


def render_clarification_message(slots: ClarificationSlots) -> str:
    prompt = _CLARIFICATION_PROMPTS[slots.question_type]
    return f"[CLARIFY supplier={slots.supplier_id} item={slots.item}] {prompt}"