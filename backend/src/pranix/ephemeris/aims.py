# SPDX-License-Identifier: AGPL-3.0-only
"""The four aims of life (purusharthas) as house trines (D93, table aims-core@1).

Each aim owns three whole-sign houses: dharma 1-5-9, artha 2-6-10, kama 3-7-11, moksha 4-8-12.
We list the grahas that sit in each trine and name the aim (or aims) with the most. Counting is
our heuristic, disclosed like elements and doshas. Needs the D1 houses, so a birth time (D56).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .ruleset import load_table

AIMS = "aims-core@1"


def aims(planets: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """`planets` = Master d1.planets (each with id and house). Returns, in table order:
    groups: [{aim, houses, planets}], lead: the aims with the most grahas, and
    label: one (a single aim leads), shared (two tie for the lead) or spread (three or four tie)."""
    t = load_table(AIMS).data
    house_of = {p["id"]: p["house"] for p in planets}
    groups = []
    for aim in t["order"]:
        houses = list(t["houses"][aim])
        members = [b for b in t["bodies"] if house_of.get(b) in houses]
        groups.append({"aim": aim, "houses": houses, "planets": members})
    top = max(len(g["planets"]) for g in groups)
    lead = [g["aim"] for g in groups if len(g["planets"]) == top]
    label = "one" if len(lead) == 1 else "shared" if len(lead) == 2 else "spread"
    return {"groups": groups, "lead": lead, "label": label}
