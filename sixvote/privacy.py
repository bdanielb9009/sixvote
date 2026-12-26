"""A quick look for private details before anything is sent. It won't catch everything."""

from __future__ import annotations

import re
from collections.abc import Iterable

_PATTERNS = {
    "an email address": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]*\w"),
    "an IP address": re.compile(
        r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}"
        r"(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"
    ),
    "a secret key": re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY|\b(?:sk|pk|rk)[-_][\w-]{16,}"
        r"|\bAIza[\w-]{30,}|\bxai-[\w-]{16,}|\bgithub_pat_\w{20,}"
        r"|\bAKIA[A-Z0-9]{16}\b|\bgh[pousr]_\w{20,}|\bxox[abpr]-[\w-]{10,}"
    ),
}
_CARD = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,30}(?!\d)")


def _is_card(text: str) -> bool:
    """Look at parts of it too, in case a code or another number sits beside the card."""
    starts = [0] + [m.end() for m in re.finditer(r"[ -]", text)]
    ends = [m.start() for m in re.finditer(r"[ -]", text)] + [len(text)]
    return any(_adds_up(re.sub(r"[ -]", "", text[s:e])) for s in starts for e in ends)


def _adds_up(number: str) -> bool:
    if not 13 <= len(number) <= 19:
        return False
    digits = [int(c) for c in number][::-1]
    total = sum(digits[0::2]) + sum(sum(divmod(d * 2, 10)) for d in digits[1::2])
    return total % 10 == 0 and len(set(digits)) > 1


def find_private(texts: Iterable[str]) -> list[str]:
    """Say what kinds of private detail are there. Never repeats the detail itself."""
    text = "\n".join(texts)
    found = [kind for kind, pattern in _PATTERNS.items() if pattern.search(text)]
    if any(_is_card(m[0]) for m in _CARD.finditer(text)):
        found.append("a card number")
    return found
