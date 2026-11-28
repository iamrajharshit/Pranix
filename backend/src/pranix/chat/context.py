# SPDX-License-Identifier: AGPL-3.0-only
"""What VEDA is given for one message (AI routing design §4.3, §4.4).

In a fixed order, stable parts first: CHART (one line per planet, so a cross question has ground
truth), FOCUS and ALSO (the router's targets, fact sentences with ids), UNAVAILABLE (D56),
KNOWLEDGE (reviewed background, never ground truth), the conversation so far and the question,
both already masked. Every chart sentence comes from insight.inspect_facts: words, not digits, no
degrees, nothing about the person.

`given` is the text the guard checks names against: the chart facts only. Knowledge, history and
the question are not ground truth about this chart.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..insight.inspect_facts import fact_lines
from ..insight.library import Library
from ..jyotish.bundle import InspectionBundle, InspectionSet
from .router import Key

HISTORY_TURNS = 6  # turns, so twelve messages at most (FR-LLM-13)
NO_TIME = "Not known without a birth time: the rising sign, houses, degrees and the D9."


@dataclass
class Turn:
    role: str  # "user" | "assistant"
    text: str  # already masked


@dataclass
class Context:
    user: str  # the prompt's user part
    given: str  # chart facts the answer may name
    fact_ids: list[str]  # focus and router facts, in order (the `cites` event)
    sentences: dict[str, str]  # fact id → sentence, for prepared answers and cites
    focus_label: str | None
    added: list[str] = field(default_factory=list)  # "D1 Saturn", for the meta event (no text)


def label(chart: str, b: InspectionBundle) -> str:
    if b.target.kind == "house":
        words = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
        return f"{chart.upper()} house {words[int(b.target.ref) - 1]}"
    return f"{chart.upper()} {b.target.ref}"


def _chart_lines(d1: InspectionSet) -> list[tuple[str, str]]:
    out = []
    if d1.level == "house" and "house:1" in d1.bundles:
        out += [ln for ln in fact_lines(d1.bundles["house:1"]) if ln[0].endswith(".occupants")]
    for key, b in d1.bundles.items():
        if key.startswith("planet:"):
            out += [ln for ln in fact_lines(b) if ln[0].endswith(".placement")]
    return out


def _knowledge(lib: Library, bundles: list[InspectionBundle]) -> list[str]:
    planets: list[str] = []
    signs: list[str] = []
    for b in bundles:
        if b.target.kind == "planet":
            planets.append(b.target.ref)
            if b.placement and b.placement.sign:
                signs.append(b.placement.sign)
        elif b.house is not None:
            signs.append(b.house.sign)
            if b.lord is not None:
                planets.append(b.lord.planet)
    out = []
    for kind, names in (("planet_deep", planets), ("sign_deep", signs)):
        for n in dict.fromkeys(names):
            e = lib.deep(kind, n)
            if e:
                out.append(f"{n}: {e.get('core', '')} {e.get('gifts', '')} {e.get('growth_edges', '')}".strip())
    return out[:4]


def build(
    sets: dict[str, InspectionSet],
    focus: Key | None,
    added: list[Key],
    lib: Library,
    history: list[Turn],
    message: str,
    whole_chart: bool = True,
) -> Context:
    """`whole_chart=False` (V2 suggested questions): the focus facts only, so the answer depends on
    nothing else in the chart and can be cached for every chart with the same focus facts (T4)."""
    d1 = sets["d1"]
    chart = _chart_lines(d1) if whole_chart else []
    parts = ["CHART (the person's birth chart, one line per planet):"] if chart else []
    parts += [f"[{i}] {t}" for i, t in chart]
    sentences = dict(chart)
    ids: list[str] = []
    used: list[InspectionBundle] = []
    focus_label = None
    for n, (c, key) in enumerate([*([focus] if focus else []), *added]):
        b = sets[c].bundles[key]
        used.append(b)
        name = label(c, b)
        if n == 0 and focus:
            focus_label = name
            parts.append(f"{chr(10) if parts else ''}FOCUS: {name} (the person is looking at this now)")
        else:
            parts.append(f"\nALSO: {name} (the question mentions it)")
        for i, t in fact_lines(b):
            parts.append(f"[{i}] {t}")
            sentences[i] = t
            ids.append(i)
    if d1.level == "sign":
        parts.append(f"\nUNAVAILABLE: {NO_TIME}")
    knowledge = _knowledge(lib, used or [d1.bundles["planet:Moon"], d1.bundles["planet:Sun"]])
    if knowledge:
        parts.append("\nKNOWLEDGE (reviewed background on meanings; use in your own words, never as chart facts):")
        parts += knowledge
    if history:
        parts.append("\nCONVERSATION SO FAR:")
        parts += [f"{'Person' if t.role == 'user' else 'VEDA'}: {t.text}" for t in history[-2 * HISTORY_TURNS :]]
    parts.append(f"\nQUESTION:\n{message}")
    given = "\n".join(sentences.values()) + ("\n" + NO_TIME if d1.level == "sign" else "")
    return Context(
        user="\n".join(parts),
        given=given,
        fact_ids=list(dict.fromkeys(ids)),
        sentences=sentences,
        focus_label=focus_label,
        added=[label(c, sets[c].bundles[k]) for c, k in added],
    )
