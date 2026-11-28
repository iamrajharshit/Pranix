# SPDX-License-Identifier: AGPL-3.0-only
"""Mask personal details in typed text before any provider sees it (plan §6.2, rule 3).

VEDA never needs a date, a time, a place, coordinates, an email, a phone number or a name: the chart
facts come from the server. Each one becomes "[masked]". House ordinals typed as numbers ("7th house")
become words first, so they survive and the model sees words, not digits (rule 2).

Limits, said plainly: a bare place name with no cue ("Pune is hot") can't be told from any other word,
so only cued places ("born in Pune", "I live in Pune") are masked. Masked text is never logged.
"""

from __future__ import annotations

import re
from functools import cache

from ..insight.entities import PLANETS

M = "[masked]"
_ORD = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh",
        "twelfth"]  # fmt: skip
_WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"

_STEPS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"), M),  # email
    (re.compile(r"\b(?:https?://|www\.)\S+", re.I), M),  # link
    (re.compile(r"-?\d{1,3}\.\d+(?:\s*°)?(?:\s*[NSEW]\b)?\s*,\s*-?\d{1,3}\.\d+(?:\s*°)?(?:\s*[NSEW]\b)?", re.I), M),
    (re.compile(r"\b\d{1,3}\s*°(?:\s*\d{1,2}\s*['′])?(?:\s*\d{1,2}\s*[\"″])?(?:\s*[NSEW]\b)?", re.I), M),
    (re.compile(r"\b\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}\b"), M),  # 08/12/1984
    (re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}(?:,?\s+\d{{2,4}})?\b", re.I), M),  # 8 Dec 1984
    (re.compile(rf"\b{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{2,4}})?\b", re.I), M),  # Dec 8, 1984
    (re.compile(r"\b\d{1,2}[:.]\d{2}(?:[:.]\d{2})?\s*(?:[ap]\.?\s?m\.?)?(?!\w)", re.I), M),  # 00:20, 12.20 am
    (re.compile(r"\b\d{1,2}\s*[ap]\.?\s?m\.?(?!\w)", re.I), M),  # 9pm
    (re.compile(r"\b(?:18|19|20)\d{2}\b"), M),  # a year
    (re.compile(r"(?<!\w)\+?\d[\d\s().-]{8,}\d\b"), "PHONE"),  # a phone: ten digits or more (checked below)
    (
        re.compile(r"\b((?:my name is|i am called|i'm called|call me)) [A-Za-z][\w-]*(?: [A-Z][\w-]*)?", re.I),
        r"\1 " + M,
    ),  # a name the person gives
]
_ORDINAL_HOUSE = re.compile(r"\b(1[0-2]|[1-9])(?:st|nd|rd|th)\b", re.I)
_HOUSE_NUMBER = re.compile(r"\b(house|bhava)\s+(1[0-2]|[1-9])\b", re.I)
_LONG_NUMBER = re.compile(r"\d{3,}")
_REPEAT = re.compile(r"(?:\[masked\][\s,]*){2,}")


_PLACE = re.compile(r"\b(in|at|near|from|to) ([A-Z][\w-]*(?:,? [A-Z][\w-]*)*)")


@cache
def _chart_words() -> frozenset[str]:
    """Capitalised words that are chart vocabulary, not places: planets, signs, stars, chart names."""
    from ..ephemeris.ruleset import load_ruleset

    rs = load_ruleset()
    words = {*PLANETS, *rs.signs, *(n.name for n in rs.nakshatras), "D1", "D9", "Lagna", "Navamsa", "Rasi", "VEDA"}
    return frozenset(w.split()[0].lower() for w in words)


def _place(m: re.Match[str]) -> str:
    return m.group(0) if m.group(2).split()[0].strip(",").lower() in _chart_words() else f"{m.group(1)} {M}"


def _phone(m: re.Match[str]) -> str:
    return M if sum(c.isdigit() for c in m.group(0)) >= 10 else m.group(0)


def mask(text: str) -> str:
    out = _ORDINAL_HOUSE.sub(lambda m: _ORD[int(m.group(1)) - 1], text)
    out = _HOUSE_NUMBER.sub(lambda m: f"{m.group(1)} {_WORDS[int(m.group(2)) - 1]}", out)
    for pattern, repl in _STEPS:
        out = pattern.sub(_phone if repl == "PHONE" else repl, out)
    out = _PLACE.sub(_place, out)
    out = _LONG_NUMBER.sub(M, out)  # anything else long and numeric (a PIN code, an id)
    return _REPEAT.sub(M + " ", out).strip()
