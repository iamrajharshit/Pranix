# SPDX-License-Identifier: AGPL-3.0-only
"""Which chart targets a question is about (plan §6.2, AI routing design §4.2 step 4).

Deterministic: a small grammar over the question and the focus bundle's own links. "What about its
lord?" means the lord link already in the bundle, never a guess by the model. At most two targets are
added to the focus; anything unclear stays on the focus. Runs on the server only, before masking (the
grammar needs the words "seventh house"; masking keeps those).
"""

from __future__ import annotations

import re

from ..insight.entities import PLANETS
from ..jyotish.bundle import InspectionBundle, InspectionSet

MAX_ADDED = 2
_ORD = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh",
        "twelfth"]  # fmt: skip
_WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
_PLANET = re.compile(r"\b(" + "|".join(PLANETS) + r")\b", re.I)
_HOUSE = re.compile(
    rf"\b(?:({'|'.join(_ORD)}|(?:1[0-2]|[1-9])(?:st|nd|rd|th)) (?:house|bhava)|"
    rf"(?:house|bhava) ({'|'.join(_WORDS)}|1[0-2]|[1-9]))\b",
    re.I,
)
_LORD = re.compile(r"\b(its|the|their|this) (lord|ruler)\b|\bwho rules (it|this)\b", re.I)
_LOOKED_BY = re.compile(r"\b(who|what|which planets?) (looks?|is looking) at (it|this|me)\b|\baspect(s|ed|ing)?\b|"
                        r"\bdrishti\b|\bgaze\b|\blooked at by\b", re.I)  # fmt: skip
_LOOKS_AT = re.compile(r"\bwhat does (it|this) look at\b|\bwhere does (it|this) look\b", re.I)
_OTHER = re.compile(r"\b(d9|navamsa|navamsha|d1|birth chart|rasi chart)\b", re.I)
_EXCHANGE = re.compile(r"\b(exchange|parivartana|swap)\b", re.I)

Key = tuple[str, str]  # (chart, "planet:Jupiter" | "house:7")


def _house_number(m: re.Match[str]) -> int:
    word = (m.group(1) or m.group(2)).lower()
    if word in _ORD:
        return _ORD.index(word) + 1
    if word in _WORDS:
        return _WORDS.index(word) + 1
    return int(re.sub(r"\D", "", word))


def route(message: str, focus: Key | None, sets: dict[str, InspectionSet], known_time: bool) -> list[Key]:
    """Targets to add to the focus, in a fixed order, at most MAX_ADDED, never the focus itself.
    `sets` holds the charts that exist for this profile ("d1", and "d9" when the birth time is known)."""
    chart = focus[0] if focus else "d1"
    other = "d9" if chart == "d1" else "d1"
    if focus is None and re.search(r"\b(d9|navamsa|navamsha)\b", message, re.I) and "d9" in sets:
        chart = "d9"  # a whole-chart question about the D9
    bundle: InspectionBundle | None = sets[focus[0]].bundles.get(focus[1]) if focus and focus[0] in sets else None
    out: list[Key] = []

    def add(c: str, key: str) -> None:
        if c in sets and key in sets[c].bundles and (c, key) != focus and (c, key) not in out:
            out.append((c, key))

    for m in _PLANET.finditer(message):
        add(chart, f"planet:{m.group(1).capitalize()}")
    if known_time:
        for m in _HOUSE.finditer(message):
            add(chart, f"house:{_house_number(m)}")
    if bundle is not None:
        if _LORD.search(message):
            if bundle.lord is not None:
                add(chart, f"planet:{bundle.lord.planet}")
            elif bundle.acts_through:
                add(chart, f"planet:{bundle.acts_through}")
            elif bundle.dispositor is not None and len(bundle.dispositor.steps) > 1:
                add(chart, f"planet:{bundle.dispositor.steps[1]}")
        if _LOOKED_BY.search(message):
            for p in bundle.aspects_in or []:
                add(chart, f"planet:{p}")
        if _LOOKS_AT.search(message):
            for h in bundle.aspects_out or []:
                add(chart, f"house:{h.house}")
        if _OTHER.search(message):
            add(other, focus[1])  # type: ignore[index]  # bundle exists, so focus does
        if _EXCHANGE.search(message) and bundle.dispositor is not None and bundle.dispositor.pair:
            for p in bundle.dispositor.pair:
                add(chart, f"planet:{p}")
    return out[:MAX_ADDED]
