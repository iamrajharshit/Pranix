# SPDX-License-Identifier: AGPL-3.0-only
"""Desire and creativity (D93): style never a score, certain facets only, opt-in, never explicit."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from pranix.ephemeris.master import BirthInput, compute
from pranix.insight import cards
from pranix.insight.library import Library
from pranix.insight.validators import GuardrailError, check_card, check_text

SAMPLE = BirthInput(datetime(1984, 12, 8, 0, 20), "Asia/Kolkata", 18.5204, 73.8567)  # invented sample
DEV, PROD = Library(allow_drafts=True), Library(allow_drafts=False)


def test_sample_facets_read_each_planet_by_its_element() -> None:
    d = compute(SAMPLE, date(2026, 12, 14))["desire"]
    assert d["draws"] == {"planet": "Venus", "sign": "Capricorn", "element": "Earth"}
    assert d["pursues"]["planet"] == "Mars" and d["feels"] == {"planet": "Moon", "sign": "Taurus", "element": "Earth"}
    assert d["where"] == {"houses": {"3": ["Saturn"], "7": [], "11": []}, "lead": [3]}
    assert d["sacral"] == {"planet": "Venus", "class": "balanced"}  # Venus for this card (owner, 14 Dec)


def test_card_is_style_with_four_facets_and_no_numbers() -> None:
    m = compute(SAMPLE, date(2026, 12, 14))
    c = cards.build("desire", m, DEV)
    check_card(c, m["facts"])
    assert [e["ref"] for e in c["entries"]] == ["draws", "pursues", "feels", "where"]
    assert c["entries"][3]["text"] == "Through creativity, play and expressing yourself."
    assert "not a measure of anyone" in c["detail"]


def test_unknown_birth_time_keeps_only_the_certain_facets() -> None:
    m = compute(BirthInput(SAMPLE.local_datetime, SAMPLE.tz, SAMPLE.lat, SAMPLE.lon, birth_time_known=False),
                date(2026, 12, 14))  # fmt: skip
    assert m["desire"]["where"] is None  # houses need a birth time (D56)
    c = cards.build("desire", m, DEV)
    assert c["state"] == "ready" and [e["ref"] for e in c["entries"]] == ["draws", "pursues", "feels"]


def test_opt_in_and_review_gate() -> None:
    assert "desire" in cards.offered(DEV) and "desire" not in cards.default_plan(DEV)
    assert "desire" in cards.offered(PROD)  # owner approved the review sheet (14 Dec 2026)
    assert "desire" not in cards.default_plan(PROD)  # still opt-in on the live site


@pytest.mark.parametrize("text", ["Your sexual energy is strong", "a lustful nature", "Erotic dreams"])
def test_explicit_words_never_pass(text: str) -> None:
    with pytest.raises(GuardrailError):
        check_text("summary", text)
