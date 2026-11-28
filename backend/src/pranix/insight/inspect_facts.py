# SPDX-License-Identifier: AGPL-3.0-only
"""FACTS for one Inspector target: fixed English sentences, one per fact id (AI routing design §4.3).

Every AI task about a placement (the Inspector Reading now, VEDA later) is given these sentences and
nothing else about the chart. They are built from the bundle, so they say exactly what the engine
found and no more: words, not digits (rule 2), no degrees, no dates, nothing about the person.
At sign level (no birth time) only sign-level facts exist, plus one line saying what is unknown (D56).
"""

from __future__ import annotations

from typing import Any

from ..jyotish.bundle import Dispositor, HouseRef, InspectionBundle
from .inspect_text import _copy

NODES = ("Rahu", "Ketu")


def _and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


class _Words:
    def __init__(self, locale: str) -> None:
        c = _copy(locale)
        self.ordinals: list[str] = c["ordinals"]
        self.house_words: list[str] = c["house_words"]
        self.phrase: dict[str, str] = c["dignity_phrase"]

    def ord(self, house: int) -> str:
        return self.ordinals[house - 1]

    def dig(self, dignity: str | None) -> str:
        return f", {self.phrase[dignity]}" if dignity in self.phrase else ""

    def holds(self, h: HouseRef) -> str:
        return f"holds {_and(h.occupants)}" if h.occupants else "is empty"

    def house(self, h: HouseRef) -> str:
        return f"the {self.ord(h.house)} house ({h.sign}, {'with ' + _and(h.occupants) if h.occupants else 'empty'})"


def _other(chart: str) -> str:
    return "D9" if chart == "d1" else "D1"


def _chain(planet: str, d: Dispositor) -> str:
    if d.end == "final" and d.steps == [planet]:
        return f"{planet} is in its own sign, so it is its own final dispositor."
    head = f"Its chain of sign lords runs {', then '.join(d.steps)}"
    if d.end == "final":
        return f"{head}, and ends with {d.steps[-1]} in its own sign."
    if d.end == "exchange" and d.pair:
        return f"{head}, and ends in an exchange: {d.pair[0]} and {d.pair[1]} sit in each other's signs."
    if d.end == "cycle" and d.cycle_members:
        return f"{head}, and loops back through {_and(d.cycle_members)}."
    return f"{head}, and stops at {d.steps[-1]}, whose sign depends on the birth time."


def _planet(b: InspectionBundle, w: _Words) -> list[tuple[str, str]]:
    p, planet, key = b.placement, b.target.ref, f"{b.chart}.{b.target.ref.lower()}"
    assert p is not None
    out: list[tuple[str, str]] = []
    if p.sign is None:
        where = f"{planet} is in {' or '.join(p.sign_options or [])}, depending on the birth time."
    elif p.house is not None:
        where = f"{planet} is in {p.sign}{w.dig(p.dignity)}, in the {w.ord(p.house)} house."
    else:
        where = f"{planet} is in {p.sign}{w.dig(p.dignity)}."
    extra = []
    if p.nakshatra:
        extra.append(f"Its star is {p.nakshatra}.")
    elif p.nakshatra_options:
        extra.append(f"Its star is {' or '.join(p.nakshatra_options)}, depending on the birth time.")
    if p.retrograde and planet not in NODES:
        extra.append("It is retrograde.")
    if p.vargottama:
        extra.append("It is vargottama: the same sign in the D1 and the D9.")
    out.append((f"{key}.placement", " ".join([where, *extra])))

    if b.houses_ruled is not None:
        if planet in NODES:
            text = f"{planet} rules no sign; it acts through {b.acts_through}, the lord of its sign."
        else:
            text = f"{planet} rules {_and([w.house(h) for h in b.houses_ruled])}."
            if any(h.house == 1 for h in b.houses_ruled):
                text += f" That makes {planet} the lord of the rising sign."
        out.append((f"{key}.houses_ruled", text))
    elif planet in NODES and b.acts_through:
        out.append((f"{key}.placement.node", f"{planet} rules no sign; it acts through {b.acts_through}."))

    if b.level == "house":
        sits = f"{_and(b.sits_with)} {'sits' if len(b.sits_with) == 1 else 'sit'} with {planet}." if b.sits_with \
            else f"No other planet sits with {planet}."  # fmt: skip
        out.append((f"{key}.sits_with", sits))
        looks = []
        if b.aspects_out:
            looks.append(f"{planet} looks at {_and([w.house(h) for h in b.aspects_out])}.")
        if b.aspects_in:
            verb = "looks" if len(b.aspects_in) == 1 else "look"
            looks.append(f"{_and(b.aspects_in)} {verb} at {planet}'s house.")
        else:
            looks.append(f"No planet looks at {planet}'s house.")
        out.append((f"{key}.aspects", " ".join(looks)))
        if b.either_side is not None:
            e = b.either_side
            out.append((f"{key}.either_side",
                        f"On one side, the {w.ord(e.before.house)} house {w.holds(e.before)}; on the other, "
                        f"the {w.ord(e.after.house)} house {w.holds(e.after)}."))  # fmt: skip
        if b.other_chart is not None:
            o = b.other_chart
            out.append((f"{key}.other_chart",
                        f"In the {o.chart.upper()}, {planet} is in {o.sign}{w.dig(o.dignity)}, "
                        f"in the {w.ord(o.house)} house."))  # fmt: skip
    else:
        if p.sign is not None:
            same = f"{_and(b.sits_with)} {'shares' if len(b.sits_with) == 1 else 'share'} {p.sign} with {planet}." \
                if b.sits_with else f"No other planet shares {p.sign} with {planet}."  # fmt: skip
            out.append((f"{key}.same_sign", same))
        if b.aspects_out_signs is not None:
            looks = [f"{planet} looks at {_and(b.aspects_out_signs)}."]
            if b.aspects_in:
                verb = "looks" if len(b.aspects_in) == 1 else "look"
                looks.append(f"{_and(b.aspects_in)} {verb} at {p.sign}.")
            out.append((f"{key}.aspects_by_sign", " ".join(looks)))

    if b.dispositor is not None:
        out.append((f"{key}.dispositor", _chain(planet, b.dispositor)))
    return out


def _house(b: InspectionBundle, w: _Words) -> list[tuple[str, str]]:
    h, lord = b.house, b.lord
    assert h is not None and lord is not None
    key, word, other = f"{b.chart}.house_{h.house}", w.house_words[h.house - 1], _other(b.chart)
    rising = ", the rising sign" if h.house == 1 else ""
    out = [(f"{key}.occupants", f"House {word} is {h.sign}{rising}, and it {w.holds(h)}.")]
    where = f"the {w.ord(lord.house)} house, in {lord.sign}{w.dig(lord.dignity)}"
    out.append((f"{key}.lord", f"Its lord, {lord.planet}, is in {where}."))
    if b.lord_other_chart is not None:
        lo = b.lord_other_chart
        where = f"the {w.ord(lo.house)} house, in {lo.sign}{w.dig(lo.dignity)}"
        out.append((f"{key}.lord_other_chart", f"In the {other}, {lo.planet} is in {where}."))
    if b.aspects_in:
        verb = "looks" if len(b.aspects_in) == 1 else "look"
        out.append((f"{key}.aspects", f"{_and(b.aspects_in)} {verb} at house {word}."))
    else:
        out.append((f"{key}.aspects", f"No planet looks at house {word}."))
    if b.same_house_other_chart is not None:
        s = b.same_house_other_chart
        out.append((f"{key}.other_chart", f"In the {other}, house {word} is {s.sign}, and it {w.holds(s)}."))
    if b.either_side is not None:
        e = b.either_side
        out.append((f"{key}.either_side",
                    f"On one side, the {w.ord(e.before.house)} house {w.holds(e.before)}; on the other, "
                    f"the {w.ord(e.after.house)} house {w.holds(e.after)}."))  # fmt: skip
    return out


def fact_lines(b: InspectionBundle, locale: str = "en") -> list[tuple[str, str]]:
    """[(fact id, sentence)] for one target, in the Snapshot order (D81)."""
    w = _Words(locale)
    out = _house(b, w) if b.target.kind == "house" else _planet(b, w)
    if b.level == "sign":
        out.append((f"{b.chart}.unavailable", "Not known without a birth time: houses, degrees and the D9."))
    return out


def facts_block(b: InspectionBundle, locale: str = "en") -> dict[str, Any]:
    """The FACTS part of a prompt: the focus and its sentences, keyed by fact id."""
    label = b.target.ref if b.target.kind == "planet" else f"house {_Words(locale).house_words[int(b.target.ref) - 1]}"
    return {"focus": f"{b.chart.upper()} {label}", "level": b.level, "facts": dict(fact_lines(b, locale))}
