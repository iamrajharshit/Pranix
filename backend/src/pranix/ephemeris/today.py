# SPDX-License-Identifier: AGPL-3.0-only
"""The Today card (D93, table today-core@1): what changes each day, and only what is certain.

- Dasha: the running periods today, down to pratyantar at most, and only the levels that are the
  same across the birth time's margin (exact: two minutes either side; unknown time: the whole
  day). Each minute of birth time moves every Dasha date by about three and a half days, so
  sookshma and prana are almost never certain (D93).
- Tara: today's Moon star counted from the birth star, in nine (tara bala). Needs a certain birth
  star; today's Moon is taken at local noon at the birth place.
- Colour: the first main colour of the weekday's planet (approved colour and weekday tables).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime, time
from fractions import Fraction
from typing import Any
from zoneinfo import ZoneInfo

from . import angles, dasha, swe
from .ruleset import Ruleset, load_table
from .timeconv import julian_day_ut

TODAY = "today-core@1"
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def local_noon_utc(day: date, tz: str) -> datetime:
    return datetime.combine(day, time(12, 0), tzinfo=ZoneInfo(tz)).astimezone(UTC)


def today(
    rs: Ruleset, seeds: Sequence[tuple[float, Fraction]], day: date, tz: str, birth_star: int | None
) -> dict[str, Any]:
    """`seeds` = (Moon longitude, birth instant) at each end of the birth time's margin (and its
    middle); a Dasha level is shown only when every seed agrees on it."""
    t = load_table(TODAY).data
    noon = local_noon_utc(day, tz)
    at = dasha.instant(noon)
    chains = [dasha.active_chain(rs, moon, birth, at, t["max_level"]) for moon, birth in seeds]
    periods: list[dict[str, Any]] = []
    for level in range(t["max_level"]):
        lords = {c[level].lord for c in chains if len(c) > level}
        if len(lords) != 1 or any(len(c) <= level for c in chains):
            break
        periods.append({"level": level + 1, "lord": chains[0][level].lord})
    moon_now = next(b for b in swe.bodies(julian_day_ut(noon)) if b.id == "Moon").longitude
    star_now = angles.nakshatra_index(moon_now)
    tara = None
    if birth_star is not None:
        n = (star_now - birth_star) % 27 % 9  # 0 = Janma (the birth star itself)
        tara = {"number": n + 1, "name": t["taras"][n], "today_star": rs.nakshatras[star_now].name}
    weekday = WEEKDAYS[day.weekday()]
    planet = next(p for p, d in load_table("days-core@1").data["weekday"].items() if d == weekday)
    colours = load_table("colors-core@1").data
    colour = colours["planets"][planet]["main"][0]
    return {
        "date": day.isoformat(),
        "weekday": weekday,
        "periods": periods,
        "tara": tara,
        "colour": {"name": colour, "hex": colours["hex"][colour], "planet": planet},
    }
