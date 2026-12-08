"""Find links in message text, including bare domains like ``bit.ly/abc``."""

import re

_TLDS = ("com|in|ly|net|org|info|top|xyz|io|co|me|link|site|online|live|club|shop|app|"
         "icu|buzz|click|cc|gd|at|id|win|loan|work|sbs|cfd|cyou|rest|monster|bank|gov")
URL_RE = re.compile(
    r"(?:https?://|www\.)[^\s<>\"']+"                       # explicit links
    r"|(?<![@\w.-])(?:[a-z0-9-]+\.)+(?:" + _TLDS + r")\b"   # bare domains, not emails/UPI
    r"(?:/[^\s<>\"']*)?",
    re.IGNORECASE,
)
_TRAILING = ".,;:!?)]}'\"।"


def find_urls(text):
    """Return (start, end, url) for each link, with trailing punctuation removed."""
    found = []
    for m in URL_RE.finditer(text):
        url = m.group(0).rstrip(_TRAILING)
        if "@" in text[m.end():m.end() + 1]:
            continue  # the "domain" is the start of an email-like string
        found.append((m.start(), m.start() + len(url), url))
    return found
