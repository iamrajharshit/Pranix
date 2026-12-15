# SPDX-License-Identifier: AGPL-3.0-only
"""Four aims of life (D93): house trines, the leading aim, the card and its review gate."""

from __future__ import annotations

from datetime import date, datetime

from pranix.ephemeris.aims import aims
from pranix.ephemeris.master import BirthInput, compute
from pranix.insight import cards
from pranix.insight.facts import facts_for
from pranix.insight.library import Library
from pranix.insight.validators import check_card

SAMPLE = BirthInput(datetime(1984, 12, 8, 0, 20), "Asia/Kolkata", 18.5204, 73.8567)  # invented sample
DEV, PROD = Library(allow_drafts=True), Library(allow_drafts=False)


def _planets(houses: dict[str, int]) -> list[dict[str, object]]:
    return [{"id": p, "house": h} for p, h in houses.items()]


def test_sample_chart_groups_every_graha_by_its_trine() -> None:
    a = compute(SAMPLE, date(2026, 12, 14))["aims"]
    got = {g["aim"]: g["planets"] for g in a["groups"]}
    # Saturn 3; Sun, Ketu 4; Mercury, Jupiter 5; Mars, Venus 6; Moon, Rahu 10 (whole-sign, Leo rising)
    assert got == {
        "dharma": ["Mercury", "Jupiter"],
        "artha": ["Moon", "Mars", "Venus", "Rahu"],
        "kama": ["Saturn"],
        "moksha": ["Sun", "Ketu"],
    }
    assert a["lead"] == ["artha"] and a["label"] == "one" and a["minute_sensitive"] is False
    assert sum(len(g) for g in got.values()) == 9


def test_two_aims_tied_at_the_top_share_the_lead() -> None:
    a = aims(_planets({"Sun": 1, "Moon": 5, "Rahu": 9, "Jupiter": 2, "Mars": 3, "Mercury": 7, "Ketu": 11,
                       "Venus": 4, "Saturn": 8}))  # fmt: skip
    assert {g["aim"]: len(g["planets"]) for g in a["groups"]} == {"dharma": 3, "artha": 1, "kama": 3, "moksha": 2}
    assert a["lead"] == ["dharma", "kama"] and a["label"] == "shared"


def test_three_way_tie_is_spread_and_the_empty_aim_gets_its_practice() -> None:
    a = aims(_planets({"Sun": 1, "Moon": 5, "Mars": 9, "Mercury": 2, "Jupiter": 6, "Venus": 10,
                       "Saturn": 3, "Rahu": 7, "Ketu": 11}))  # fmt: skip
    assert a["lead"] == ["dharma", "artha", "kama"] and a["label"] == "spread"
    m = {**compute(SAMPLE, date(2026, 12, 14)), "aims": {**a, "minute_sensitive": True}}
    c = cards.build("aims", m, DEV)
    check_card(c, m["facts"])
    assert c["headline"] == "Your aims are in balance"
    assert "Moksha has no planets of its own here" in c["detail"]
    assert "regroup these houses" in c["detail"]  # rising sign within the birth-time margin (D83)
    assert c["sections"][1]["items"] == [DEV.get("aims", "moksha")["practice"]]


def test_unknown_birth_time_has_no_aims_and_the_card_says_why() -> None:
    m = compute(BirthInput(SAMPLE.local_datetime, SAMPLE.tz, SAMPLE.lat, SAMPLE.lon, birth_time_known=False),
                date(2026, 12, 14))  # fmt: skip
    assert m["aims"] is None
    c = cards.build("aims", m, DEV)
    assert c["state"] == "unavailable" and c["reason"] == "BIRTH_TIME_REQUIRED"


def test_card_reads_cleanly_and_points_at_the_leading_planets() -> None:
    m = compute(SAMPLE, date(2026, 12, 14))
    c = cards.build("aims", m, DEV)
    check_card(c, m["facts"])  # no digits, no fear or medical words, known facts only
    assert c["headline"] == "Artha leads your aims"
    assert c["summary"].startswith("Artha is strong in your chart")
    assert c["fact_ids"] == ["moon.house", "mars.house", "venus.house"]
    assert "our own way of summarising" in c["detail"]  # the count is disclosed as a heuristic
    f = facts_for("aims", m)
    assert f["leading"] == ["artha"] and f["aims"]["kama"]["houses"] == ["third", "seventh", "eleventh"]


def test_the_approved_card_is_served_on_the_live_site() -> None:
    assert "aims" in cards.offered(DEV)
    assert "aims" in cards.offered(PROD)  # owner approved the review sheet (14 Dec 2026)
    assert (
        len(cards.offered(PROD)) == 17
    )  # twelve + Four aims + Desire (opt-in) + tree + Today + Love and partnership (D94)
