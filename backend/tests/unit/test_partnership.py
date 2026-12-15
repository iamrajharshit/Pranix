# SPDX-License-Identifier: AGPL-3.0-only
"""Love and partnership (D94): Darakaraka, Upapada and the sign second from it; certain-only.
D95's parts and seasons are in test_love_seasons.py."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from itertools import product

import pytest

from pranix.ephemeris import partnership as pc
from pranix.ephemeris.master import BirthInput, compute
from pranix.ephemeris.ruleset import load_ruleset, load_table
from pranix.ephemeris.swe import Body
from pranix.insight import cards
from pranix.insight.facts import facts_for
from pranix.insight.library import Library
from pranix.insight.validators import JARGON, GuardrailError, check_card, check_text

RS = load_ruleset()
SIGNS = list(RS.signs)
SAMPLE = BirthInput(datetime(1984, 12, 8, 0, 20), "Asia/Kolkata", 18.5204, 73.8567)  # invented sample
PROD = Library(allow_drafts=False)


def bodies(**deg: float) -> list[Body]:
    """Seven planets at the given longitudes (others far from 0 degrees and from each other)."""
    base = {
        "Sun": 25.5,
        "Moon": 55.5,
        "Mars": 85.5,
        "Mercury": 115.5,
        "Jupiter": 145.5,
        "Venus": 175.5,
        "Saturn": 205.5,
    }
    base.update(deg)
    return [Body(p, lon, 0.5, False) for p, lon in base.items()]


def S(name: str) -> int:
    return SIGNS.index(name)


def test_darakaraka_is_the_lowest_degree_within_its_sign() -> None:
    assert pc.darakaraka(bodies(Saturn=211.0)) == "Saturn"  # 1 degree into Scorpio
    assert pc.darakaraka(bodies(Venus=170.2)) == "Venus"  # 20.2 into Virgo, below the others' 25.5
    assert pc.darakaraka(bodies(Sun=29.0, Moon=40.0)) == "Moon"  # 10 degrees into Taurus


@pytest.mark.parametrize(
    ("lagna", "lord_at", "expected", "why"),
    [
        (
            "Aries",
            ("Jupiter", 350.0),
            "Sagittarius",
            "lord in the 12th itself: n = 1, lands on the 12th, so the 10th from it",
        ),
        (
            "Aries",
            ("Jupiter", 170.0),
            "Sagittarius",
            "lord in the 7th from the 12th: lands on the 12th, so the 10th from it",
        ),
        (
            "Aries",
            ("Jupiter", 80.0),
            "Gemini",
            "lord 4th from the 12th: lands on the 7th from it, so the 10th from there",
        ),
        ("Aries", ("Jupiter", 20.0), "Taurus", "lord 2nd from the 12th (Aries): two signs on from Aries, inclusive"),
        ("Leo", ("Moon", 40.0), "Pisces", "the sample: Cancer's lord the Moon in Taurus, eleven on, inclusive"),
    ],
)
def test_upapada_counts_inclusively_with_the_exception(
    lagna: str, lord_at: tuple[str, float], expected: str, why: str
) -> None:
    b = bodies(**{lord_at[0]: lord_at[1]})
    assert SIGNS[pc.upapada(RS, S(lagna), b)] == expected, why


def test_scorpio_and_aquarius_use_mars_and_saturn() -> None:
    # Sagittarius rising: the 12th is Scorpio, lord Mars (not Ketu). Mars in Scorpio itself -> 10th from it.
    assert SIGNS[pc.upapada(RS, S("Sagittarius"), bodies(Mars=215.0))] == "Leo"
    # Pisces rising: the 12th is Aquarius, lord Saturn (not Rahu). Saturn in Pisces: n = 2 -> Aries.
    assert SIGNS[pc.upapada(RS, S("Pisces"), bodies(Saturn=335.0))] == "Aries"


def test_any_planet_changing_sign_leaves_the_partner_uncertain() -> None:
    """A planet entering a sign stands at 0 degrees and is briefly the lowest."""
    before, after = bodies(Mars=89.9), bodies(Mars=90.1)  # Mars enters Cancer inside the margin
    assert pc.partnership(RS, [(before, 10.0), (after, 10.0)])["partner"] is None
    steady = bodies()
    assert pc.partnership(RS, [(steady, 10.0), (steady, 10.0)])["partner"] == {"planet": "Sun"}


def test_bond_needs_a_certain_rising_sign_and_upapada() -> None:
    b = bodies()
    assert pc.partnership(RS, [(b, None), (b, None)])["bond"] is None  # unknown time: no ascendant
    assert pc.partnership(RS, [(b, 29.0), (b, 31.0)])["bond"] is None  # rising sign changes
    assert pc.partnership(RS, [(b, 10.0), (b, 12.0)])["bond"] is not None


def test_moon_as_twelfth_lord_changing_sign_leaves_the_bond_uncertain() -> None:
    # Leo rising: the 12th is Cancer, lord the Moon; the Moon crosses from Taurus into Gemini.
    a, b = bodies(Moon=59.5), bodies(Moon=60.5)
    assert pc.partnership(RS, [(a, 125.0), (b, 125.0)])["bond"] is None


def test_the_sample_at_four_precisions() -> None:
    got = {
        acc: compute(replace(SAMPLE, time_accuracy=acc), date(2026, 12, 15))["partnership"]
        for acc in ("exact", "approx_30m", "approx_1h")
    }
    assert got["exact"] == {
        "partner": {"planet": "Venus"},
        "bond": {"sign": "Pisces", "second_sign": "Aries"},
        "partner_navamsa": {"sign": "Aquarius"},  # D95: Venus at 4.8 deg Capricorn, its second ninth part
        "setting": {"house": 3, "planet": "Saturn"},  # Leo rising: the 7th lord Saturn in Libra
        "navamsa_bond": None,  # the Navamsa rising sign changes inside the two-minute margin
    }
    assert got["approx_1h"] == {
        "partner": {"planet": "Venus"},
        "bond": None,
        "partner_navamsa": {"sign": "Aquarius"},
        "setting": None,
        "navamsa_bond": None,
    }
    assert compute(replace(SAMPLE, birth_time_known=False), date(2026, 12, 15))["partnership"] == {
        "partner": None,
        "bond": None,
        "partner_navamsa": None,
        "setting": None,
        "navamsa_bond": None,
    }


def _with(m: dict, partner: dict | None, bond: dict | None) -> dict:
    return {**m, "partnership": {"partner": partner, "bond": bond}}


def test_nothing_certain_unknown_time_is_e4_with_the_birth_time_button() -> None:
    t = PROD.get("partnership", "text")
    c = cards.build("partnership", compute(replace(SAMPLE, birth_time_known=False), date(2026, 12, 15)), PROD)
    assert c["state"] == "unavailable" and c["summary"] == t["none"]  # the dashboard shows "Add a birth time"


@pytest.mark.parametrize("acc", ["exact", "approx_5m", "approx_30m", "approx_1h"])
def test_nothing_certain_any_known_time_is_e4b_without_a_button(acc: str) -> None:
    """unknown -> E4; else -> E4b, for every known precision, not only rough ones."""
    t = PROD.get("partnership", "text")
    m = _with(compute(replace(SAMPLE, time_accuracy=acc), date(2026, 12, 15)), None, None)
    c = cards.build("partnership", m, PROD)
    assert c["state"] == "ready" and c["summary"] == t["none_imprecise"]
    check_card(c, m["facts"])


def test_partial_cards_say_what_is_left_out() -> None:
    t = PROD.get("partnership", "text")
    m = compute(SAMPLE, date(2026, 12, 15))
    only_partner = cards.build("partnership", _with(m, {"planet": "Saturn"}, None), PROD)
    assert t["no_bond"] in only_partner["detail"] and [e["ref"] for e in only_partner["entries"]] == ["partner"]
    only_bond = cards.build("partnership", _with(m, None, {"sign": "Libra", "second_sign": "Scorpio"}), PROD)
    assert t["no_partner"] in only_bond["detail"] and [e["ref"] for e in only_bond["entries"]] == ["bond", "sustain"]


def test_every_combination_of_the_reviewed_lines_passes_the_guardrails() -> None:
    m = compute(SAMPLE, date(2026, 12, 15))
    for planet, sign in product(pc.SEVEN, SIGNS):
        second = SIGNS[(SIGNS.index(sign) + 1) % 12]
        for partner, bond in (
            ({"planet": planet}, {"sign": sign, "second_sign": second}),
            ({"planet": planet}, None),
            (None, {"sign": sign, "second_sign": second}),
        ):
            check_card(cards.build("partnership", _with(m, partner, bond), PROD), m["facts"])


def test_the_jaimini_terms_never_reach_card_text_or_the_ai() -> None:
    """A6: "Darakaraka" and "Upapada" only in the how-it-works note (web HOW, E5)."""
    for word in ("Darakaraka", "the upapada lagna", "UPAPADA"):
        with pytest.raises(GuardrailError):
            check_text("summary", word)
    t = PROD.get("partnership", "text")
    for key in ("intro", "no_bond", "no_partner", "none", "none_imprecise"):  # E1 to E4b
        check_text(key, t[key])
        assert not JARGON.search(t[key])
    for kw in ({}, {"time_accuracy": "approx_1h"}, {"birth_time_known": False}):
        facts = facts_for("partnership", compute(replace(SAMPLE, **kw), date(2026, 12, 15)))
        assert not JARGON.search(str(facts))
    table = load_table(pc.PARTNERSHIP).data
    assert not JARGON.search(str({k: v for k, v in table.items() if k.endswith("_themes")}))


@pytest.mark.parametrize(
    "text",
    [
        "She is Manglik.",
        "a mangal dosha",
        "Manglik dosha",
        "kuja dosha",
        "a divorce",
        "after separation",
        "they separated",
        "they were separated",
        "he cheated",
        "unfaithful",
        "an affair",
        "extramarital",
        "delayed marriage",
        "a guaranteed match",
        "this guarantees love",
    ],
)
def test_relationship_fear_words_are_blocked_on_every_card(text: str) -> None:
    with pytest.raises(GuardrailError):
        check_text("summary", text)


@pytest.mark.parametrize(
    "text",
    [
        "These are traditional associations to use for reflection and mood, not guarantees.",
        "never guaranteed",
        "each strengthens and colours the other's affairs",
        "separate what belongs to you from what belongs to others",
    ],
)
def test_approved_text_still_passes(text: str) -> None:
    check_text("detail", text)


def test_shown_by_default_before_desire_and_with_an_image() -> None:
    plan = cards.default_plan(PROD)
    assert "partnership" in plan and "partnership" not in cards.OPT_IN
    assert cards.MODULES.index("partnership") == cards.MODULES.index("desire") - 1
    assert load_table(pc.PARTNERSHIP).data["status"] == "STANDARD"
