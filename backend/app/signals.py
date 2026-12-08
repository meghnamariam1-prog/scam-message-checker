"""Named checks shown to the user as evidence, and the 5-step verdict scale.

Each check either "held" (looks fine), "reacted" (a warning sign) or was
"skipped". They are computed with rules from the masked text, the link checks,
the classifier and the LLM review, so the evidence is the same for every
identical message and does not depend on the LLM's wording.
"""

import re

from app.labels import DESCRIPTIONS

SIGNAL_NAMES = {
    "classifier": "Pattern match",
    "urgency": "Pressure",
    "link": "Link",
    "money": "Money",
    "secrets": "OTP / PIN",
    "phone": "Phone number",
    "prize": "Prize or reward",
    "ai_review": "AI review",
}

URGENCY = ("today", "immediately", "urgent", "urgently", "within 24", "expire", "expires", "expired",
           "blocked", "block", "suspend", "suspended",
           "last chance", "turant", "aaj", "abhi", "तुरंत", "आज", "बंद")
MONEY = ("pay", "payment", "paying", "fee", "fees", "deposit", "₹", "rs ", "rs.", "inr", "paise", "charges",
         "शुल्क", "भुगतान", "रुपये")
SECRETS = ("otp", "pin", "cvv", "password", "passwords", "ओटीपी")
PRIZE = ("won", "win", "winner", "lottery", "prize", "prizes", "reward", "rewards", "cashback", "jeeta", "jeete",
         "इनाम", "जीत")

SCALE = [("safe", "Safe"), ("probably_fine", "Probably fine"), ("careful", "Be careful"),
         ("likely_scam", "Likely scam"), ("scam", "Scam")]


def has_any(text, words):
    """Whole-word match for plain English words (so 'pin' doesn't match 'shopping'),
    substring match for symbols and Devanagari."""
    for w in words:
        if w.isascii() and w.replace(" ", "").isalnum():
            if re.search(rf"\b{re.escape(w)}\b", text):
                return True
        elif w in text:
            return True
    return False


def _signal(key, status, detail):
    return {"key": key, "name": SIGNAL_NAMES[key], "status": status, "detail": detail}


def compute_signals(masked, label, confidence, url_checks, llm_used, llm_label, summary):
    low = masked.lower()
    pct = round(confidence * 100)
    out = []

    if label == "genuine":
        out.append(_signal("classifier", "held", f"Reads like a normal message ({pct}%)"))
    else:
        out.append(_signal("classifier", "reacted",
                           f"Matches {DESCRIPTIONS[label]} messages ({pct}%)"))

    out.append(_signal("urgency", "reacted", "Rushes you or threatens a block or deadline")
               if has_any(low, URGENCY) else _signal("urgency", "held", "No deadline or threat"))

    if not url_checks:
        out.append(_signal("link", "held", "No link in the message"))
    else:
        worst = max(url_checks, key=lambda c: {"low": 0, "medium": 1, "high": 2}[c["risk"]])
        if worst["risk"] == "low":
            out.append(_signal("link", "held", f"{worst['domain']} looks like an official site"))
        else:
            reason = worst["reasons"][0] if worst["reasons"] else "Looks risky"
            out.append(_signal("link", "reacted", f"{worst['domain']}: {reason}"))

    out.append(_signal("money", "reacted", "Asks for money or mentions a fee")
               if has_any(low, MONEY) else _signal("money", "held", "Doesn't ask for money"))
    out.append(_signal("secrets", "reacted", "Mentions an OTP, PIN or password")
               if has_any(low, SECRETS) else _signal("secrets", "held", "Doesn't ask for an OTP or PIN"))
    out.append(_signal("phone", "reacted", "Asks you to call or message a number")
               if "[PHONE]" in masked else _signal("phone", "held", "No number to call"))
    out.append(_signal("prize", "reacted", "Promises a prize, reward or cashback")
               if has_any(low, PRIZE) else _signal("prize", "held", "No prize or reward"))

    if not llm_used:
        out.append(_signal("ai_review", "skipped", "AI review not available for this check"))
    elif llm_label and llm_label != "genuine":
        out.append(_signal("ai_review", "reacted", summary or "The AI also flagged this message"))
    else:
        out.append(_signal("ai_review", "held", summary or "The AI found nothing suspicious"))
    return out


def verdict_scale(label, confidence, uncertain, reacted):
    """Map the result onto Safe -> Probably fine -> Be careful -> Likely scam -> Scam."""
    if label != "genuine":
        if confidence < 0.60:
            step = 2
        elif uncertain or confidence < 0.85:
            step = 3
        else:
            step = 4
    else:
        if uncertain or reacted >= 3:
            step = 2
        elif reacted >= 1 or confidence < 0.85:
            step = 1
        else:
            step = 0
    key, text = SCALE[step]
    return {"step": step, "key": key, "label": text}
