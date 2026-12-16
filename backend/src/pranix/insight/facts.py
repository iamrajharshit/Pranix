# SPDX-License-Identifier: AGPL-3.0-only
"""Per-card facts for the AI (D80): richer than before, still de-identified.

Never a name, date, time, place, coordinate, degree or any digit: houses are ordinal words, and
facts that changed during an unknown birth day are passed as options (D56), never chosen.
These facts are also the meaning part of the cache key, so equal facts share one AI answer.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..ephemeris.partnership import PARTNERSHIP
from ..ephemeris.ruleset import load_table
from ..ephemeris.today import TODAY

Master = Mapping[str, Any]
ORD = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
       "eleventh", "twelfth")  # fmt: skip


def word(n: int | None) -> str | None:
    return ORD[n - 1] if n else None


def _ts(m: Master, fact_id: str) -> list[str] | None:
    for t in m["flags"]["time_sensitive"]:
        if t["fact_id"] == fact_id:
            return list(t["values"])
    return None


def planet(m: Master, pid: str | None) -> dict[str, Any] | None:
    """Sign, dignity and house (as a word) of a planet in D1; only what is certain."""
    if not pid or not m.get("d1"):
        return None
    for p in m["d1"]["planets"]:
        if p["id"] == pid:
            out = {"planet": pid, "sign": p.get("sign"), "dignity": p.get("dignity"), "house": word(p.get("house"))}
            if p.get("retrograde") and pid not in ("Rahu", "Ketu"):
                out["retrograde"] = True
            if p.get("vargottama"):
                out["vargottama"] = True  # same sign in D1 and D9
            return {k: v for k, v in out.items() if v is not None}
    return None


def _identity(m: Master) -> dict[str, Any]:
    ident = m["identity"]
    lagna = ident["lagna"]
    return {
        "rising": lagna["sign"] if lagna else None,
        "rising_lord": planet(m, lagna["lord"]) if lagna else None,
        "moon": planet(m, "Moon") or {"sign_options": _ts(m, "moon.sign")},
        "sun": planet(m, "Sun"),
        "birth_time_known": m["meta"]["birth_time_known"],
    }


def _birthstar(m: Master) -> dict[str, Any]:
    n = m["nakshatra"]
    if n is None:
        return {"star_options": _ts(m, "moon.nakshatra"), "birth_time_known": m["meta"]["birth_time_known"]}
    return {
        "star": n["name"],
        "quarter": word(n["pada"]),
        "symbol": n["symbol"],
        "deity": n["deity"],
        "star_lord": planet(m, n["lord"]) or {"planet": n["lord"]},
        "moon": planet(m, "Moon"),
    }


def _nameletter(m: Master) -> dict[str, Any]:
    nm = m["naming"]
    state = "known" if nm["pada"] else ("changed" if nm["alternatives"] else "unknown")
    mine = next((s["latin"] for s in nm["syllables"] if s["pada"] == nm["pada"]), None)
    return {
        "star": nm["nakshatra"],
        "quarter": word(nm["pada"]),
        "your_sound": mine,
        "sounds": [s["latin"] for s in nm["syllables"]],
        "state": state,
        "other_star": [a["nakshatra"] for a in nm["alternatives"]] or None,
    }


def _elements(m: Master) -> dict[str, Any]:
    pct = m["elements"]["percent"]
    order = sorted(pct, key=lambda k: (-pct[k], k))
    return {"strongest": order[:2], "quietest": order[-1]}


def _motive(m: Master) -> dict[str, Any]:
    axis = m["purpose"]["rahu_ketu_axis"]
    return {
        "soul_planet": planet(m, m["purpose"]["atmakaraka"]) or {"planet": m["purpose"]["atmakaraka"]},
        "growth_house": word(axis["rahu_house"]) if axis else None,
        "natural_house": word(axis["ketu_house"]) if axis else None,
    }


def _season(m: Master) -> dict[str, Any]:
    chain = m["dasha"]["active_chain"] or []
    return {
        "period": (planet(m, chain[0]["lord"]) or {"planet": chain[0]["lord"]}) if chain else None,
        "sub_period": (planet(m, chain[1]["lord"]) or {"planet": chain[1]["lord"]}) if len(chain) > 1 else None,
    }


def _growth(m: Master) -> dict[str, Any]:
    axis = m["purpose"]["rahu_ketu_axis"]
    return {
        "quiet_centres": [c["id"] for c in m["chakras"] or [] if c["class"] == "low_activity"],
        "growth_house": word(axis["rahu_house"]) if axis else None,
        "soul_planet": m["purpose"]["atmakaraka"],
    }


def _deity(m: Master) -> dict[str, Any]:
    d = m["ishta_devta"]
    return {
        "deity": d["main"],
        "other_forms": d["others"],
        "deciding_planet": d["deciding_planet"],
        "soul_planet": m["purpose"]["atmakaraka"],
        "depends_on_exact_time": bool(d["time_sensitive"]),
    }


def _colors(m: Master) -> dict[str, Any]:
    return {
        "colours": [
            {"colour": s["name"], "planets": s["planets"], "roles": s["roles"]} for s in m["colors"]["swatches"]
        ]
    }


def _days(m: Master) -> dict[str, Any]:
    return {"days": [{"day": d["weekday"], "planets": d["planets"], "roles": d["roles"]} for d in m["days"]["items"]]}


def _aims(m: Master) -> dict[str, Any]:
    a = m["aims"]
    return {
        "aims": {g["aim"]: {"houses": [word(h) for h in g["houses"]], "planets": g["planets"]} for g in a["groups"]},
        "leading": a["lead"],
        "pattern": a["label"],
        "depends_on_birth_minute": a["minute_sensitive"],
    }


def _tara_theme(name: str) -> str:
    return str(load_table(TODAY).data["themes"][name])


def facts_for(module: str, m: Master) -> dict[str, Any]:
    if module == "identity":
        return _identity(m)
    if module == "birthstar":
        return _birthstar(m)
    if module == "nameletter":
        return _nameletter(m)
    if module == "elements":
        return _elements(m)
    if module == "doshas":
        return {"pattern": m["doshas"]["label"], "leading": m["doshas"]["dominant"]}
    if module == "chakras":
        return {c["id"]: c["class"] for c in m["chakras"]}
    if module == "motive":
        return _motive(m)
    if module == "season":
        return _season(m)
    if module == "growth":
        return _growth(m)
    if module == "aims":
        return _aims(m)
    if module == "desire":
        d = m["desire"]
        return {
            "what_draws_you": d["draws"],
            "how_you_pursue": d["pursues"],
            "how_you_feel_it": d["feels"],
            "where_it_seeks_expression": ({"houses": [word(h) for h in d["where"]["lead"]]} if d["where"] else None),
            "sacral_centre": d["sacral"]["class"] if d["sacral"] else None,
            "style_never_a_score": True,
        }
    if module == "deity":
        return _deity(m)
    if module == "tree":
        t = m["tree"]
        return {
            "trees": [
                {"star": x["nakshatra"], "tree": x["name"], "also_called": x["regional"]}
                for x in (t, *t["alternatives"])
            ],
            "star_changed_that_day": bool(t["alternatives"]),
            "never_advice_to_use_a_plant": True,
        }
    if module == "partnership":
        p = m.get("partnership") or {}
        t = load_table(PARTNERSHIP).data
        partner, bond = p.get("partner"), p.get("bond")
        nav, where, shapes = p.get("partner_navamsa"), p.get("setting"), p.get("navamsa_bond")
        # D94 A6 and E1, D95: themes only, never the classical terms, never a season or a date;
        # any partner, any kind of bond.
        return {
            "partner_you_resonate_with": t["partner_themes"][partner["planet"]] if partner else None,
            "what_they_bring_over_time": t["navamsa_partner_themes"][nav["sign"]] if nav else None,
            "where_connection_often_grows": t["setting_themes"][where["house"]] if where else None,
            "how_commitment_takes_shape": t["bond_themes"][bond["sign"]] if bond else None,
            "what_keeps_a_bond_steady": t["sustain_themes"][bond["second_sign"]] if bond else None,
            "how_a_lasting_bond_shapes_you": t["navamsa_self_themes"][shapes["lagna_sign"]] if shapes else None,
            "what_a_lasting_bond_draws_out": t["navamsa_bond_themes"][shapes["seventh_lord"]] if shapes else None,
            "words": "partner, never husband, wife or spouse; never assume marriage; never a forecast, a date "
            "or a time of meeting; settings are places where connection often grows, never where it will happen",
        }
    if module == "today":
        t = m["today"]
        tone = _tara_theme(t["tara"]["name"]) if t["tara"] else None
        return {
            "weekday": t["weekday"],
            # Named levels, not a bare list: a planet often repeats (each period opens with its own
            # planet's sub-period), and a list invites "Venus and Venus" (review sheet v3, D8).
            "certain_periods": dict(
                zip(("period", "sub_period", "smaller_sub_period"), (p["lord"] for p in t["periods"]), strict=False)
            ),
            "same_planet_at_two_levels_is_normal": "each period opens with its own planet's sub-period",
            "todays_moon_star": t["tara"]["today_star"] if t["tara"] else None,
            # A5: the AI gets the reviewed gentle label, never the traditional name.
            "tone_of_the_day": tone,
            "colour_of_the_day": {"colour": t["colour"]["name"], "planet": t["colour"]["planet"]},
            "never_a_forecast": True,
        }
    if module == "colors":
        return _colors(m)
    if module == "days":
        return _days(m)
    raise ValueError(module)
