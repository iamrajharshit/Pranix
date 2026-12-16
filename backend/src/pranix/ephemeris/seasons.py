# SPDX-License-Identifier: AGPL-3.0-only
"""Seasons for connection (D95, table partnership-core@2): when the partnership planets' sub-periods run.

- Sub-periods (Antardashas) only. Meeting: the Darakaraka and Venus. Commitment: the seventh lord and
  the Upapada's lord. When one planet holds both roles, commitment wins (A6). Adjacent sub-periods of
  the same kind merge into one season.
- Certain core (A9): the seasons are worked out at both ends of the birth time's margin, and only the
  time that lies inside a season of the same kind at both ends is shown. When the kinds come in the
  same order at both ends this is "the later start to the earlier end"; when they don't, it still
  shows only what both ends agree on. A season is shown when three months or more of its core lie
  ahead.
- Shown (A8): the season running now, if any, and the next two, starting within ten years. Months
  only, in the viewer's zone. Nothing for anyone under 18 (A10).
- Jupiter's support (A7): the stretches of a season while Jupiter is in the seventh sign from the
  rising sign or in the Upapada's sign, re-entries included. Touches shorter than about two weeks
  are not shown.

Dates never reach the AI: the app draws them from this, as on the Dasha tab.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from fractions import Fraction
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

from . import angles, dasha, swe
from .partnership import PARTNERSHIP, Roles
from .ruleset import Ruleset, load_table

MONTH = Fraction(36524250, 1_200_000) * 86400  # a mean calendar month, 30.436875 days
_EPOCH_JD = Fraction(4881175, 2)  # 1970-01-01T00:00Z = JD 2440587.5


@dataclass(frozen=True)
class Basis:
    """What the seasons need from the birth, made once when the profile is created."""

    ends: tuple[tuple[float, Fraction], ...]  # (Moon longitude, birth instant) at the margin's ends
    roles: Roles | None  # None: a part of the card is not certain, and its own note says so
    birth_date: date


def seasons(rs: Ruleset, basis: Basis, today: date, tz: str) -> dict[str, Any]:
    t = load_table(PARTNERSHIP).data["seasons"]
    z = ZoneInfo(tz)
    now = dasha.instant(datetime.combine(today, time(0), z))
    horizon = dasha.instant(datetime.combine(_add_years(today, int(t["horizon_years"])), time(0), z))
    out: dict[str, Any] = {"status": "shown", "seasons": [], "horizon_end": _month(horizon, z)}
    if _add_years(basis.birth_date, int(t["min_age"])) > today:
        return {**out, "status": "under_18"}
    if basis.roles is None:
        return {**out, "status": "parts_uncertain"}
    each = [_kinds(rs, moon, birth, basis.roles, now, horizon) for moon, birth in basis.ends]
    least = int(t["min_core_months"]) * MONTH

    def usable(kinds: dict[str, list[tuple[Fraction, Fraction]]]) -> list[tuple[Fraction, Fraction, str]]:
        return sorted((s, e, k) for k, ivs in kinds.items() for s, e in ivs if e - max(s, now) >= least)

    if not any(usable(k) for k in each):  # not even one end of the margin has a season to show
        return {**out, "status": "none_ahead"}
    core = usable({kind: _intersect([k[kind] for k in each]) for kind in ("meeting", "commitment")})
    current = [c for c in core if c[0] <= now]
    later = [c for c in core if now < c[0] < horizon][: int(t["show_next"])]
    picked = current[:1] + later
    if not picked:  # there are seasons, but the birth time's margin moves them too far to settle
        return {**out, "status": "needs_closer_time"}
    out["seasons"] = [
        {
            "kind": kind,
            "start": _month(s, z),
            "end": _month(e, z),
            "active": s <= now,
            "jupiter": [
                {"start": _month(a, z), "end": _month(b, z)}
                for a, b in _jupiter(basis.roles.jupiter_signs, s, e)
                if b - a >= int(t["min_jupiter_days"]) * 86400
            ],
        }
        for s, e, kind in picked
    ]
    return out


def _kinds(
    rs: Ruleset, moon: float, birth: Fraction, roles: Roles, now: Fraction, horizon: Fraction
) -> dict[str, list[tuple[Fraction, Fraction]]]:
    """Each kind's merged seasons that reach past `now` and start before the horizon."""
    first = dasha.cycle_at(rs, moon, birth, now)
    out: dict[str, list[tuple[Fraction, Fraction]]] = {"meeting": [], "commitment": []}
    for cycle in (first, first + 1):
        if cycle > dasha.MAX_CYCLE:
            break
        for md in dasha.mahadashas(rs, moon, birth, cycle):
            for a in dasha.children(rs, md):
                kind = "commitment" if a.lord in roles.commitment else "meeting" if a.lord in roles.meeting else None
                if kind is None:
                    continue
                ivs = out[kind]
                if ivs and ivs[-1][1] == a.start:  # adjacent sub-periods of the same kind merge
                    ivs[-1] = (ivs[-1][0], a.end)
                else:
                    ivs.append((a.start, a.end))
    for kind, ivs in out.items():
        out[kind] = [(s, e) for s, e in ivs if e > now and s < horizon]
    return out


def _intersect(sets: list[list[tuple[Fraction, Fraction]]]) -> list[tuple[Fraction, Fraction]]:
    """The time inside a season at every end of the margin (intervals sorted and disjoint)."""
    result = sets[0]
    for other in sets[1:]:
        both: list[tuple[Fraction, Fraction]] = []
        for s1, e1 in result:
            for s2, e2 in other:
                s, e = max(s1, s2), min(e1, e2)
                if s < e:
                    both.append((s, e))
        result = sorted(both)
    return result


def _jupiter(signs: frozenset[int], start: Fraction, end: Fraction) -> list[tuple[Fraction, Fraction]]:
    out: list[tuple[Fraction, Fraction]] = []
    first, last = _year(start), _year(end)
    for year in range(first, last + 1):
        for s, e, sign in _jupiter_year(year):
            s, e = max(s, start), min(e, end)
            if sign in signs and s < e:
                if out and out[-1][1] == s:  # one stay across the turn of a year
                    out[-1] = (out[-1][0], e)
                else:
                    out.append((s, e))
    return out


@lru_cache(maxsize=64)
def _jupiter_year(year: int) -> tuple[tuple[Fraction, Fraction, int], ...]:
    """Jupiter's sidereal sign through one UTC year, as (from, to, sign); changes found to about a
    minute. The same for everyone, so cached per process."""
    a = dasha.instant(datetime(year, 1, 1, tzinfo=UTC))
    b = dasha.instant(datetime(year + 1, 1, 1, tzinfo=UTC))
    step = Fraction(2 * 86400)
    out: list[tuple[Fraction, Fraction, int]] = []
    t, sign, since = a, _sign(a), a
    while t < b:
        nxt = min(t + step, b)
        s2 = _sign(nxt)
        if s2 != sign:
            lo, hi = t, nxt
            while hi - lo > 60:
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if _sign(mid) == sign else (lo, mid)
            out.append((since, hi, sign))
            sign, since = s2, hi
        t = nxt
    out.append((since, b, sign))
    return tuple(out)


def _sign(t: Fraction) -> int:
    return angles.sign_index(swe.longitude(float(_EPOCH_JD + t / 86400), "Jupiter"))


def _year(t: Fraction) -> int:
    return datetime.fromtimestamp(float(t), tz=UTC).year


def _month(t: Fraction, z: ZoneInfo) -> str:
    return datetime.fromtimestamp(float(t), tz=UTC).astimezone(z).strftime("%Y-%m")


def _add_years(d: date, n: int) -> date:
    try:
        return d.replace(year=d.year + n)
    except ValueError:  # 29 February
        return d.replace(year=d.year + n, day=28)


__all__ = ["MONTH", "Basis", "seasons"]
