"""Mask personal data before text reaches the LLM, translation or the database.

Kept on purpose: money amounts (a red flag in themselves) and link domains and
paths (needed by ``check_url``). Query strings are dropped from links because
they often carry phone numbers or IDs.

Not masked: personal names. Reliable name detection in Hindi and Hinglish
needs a named-entity model, which is not in this build.
"""

import re

from app.urls import find_urls

_AMOUNT = re.compile(r"(?:₹|\bRs\.?|\bINR)\s?\d[\d,]*(?:\.\d+)?", re.IGNORECASE)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_UPI = re.compile(r"\b[\w.-]{2,}@[a-zA-Z][a-zA-Z0-9]+\b")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_CARD = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
_PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
_AADHAAR = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
_LONG_DIGITS = re.compile(r"(?<!\d)\d{4,}(?!\d)")


def _protect(text, spans, store):
    """Replace spans with placeholders so later rules cannot touch them."""
    for start, end, value in sorted(spans, reverse=True):
        store.append(value)
        text = text[:start] + f"\x00{len(store) - 1}\x00" + text[end:]
    return text


def mask_pii(text: str) -> str:
    kept = []
    url_spans = []
    for start, end, url in find_urls(text):
        url_spans.append((start, end, url.split("?", 1)[0] + ("?[QUERY]" if "?" in url else "")))
    text = _protect(text, url_spans, kept)
    text = _protect(text, [(m.start(), m.end(), m.group(0)) for m in _AMOUNT.finditer(text)], kept)

    text = _EMAIL.sub("[EMAIL]", text)
    text = _UPI.sub("[UPI_ID]", text)
    text = _PAN.sub("[PAN]", text)
    text = _CARD.sub("[CARD]", text)
    text = _PHONE.sub("[PHONE]", text)
    text = _AADHAAR.sub("[AADHAAR]", text)
    text = _LONG_DIGITS.sub("[NUMBER]", text)

    return re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m.group(1))], text)
