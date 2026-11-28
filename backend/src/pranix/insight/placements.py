# SPDX-License-Identifier: AGPL-3.0-only
"""Placement check: AI text may not put a planet where the chart doesn't (owner, 28 Nov 2026).

The entity check only asks whether a name was given. A model can still join two true names into a
false claim: "Saturn is placed in the seventh house" when Saturn sits in the third and only rules the
seventh. This finds claims that tie a planet to a house or a sign and compares them with the chart.

Which chart: the D9 when a sentence mentions only the D9 (or navamsa), the D1 when it mentions only
the D1 or neither, and either when it mentions both. Unknown birth time: no houses exist, so any house
claim is wrong; a sign that changed during the day isn't checked here (the entity check and the facts
cover it).

It leans towards letting a sentence through when the wording is ambiguous ("Saturn, the lord of your
seventh house in Aquarius": "in Aquarius" describes the house, not Saturn), so a correct sentence is
never replaced. What it does flag is plainly false.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
from typing import Any

from .entities import PLANETS

ORD = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh",
       "twelfth"]  # fmt: skip
_P = "|".join(PLANETS)
_O = "|".join(ORD)
_NOT_PLANET = rf"(?:(?!\b(?:{_P})\b)[^.!?;:])"
# words that show the "in ..." phrase describes something other than the planet's own position
_AMBIGUOUS = re.compile(r"\b(house|lord|rul\w*|looks?|looking|aspect\w*|gaze|drishti|sign of|towards?|opposite|"
                        r"from|than|unlike|while|whereas|and|or)\b", re.I)  # fmt: skip
_D9 = re.compile(r"\b(D9|navamsa|navamsha)\b", re.I)
_D1 = re.compile(r"\b(D1|birth chart|rasi)\b", re.I)


@cache
def _signs() -> tuple[str, ...]:
    from ..ephemeris.ruleset import load_ruleset

    return tuple(load_ruleset().signs)


@cache
def _forward() -> re.Pattern[str]:
    s = "|".join(_signs())
    return re.compile(
        rf"\b(?P<p>{_P})\b(?P<gap>{_NOT_PLANET}{{0,60}}?)\bin (?:the |your |its )?"
        rf"(?:(?P<ord>{_O}) house\b|(?P<sign>{s})\b)"
    )


_REVERSE = re.compile(
    rf"\b(?P<ord>{_O}) house\b(?P<gap>{_NOT_PLANET}{{0,25}}?)\b(?:holds|has|contains|hosts|is home to)\s+"
    rf"(?:only\s+)?(?:the\s+)?(?P<p>{_P})\b",
    re.I,
)


@dataclass(frozen=True)
class Truth:
    """Planet → (sign or None, house or None), per chart. Built from the Master; nothing personal."""

    charts: dict[str, dict[str, tuple[str | None, int | None]]] = field(default_factory=dict)


def truth_of(master: Mapping[str, Any]) -> Truth:
    charts: dict[str, dict[str, tuple[str | None, int | None]]] = {}
    for chart in ("d1", "d9"):
        planets = (master.get(chart) or {}).get("planets") or []
        if planets:
            charts[chart] = {p["id"]: (p.get("sign"), p.get("house")) for p in planets}
    return Truth(charts)


def _charts_for(sentence: str, t: Truth) -> list[str]:
    d9, d1 = bool(_D9.search(sentence)), bool(_D1.search(sentence))
    wanted = ["d9"] if d9 and not d1 else ["d1", "d9"] if d9 and d1 else ["d1"]
    return [c for c in wanted if c in t.charts]


def _holds(t: Truth, charts: list[str], planet: str, sign: str | None, house: int | None) -> bool:
    for c in charts:
        real_sign, real_house = t.charts[c].get(planet, (None, None))
        if sign is not None and (real_sign is None or real_sign == sign):
            return True  # a sign we can't know (options) is left to the facts
        if house is not None and real_house == house:
            return True
    return False


def wrong_claims(text: str, t: Truth) -> list[str]:
    """Claims in `text` that the chart contradicts, as short labels ("Saturn in the seventh house").
    Never the sentence itself, so the label is safe to log."""
    out: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        charts = _charts_for(sentence, t)
        if not charts:
            continue
        for m in _forward().finditer(sentence):
            if _AMBIGUOUS.search(m.group("gap")):
                continue
            planet, ordinal, sign = m.group("p"), m.group("ord"), m.group("sign")
            house = ORD.index(ordinal.lower()) + 1 if ordinal else None
            if not _holds(t, charts, planet, sign, house):
                out.append(f"{planet} in {sign or f'the {ordinal.lower()} house'}")
        for m in _REVERSE.finditer(sentence):
            if _AMBIGUOUS.search(m.group("gap")):
                continue
            planet = m.group("p").capitalize()
            house = ORD.index(m.group("ord").lower()) + 1
            if planet in PLANETS and not _holds(t, charts, planet, None, house):
                out.append(f"{planet} in the {m.group('ord').lower()} house")
    return list(dict.fromkeys(out))
