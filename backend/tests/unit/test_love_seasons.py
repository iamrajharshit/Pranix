# SPDX-License-Identifier: AGPL-3.0-only
"""D95: the partner's Navamsa sign, where connection often grows, how a lasting bond shapes you, and
seasons for connection. Every part certain-only; seasons never reach the AI."""

from __future__ import annotations

import itertools
import random
import re
from dataclasses import replace
from datetime import date, datetime
from fractions import Fraction

import pytest

from pranix.ephemeris import dasha, swe
from pranix.ephemeris import partnership as pc
from pranix.ephemeris import seasons as sc
from pranix.ephemeris.master import compute, seasons_basis
from pranix.ephemeris.ruleset import load_ruleset, load_table
from pranix.insight import cards
from pranix.insight.facts import facts_for
from pranix.insight.library import Library
from pranix.insight.validators import LIMITS, GuardrailError, check_card, check_text

from .test_partnership import SAMPLE, bodies

RS = load_ruleset()
SIGNS = list(RS.signs)
PROD = Library(allow_drafts=False)
TODAY = date(2026, 12, 15)
ZONE = "Asia/Kolkata"
YEAR = dasha.year_seconds(RS)
CLASSICAL = re.compile(r"\b(navamsa|antardasha|darakaraka|upapada)\w*", re.I)


def roles(meeting: set[str], commitment: set[str], jupiter: set[int] = frozenset()) -> pc.Roles:  # type: ignore[assignment]
    return pc.Roles(frozenset(meeting), frozenset(commitment), frozenset(jupiter))


def sample_basis(**kw: object) -> sc.Basis:
    return seasons_basis(replace(SAMPLE, **kw))  # type: ignore[arg-type]


def shifted(r: pc.Roles, shift_days: float, born: date = date(1984, 12, 8)) -> sc.Basis:
    """Both ends of the margin with the whole timeline moved by `shift_days` between them."""
    (moon, birth), _ = sample_basis().ends
    return sc.Basis(((moon, birth), (moon, birth + Fraction(shift_days) * 86400)), r, born)


# ---------- the three new parts ----------


def test_partner_navamsa_needs_its_ninth_part_to_hold() -> None:
    # The Moon is the Darakaraka (3 degrees into Taurus) and crosses a ninth-part line at 3 deg 20.
    a, b = bodies(Moon=33.0), bodies(Moon=33.5)
    got = pc.partnership(RS, [(a, None), (b, None)])
    assert got["partner"] == {"planet": "Moon"} and got["partner_navamsa"] is None
    steady = pc.partnership(RS, [(a, None), (bodies(Moon=33.2), None)])
    assert steady["partner_navamsa"] == {"sign": "Capricorn"}  # Taurus 0-3 deg 20: the ninth from Capricorn


def test_setting_is_the_seventh_lords_house_and_needs_its_sign_to_hold() -> None:
    # Aries rising: the 7th is Libra, lord Venus. Venus at 175.5 (Virgo) is in the 6th house.
    got = pc.partnership(RS, [(bodies(), 10.0), (bodies(), 12.0)])
    assert got["setting"] == {"house": 6, "planet": "Venus"}
    moving = pc.partnership(RS, [(bodies(Venus=179.9), 10.0), (bodies(Venus=180.1), 12.0)])
    assert moving["setting"] is None  # Venus enters Libra inside the margin
    assert pc.partnership(RS, [(bodies(), 29.0), (bodies(), 31.0)])["setting"] is None  # rising sign changes
    assert pc.partnership(RS, [(bodies(), None), (bodies(), None)])["setting"] is None  # no time


def test_navamsa_layer_needs_the_navamsa_rising_sign_to_hold() -> None:
    # 10 and 12 degrees Aries: both in the fourth ninth part, which is Cancer; its 7th is Capricorn.
    got = pc.partnership(RS, [(bodies(), 10.0), (bodies(), 12.0)])
    assert got["navamsa_bond"] == {"lagna_sign": "Cancer", "seventh_lord": "Saturn"}
    assert pc.partnership(RS, [(bodies(), 13.0), (bodies(), 14.0)])["navamsa_bond"] is None  # crosses 13 deg 20


def test_roles_only_when_rising_sign_partner_and_upapada_are_all_certain() -> None:
    r = pc.roles(RS, [(bodies(), 10.0), (bodies(), 12.0)])
    assert r is not None
    assert r.meeting == {"Sun", "Venus"}  # the Darakaraka (the Sun, all at 25.5) and Venus
    ul = SIGNS.index(pc.partnership(RS, [(bodies(), 10.0)])["bond"]["sign"])
    assert r.commitment == {"Venus", RS.sign_lords[ul]}  # the 7th lord (Libra: Venus) and the Upapada's
    assert r.jupiter_signs == {SIGNS.index("Libra"), ul}
    assert pc.roles(RS, [(bodies(), 29.0), (bodies(), 31.0)]) is None  # no certain rising sign
    assert pc.roles(RS, [(bodies(), None), (bodies(), None)]) is None


# ---------- seasons ----------


def test_the_sample_has_one_commitment_season_with_jupiters_support() -> None:
    got = sc.seasons(RS, sample_basis(), TODAY, ZONE)
    assert got == {
        "status": "shown",
        "seasons": [
            {
                "kind": "commitment",  # Saturn's own sub-period in its period (Saturn is the Upapada's lord)
                "start": "2032-08",
                "end": "2035-08",
                "active": False,
                "jupiter": [{"start": "2033-03", "end": "2035-04"}],  # through Aquarius and Pisces
            }
        ],
        "horizon_end": "2036-12",
    }


def test_a_rougher_time_shows_only_the_certain_core() -> None:
    exact = sc.seasons(RS, sample_basis(), TODAY, ZONE)["seasons"][0]
    rough = sc.seasons(RS, sample_basis(time_accuracy="approx_30m"), TODAY, ZONE)["seasons"][0]
    assert (rough["start"], rough["end"]) == ("2032-10", "2035-06")
    assert rough["start"] > exact["start"] and rough["end"] < exact["end"]


def test_commitment_wins_when_one_planet_holds_both_roles_and_neighbours_merge() -> None:
    (moon, birth), _ = sample_basis().ends
    now, far = dasha.instant(datetime(2026, 12, 15, tzinfo=sc.UTC)), dasha.instant(datetime(2140, 1, 1, tzinfo=sc.UTC))
    subs = [a for c in (1, 2) for m in dasha.mahadashas(RS, moon, birth, c) for a in dasha.children(RS, m)]
    subs = [a for a in subs if a.end > now and a.start < far]
    got = sc._kinds(RS, moon, birth, roles({"Venus", "Mars"}, {"Venus"}), now, far)
    venus = [(a.start, a.end) for a in subs if a.lord == "Venus"]
    mars = [(a.start, a.end) for a in subs if a.lord == "Mars"]
    covered = lambda ivs, x: any(s <= x[0] and x[1] <= e for s, e in ivs)  # noqa: E731
    assert all(covered(got["commitment"], v) for v in venus)  # every Venus sub-period is commitment
    assert not any(covered(got["meeting"], v) for v in venus)  # and never meeting
    assert all(covered(got["meeting"], x) for x in mars)
    # Neighbouring sub-periods of one kind make one season: Jupiter's is followed by Saturn's in
    # most periods (not in Saturn's own, where Jupiter's comes last), so most seasons are both.
    both = sc._kinds(RS, moon, birth, roles(set(), {"Jupiter", "Saturn"}), now, far)["commitment"]
    expected: list[tuple[Fraction, Fraction]] = []
    for a in (x for x in subs if x.lord in ("Jupiter", "Saturn")):
        if expected and expected[-1][1] == a.start:
            expected[-1] = (expected[-1][0], a.end)
        else:
            expected.append((a.start, a.end))
    assert both == expected and len(expected) < len([x for x in subs if x.lord in ("Jupiter", "Saturn")])


def test_seasons_never_overlap_and_are_in_order() -> None:
    rng = random.Random(5)
    planets = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
    for _ in range(40):
        r = roles(set(rng.sample(planets, 2)), set(rng.sample(planets, 2)))
        got = sc.seasons(RS, shifted(r, rng.choice([0, 7, 110])), TODAY, ZONE)
        ss = got["seasons"]
        assert len(ss) <= 3 and sum(s["active"] for s in ss) <= 1 and (not ss or not any(s["active"] for s in ss[1:]))
        for a, b in itertools.pairwise(ss):
            assert a["end"] <= b["start"]  # months may touch, never overlap
        assert all(s["start"] < got["horizon_end"] for s in ss)


def test_three_months_of_core_or_the_season_is_not_shown() -> None:
    # The Sun's sub-periods last 3.6 months to a year. Moving the timeline by eleven months between
    # the margin's ends leaves at most a month of any of them certain.
    got = sc.seasons(RS, shifted(roles({"Sun"}, set()), 330), TODAY, ZONE)
    assert got["status"] == "needs_closer_time" and got["seasons"] == []
    assert sc.seasons(RS, shifted(roles({"Sun"}, set()), 0), TODAY, ZONE)["status"] == "shown"


def test_the_statuses_in_order() -> None:
    teen = shifted(roles({"Venus"}, {"Saturn"}), 0, born=date(2010, 1, 1))
    assert sc.seasons(RS, teen, TODAY, ZONE) == {"status": "under_18", "seasons": [], "horizon_end": "2036-12"}
    assert sc.seasons(RS, replace(teen, birth_date=date(2008, 12, 15)), TODAY, ZONE)["status"] == "shown"  # 18 today
    unsure = sc.Basis(sample_basis().ends, None, date(1984, 12, 8))
    assert sc.seasons(RS, unsure, TODAY, ZONE)["status"] == "parts_uncertain"
    assert sc.seasons(RS, shifted(roles(set(), set()), 0), TODAY, ZONE)["status"] == "none_ahead"
    no_time = sample_basis(birth_time_known=False)
    assert no_time.roles is None and sc.seasons(RS, no_time, TODAY, ZONE)["status"] == "parts_uncertain"
    hour = sample_basis(time_accuracy="approx_1h")
    assert sc.seasons(RS, hour, TODAY, ZONE)["status"] == "parts_uncertain"  # the card's own note says why


def test_current_season_needs_three_months_left() -> None:
    # Find a day inside a Venus sub-period of the sample's timeline, then look from just before its end.
    (moon, birth), _ = sample_basis().ends
    md = dasha.mahadashas(RS, moon, birth, 1)
    venus = next(
        a
        for m in md
        for a in dasha.children(RS, m)
        if a.lord == "Venus" and a.start > dasha.instant(datetime(2027, 1, 1, tzinfo=sc.UTC))
    )
    r = roles({"Venus"}, set())
    inside = datetime.fromtimestamp(float(venus.start + 86400 * 40), tz=sc.UTC).date()
    late = datetime.fromtimestamp(float(venus.end - 86400 * 40), tz=sc.UTC).date()
    now = sc.seasons(RS, shifted(r, 0), inside, ZONE)["seasons"]
    assert now and now[0]["active"] and now[0]["kind"] == "meeting"
    ending = sc.seasons(RS, shifted(r, 0), late, ZONE)["seasons"]
    assert not any(s["active"] for s in ending)  # forty days left: not shown as current


def test_jupiter_signs_match_the_full_ephemeris_and_include_re_entries() -> None:
    start = dasha.instant(datetime(2026, 1, 1, tzinfo=sc.UTC))
    end = dasha.instant(datetime(2038, 1, 1, tzinfo=sc.UTC))
    stays = {s: sc._jupiter(frozenset({s}), start, end) for s in range(12)}
    for s, spans in stays.items():
        for a, b in spans:
            mid = float((a + b) / 2)
            jd = 2440587.5 + mid / 86400
            jup = next(x for x in swe.bodies(jd) if x.id == "Jupiter")
            assert int(jup.longitude // 30) == s
    gaps = [b2[0] - a2[1] for spans in stays.values() for a2, b2 in itertools.pairwise(spans)]
    assert any(g < 300 * 86400 for g in gaps)  # a retrograde re-entry within the same year or so


def test_seasons_hold_no_words_and_reach_neither_the_card_nor_the_ai() -> None:
    m = compute(SAMPLE, TODAY)
    assert "seasons" not in m and "seasons" not in m["partnership"]
    facts = facts_for("partnership", m)
    text = repr(facts)
    assert not re.search(r"\d{4}|season|jupiter's support", text, re.I)
    assert not CLASSICAL.search(text)


# ---------- the card ----------


def _master(p: dict, known: bool = True) -> dict:
    m = compute(SAMPLE, TODAY)
    return {**m, "partnership": p, "meta": {**m["meta"], "birth_time_known": known}}


FULL = {
    "partner": {"planet": "Venus"},
    "bond": {"sign": "Pisces", "second_sign": "Aries"},
    "partner_navamsa": {"sign": "Aquarius"},
    "setting": {"house": 3, "planet": "Saturn"},
    "navamsa_bond": {"lagna_sign": "Libra", "seventh_lord": "Mars"},
}


def test_the_card_has_five_sections_in_the_agreed_order() -> None:
    c = cards.partnership(_master(FULL), PROD)
    lib = PROD.get
    assert [e["ref"] for e in c["entries"]] == ["partner", "where", "bond", "sustain", "shapes"]
    assert [e["title"] for e in c["entries"]] == [
        "The partner you resonate with",
        "Where connection often grows",
        "How commitment takes shape",
        "What keeps a bond steady",
        "How a lasting bond shapes you",
    ]
    assert c["entries"][0]["text"] == (
        lib("partnership", "partner", "Venus")["line"] + " " + lib("partnership", "partner_navamsa", "Aquarius")["line"]
    )
    assert c["entries"][1]["text"] == lib("partnership", "where", "h3")["line"]
    assert c["entries"][4]["text"].startswith("Within a lasting bond you grow more balanced")
    # the summary is D94's, unchanged: the partner line and the bond line
    assert (
        c["summary"]
        == lib("partnership", "partner", "Venus")["line"] + " " + lib("partnership", "bond", "Pisces")["line"]
    )
    check_card(c, _master(FULL)["facts"])


def test_parts_that_are_not_certain_are_left_out() -> None:
    c = cards.partnership(_master({**FULL, "partner_navamsa": None, "setting": None, "navamsa_bond": None}), PROD)
    assert [e["ref"] for e in c["entries"]] == ["partner", "bond", "sustain"]
    assert c["entries"][0]["text"] == PROD.get("partnership", "partner", "Venus")["line"]  # the D94 card exactly


def test_every_combination_passes_the_guardrails_and_never_cuts_a_line() -> None:
    signs, planets = SIGNS, ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
    longest = lambda kind, keys: max(keys, key=lambda k: len(PROD.get("partnership", kind, k)["line"]))  # noqa: E731
    worst = {
        "partner": {"planet": longest("partner", planets)},
        "bond": {"sign": longest("bond", signs), "second_sign": longest("sustain", signs)},
        "partner_navamsa": {"sign": longest("partner_navamsa", signs)},
        "setting": {"house": int(longest("where", [f"h{i}" for i in range(1, 13)])[1:]), "planet": "Saturn"},
        "navamsa_bond": {"lagna_sign": longest("shapes_self", signs), "seventh_lord": longest("shapes_bond", planets)},
    }
    rng = random.Random(9)
    cases = [worst] + [
        {
            "partner": {"planet": rng.choice(planets)},
            "bond": {"sign": (b := rng.choice(signs)), "second_sign": signs[(signs.index(b) + 1) % 12]},
            "partner_navamsa": rng.choice([None, {"sign": rng.choice(signs)}]),
            "setting": rng.choice([None, {"house": rng.randint(1, 12), "planet": rng.choice(planets)}]),
            "navamsa_bond": rng.choice([None, {"lagna_sign": rng.choice(signs), "seventh_lord": rng.choice(planets)}]),
        }
        for _ in range(300)
    ]
    for p in cases:
        m = _master(p)
        c = cards.partnership(m, PROD)
        check_card(c, m["facts"])
        assert len(c["detail"]) <= LIMITS["detail"]
        for e in c["entries"]:  # every section's text is whole lines, and never cut
            assert e["text"].endswith(".")
        assert not CLASSICAL.search(c["summary"] + c["detail"] + " ".join(e["text"] + e["title"] for e in c["entries"]))


def test_every_new_line_passes_the_guardrails_and_names_no_classical_term() -> None:
    for kind in ("partner_navamsa", "where", "shapes_self", "shapes_bond"):
        for key, entry in PROD.raw("partnership", kind).items():
            check_text("entries.text", entry["line"])
            assert len(entry["line"]) <= LIMITS["item"], (kind, key)
            assert not CLASSICAL.search(entry["line"]), (kind, key)
    seasons = PROD.get("partnership", "seasons")
    for key, text in seasons.items():
        if key != "status":
            check_text("seasons", text)
            assert not CLASSICAL.search(text)
    titles = PROD.get("partnership", "text")["titles"]
    assert titles["shapes"] == "How a lasting bond shapes you" and not CLASSICAL.search(" ".join(titles.values()))


@pytest.mark.parametrize(
    "phrase",
    [
        "You will meet someone",
        "you will marry",
        "Your soulmate",
        "a soul mate",
        "destined",
        "fated",
        "Twin flame",
        "meant to be",
    ],
)
def test_new_blocked_phrases(phrase: str) -> None:
    with pytest.raises(GuardrailError):
        check_text("summary", f"Here: {phrase} now.")


def test_the_table_is_approved_and_complete() -> None:
    t = load_table(pc.PARTNERSHIP).data
    assert t["status"] == "STANDARD" and t["version"] == 2
    assert set(t["navamsa_partner_themes"]) == set(SIGNS) == set(t["navamsa_self_themes"])
    assert set(t["setting_themes"]) == set(range(1, 13))
    assert set(t["navamsa_bond_themes"]) == {"Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"}
    assert t["seasons"]["min_core_months"] == 3 and t["seasons"]["show_next"] == 2 and t["seasons"]["min_age"] == 18
    assert sc.MONTH == Fraction(30436875, 1_000_000) * 86400
    assert YEAR  # dasha years are only used through the engine
