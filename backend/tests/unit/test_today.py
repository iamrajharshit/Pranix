# SPDX-License-Identifier: AGPL-3.0-only
"""Today (D93): certain Dasha levels, today's Moon from the birth star (tara), the day's colour."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from importlib.resources import files

import pytest
import yaml

from pranix.ephemeris import today as today_card
from pranix.ephemeris.master import BirthInput, compute, today_basis
from pranix.ephemeris.ruleset import load_ruleset, load_table
from pranix.insight import cards
from pranix.insight.library import Library
from pranix.insight.validators import check_card, check_text

SAMPLE = BirthInput(datetime(1984, 12, 8, 0, 20), "Asia/Kolkata", 18.5204, 73.8567)  # invented sample
AS_OF, DAY = date(2026, 12, 14), date(2026, 12, 15)  # a Tuesday
DEV, PROD = Library(allow_drafts=True), Library(allow_drafts=False)


def _m(**kw: object) -> dict:
    return compute(replace(SAMPLE, **kw), AS_OF, DAY)  # type: ignore[arg-type]


def test_exact_time_shows_three_certain_levels_and_the_tara() -> None:
    t = _m()["today"]
    assert t["date"] == "2026-12-15" and t["weekday"] == "Tuesday"
    assert [p["lord"] for p in t["periods"]] == ["Jupiter", "Venus", "Mercury"]
    # Rohini (birth) to Shatabhisha (today) counts to the third tara.
    assert t["tara"] == {"number": 3, "name": "Vipat", "today_star": "Shatabhisha"}
    assert t["colour"] == {"name": "Red", "hex": "#B92540", "planet": "Mars"}


def test_never_deeper_than_pratyantar_and_matches_the_main_chain() -> None:
    m = _m()
    assert len(m["today"]["periods"]) <= 3
    # Same day for both, so the certain levels are the start of the main chain.
    same = compute(SAMPLE, DAY)
    card, chain = [p["lord"] for p in same["today"]["periods"]], [p["lord"] for p in same["dasha"]["active_chain"]]
    n = min(len(card), len(chain))
    assert n >= 1 and card[:n] == chain[:n]  # both certain-only, so they never disagree


@pytest.mark.parametrize(("accuracy", "levels"), [("exact", 3), ("approx_30m", 2), ("approx_1h", 1)])
def test_a_wider_margin_shows_fewer_levels(accuracy: str, levels: int) -> None:
    assert len(_m(time_accuracy=accuracy)["today"]["periods"]) == levels


def test_unknown_time_gives_the_colour_and_only_what_is_certain() -> None:
    t = _m(birth_time_known=False)["today"]
    assert t["periods"] == [] and t["tara"] is None and t["colour"]["planet"] == "Mars"


def test_fallbacks_when_neither_periods_nor_tara_are_certain() -> None:
    """Review sheet A7 and D: the headline drops its label, the strength comes from the weekday's
    planet with no edge, and the reflect question does not need the tara."""
    c = cards.build("today", _m(birth_time_known=False), DEV)
    assert c["headline"] == "Today, Tuesday"
    assert c["sections"][0]["items"] == ["Tuesday's quality: courage", "Wear or keep something red nearby"]
    assert c["sections"][1] == {"kind": "reflect", "items": ["What would make today feel well spent?"]}


@pytest.mark.parametrize(("steps", "number"), [(0, 1), (2, 3), (8, 9), (9, 1), (17, 9), (18, 1), (26, 9)])
def test_tara_counts_inclusive_and_a_zero_remainder_is_the_ninth(steps: int, number: int) -> None:
    """Review sheet A4: count = steps + 1; ((count - 1) mod 9) + 1. The 9th, 18th and 27th stars
    are Parama Mitra, the 10th and 19th start again at Janma."""
    for birth in (0, 5, 26):
        assert today_card.tara(birth, (birth + steps) % 27) == number


def test_the_viewers_zone_sets_the_day_and_noon() -> None:
    basis = today_basis(SAMPLE)
    rs = load_ruleset()
    east = today_card.today(rs, basis, DAY, "Pacific/Kiritimati")
    assert east["date"] == "2026-12-15" and east["weekday"] == "Tuesday"
    # Same date, far-apart zones: noon is a day apart in UTC, so the Moon may have moved on a star.
    west = today_card.today(rs, basis, DAY, "Pacific/Pago_Pago")
    assert west["colour"] == east["colour"] and west["periods"] == east["periods"]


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
    assert c["summary"].startswith("You are in the Jupiter period, moving through its Venus and Mercury sub-periods.")
    one = cards.build("today", _m(time_accuracy="approx_30m"), DEV)
    assert one["summary"].startswith("You are in the Jupiter period, moving through its Venus sub-period.")
    assert "not a forecast" in c["detail"]
    shown = " ".join([c["headline"], c["summary"], c["detail"], *(i for s in c["sections"] for i in s["items"])])
    assert not any(n in shown for n in load_table(today_card.TODAY).data["taras"])  # A5: never the names
    assert "can wait" not in (files("pranix") / "library" / "en" / "today.yaml").read_text()  # A8: never avoid


def test_every_library_line_passes_the_guardrails() -> None:
    d = yaml.safe_load((files("pranix") / "library" / "en" / "today.yaml").read_text(encoding="utf-8"))
    assert set(d["taras"]) == set(load_table(today_card.TODAY).data["taras"])
    for k, v in d["text"].items():
        if k != "status":
            check_text(k, v)
    for v in d["taras"].values():
        for f in ("label", "line", "reflect"):
            check_text(f, v[f])


def test_served_on_the_live_site_once_approved() -> None:
    assert "today" in cards.offered(PROD) and "today" in cards.default_plan(PROD)
    assert load_table(today_card.TODAY).data["status"] == "STANDARD"


@pytest.mark.parametrize(
    ("lords", "line"),
    [
        (["Jupiter"], "You are in the Jupiter period."),
        (["Jupiter", "Venus"], "You are in the Jupiter period, moving through its Venus sub-period."),
        (["Jupiter", "Jupiter"], "You are in the Jupiter period, moving through its own Jupiter sub-period."),
        (
            ["Jupiter", "Venus", "Mercury"],
            "You are in the Jupiter period, moving through its Venus and Mercury sub-periods.",
        ),
        (["Jupiter", "Venus", "Venus"], "You are in the Jupiter period, near the start of its Venus sub-period."),
        (
            ["Jupiter", "Jupiter", "Saturn"],
            "You are in the Jupiter period, moving through its own Jupiter and Saturn sub-periods.",
        ),
        (
            ["Jupiter", "Venus", "Jupiter"],
            "You are in the Jupiter period, moving through its Venus and Jupiter sub-periods.",
        ),
        (
            ["Jupiter", "Jupiter", "Jupiter"],
            "You are in the Jupiter period, near the start of its own Jupiter sub-period.",
        ),
    ],
)
def test_periods_line_never_repeats_a_planet_as_a_list(lords: list[str], line: str) -> None:
    """Review sheet v3, D8: about one chart in three shows a repeated planet on a given day."""
    assert cards._periods_line(lords) == line
    m = _m()
    periods = [{"level": i + 1, "lord": x} for i, x in enumerate(lords)]
    c = cards.build("today", {**m, "today": {**m["today"], "periods": periods}}, DEV)
    assert c["summary"].startswith(line)
    check_card(c, m["facts"])


def test_one_level_has_no_dangling_clause() -> None:
    c = cards.build("today", _m(time_accuracy="approx_1h"), DEV)
    assert c["summary"].startswith("You are in the Jupiter period. A day")


def test_the_ai_never_sees_or_writes_an_alarming_tara_name() -> None:
    """A5: the AI is given the theme of the reviewed label, and the guardrails reject the two
    names that mean danger and death in any card's text, AI-written or not."""
    from pranix.insight.facts import facts_for
    from pranix.insight.validators import GuardrailError

    f = facts_for("today", _m())
    assert f["tone_of_the_day"] == "going gently" and "Vipat" not in str(f)
    assert f["certain_periods"] == {"period": "Jupiter", "sub_period": "Venus", "smaller_sub_period": "Mercury"}
    themes = load_table(today_card.TODAY).data["themes"]
    assert set(themes) == set(load_table(today_card.TODAY).data["taras"])
    for word in ("Vipat", "VIPATA", "a naidhana day", "Nidhana", "nadhana"):
        with pytest.raises(GuardrailError):
            check_text("summary", f"Today is {word}.")


def test_every_three_level_shape_has_a_line() -> None:
    """All five equality shapes of (maha, antar, pratyantar): each has its own wording, and none
    lists the same planet twice."""
    shapes = {
        ("A", "B", "C"): ["Jupiter", "Venus", "Mercury"],
        ("A", "A", "B"): ["Jupiter", "Jupiter", "Saturn"],
        ("A", "B", "B"): ["Jupiter", "Venus", "Venus"],
        ("A", "B", "A"): ["Jupiter", "Venus", "Jupiter"],
        ("A", "A", "A"): ["Jupiter", "Jupiter", "Jupiter"],
    }
    lines = {cards._periods_line(lords) for lords in shapes.values()}
    assert len(lines) == len(shapes)
    assert not any("Venus and Venus" in x or "Jupiter and Jupiter" in x for x in lines)


def test_the_ai_cache_follows_the_days_facts() -> None:
    """The AI cache key holds the card's facts (weekday, periods, theme, Moon star, colour), so a
    chart made at 11:45 PM and viewed after midnight never reuses yesterday's text."""
    from pranix.insight.pipeline import nodes

    tue, wed = compute(SAMPLE, AS_OF, DAY), compute(SAMPLE, AS_OF, date(2026, 12, 16))
    assert nodes("today", tue) != nodes("today", wed)
    assert nodes("today", tue) == nodes("today", compute(SAMPLE, date(2026, 12, 1), DAY))  # same day, same facts


def test_unknown_time_margin_is_the_birth_places_calendar_day() -> None:
    """Unknown time: the margin runs from midnight to midnight at the birth place, not in UTC."""
    from datetime import UTC

    from pranix.ephemeris import dasha

    basis = today_basis(replace(SAMPLE, birth_time_known=False))
    start, end = basis.seeds[0][1], basis.seeds[-1][1]
    assert start == dasha.instant(datetime(1984, 12, 7, 18, 30, tzinfo=UTC))  # 00:00 in Pune
    assert end == dasha.instant(datetime(1984, 12, 8, 18, 29, 59, tzinfo=UTC))  # 23:59:59 in Pune


def _now_chain(**kw: object) -> list[dict]:
    from pranix.ephemeris import dasha

    at = dasha.instant(datetime(2026, 12, 15, 9, 0, tzinfo=UTC))
    return today_card.now_chain(load_ruleset(), today_basis(replace(SAMPLE, **kw)), at)  # type: ignore[arg-type]


def test_dasha_now_names_only_certain_levels() -> None:
    """The Dasha tab (owner, 15 Dec 2026): five levels, each named only when it is the same across
    the birth time's margin; the dates' shift grows with the margin."""
    exact = _now_chain()
    assert [x["name"] for x in exact] == ["Mahadasha", "Antardasha", "Pratyantar", "Sookshma", "Prana"]
    assert [x["lord"] for x in exact] == ["Jupiter", "Venus", "Mercury", None, None]
    assert [x["shift_days"] for x in exact[:3]] == [5, 5, 5]
    assert exact[3]["possible"] == ["Jupiter", "Saturn"] and exact[4]["possible"] == []
    half = _now_chain(time_accuracy="approx_30m")
    assert [x["lord"] for x in half] == ["Jupiter", "Venus", None, None, None] and half[0]["shift_days"] == 72
    assert [x["certain"] for x in _now_chain(birth_time_known=False)] == [False] * 5


@pytest.mark.parametrize(
    "kw", [{}, {"time_accuracy": "approx_5m"}, {"time_accuracy": "approx_30m"}, {"birth_time_known": False}]
)
def test_dasha_now_once_unsure_always_unsure_below(kw: dict) -> None:
    chain = _now_chain(**kw)
    flags = [x["certain"] for x in chain]
    assert flags == sorted(flags, reverse=True)  # True... then False...
    # "A or B" only at the first unsure level, and never more than two planets.
    hints = [i for i, x in enumerate(chain) if x.get("possible")]
    assert all(len(chain[i]["possible"]) == 2 for i in hints)
    assert all(i == flags.index(False) for i in hints)


def test_dasha_now_agrees_with_the_today_card() -> None:
    """Both follow the same rule, so the Dasha tab never names a level the Today card leaves out."""
    tab = [x["lord"] for x in _now_chain() if x["certain"]]
    card = [p["lord"] for p in compute(SAMPLE, DAY, DAY, "UTC")["today"]["periods"]]
    assert tab[: len(card)] == card


@pytest.mark.parametrize("acc", ["exact", "approx_5m", "approx_30m", "approx_1h"])
def test_the_ai_sees_only_certain_dasha_levels(acc: str) -> None:
    """The AI reads the Master JSON's chain (season card, facts, knowledge), never /dasha; that
    chain is certain-only too, so no reading can name a period Today or the Dasha tab hides."""
    from pranix.ephemeris import dasha

    m = compute(replace(SAMPLE, time_accuracy=acc), AS_OF)
    at = dasha.instant(datetime(2026, 12, 14, tzinfo=UTC))
    tab = [
        x["lord"]
        for x in today_card.now_chain(load_ruleset(), today_basis(replace(SAMPLE, time_accuracy=acc)), at)
        if x["certain"]
    ]
    assert [p["lord"] for p in m["dasha"]["active_chain"]] == tab
