"""Deterministic wording built only from tool results: conclusions, option effects and fallback text."""
from backend.services.store import OPTIONS

VERSION = "report-1.0"


def names(exposure, kind):
    return ", ".join(n["name"] for n in exposure["candidates"][kind]) or "none found"


def assess(exposure, coverage, freshness):
    """Facts that follow from the tool results. Each sentence depends on the data, none is fixed."""
    c, status = coverage, exposure["status"]
    if status == "unresolved":
        exposed = (f"Exposure is unresolved: no evidence-backed path was found from {exposure['site']['name']} "
                   "to any ApexMotion component. This is not proof of no exposure; request relationship verification.")
    else:
        lead = "Confirmed" if status == "confirmed" else "Potential, not confirmed,"
        exposed = (f"{lead} exposure. Path confidence: {exposure['confidence']} (weakest link). "
                   f"Products: {names(exposure, 'Product')}. Plants: {names(exposure, 'Plant')}. "
                   f"Customer orders: {names(exposure, 'CustomerOrder')}.")
        if any(n.get("synthetic") for n in exposure["candidates"]["CustomerOrder"]):
            exposed += " The orders are synthetic demo records, not real commitments."
    if exposure["partial"]:
        exposed += " The search hit a limit, so more exposure may exist."

    stock = (f"{c['units_on_hand']:,} units on hand at {c['daily_use']:,} units/day gives "
             f"{c['days_of_cover']:.2f} days of cover. ")
    if c["pre_receipt_shortage"]:
        serious = stock + (f"The {c['shipment_units']:,}-unit shipment is usable from day {c['usable_from_day']}, "
                           f"leaving {c['pre_receipt_shortage']:,} units unmet before then.")
        timing = f"First shortage: day {c['first_shortage_day']}."
    else:
        serious = stock + f"No shortage is calculated before the shipment is usable on day {c['usable_from_day']}."
        timing = "No shortage before the shipment."
    if c["post_receipt_shortage_day"]:
        timing += (f" After the shipment, stock falls short again on day {c['post_receipt_shortage_day']} "
                   f"({c['post_receipt_shortage_that_day']:,} units that day)")
        if c["post_receipt_shortage_day_if_backlog"]:
            timing += f", or day {c['post_receipt_shortage_day_if_backlog']} if the earlier shortage is carried as backlog"
        timing += ", unless more supply is ordered."
    else:
        timing += f" No later shortage within {c['horizon_days']} days."

    uncertain = []
    if status == "unresolved":
        uncertain.append("Whether NanoCore feeds any ApexMotion component at all.")
    else:
        weak = {}
        for path in exposure["paths"]:
            for e in path["edges"]:
                if e["confidence"] in ("Unverified", "Inferred"):
                    weak[e["id"]] = f"{e['id']} {e['relation']} is {e['confidence']}: {e['evidence']}."
        uncertain += [weak[k] for k in sorted(weak)]
    uncertain.append("Stock is a pooled total; plant-level stock and reservations are unknown.")
    if freshness["stale"]:
        uncertain.append(f"Stock data is dated {freshness['as_of']} ({freshness['age_days']} days old) and is stale; "
                         "day numbers count from that date. Refresh it before acting.")
    return {"exposure": exposed, "seriousness": serious, "timing": timing, "uncertainties": uncertain}


def option_effects(exposure, coverage):
    c = coverage
    earlier = [s for s in c["expedite_scenarios"] if s["usable_from_day"] < c["usable_from_day"]]
    expedite = "; ".join(f"usable from day {s['usable_from_day']}: {s['pre_receipt_shortage']:,} units short"
                         for s in earlier) or "No earlier date to model"
    tiers = ", ".join(sorted({a["confidence"] for a in exposure["alternates"]})) or "no alternate on record"
    return {"expedite": f"Calculated: {expedite} (now {c['pre_receipt_shortage']:,}).",
            "reallocate": "Cannot be calculated: no plant-level stock. It moves stock and does not add units.",
            "switch": f"Cannot be calculated: no alternate quantity or lead time. Alternate confidence: {tiers}."}


def build_result(exposure, coverage, freshness, narrative):
    facts = assess(exposure, coverage, freshness)
    effects = option_effects(exposure, coverage)
    order = [o.id for o in narrative.options] if narrative else list(OPTIONS)
    rationale = {o.id: o.rationale for o in narrative.options} if narrative else {}
    options = [{"id": k, **OPTIONS[k], "effect": effects[k], "rationale": rationale.get(k)} for k in order]
    lines = []
    if narrative:
        lines += [narrative.answer, "", "EXPOSURE: " + narrative.exposure, "SERIOUSNESS: " + narrative.seriousness,
                  "TIMING: " + narrative.timing, "", "TOOL FIGURES (calculated in code, not by the model)"]
    lines += [facts["exposure"], facts["seriousness"], facts["timing"], "", "OPTIONS (none approved; each needs human approval)"]
    for o in options:
        lines.append(f"- {o['label']}. {o['effect']} {o['constraint']}" + (f" Agent view: {o['rationale']}" if o["rationale"] else ""))
    lines += ["", "UNCERTAIN"] + ["- " + u for u in facts["uncertainties"]]
    if narrative:
        lines += ["- (agent) " + u for u in narrative.uncertainties]
        lines += ["", "EVIDENCE CITED: " + ", ".join(narrative.evidence)]
    return {"answer": "\n".join(lines), "facts": facts, "options": options,
            "narrative": narrative.model_dump() if narrative else None,
            "exposure": exposure, "coverage": coverage, "freshness": freshness}
