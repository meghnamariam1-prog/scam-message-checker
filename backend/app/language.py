"""Guess whether a message is English, Hindi (Devanagari) or Hinglish."""

import re

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_LETTER = re.compile(r"[^\W\d_]")
_HINGLISH_WORDS = {
    "hai", "hain", "aapka", "aapke", "aapki", "apna", "apne", "karein", "kare", "karo",
    "kijiye", "nahi", "nahin", "turant", "mein", "aaj", "jayega", "jaayega", "hoga",
    "raha", "rahi", "paise", "bhejein", "abhi", "liye", "yeh", "woh", "kya", "ho",
    "gaya", "gayi", "milega", "jeeta", "jeete", "aap", "lijiye", "dijiye", "par", "ke",
}


def detect_language(text: str) -> str:
    letters = _LETTER.findall(text)
    if letters and len(_DEVANAGARI.findall(text)) / len(letters) > 0.3:
        return "hi"
    words = re.findall(r"[a-z]+", text.lower())
    if sum(w in _HINGLISH_WORDS for w in words) >= 2:
        return "hinglish"
    return "en"
