# SPDX-License-Identifier: AGPL-3.0-only
"""The Today card (D93, table today-core@1): what changes each day, and only what is certain.

- Dasha: the running periods today, down to pratyantar at most, and only the levels that are the
  same across the birth time's margin (exact: two minutes either side; unknown time: the whole
  day). Each minute of birth time moves every Dasha date by about three and a half days, so
  sookshma and prana are almost never certain (D93).
- Tara: today's Moon star counted from the birth star, in nines (tara bala). Needs a certain birth
  star. Today's Moon is taken at local noon in the viewer's time zone.
- Colour: the first main colour of the weekday's planet (approved colour and weekday tables).

The day and time zone are the viewer's, chosen when the card is viewed (review sheet A2), so the
birth-side inputs are kept apart as a `Basis` and the card is rebuilt for each view.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from fractions import Fraction
from typing import Any
from zoneinfo import ZoneInfo

from . import angles, dasha, swe
from .ruleset import Ruleset, load_table
from .timeconv import julian_day_ut

TODAY = "today-core@1"
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


@dataclass(frozen=True)
class Basis:
    """Birth-side inputs: (Moon longitude, birth instant) at the ends and middle of the birth
    time's margin, the birth star when it is the same across it, and the birth place's zone
    (the fallback when the viewer's zone is not known). Never sent to the browser."""

    seeds: tuple[tuple[float, Fraction], ...]
    birth_star: int | None
    birth_tz: str


def tara(birth_star: int, star_now: int) -> int:
    """1 to 9. Count from the birth star to today's star, inclusive, then the remainder by nine,
    where a remainder of zero is the ninth (Parama Mitra): ((count - 1) mod 9) + 1."""
    count = (star_now - birth_star) % 27 + 1
    return (count - 1) % 9 + 1


def local_noon_utc(day: date, tz: str) -> datetime:
    return datetime.combine(day, time(12, 0), tzinfo=ZoneInfo(tz)).astimezone(UTC)


def today(rs: Ruleset, basis: Basis, day: date, tz: str) -> dict[str, Any]:
    t = load_table(TODAY).data
    noon = local_noon_utc(day, tz)
    at = dasha.instant(noon)
    chains = [dasha.active_chain(rs, moon, birth, at, t["max_level"]) for moon, birth in basis.seeds]
    periods: list[dict[str, Any]] = []
    for level in range(t["max_level"]):
        if any(len(c) <= level for c in chains) or len({c[level].lord for c in chains}) != 1:
            break  # not the same across the margin: stop here (certain-only, D56)
        periods.append({"level": level + 1, "lord": chains[0][level].lord})
    moon_now = next(b for b in swe.bodies(julian_day_ut(noon)) if b.id == "Moon").longitude
    star_now = angles.nakshatra_index(moon_now)
    tr = None
    if basis.birth_star is not None:
        n = tara(basis.birth_star, star_now)
        tr = {"number": n, "name": t["taras"][n - 1], "today_star": rs.nakshatras[star_now].name}
    weekday = WEEKDAYS[day.weekday()]
    planet = next(p for p, d in load_table("days-core@1").data["weekday"].items() if d == weekday)
    colours = load_table("colors-core@1").data
    colour = colours["planets"][planet]["main"][0]
    return {
        "date": day.isoformat(),
        "weekday": weekday,
        "periods": periods,
        "tara": tr,
        "colour": {"name": colour, "hex": colours["hex"][colour], "planet": planet},
    }
