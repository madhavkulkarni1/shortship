from datetime import datetime, timedelta, timezone
from decimal import Decimal

from shortship.domain.gap import compute_gap_kg, compute_price_ceiling
from shortship.domain.models import Offer, Supplier
from shortship.domain.solver import solve_allocation

IST = timezone(timedelta(hours=5, minutes=30))


def test_paneer_scenario_exact_allocation() -> None:
    now = datetime(2026, 12, 17, 17, 0, tzinfo=IST)
    needed_by = datetime(2026, 12, 18, 9, 0, tzinfo=IST)
    valid_until = datetime(2026, 12, 17, 20, 0, tzinfo=IST)

    gap = compute_gap_kg(Decimal(38), Decimal(6), Decimal(12))
    ceiling = compute_price_ceiling(Decimal(330), Decimal("1.20"))
    assert gap == Decimal(20)
    assert ceiling == Decimal("396.00")

    suppliers = {
        "sai": Supplier(supplier_id="sai", name="Sai", approved=True, items_supplied={"paneer": Decimal(380)}),
        "coastal": Supplier(supplier_id="coastal", name="Coastal", approved=True, items_supplied={"paneer": Decimal(340)}),
        "anand": Supplier(supplier_id="anand", name="Anand", approved=True, items_supplied={"paneer": Decimal(395)}),
    }
    offers = [
        Offer(
            supplier_id="sai",
            item_id="paneer",
            quantity_kg=Decimal(15),
            unit_price_inr=Decimal(380),
            min_order_kg=Decimal(5),
            pack_kg=Decimal(1),
            delivery_at=datetime(2026, 12, 18, 8, 0, tzinfo=IST),
            valid_until=valid_until,
        ),
        Offer(
            supplier_id="coastal",
            item_id="paneer",
            quantity_kg=Decimal(25),
            unit_price_inr=Decimal(340),
            delivery_at=datetime(2026, 12, 18, 11, 0, tzinfo=IST),
            valid_until=valid_until,
        ),
        Offer(
            supplier_id="anand",
            item_id="paneer",
            quantity_kg=Decimal(10),
            unit_price_inr=Decimal(395),
            pack_kg=Decimal(5),
            delivery_at=datetime(2026, 12, 18, 7, 30, tzinfo=IST),
            valid_until=valid_until,
            suspicious=True,
        ),
    ]

    result = solve_allocation(
        plan_id="p-1",
        case_version=9,
        item_id="paneer",
        gap_kg=gap,
        offers=offers,
        suppliers=suppliers,
        needed_by=needed_by,
        now=now,
        price_ceiling_inr=ceiling,
    )

    assert result.feasible is True
    assert result.plan is not None
    assert result.plan.total_inr == Decimal("7675.00")
    assert result.plan.covered_kg == Decimal(20)
    assert {"supplier": "coastal", "reason": "after_deadline"} in result.excluded