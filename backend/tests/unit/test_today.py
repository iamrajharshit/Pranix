# SPDX-License-Identifier: AGPL-3.0-only
"""Today (D93): certain Dasha levels, today's Moon from the birth star (tara), the day's colour."""

from __future__ import annotations

from datetime import date, datetime
from importlib.resources import files

import pytest
import yaml

from pranix.ephemeris import today as today_card
from pranix.ephemeris.master import BirthInput, compute
from pranix.ephemeris.ruleset import load_table
from pranix.insight import cards
from pranix.insight.library import Library
from pranix.insight.validators import check_card, check_text

SAMPLE = BirthInput(datetime(1984, 12, 8, 0, 20), "Asia/Kolkata", 18.5204, 73.8567)  # invented sample
AS_OF, DAY = date(2026, 12, 14), date(2026, 12, 15)  # a Tuesday
DEV, PROD = Library(allow_drafts=True), Library(allow_drafts=False)


def _m(**kw: object) -> dict:
    from dataclasses import replace

    return compute(replace(SAMPLE, **kw), AS_OF, DAY)  # type: ignore[arg-type]


def test_exact_time_shows_three_certain_levels_and_the_tara() -> None:
    t = _m()["today"]
    assert t["date"] == "2026-12-15" and t["weekday"] == "Tuesday"
    assert [p["lord"] for p in t["periods"]] == ["Jupiter", "Venus", "Mercury"]
    # Rohini (birth) to Shatabhisha (today) counts to the third tara.
    assert t["tara"] == {"number": 3, "name": "Vipat", "today_star": "Shatabhisha"}
    assert t["colour"] == {"name": "Red", "hex": "#D93A3A", "planet": "Mars"}


def test_never_deeper_than_pratyantar_and_matches_the_main_chain() -> None:
    m = _m()
    assert len(m["dasha"]["active_chain"]) == 5 and len(m["today"]["periods"]) <= 3
    # Same day for both, so the certain levels are the start of the main chain.
    same = compute(SAMPLE, DAY)
    assert [p["lord"] for p in same["today"]["periods"]] == [p["lord"] for p in same["dasha"]["active_chain"][:3]]


@pytest.mark.parametrize(("accuracy", "levels"), [("exact", 3), ("approx_30m", 2), ("approx_1h", 1)])
def test_a_wider_margin_shows_fewer_levels(accuracy: str, levels: int) -> None:
    assert len(_m(time_accuracy=accuracy)["today"]["periods"]) == levels


def test_unknown_time_gives_the_colour_and_only_what_is_certain() -> None:
    t = _m(birth_time_known=False)["today"]
    assert t["periods"] == [] and t["tara"] is None and t["colour"]["planet"] == "Mars"


def test_tara_names_and_weekday_colours() -> None:
    names = load_table(today_card.TODAY).data["taras"]
    assert len(names) == 9 and names[0] == "Janma" and names[8] == "Parama Mitra"
    # Each weekday maps to its own planet's first main colour.
    for offset, planet in enumerate(("Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Sun")):
        d = date(2026, 12, 14 + offset)  # Monday 14 Dec 2026 onwards
        assert compute(SAMPLE, AS_OF, d)["today"]["colour"]["planet"] == planet


def test_today_is_the_date_at_the_birth_place_and_defaults_to_as_of() -> None:
    assert compute(SAMPLE, AS_OF)["today"]["date"] == "2026-12-14"


@pytest.mark.parametrize("kw", [{}, {"time_accuracy": "approx_1h"}, {"birth_time_known": False}])
def test_card_passes_the_guardrails(kw: dict) -> None:
    m = _m(**kw)
    c = cards.build("today", m, DEV)
    check_card(c, m["facts"])
    assert c["headline"].startswith("Today, Tuesday")


def test_card_text_for_the_sample() -> None:
    c = cards.build("today", _m(), DEV)
    assert c["headline"] == "Today, Tuesday: a day to go gently"
    assert c["summary"].startswith("You are in the Jupiter period, within Venus and Mercury.")
    assert "not a forecast" in c["detail"] and "Vipat" not in c["headline"] + c["summary"] + c["detail"]


def test_every_library_line_passes_the_guardrails() -> None:
    d = yaml.safe_load((files("pranix") / "library" / "en" / "today.yaml").read_text(encoding="utf-8"))
    assert set(d["taras"]) == set(load_table(today_card.TODAY).data["taras"])
    for k, v in d["text"].items():
        if k != "status":
            check_text(k, v)
    for v in d["taras"].values():
        for f in ("label", "line", "reflect"):
            check_text(f, v[f])


def test_drafts_keep_the_card_off_the_live_site() -> None:
    assert "today" in cards.offered(DEV) and "today" not in cards.offered(PROD)
