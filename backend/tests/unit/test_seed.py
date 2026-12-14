# SPDX-License-Identifier: AGPL-3.0-only
"""Your seed sound (D93): the deity's deciding planet chooses the mantra; no birth time, no sound."""

from __future__ import annotations

import re
from datetime import date, datetime

from pranix.ephemeris.allies import SEED, seed_sound
from pranix.ephemeris.master import BirthInput, compute
from pranix.ephemeris.ruleset import load_table
from pranix.insight import cards
from pranix.insight.library import Library
from pranix.insight.validators import check_card

SAMPLE = BirthInput(datetime(1984, 12, 8, 0, 20), "Asia/Kolkata", 18.5204, 73.8567)  # invented sample
DEV, PROD = Library(allow_drafts=True), Library(allow_drafts=False)
NINE = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")


def test_every_planet_has_a_mantra_whose_seed_is_inside_it() -> None:
    t = load_table(SEED).data["mantras"]
    assert set(t) == set(NINE)
    for p, m in t.items():
        assert m["deva"].startswith("ॐ ") and m["deva"].endswith("नमः"), p
        assert m["seed_deva"] in m["deva"] and m["seed_latin"] in m["latin"], p
        assert not re.search(r"\d", m["latin"] + m["deva"]), p  # NO_NUMERALS reaches the card text


def test_the_sound_follows_the_deity() -> None:
    m = compute(SAMPLE, date(2026, 12, 14))
    s = m["seed_sound"]
    assert s["planet"] == m["ishta_devta"]["deciding_planet"] == "Moon"
    assert s["seed_latin"] == "Shraam Shreem Shraum"
    assert s["time_sensitive"] == m["ishta_devta"]["time_sensitive"]
    assert seed_sound(None) is None


def test_card_shows_both_scripts_and_a_gentle_practice() -> None:
    m = compute(SAMPLE, date(2026, 12, 14))
    c = cards.build("seed", m, DEV)
    check_card(c, m["facts"])
    assert c["headline"] == "Your seed sound: Shraam Shreem Shraum"
    assert c["summary"].startswith("Your sound comes from the Moon")
    assert c["sections"][0]["items"] == ["ॐ श्रां श्रीं श्रौं सः चन्द्राय नमः", "Om Shraam Shreem Shraum Sah Chandraya Namah"]
    assert "never as a remedy" in c["detail"] and c["fact_ids"] == ["deity.planet"]


def test_unknown_birth_time_asks_for_it() -> None:
    m = compute(BirthInput(SAMPLE.local_datetime, SAMPLE.tz, SAMPLE.lat, SAMPLE.lon, birth_time_known=False),
                date(2026, 12, 14))  # fmt: skip
    assert m["seed_sound"] is None and m["ishta_devta"] is None
    assert cards.build("seed", m, DEV)["reason"] == "BIRTH_TIME_REQUIRED"


def test_drafts_keep_the_card_off_the_live_site() -> None:
    assert "seed" in cards.offered(DEV) and "seed" not in cards.offered(PROD)
