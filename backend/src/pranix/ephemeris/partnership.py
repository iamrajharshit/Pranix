# SPDX-License-Identifier: AGPL-3.0-only
"""Love and partnership (D94, table partnership-core@1): Jaimini only, and only what is certain.

- The partner you resonate with: the Darakaraka, the planet at the lowest degree within its sign
  among Sun to Saturn (the 7-karaka scheme the Atmakaraka uses).
- How commitment takes shape, and what keeps a bond steady: the Upapada (the arudha of the twelfth
  house) and the sign second from it. Every count is inclusive.

Certain-only (D56, D93): each part is the same at every sample across the birth time's margin (both
ends and every twenty minutes between). The partner part is also uncertain if any of the seven
planets changes sign inside the margin, since a planet entering a sign stands at 0 degrees and is
briefly the lowest. The bond parts need the rising sign; when the Moon is the twelfth lord they are
uncertain if it changes sign inside the margin.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from . import angles, swe
from .ruleset import Ruleset

PARTNERSHIP = "partnership-core@1"
SEVEN = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn")


def _lon(bodies: Sequence[swe.Body], pid: str) -> float:
    return next(b.longitude for b in bodies if b.id == pid)


def darakaraka(bodies: Sequence[swe.Body]) -> str:
    return min(SEVEN, key=lambda p: _lon(bodies, p) % 30.0)


def upapada(rs: Ruleset, lagna_sign: int, bodies: Sequence[swe.Body]) -> int:
    """Sign index of the Upapada. n = signs from the twelfth to its lord's sign, inclusive (1 when
    the lord sits in the twelfth); the arudha is n signs from the lord's sign, inclusive. Landing on
    the twelfth itself or the seventh from it moves to the tenth from the landing sign, inclusive."""
    twelfth = (lagna_sign + 11) % 12
    lord_sign = angles.sign_index(_lon(bodies, rs.sign_lords[twelfth]))
    n = (lord_sign - twelfth) % 12 + 1
    ul = (lord_sign + n - 1) % 12
    if ul in (twelfth, (twelfth + 6) % 12):
        ul = (ul + 9) % 12
    return ul


def partnership(rs: Ruleset, samples: Sequence[tuple[Sequence[swe.Body], float | None]]) -> dict[str, Any]:
    """`samples`: (bodies, ascendant or None) across the birth time's margin, in time order."""
    signs = {p: {angles.sign_index(_lon(b, p)) for b, _ in samples} for p in SEVEN}
    dks = {darakaraka(b) for b, _ in samples}
    partner = None
    if len(dks) == 1 and all(len(s) == 1 for s in signs.values()):
        partner = {"planet": dks.pop()}
    bond = None
    ascs = [a for _, a in samples]
    if all(a is not None for a in ascs):
        lagnas = {angles.sign_index(a) for a in ascs if a is not None}
        if len(lagnas) == 1:
            lagna = lagnas.pop()
            lord = rs.sign_lords[(lagna + 11) % 12]
            uls = {upapada(rs, lagna, b) for b, _ in samples}
            if len(uls) == 1 and not (lord == "Moon" and len(signs["Moon"]) > 1):
                ul = uls.pop()
                bond = {"sign": rs.signs[ul], "second_sign": rs.signs[(ul + 1) % 12]}
    return {"partner": partner, "bond": bond}
