# SPDX-License-Identifier: AGPL-3.0-only
"""The viewer's day for the Today card (D93, review sheet A2).

The browser sends its IANA time zone as `?tz=` (EventSource and image URLs cannot carry headers).
A zone is not personal data on its own, it is never logged (the request log keeps only the route
pattern), and an unknown or missing zone falls back to the birth place's. The card is rebuilt on
every view, so a chart opened before midnight shows the new day after a reload.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Query

from ..ephemeris import today as today_card
from ..ephemeris.ruleset import load_ruleset
from .guest_store import GuestChart

TZ_QUERY = Query(default=None, alias="tz", max_length=64, pattern=r"^[A-Za-z][A-Za-z0-9_+\-/]*$")


def zone(tz: str | None, fallback: str) -> str:
    if tz:
        try:
            ZoneInfo(tz)
            return tz
        except (ZoneInfoNotFoundError, ValueError):
            pass
    return fallback


def for_view(item: GuestChart, tz: str | None) -> dict[str, Any]:
    """The stored Master JSON with Today rebuilt for the viewer's date and zone."""
    if item.today is None:
        return item.master
    z = zone(tz, item.today.birth_tz)
    day = datetime.now(ZoneInfo(z)).date()
    return {**item.master, "today": today_card.today(load_ruleset(), item.today, day, z)}
