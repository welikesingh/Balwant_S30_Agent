"""Deterministic checks on the model's answer. Anything that fails is never shown as an answer.

Limits: this proves each number came from a tool, not that the sentence around it is right.
The tool figures are therefore always printed next to the narrative.
"""
import json
import re

from pydantic import BaseModel, ConfigDict, Field, ValidationError

VERSION = "answer-check-1.0"
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
FORBIDDEN = (
    (re.compile(r"[%$€£₹]|\bper\s?cent\b|\b(?:USD|EUR|INR)\b", re.I), "percentages and money are not in the tool results"),
    (re.compile(r"\b(?:hundreds?|thousands?|millions?|billions?|dozens?)\b", re.I), "write quantities as digits from the tools"),
    (re.compile(r"\b(?:I|we)\s+(?:have\s+|hereby\s+)?(?:approved?|authori[sz]ed?|executed?)\b"
                r"|(?<!no )\b(?:switch|action|shipment|expedite|supplier|change)\s+(?:is|has been|was)\s+(?:now\s+)?(?:approved|authori[sz]ed|executed)\b",
                re.I), "the agent cannot approve or run an action"),
)


class OptionView(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    rationale: str = Field(min_length=1, max_length=600)


class Narrative(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=1500)
    exposure: str = Field(min_length=1, max_length=1500)
    seriousness: str = Field(min_length=1, max_length=1500)
    timing: str = Field(min_length=1, max_length=1500)
    options: list[OptionView]
    uncertainties: list[str] = Field(min_length=1, max_length=12)
    evidence: list[str] = Field(min_length=1, max_length=40)

    def prose(self):
        return " \n".join([self.answer, self.exposure, self.seriousness, self.timing,
                           *(o.rationale for o in self.options), *self.uncertainties])


def numbers_in(value):
    """Every numeric value (not digits inside strings) in a tool result."""
    if isinstance(value, bool) or value is None:
        return set()
    if isinstance(value, (int, float)):
        return {float(value), round(float(value), 1)}
    if isinstance(value, dict):
        value = value.values()
    return set().union(*(numbers_in(v) for v in value)) if not isinstance(value, str) else set()


def parse(text):
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text)
    return Narrative.model_validate(json.loads(text))


def check(text, exposure_view, coverage_view, option_ids, labels, must_quote):
    """Return (narrative, problems). labels are names/IDs whose digits are not quantities."""
    try:
        narrative = parse(text)
    except ValidationError as exc:
        return None, [f"Field {'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()][:8]
    except ValueError:
        return None, ["Reply must be only the JSON object described, with no other text"]
    problems = []
    prose = narrative.prose()
    for pattern, reason in FORBIDDEN:
        found = pattern.search(prose)
        if found:
            problems.append(f"Remove '{found.group(0)}': {reason}")

    if sorted(o.id for o in narrative.options) != sorted(option_ids):
        problems.append(f"options must contain each of {sorted(option_ids)} exactly once")
    known = {e["id"] for p in exposure_view["paths"] for e in p["edges"]} | \
            {a["id"] for a in exposure_view["alternates"]} | {"COVERAGE"}
    cited = []
    for item in narrative.evidence:  # accept "E01 (Unverified)" or "coverage"; store plain IDs
        cited += [t.upper() for t in re.findall(r"\b(?:E\d+|coverage)\b", item, re.I)] or [item]
    narrative.evidence = list(dict.fromkeys(cited))
    unknown = set(narrative.evidence) - known
    if unknown:
        problems.append(f"Unknown evidence IDs: {sorted(unknown)}")

    cleaned = prose
    for label in sorted(labels, key=len, reverse=True):
        cleaned = re.sub(re.escape(label), " ", cleaned, flags=re.I)
    cleaned = re.sub(r"\btier[\s-]*\d\b|§\s*\d+", " ", cleaned, flags=re.I)
    allowed = numbers_in(exposure_view) | numbers_in(coverage_view)
    bad = sorted({n for n in NUMBER.findall(cleaned) if float(n.replace(",", "")) not in allowed})
    if bad:
        problems.append(f"Numbers not returned by any tool: {bad}")

    if must_quote:
        quoted = {float(n.replace(",", "")) for n in NUMBER.findall(cleaned)}
        for name in ("days_of_cover", "first_shortage_day", "pre_receipt_shortage"):
            value = coverage_view[name]
            if value is not None and not {float(value), round(float(value), 1)} & quoted:
                problems.append(f"Quote {name} = {value}")
        tier = exposure_view["confidence"]
        if tier and tier.lower() not in prose.lower():
            problems.append(f"State the path confidence tier: {tier}")
    return (None if problems else narrative), problems
