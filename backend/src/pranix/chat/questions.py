# SPDX-License-Identifier: AGPL-3.0-only
"""Suggested questions for one Inspector target (V2, AI task T3). No AI: fixed rules over the bundle.

Up to four, in priority order: what the placement means, then the most telling fact about it (an
exchange, a dignity, vargottama), then what shapes it (who sits with it, who looks at it, its lord),
then the other chart. Each has a stable id, so the answer can be cached by meaning (T4).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any

import yaml

from ..jyotish.bundle import InspectionBundle

MAX_QUESTIONS = 4
_ORD = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh",
        "twelfth"]  # fmt: skip


@dataclass(frozen=True)
class Question:
    id: str
    text: str


@cache
def _templates(locale: str) -> dict[str, Any]:
    raw = resources.files("pranix.library").joinpath(locale, "veda_questions.yaml").read_text("utf-8")
    return dict(yaml.safe_load(raw))


def _the(name: str) -> str:
    """'the Sun', 'the Moon'; other planets as they are. Capitalised where it starts a question."""
    return f"the {name}" if name in ("Sun", "Moon") else name


def _fill(template: str, **names: str) -> str:
    text = template.format(**names)
    return text[0].upper() + text[1:]


def _and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def questions(b: InspectionBundle, locale: str = "en", allow_drafts: bool = False) -> list[Question]:
    """The suggested questions for this target; none when the wording isn't approved and drafts aren't allowed."""
    t = _templates(locale)
    if t.get("status") != "approved" and not allow_drafts:
        return []
    out = _house(b, t["house"]) if b.target.kind == "house" else _planet(b, t["planet"])
    return out[:MAX_QUESTIONS]


def find(b: InspectionBundle, qid: str, locale: str = "en", allow_drafts: bool = False) -> Question | None:
    return next((q for q in questions(b, locale, allow_drafts) if q.id == qid), None)


def _planet(b: InspectionBundle, t: dict[str, Any]) -> list[Question]:
    planet, p = _the(b.target.ref), b.placement
    assert p is not None
    other_chart = "D9" if b.chart == "d1" else "D1"
    out: list[Question] = []
    if p.sign is None:
        out.append(Question("placement", _fill(t["placement_options"], planet=planet)))
    elif p.house is not None:
        out.append(Question("placement", _fill(t["placement_house"], planet=planet, ordinal=_ORD[p.house - 1])))
    else:
        out.append(Question("placement", _fill(t["placement_sign"], planet=planet, sign=p.sign)))
    d = b.dispositor
    if d is not None and d.end == "exchange" and d.pair and b.target.ref in d.pair:
        a, z = d.pair
        out.append(Question("exchange", _fill(t["exchange"], a=_the(a), b=_the(z))))
    if p.dignity in t["dignity"]:
        out.append(Question("dignity", _fill(t["dignity"][p.dignity], planet=planet)))
    if p.vargottama:
        out.append(Question("vargottama", _fill(t["vargottama"], planet=planet)))
    if b.sits_with:
        out.append(Question("sits_with", _fill(t["sits_with"], planet=planet, other=_the(b.sits_with[0]))))
    if b.aspects_in:
        out.append(Question("looked_by", _fill(t["looked_by"], planet=planet, other=_the(b.aspects_in[0]))))
    if d is not None and d.end == "final" and d.steps == [b.target.ref]:
        out.append(Question("own_dispositor", _fill(t["own_dispositor"], planet=planet)))
    elif d is not None and len(d.steps) > 1:
        out.append(Question("chain", _fill(t["chain"], planet=planet, lord=_the(d.steps[1]))))
    if b.other_chart is not None:
        out.append(Question("other_chart", _fill(t["other_chart"], planet=planet, other_chart=other_chart)))
    return out


def _house(b: InspectionBundle, t: dict[str, Any]) -> list[Question]:
    h = b.house
    assert h is not None
    ordinal = _ORD[h.house - 1]
    other_chart = "D9" if b.chart == "d1" else "D1"
    out = [Question("about", t["about"].format(ordinal=ordinal))]
    if h.occupants:
        out.append(
            Question("occupied", _fill(t["occupied"], names=_and([_the(n) for n in h.occupants]), ordinal=ordinal))
        )
    else:
        out.append(Question("empty", t["empty"].format(ordinal=ordinal)))
    if b.lord is not None:
        out.append(Question("lord", t["lord"].format(ordinal=ordinal)))
    if b.aspects_in:
        out.append(Question("looked_by", _fill(t["looked_by"], other=_the(b.aspects_in[0]), ordinal=ordinal)))
    if b.same_house_other_chart is not None:
        out.append(Question("other_chart", t["other_chart"].format(ordinal=ordinal, other_chart=other_chart)))
    return out
