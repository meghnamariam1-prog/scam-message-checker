"""Tools the agent can call. Each returns plain JSON-serialisable data.

* check_url      — rule-based link check. It never opens the link.
* lookup_reports — how often this scam type has been checked before.
* get_advice     — fixed, reviewed next steps.
"""

import ipaddress
from urllib.parse import urlsplit

from app.advice import LANGUAGES, advice_steps
from app.labels import LABELS
from app.urls import find_urls

SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "cutt.ly", "rb.gy", "is.gd", "goo.gl", "ow.ly",
    "shorturl.at", "tiny.cc", "rebrand.ly", "s.id", "t.ly", "bitly.com",
}
# Brand keyword -> official registrable domains.
OFFICIAL = {
    "sbi": ["sbi.co.in", "onlinesbi.sbi", "sbi.bank.in", "sbicard.com"],
    "hdfc": ["hdfcbank.com", "hdfc.com", "hdfcbank.bank.in"],
    "icici": ["icicibank.com", "icici.bank.in"],
    "axis": ["axisbank.com", "axis.bank.in"],
    "kotak": ["kotak.com", "kotak.bank.in"],
    "paytm": ["paytm.com"],
    "phonepe": ["phonepe.com"],
    "amazon": ["amazon.in", "amazon.com"],
    "flipkart": ["flipkart.com"],
    "indiapost": ["indiapost.gov.in"],
    "bluedart": ["bluedart.com"],
    "delhivery": ["delhivery.com"],
    "dhl": ["dhl.com", "dhl.co.in"],
    "fedex": ["fedex.com"],
    "uidai": ["uidai.gov.in"],
    "aadhaar": ["uidai.gov.in"],
    "incometax": ["incometax.gov.in"],
    "irctc": ["irctc.co.in"],
    "epfo": ["epfindia.gov.in"],
    "npci": ["npci.org.in"],
    "kbc": [],
}
# Registries open only to Indian banks and government bodies.
TRUSTED_SUFFIXES = (".bank.in", ".gov.in")
BAIT_WORDS = ("kyc", "verify", "update", "reward", "prize", "lottery", "refund", "claim",
              "login", "redelivery", "fee", "bonus", "gift", "winner", "unblock", "secure")
RISKY_TLDS = (".top", ".xyz", ".icu", ".buzz", ".click", ".rest", ".monster", ".cyou",
              ".sbs", ".cfd", ".live", ".online", ".site", ".shop", ".win", ".loan", ".work")


def _is_official(host, domains):
    return any(host == d or host.endswith("." + d) for d in domains)


def check_url(url: str) -> dict:
    raw = url.strip()
    parsed = urlsplit(raw if "://" in raw else "http://" + raw)
    host = (parsed.hostname or "").lower()
    score, reasons = 0, []

    def flag(points, reason):
        nonlocal score
        score += points
        reasons.append(reason)

    if not host:
        return {"url": raw, "domain": "", "risk": "high",
                "reasons": ["Could not read a domain from this link"], "opened": False}

    try:
        ipaddress.ip_address(host)
        flag(3, "Uses a raw IP address instead of a website name")
    except ValueError:
        pass
    if "xn--" in host:
        flag(3, "Uses look-alike characters (punycode) to imitate a real name")
    if host in SHORTENERS or host.removeprefix("www.") in SHORTENERS:
        flag(2, "A URL shortener hides the real destination")
    if "@" in raw.split("://", 1)[-1].split("/", 1)[0]:
        flag(2, "Contains '@', which can disguise the real destination")

    trusted = host.endswith(TRUSTED_SUFFIXES)
    compact = host.replace("-", "").replace(".", "")
    for brand, domains in OFFICIAL.items():
        if brand in compact and not _is_official(host, domains) and not trusted:
            flag(3, f"Mentions '{brand}' but is not {brand.upper()}'s official website")
            break

    text = (host + parsed.path).lower()
    bait = [w for w in BAIT_WORDS if w in text]
    if bait and not trusted:
        flag(1, "Uses bait words: " + ", ".join(bait[:3]))
    if host.endswith(RISKY_TLDS):
        flag(1, f"Uses a domain ending often seen in scams ({host.rsplit('.', 1)[-1]})")
    if host.count("-") >= 2:
        flag(1, "Long hyphenated domain name, common in fake sites")
    if raw.lower().startswith("http://"):
        flag(1, "Not encrypted (http, not https)")

    risk = "high" if score >= 3 else "medium" if score >= 1 else "low"
    return {"url": raw, "domain": host, "risk": risk, "reasons": reasons,
            "opened": False, "note": "Checked with rules only; the link was not opened."}


def extract_urls(text: str) -> list:
    return [u for _, _, u in find_urls(text)]


def get_advice(label: str, language: str = "en") -> dict:
    if label not in LABELS:
        raise ValueError(f"unknown label: {label}")
    language = language if language in LANGUAGES else "en"
    return {"label": label, "language": language, "steps": advice_steps(label, language)}


def lookup_reports(scam_type: str, db) -> dict:
    if scam_type not in LABELS:
        raise ValueError(f"unknown scam type: {scam_type}")
    counts = db.report_counts(scam_type)
    return {"scam_type": scam_type, **counts}


TOOL_SPECS = [
    {"toolSpec": {
        "name": "check_url",
        "description": "Check a link from the message for scam signs (look-alike brand names, "
                       "shorteners, IP addresses, risky domain endings). Does not open the link.",
        "inputSchema": {"json": {"type": "object", "properties": {
            "url": {"type": "string", "description": "The link exactly as it appears"}},
            "required": ["url"]}}}},
    {"toolSpec": {
        "name": "lookup_reports",
        "description": "How many messages of this scam type were checked in the last 30 days "
                       "and in total.",
        "inputSchema": {"json": {"type": "object", "properties": {
            "scam_type": {"type": "string", "enum": list(LABELS)}},
            "required": ["scam_type"]}}}},
    {"toolSpec": {
        "name": "get_advice",
        "description": "The fixed, reviewed next steps shown to the user for this label. "
                       "Use it to avoid contradicting the advice; do not rewrite it.",
        "inputSchema": {"json": {"type": "object", "properties": {
            "label": {"type": "string", "enum": list(LABELS)},
            "language": {"type": "string", "enum": list(LANGUAGES)}},
            "required": ["label"]}}}},
]


def run_tool(name: str, tool_input: dict, db) -> dict:
    """Execute a tool by name. Errors go back to the LLM as data, never raised."""
    try:
        if name == "check_url":
            return check_url(str(tool_input["url"]))
        if name == "lookup_reports":
            return lookup_reports(str(tool_input["scam_type"]), db)
        if name == "get_advice":
            return get_advice(str(tool_input["label"]), str(tool_input.get("language", "en")))
        return {"error": f"unknown tool: {name}"}
    except (KeyError, TypeError, ValueError) as e:
        return {"error": f"{type(e).__name__}: {e}"}
