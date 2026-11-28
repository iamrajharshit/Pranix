# SPDX-License-Identifier: AGPL-3.0-only
"""The placement check (owner, 28 Nov 2026): AI text may not put a planet where the chart doesn't.
Sample chart: Saturn in Libra in the third house (it rules the seventh, Aquarius); Jupiter in
Sagittarius in the fifth (D9: Libra); Venus in Capricorn in the sixth."""

import json
from pathlib import Path

import pytest

from pranix.insight.placements import truth_of, wrong_claims

FIX = Path(__file__).parents[3] / "web" / "src" / "__fixtures__"
T = truth_of(json.loads((FIX / "sample_1984.json").read_text()))
U = truth_of(json.loads((FIX / "sample_1984_unknown_time.json").read_text()))


@pytest.mark.parametrize(
    ("text", "wrong"),
    [
        ("Saturn is placed in the seventh house, which brings themes of learning.", ["Saturn in the seventh house"]),
        ("Your seventh house holds Saturn.", ["Saturn in the seventh house"]),
        ("The Moon in Gemini is restless.", ["Moon in Gemini"]),
        ("In the D9, Jupiter is in Sagittarius.", ["Jupiter in Sagittarius"]),  # the D9 has it in Libra
        ("Venus is in Capricorn, which suggests a practical way of loving.", []),
        ("Saturn is exalted in Libra, in the third house.", []),
        ("Mercury sits with Jupiter in the fifth house.", []),
        ("Your fifth house holds Jupiter and Mercury.", []),
        ("In the D9, Jupiter is in Libra.", []),
        ("Jupiter is in Sagittarius in your D1 and in Libra in the D9.", []),
        ("Your Moon in Taurus and Mars in Capricorn work together.", []),
    ],
)
def test_claims_are_checked_against_the_chart(text: str, wrong: list[str]) -> None:
    assert wrong_claims(text, T) == wrong


@pytest.mark.parametrize(
    "text",
    [
        "Saturn, the lord of your seventh house in Aquarius, sits in Libra.",  # "in Aquarius" is the house
        "Saturn looks at the planets in the fifth house.",
        "Saturn rules the seventh house in Aquarius.",
        "Jupiter, unlike Saturn in the third house, feels at home.",
    ],
)
def test_ambiguous_wording_is_never_replaced(text: str) -> None:
    assert wrong_claims(text, T) == []


def test_unknown_time_has_no_houses_and_still_checks_fixed_signs() -> None:
    assert wrong_claims("Your Moon is in the tenth house.", U) == ["Moon in the tenth house"]
    assert wrong_claims("Your Sun is in Scorpio.", U) == []
    assert wrong_claims("Your Sun is in Leo.", U) == ["Sun in Leo"]
    assert wrong_claims("In the D9, the Sun is in Leo.", U) == []  # no D9 without a time: nothing to compare
