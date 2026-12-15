# SPDX-License-Identifier: AGPL-3.0-only
"""Boot self-test (ENG-06): a golden chart must reproduce before /readyz reports ready."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from fractions import Fraction

from . import dasha
from .master import BirthInput, compute, dasha_seed
from .ruleset import load_ruleset

# Invented sample (not a real person): 8 Dec 1984, 00:20 IST, Pune.
GOLDEN = BirthInput(datetime(1984, 12, 8, 0, 20), "Asia/Kolkata", 18.5204, 73.8567)
EXPECT = {
    "lagna_sign": "Leo",
    "d9_lagna_sign": "Libra",
    "moon": ("Taurus", "Rohini", 2),
    "atmakaraka": "Saturn",
    "chain": ["Jupiter", "Venus", "Mercury", "Rahu"],
    "deity": "Gauri (Parvati)",
    "colors": ["Saffron", "White", "Black"],
    "syllable": "Va",
}


@dataclass
class SelfTestResult:
    ok: bool
    failures: list[str] = field(default_factory=list)


def _at(day: date) -> Fraction:
    from datetime import UTC, time

    return dasha.instant(datetime.combine(day, time(0, 0), tzinfo=UTC))


def run() -> SelfTestResult:
    m = compute(GOLDEN, date(2026, 11, 14))
    moon = next(p for p in m["d1"]["planets"] if p["id"] == "Moon")
    got = {
        "lagna_sign": m["d1"]["lagna"]["sign"],
        "d9_lagna_sign": m["d9"]["lagna"]["sign"],
        "moon": (moon["sign"], moon["nakshatra"], moon["pada"]),
        "atmakaraka": m["purpose"]["atmakaraka"],
        # The engine itself, not the certain-only view the Master JSON serves (D93).
        "chain": [p.lord for p in dasha.active_chain(load_ruleset(), *dasha_seed(GOLDEN), _at(date(2026, 11, 14)), 4)],
        "deity": m["ishta_devta"]["main"],
        "colors": [c["name"] for c in m["colors"]["swatches"]],
        "syllable": m["naming"]["syllables"][m["naming"]["pada"] - 1]["latin"],
    }
    failures = [k for k, v in EXPECT.items() if got[k] != v]
    return SelfTestResult(ok=not failures, failures=failures)
