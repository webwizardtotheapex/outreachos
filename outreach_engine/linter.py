"""Content linter — catch the things that trip spam filters before you send.

Not a guarantee (filters are opaque), but it removes the obvious own-goals:
spammy phrases, too many links, shouting caps, missing personalization, and
bodies that are too short/long. Returns a score and human-readable issues; the
send step blocks anything at or above the configured score in strict mode.
"""
from __future__ import annotations

import re

# (pattern, weight, message)
_RULES = [
    (r"\b(free|100% free|risk[- ]free)\b", 2, "spam phrase: 'free'"),
    (r"\b(guarantee|guaranteed)\b", 2, "spam phrase: 'guarantee'"),
    (r"\b(act now|urgent|limited time|expires|don'?t miss)\b", 2, "urgency phrase"),
    (r"\b(click here|buy now|order now)\b", 2, "pushy CTA"),
    (r"\b(cheap|discount|bonus|cash|earn \$)\b", 1, "money/discount phrase"),
    (r"\${0,1}\d[\d,]*\s*(million|/day|per day)", 2, "income-claim pattern"),
    (r"!!+", 1, "multiple exclamation marks"),
    (r"\$\$+", 2, "multiple dollar signs"),
]


def lint(subject: str, body: str, require_tokens=("{first_name}",)) -> dict:
    """Lint a RAW template (before rendering) so we can also check that the
    personalization tokens are present. Pass rendered text with require_tokens=()
    to lint a finished email."""
    text = f"{subject}\n{body}"
    low = text.lower()
    issues, score = [], 0

    for pat, w, msg in _RULES:
        if re.search(pat, low):
            issues.append(msg)
            score += w

    links = len(re.findall(r"https?://", low))
    if links > 2:
        issues.append(f"{links} links (keep to <=2 in cold email)")
        score += 2

    letters = [c for c in text if c.isalpha()]
    if letters:
        caps_ratio = sum(c.isupper() for c in letters) / len(letters)
        if caps_ratio > 0.3:
            issues.append("excessive capitalisation")
            score += 1

    words = len(re.findall(r"\w+", body))
    if words < 25:
        issues.append(f"body very short ({words} words) — looks templated")
        score += 1
    elif words > 200:
        issues.append(f"body long ({words} words) — trim for cold outreach")
        score += 1

    for tok in require_tokens:
        if tok not in text:
            issues.append(f"missing personalization token {tok}")
            score += 1

    return {"score": score, "issues": issues}
