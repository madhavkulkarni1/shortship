from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from shortship.domain.models import Item, Offer, Supplier


@dataclass(frozen=True)
class PolicyResult:
    allowed: bool
    reason: str | None = None
    detail: str | None = None


def check_supplier_eligible(
    supplier: Supplier,
    item_id: str,
) -> PolicyResult:
    if not supplier.approved:
        return PolicyResult(False, "supplier_not_approved", f"{supplier.supplier_id} is not approved")
    if item_id not in supplier.items_supplied:
        return PolicyResult(False, "item_not_supplied", f"{supplier.supplier_id} does not supply {item_id}")
    return PolicyResult(True)


def check_substitution_allowed(
    base_item: Item,
    substitute_item: Item,
) -> PolicyResult:
    if substitute_item.item_id not in base_item.allowed_substitutes:
        return PolicyResult(
            False,
            "substitute_not_listed",
            f"{substitute_item.item_id} is not a listed substitute for {base_item.item_id}",
        )
    new_allergens = substitute_item.allergens - base_item.allergens
    if new_allergens:
        return PolicyResult(
            False,
            "new_allergen_blocked",
            f"introduces allergens: {sorted(new_allergens)}",
        )
    return PolicyResult(True)


def check_offer_eligible(
    offer: Offer,
    supplier: Supplier,
    item_id: str,
    needed_by: datetime,
    now: datetime,
    price_ceiling_inr: Decimal,
) -> PolicyResult:
    sup_check = check_supplier_eligible(supplier, item_id)
    if not sup_check.allowed:
        return sup_check

    if (
        offer.quantity_kg is None
        or offer.unit_price_inr is None
        or offer.delivery_at is None
        or offer.valid_until is None
    ):
        return PolicyResult(False, "incomplete_offer", "missing required quote fields")

    if offer.quantity_kg <= Decimal(0):
        return PolicyResult(False, "invalid_quantity", f"{offer.quantity_kg} <= 0")

    if offer.valid_until <= now:
        return PolicyResult(False, "quote_expired", f"expired at {offer.valid_until.isoformat()}")

    if offer.delivery_at > needed_by:
        return PolicyResult(False, "after_deadline", f"{offer.delivery_at.isoformat()} > {needed_by.isoformat()}")

    if offer.unit_price_inr > price_ceiling_inr:
        return PolicyResult(
            False,
            "price_above_ceiling",
            f"{offer.unit_price_inr} > {price_ceiling_inr}",
        )

    return PolicyResult(True)