"""AP-01: all inventory arithmetic is deterministic and independent of the LLM."""
from datetime import date

VERSION = "coverage-2.0"
DEFAULT_HORIZON = 30  # client brief §4 asks about the next 7-30 days
MAX_SNAPSHOT_AGE_DAYS = 7  # assumption: freshness threshold to be agreed with the client


def _shortage_before(units_on_hand, daily_use, usable_from_day):
    """LLD: max(0, elapsed demand before the receipt - opening stock)."""
    return max(0, (usable_from_day - 1) * daily_use - units_on_hand)


def calculate_coverage(units_on_hand: int, daily_use: int, shipment_units: int,
                       arrival_day: int, usable_from_day: int, horizon_days: int = DEFAULT_HORIZON):
    values = (units_on_hand, daily_use, shipment_units, arrival_day, usable_from_day, horizon_days)
    if any(type(v) is not int for v in values):
        raise ValueError("All inputs must be integer units or days")
    if units_on_hand < 0 or daily_use <= 0 or shipment_units < 0:
        raise ValueError("Invalid stock, demand or shipment")
    if not 1 <= arrival_day < usable_from_day <= 365:
        raise ValueError("Shipment must become usable after its arrival (max 365 days)")
    if not 1 <= horizon_days <= 365:
        raise ValueError("Horizon must be 1 to 365 days")
    horizon = max(horizon_days, usable_from_day)

    # Two views. Ledger: unmet demand is lost. Projected balance (LLD formula):
    # opening + receipts - demand, so a negative balance is carried as backlog.
    stock = projected = units_on_hand
    timeline = []
    for day in range(1, horizon + 1):
        receipt = shipment_units if day == usable_from_day else 0
        available = stock + receipt
        served = min(available, daily_use)
        stock = available - served
        projected += receipt - daily_use
        timeline.append({"day": day, "usable_receipt": receipt, "demand": daily_use,
                         "served": served, "unmet_demand": daily_use - served,
                         "closing_stock": stock, "projected_balance": projected})

    before = [r for r in timeline if r["day"] < usable_from_day]
    after = [r for r in timeline if r["day"] >= usable_from_day]
    first = next((r["day"] for r in before if r["unmet_demand"]), None)
    second = next((r for r in after if r["unmet_demand"]), None)
    backlog = next((r["day"] for r in after if r["projected_balance"] < 0), None)
    earliest = max(1, usable_from_day - 2)
    return {
        "tool_version": VERSION, "units_on_hand": units_on_hand, "daily_use": daily_use,
        "days_of_cover": round(units_on_hand / daily_use, 2),
        "full_days_covered": units_on_hand // daily_use,
        "shipment_units": shipment_units, "arrival_day": arrival_day,
        "usable_from_day": usable_from_day,
        "pre_receipt_shortage": sum(r["unmet_demand"] for r in before),
        "first_shortage_day": first,
        "post_receipt_shortage_day": second["day"] if second else None,
        "post_receipt_shortage_that_day": second["unmet_demand"] if second else 0,
        "post_receipt_shortage_day_if_backlog": backlog,
        "horizon_days": horizon,
        "expedite_scenarios": [{"usable_from_day": d,
                                "pre_receipt_shortage": _shortage_before(units_on_hand, daily_use, d)}
                               for d in range(earliest, usable_from_day + 1)],
        "timeline": timeline,
        "assumptions": [
            "Constant daily use; all aggregate stock usable.",
            f"Shipment arrives day {arrival_day}, usable only from day {usable_from_day}.",
            "No other receipts are known, so any later shortage assumes nothing further is ordered.",
            "Unmet demand is counted as lost; the backlog figure carries it forward instead.",
            "No plant allocation or verified shutdown estimate."],
    }


def check_freshness(as_of: str, today: date, max_age_days: int = MAX_SNAPSHOT_AGE_DAYS):
    age = (today - date.fromisoformat(as_of)).days
    return {"as_of": as_of, "age_days": age, "max_age_days": max_age_days,
            "stale": age > max_age_days or age < 0}
