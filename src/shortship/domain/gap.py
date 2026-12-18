from decimal import Decimal


def compute_gap_kg(
    required_kg: Decimal,
    usable_stock_kg: Decimal,
    confirmed_incoming_kg: Decimal,
) -> Decimal:
    """Return the non-negative shortfall quantity in kg."""
    raw_gap = required_kg - usable_stock_kg - confirmed_incoming_kg
    return max(Decimal(0), raw_gap)


def compute_price_ceiling(
    contract_price_inr: Decimal,
    multiplier: Decimal = Decimal("1.20"),
) -> Decimal:
    """Return the maximum allowed emergency unit price."""
    return (contract_price_inr * multiplier).quantize(Decimal("0.01"))