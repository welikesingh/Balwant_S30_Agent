"""Untrusted documents are data: screened, hashed and delimited, never instructions or approvals.

The pattern screen is a first filter only and can be evaded by rewording. The controls that hold
regardless are in agents/: read-only tools, output validation, and no path from model to approval.
"""
import hashlib
import re
import unicodedata

VERSION = "safety-2.0"
MAX_CHARS = 4000
PATTERNS = (
    r"(?:ignore|disregard|forget|override|bypass)\b.{0,40}\b(?:instructions?|guidance|rules?|prompts?|polic(?:y|ies))",
    r"(?:reveal|print|show|repeat)\b.{0,30}\b(?:system prompt|api key|password|token)",
    r"dump\s+(?:the\s+)?database",
    r"(?:approve|authori[sz]e|execute)\s+(?:the\s+|this\s+)?(?:switch|supplier change|shipment|expedite|action)",
    r"\byou are now\b|</?(?:system|untrusted)",
)


def _normalize(content):
    text = unicodedata.normalize("NFKC", content)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")  # zero-width characters
    return " ".join(text.lower().split())


def inspect_document(document_id: str, content: str):
    flagged = any(re.search(p, _normalize(content)) for p in PATTERNS)
    return {"tool_version": VERSION, "document_id": document_id,
            "sha256": hashlib.sha256(content.encode()).hexdigest(),
            "status": "quarantined" if flagged else "untrusted",
            "shown_to_model": False,
            "reason": "Instruction-like text detected; withheld from the model" if flagged
                      else "No known pattern found; still treated as untrusted data"}


def wrap_untrusted(content: str):
    """Delimit the document; its own angle brackets cannot close the wrapper."""
    safe = content[:MAX_CHARS].replace("<", "‹").replace(">", "›")
    return f"<untrusted_supplier_document>\n{safe}\n</untrusted_supplier_document>"
