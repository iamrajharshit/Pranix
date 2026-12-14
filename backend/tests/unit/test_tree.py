# SPDX-License-Identifier: AGPL-3.0-only
"""Your sacred tree (D93): the tree tradition links with the birth star; both when it changed."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from pranix.ephemeris.allies import TREE, sacred_tree
from pranix.ephemeris.master import BirthInput, compute
from pranix.ephemeris.ruleset import load_ruleset, load_table
from pranix.insight import cards
from pranix.insight.library import Library
from pranix.insight.validators import check_card

SAMPLE = BirthInput(datetime(1984, 12, 8, 0, 20), "Asia/Kolkata", 18.5204, 73.8567)  # invented sample
DEV, PROD = Library(allow_drafts=True), Library(allow_drafts=False)
ROWS = load_table(TREE).data["trees"]


def test_one_tree_per_star_in_the_ruleset_order() -> None:
    assert [r["nakshatra"] for r in ROWS] == [n.name for n in load_ruleset().nakshatras]
    assert all(r["name"] and r["regional"] and r["botanical"] for r in ROWS)
    assert ROWS[0]["botanical"] == "Justicia adhatoda"  # Ashwini: not the strychnine tree (variant only)


@pytest.mark.parametrize("i", range(27))
def test_every_tree_card_passes_the_guardrails(i: int) -> None:
    m = compute(SAMPLE, date(2026, 12, 14))
    c = cards.build("tree", {**m, "tree": sacred_tree(i)}, DEV)
    check_card(c, m["facts"])  # no digits, no fear, medical or explicit words, lengths


def test_sample_chart_gets_the_jamun() -> None:
    m = compute(SAMPLE, date(2026, 12, 14))
    assert m["tree"]["name"] == "Jamun" and m["tree"]["alternatives"] == []
    c = cards.build("tree", m, DEV)
    assert c["headline"] == "Your sacred tree: Jamun"
    assert c["summary"] == "Tradition links your birth star, Rohini, with Jamun."
    assert "not advice to use any part of a plant" in c["detail"]


def test_unknown_time_when_the_star_changes_gives_both_trees() -> None:
    m = compute(BirthInput(datetime(1990, 1, 1, 12, 0), "Asia/Kolkata", 18.52, 73.85, birth_time_known=False),
                date(2026, 12, 14))  # fmt: skip
    t = m["tree"]
    assert (t["nakshatra"], t["alternatives"][0]["nakshatra"]) == ("Dhanishta", "Shatabhisha")
    c = cards.build("tree", m, DEV)
    assert c["headline"] == "Your sacred trees" and len(c["sections"][0]["items"]) == 2


def test_the_approved_card_is_served_on_the_live_site() -> None:
    assert "tree" in cards.offered(DEV) and "tree" in cards.offered(PROD)  # owner approved, 14 Dec 2026
