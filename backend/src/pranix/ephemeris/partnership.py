# SPDX-License-Identifier: AGPL-3.0-only
"""Love and partnership (D94, D95; table partnership-core@2): Jaimini only, and only what is certain.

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
from dataclasses import dataclass
from typing import Any

from . import angles, swe
from .ruleset import Ruleset

PARTNERSHIP = "partnership-core@2"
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
    return _read(rs, samples)[0]


def roles(rs: Ruleset, samples: Sequence[tuple[Sequence[swe.Body], float | None]]) -> Roles | None:
    """The planets and signs the seasons read (D95 A5, A7), or None unless the rising sign, the
    Darakaraka and the Upapada are all certain (A9: the block needs all three)."""
    return _read(rs, samples)[1]


@dataclass(frozen=True)
class Roles:
    meeting: frozenset[str]  # the Darakaraka and Venus
    commitment: frozenset[str]  # the seventh lord and the Upapada's lord
    jupiter_signs: frozenset[int]  # the seventh sign from the rising sign, and the Upapada's sign


def _read(
    rs: Ruleset, samples: Sequence[tuple[Sequence[swe.Body], float | None]]
) -> tuple[dict[str, Any], Roles | None]:
    signs = {p: {angles.sign_index(_lon(b, p)) for b, _ in samples} for p in SEVEN}
    steady = all(len(s) == 1 for s in signs.values())
    dks = {darakaraka(b) for b, _ in samples}
    partner = navamsa = None
    if len(dks) == 1 and steady:
        dk = next(iter(dks))
        partner = {"planet": dk}
        d9 = {angles.d9_sign_index(_lon(b, dk)) for b, _ in samples}
        if len(d9) == 1:  # D95 A2: the Moon as Darakaraka changes Navamsa about every six hours
            navamsa = {"sign": rs.signs[d9.pop()]}
    bond = setting = shapes = None
    ul = lagna = None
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
            seventh = rs.sign_lords[(lagna + 6) % 12]
            if len(signs[seventh]) == 1:  # D95 A3: where connection often grows
                setting = {"house": (next(iter(signs[seventh])) - lagna) % 12 + 1, "planet": seventh}
        nav = {angles.d9_sign_index(a) for a in ascs if a is not None}
        if len(nav) == 1:  # D95 A4: the ascendant only moves forward, so the samples settle it
            n9 = nav.pop()
            shapes = {"lagna_sign": rs.signs[n9], "seventh_lord": rs.sign_lords[(n9 + 6) % 12]}
    out = {"partner": partner, "bond": bond, "partner_navamsa": navamsa, "setting": setting, "navamsa_bond": shapes}
    r = None
    if partner and bond and lagna is not None and ul is not None:
        r = Roles(
            frozenset({partner["planet"], "Venus"}),
            frozenset({rs.sign_lords[(lagna + 6) % 12], rs.sign_lords[ul]}),
            frozenset({(lagna + 6) % 12, ul}),
        )
    return out, r
