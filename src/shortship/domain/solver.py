from __future__ import annotations
from typing import Any

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from ortools.sat.python import cp_model

from shortship.domain.models import Offer, Plan, PlanLine, Supplier
from shortship.domain.policy import check_offer_eligible


@dataclass(frozen=True)
class SolveResult:
    feasible: bool
    plan: Plan | None
    excluded: list[dict[str, str]]
    binding_constraints: list[str]


def solve_allocation(
    plan_id: str,
    case_version: int,
    item_id: str,
    gap_kg: Decimal,
    offers: Sequence[Offer],
    suppliers: dict[str, Supplier],
    needed_by: datetime,
    now: datetime,
    price_ceiling_inr: Decimal,
) -> SolveResult:
    """Find the cheapest feasible split covering at least gap_kg."""
    if gap_kg <= Decimal(0):
        return SolveResult(False, None, [], ["gap_already_covered"])

    # Scale kg to grams (integers) and INR to paise (integers) for CP-SAT.
    def to_grams(val: Decimal) -> int:
        return int((val * 1000).to_integral_value())

    def to_paise(val: Decimal) -> int:
        return int((val * 100).to_integral_value())

    eligible: list[Offer] = []
    excluded: list[dict[str, str]] = []

    for offer in offers:
        supplier = suppliers.get(offer.supplier_id)
        if supplier is None:
            excluded.append({"supplier": offer.supplier_id, "reason": "unknown_supplier"})
            continue
        check = check_offer_eligible(
            offer=offer,
            supplier=supplier,
            item_id=item_id,
            needed_by=needed_by,
            now=now,
            price_ceiling_inr=price_ceiling_inr,
        )
        if not check.allowed:
            excluded.append({"supplier": offer.supplier_id, "reason": check.reason or "ineligible"})
            continue
        eligible.append(offer)

    if not eligible:
        return SolveResult(False, None, excluded, ["no_eligible_offers"])

    gap_g = to_grams(gap_kg)
    model: Any = cp_model.CpModel()

    qty_vars: list[cp_model.IntVar] = []
    total_cost_terms = []

    for idx, offer in enumerate(eligible):
        assert offer.quantity_kg is not None and offer.unit_price_inr is not None
        max_g = to_grams(offer.quantity_kg)
        min_g = to_grams(offer.min_order_kg or Decimal(0))
        pack_g = to_grams(offer.pack_kg or Decimal(1))
        if pack_g <= 0:
            pack_g = 1000

        max_packs = max_g // pack_g
        if max_packs == 0:
            excluded.append({"supplier": offer.supplier_id, "reason": "capacity_below_pack_size"})
            continue

        used = model.NewBoolVar(f"used_{idx}")
        packs = model.NewIntVar(0, max_packs, f"packs_{idx}")
        qty_g = model.NewIntVar(0, max_g, f"qty_{idx}")

        model.Add(qty_g == packs * pack_g)
        model.Add(qty_g >= min_g).OnlyEnforceIf(used)
        model.Add(qty_g == 0).OnlyEnforceIf(used.Not())
        model.Add(qty_g >= 1).OnlyEnforceIf(used)

        price_paise_per_kg = to_paise(offer.unit_price_inr)
        # Cost in paise = (qty_g * price_paise_per_kg) / 1000; minimize numerator directly.
        qty_vars.append(qty_g)
        total_cost_terms.append(qty_g * price_paise_per_kg)

    if not qty_vars:
        return SolveResult(False, None, excluded, ["no_valid_pack_offers"])

    model.Add(sum(qty_vars) >= gap_g)
    model.Minimize(sum(total_cost_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5.0
    status = solver.Solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return SolveResult(False, None, excluded, ["insufficient_eligible_capacity_or_pack_mismatch"])

    lines: list[PlanLine] = []
    earliest_expiry: datetime | None = None
    total_inr = Decimal(0)
    covered_kg = Decimal(0)

    for offer, qty_var in zip(eligible, qty_vars):
        chosen_g = solver.Value(qty_var)
        if chosen_g <= 0:
            continue
        assert offer.unit_price_inr is not None and offer.valid_until is not None
        qty_kg = Decimal(chosen_g) / Decimal(1000)
        cost_inr = (qty_kg * offer.unit_price_inr).quantize(Decimal("0.01"))
        lines.append(
            PlanLine(
                supplier_id=offer.supplier_id,
                item_id=item_id,
                quantity_kg=qty_kg,
                unit_price_inr=offer.unit_price_inr,
                cost_inr=cost_inr,
            )
        )
        total_inr += cost_inr
        covered_kg += qty_kg
        if earliest_expiry is None or offer.valid_until < earliest_expiry:
            earliest_expiry = offer.valid_until

    assert earliest_expiry is not None
    plan = Plan(
        plan_id=plan_id,
        case_version=case_version,
        lines=lines,
        total_inr=total_inr,
        covered_kg=covered_kg,
        earliest_expiry=earliest_expiry,
    )
    return SolveResult(True, plan, excluded, [])
