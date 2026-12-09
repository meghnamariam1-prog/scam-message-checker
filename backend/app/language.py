"""Work out which language a message is in.

* ``detect_language`` picks the language for advice and replies: en, hi or hinglish
  (the three languages the advice templates and the classifier cover).
* ``language_info`` is what the agent's detect_language tool returns. It also
  recognises other Indian scripts, so the agent can decide to translate first.
"""

import re

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_LETTER = re.compile(r"[^\W\d_]")
_HINGLISH_WORDS = {
    "hai", "hain", "aapka", "aapke", "aapki", "apna", "apne", "karein", "kare", "karo",
    "kijiye", "nahi", "nahin", "turant", "mein", "aaj", "jayega", "jaayega", "hoga",
    "raha", "rahi", "paise", "bhejein", "abhi", "liye", "yeh", "woh", "kya", "ho",
    "gaya", "gayi", "milega", "jeeta", "jeete", "aap", "lijiye", "dijiye", "par", "ke",
}

# The classifier was fine-tuned on these three only.
BERT_LANGUAGES = ("en", "hi", "hinglish")
NAMES = {"en": "English", "hi": "Hindi", "hinglish": "Hinglish"}

# Unicode blocks of other scripts used in India: (code, language, script, first, last).
_SCRIPTS = [
    ("bn", "Bengali", "Bengali", 0x0980, 0x09FF),
    ("pa", "Punjabi", "Gurmukhi", 0x0A00, 0x0A7F),
    ("gu", "Gujarati", "Gujarati", 0x0A80, 0x0AFF),
    ("or", "Odia", "Odia", 0x0B00, 0x0B7F),
    ("ta", "Tamil", "Tamil", 0x0B80, 0x0BFF),
    ("te", "Telugu", "Telugu", 0x0C00, 0x0C7F),
    ("kn", "Kannada", "Kannada", 0x0C80, 0x0CFF),
    ("ml", "Malayalam", "Malayalam", 0x0D00, 0x0D7F),
    ("ur", "Urdu", "Arabic", 0x0600, 0x06FF),
]


def detect_language(text: str) -> str:
    letters = _LETTER.findall(text)
    if letters and len(_DEVANAGARI.findall(text)) / len(letters) > 0.3:
        return "hi"
    words = re.findall(r"[a-z]+", text.lower())
    if sum(w in _HINGLISH_WORDS for w in words) >= 2:
        return "hinglish"
    return "en"


def language_info(text: str) -> dict:
    letters = _LETTER.findall(text)
    found = None
    if letters:
        counts = {code: sum(lo <= ord(ch) <= hi for ch in letters)
                  for code, _, _, lo, hi in _SCRIPTS}
        code = max(counts, key=counts.get)
        if counts[code] / len(letters) > 0.3:
            found = next(s for s in _SCRIPTS if s[0] == code)
    if found:
        code, name, script = found[:3]
    else:
        code = detect_language(text)
        name = NAMES[code]
        script = "Devanagari" if code == "hi" else "Latin"
    return {
        "language": code,
        "name": name,
        "script": script,
        "bert_supported": code in BERT_LANGUAGES,
        "note": "The classifier was fine-tuned on English, Hindi and Hinglish only.",
    }
