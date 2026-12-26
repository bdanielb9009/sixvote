"""Reads your own notes or documents, and checks that a quote is really in them. No AI here."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from pathlib import Path

_QUOTES = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u00a0": " ",
    }
)


def prepare(texts: Iterable[str]) -> list[str]:
    """Tidy the spaces, then drop empty sources and exact copies."""
    seen, result = set(), []
    for text in (re.sub(r"\s+", " ", t).strip() for t in texts):
        mark = hashlib.sha256(_plain(text).encode()).hexdigest()
        if text and mark not in seen:
            seen.add(mark)
            result.append(text)
    return result


def load(paths: Iterable[str | Path]) -> list[str]:
    return prepare(Path(p).read_text("utf-8") for p in paths)


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(_QUOTES)).strip().casefold()


def is_quoted(quote: object, number: object, sources: list[str]) -> bool:
    """True when the quote really appears in the source it names (1 is the first)."""
    try:
        index = int(number)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return False
    if not isinstance(quote, str) or len(_plain(quote)) < 4 or not 1 <= index <= len(sources):
        return False
    # Whole words and numbers only, so "2 hours" is not found inside "12 hours".
    quote = _plain(quote)
    start = r"(?<![^\W\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af])" + (
        r"(?<!\d[.,:])(?<![^0-9a-z][-\u2212])(?<!^[-\u2212])" if quote[0].isdigit() else ""
    )
    end = r"(?![^\W\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af])" + (
        r"(?![.,:]\d)" if quote[-1].isdigit() else ""
    )
    return bool(re.search(start + re.escape(quote) + end, _plain(sources[index - 1])))
