"""The voting rules. No network calls here, so this part is easy to test."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

_UNKNOWN = {"", "unknown", "not sure", "unsure", "n/a", "na", "none", "null", "unclear"}
_CLOCK = re.compile(r"(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)")
_CLOCK_24 = re.compile(r"(\d{1,2}):(\d{2})")
_DURATION = re.compile(r"(\d+(?:\.\d+)?)\s*(hours?|hrs?|h|minutes?|mins?)")
_COMMAS = re.compile(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?")
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
_UNIT = re.compile(
    r"-?[\d.,]+ ?(?!jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[^\W\d_]{1,3}", re.I
)
_WORDS = {"true": "yes", "false": "no", "noon": "12:00", "midday": "12:00", "midnight": "00:00"}


def _number(value: Any) -> str:
    """Write a number one way, so 5, 5.0 and "5.00" match. Nothing is rounded."""
    text = format(Decimal(str(value)), "f")
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return "0" if text == "-0" else text


def normalise(value: Any) -> str | None:
    """Turn different spellings of one answer into the same text.

    "2 pm", "2:00PM" and "14:00" all become "14:00". "2 hours" and "120 min"
    both become "120 min". Returns None when the model did not know.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return _number(value)
    if isinstance(value, (list, tuple)):
        parts = [normalise(v) for v in value]
        return ", ".join(p for p in parts if p) or None

    given = re.sub(r"\s+", " ", str(value)).strip().rstrip(".")
    text = given.lower()
    text = re.sub(r"\b([ap])\.\s?m\b", r"\1m", text)  # "2 p.m." is "2 pm"
    if text in _UNKNOWN:
        return None
    if text in _WORDS:
        return _WORDS[text]
    if m := _CLOCK.fullmatch(text):
        hour, minute = int(m[1]), int(m[2] or 0)
        if 1 <= hour <= 12 and minute < 60:
            return f"{hour % 12 + (12 if m[3] == 'pm' else 0):02d}:{minute:02d}"
    if m := _CLOCK_24.fullmatch(text):
        if int(m[1]) < 24 and int(m[2]) < 60:
            return f"{int(m[1]):02d}:{m[2]}"
    if m := _DURATION.fullmatch(text):
        return f"{_number(Decimal(m[1]) * (60 if m[2].startswith('h') else 1))} min"
    if _COMMAS.fullmatch(text):
        text = text.replace(",", "")
    if _NUMBER.fullmatch(text):
        return _number(text)
    if _UNIT.fullmatch(given):
        # Capitals matter here: 1 mW is not 1 MW.
        return re.sub(r" |(?<=\d),(?=\d{3}(?!\d))", "", given)
    return text


def votes_needed(asked: int, agree: int = 66) -> int:
    """Turn a pass mark into votes: 66 means 4 of 6 or 7 of 10.

    It rounds up. It never goes below two votes, or below more than half.
    """
    if not 1 <= agree <= 100:
        raise ValueError("The pass mark must be from 1 to 100 percent.")
    return max(2, asked // 2 + 1, -(-asked * agree // 100))


def check_settings(
    asked: int, fields: list[str], needed: int | None, strict: Iterable[str], agree: int
) -> int:
    """Refuse settings that can't work, and say how many votes are needed."""
    if not fields:
        raise ValueError("Give at least one field to check.")
    if set(strict) - set(fields):
        raise ValueError("Every strict field must also be in the list of fields.")
    if asked < 2:
        raise ValueError("Ask at least two models. One model cannot agree with itself.")
    least = votes_needed(asked, 1)
    needed = votes_needed(asked, agree) if needed is None else needed
    if not least <= needed <= asked:
        raise ValueError(f"needed must be between {least} and {asked}.")
    return needed


@dataclass
class FieldResult:
    name: str
    agreed: bool
    value: str | None
    votes: dict[str, list[str]] = field(default_factory=dict)  # answer -> models
    no_answer: list[str] = field(default_factory=list)
    strict: bool = False
    first_votes: dict[str, list[str]] | None = None  # set when a cross-review ran
    judge: str | None = None  # the model that settled a split, if one did

    @property
    def settled(self) -> bool:
        return self.agreed or self.judge is not None


@dataclass
class Verdict:
    fields: dict[str, FieldResult]
    needed: int
    asked: int
    errors: dict[str, str] = field(default_factory=dict)
    reasons: dict[str, str] = field(default_factory=dict)  # model -> why, for --options
    warnings: list[str] = field(default_factory=list)

    @property
    def sure(self) -> bool:
        """True only when every field was agreed."""
        return bool(self.fields) and all(f.agreed for f in self.fields.values())

    @property
    def answer(self) -> dict[str, str] | None:
        """The settled answer, or None. There is no best guess on purpose."""
        if not self.fields or not all(f.settled for f in self.fields.values()):
            return None
        return {k: f.value for k, f in self.fields.items()}


def decide(
    answers: Mapping[str, Mapping[str, Any] | None],
    fields: Iterable[str],
    needed: int | None = None,
    errors: Mapping[str, str] | None = None,
    strict: Iterable[str] = (),
    agree: int = 66,
) -> Verdict:
    """Compare answers field by field.

    answers: model name -> its answer, or None if that model failed.
    needed:  how many models must give the same value, if you want an exact number.
    agree:   the pass mark in percent, used when needed is not given.
    strict:  fields where every model asked must agree, such as a closing date.

    A model that fails or says "unknown" still counts as asked. Silence makes
    agreement harder, never easier.
    """
    fields = list(dict.fromkeys(fields))
    strict = set(strict)
    asked = len(answers)
    needed = check_settings(asked, fields, needed, strict, agree)

    results = {}
    for name in fields:
        votes: dict[str, list[str]] = defaultdict(list)
        silent = []
        for model, answer in answers.items():
            value = normalise(answer.get(name)) if answer else None
            (silent if value is None else votes[value]).append(model)
        top = max(votes, key=lambda v: len(votes[v]), default=None)
        agreed = top is not None and len(votes[top]) >= (asked if name in strict else needed)
        results[name] = FieldResult(
            name, agreed, top if agreed else None, dict(votes), silent, name in strict
        )
    return Verdict(results, needed, asked, dict(errors or {}))
