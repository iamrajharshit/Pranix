# SPDX-License-Identifier: AGPL-3.0-only
"""Desire and creativity (D93, table desire-core@1): how desire and creativity tend to move.

Style, never a score: each facet is a planet read by its sign's element (Venus: what draws you,
Mars: how you pursue, the Moon: how you feel it), plus which kama house (3, 7, 11) holds the most
planets, plus the sacral centre's class from Venus's dignity (owner, 14 Dec; the chakra table keeps
Jupiter for the Energy centres card, D39). A facet that is not certain is None (D56).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .ruleset import Ruleset, load_table

DESIRE = "desire-core@1"


def desire(rs: Ruleset, planets: Sequence[Mapping[str, Any]], houses_known: bool) -> dict[str, Any] | None:
    t = load_table(DESIRE).data
    by_id = {p["id"]: p for p in planets}
    sign_el: list[str] = rs.raw["elements"]["sign_element"]

    def facet(pid: str) -> dict[str, Any] | None:
        p = by_id.get(pid) or {}
        if not p.get("sign"):  # unknown birth time and the sign changed during the day
            return None
        return {"planet": pid, "sign": p["sign"], "element": sign_el[rs.signs.index(p["sign"]) % 4]}

    out: dict[str, Any] = {name: facet(pid) for name, pid in t["facets"].items()}
    out["where"] = None
    if houses_known:
        kama = {h: [b for b, p in by_id.items() if p.get("house") == h] for h in t["kama_houses"]}
        top = max(len(v) for v in kama.values())
        out["where"] = {"houses": {str(h): v for h, v in kama.items()},
                        "lead": [h for h, v in kama.items() if v and len(v) == top]}  # fmt: skip
    s = by_id.get(t["sacral"]) or {}
    out["sacral"] = {"planet": t["sacral"], "class": rs.raw["chakra_class"][s["dignity"]]} if s.get("dignity") else None
    if not any(out[k] for k in ("draws", "pursues", "feels", "where")):
        return None
    return out
