# SPDX-License-Identifier: AGPL-3.0-only
"""Master JSON builder: meta, identity, nakshatra, naming, d1, d9, purpose, ishta_devta, colors,
days, elements, doshas, chakras, dasha, aims, desire, tree, today, partnership, facts, flags.

Unknown birth time follows the certain-only rule (D56): the chart is computed at the start
(00:00:00) and end (23:59:59) of the local birth day; a value is published only when both
agree. Signs and nakshatras that change are listed in flags.time_sensitive with both values.

Known birth time, birth-minute honesty (D83): the D1 rising sign and every D9 sign (rising and
planets) are also checked across the birth time's own margin: exact ±2 minutes, about five ±5,
about thirty ±30, about an hour ±60. Any that differ are listed in flags.minute_sensitive (all
options, in time order), and flags.minute_window holds the margin in minutes. Values are unchanged.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from fractions import Fraction
from typing import Any, Literal

from .. import __version__
from . import aims, allies, angles, charts, dasha, desire, facts, heuristics, swe
from . import partnership as partnership_card
from . import seasons as seasons_card
from . import today as today_card
from .ruleset import Ruleset, load_ruleset, load_table
from .timeconv import BirthTimeError, day_bounds_utc, julian_day_ut, to_utc

# 1.1: minute flags (D83); 1.2: aims; 1.3: desire; 1.4: tree; 1.5: today (D93); 1.6: partnership (D94);
# 1.7: the partnership's Navamsa sign, setting and Navamsa layer (D95)
SCHEMA_VERSION = "1.7.0"
NEAR_TOL = 0.01
NEAR_TOL_LAGNA = 0.25
# D83 (owner, 26 Nov 2026): the margin each stated accuracy gets; not stated counts as exact
WINDOW_MIN: dict[str, int] = {"exact": 2, "approx_5m": 5, "approx_30m": 30, "approx_1h": 60}


@dataclass(frozen=True)
class BirthInput:
    local_datetime: datetime  # naive local wall time
    tz: str  # IANA id, resolved server-side
    lat: float
    lon: float
    birth_time_known: bool = True
    time_accuracy: Literal["exact", "approx_5m", "approx_30m", "approx_1h"] | None = None
    disambiguation: Literal["earlier", "later"] | None = None
    ruleset: str = "vedic-core@1"

    def canonical(self) -> BirthInput:
        """FR-INP-06: 4 dp coordinates, whole seconds; unknown time -> noon, accuracy dropped."""
        t = self.local_datetime.replace(microsecond=0)
        if not self.birth_time_known:
            t = datetime.combine(t.date(), time(12, 0, 0))
        return BirthInput(
            local_datetime=t,
            tz=self.tz,
            lat=round(self.lat, 4),
            lon=round(self.lon, 4),
            birth_time_known=self.birth_time_known,
            time_accuracy=self.time_accuracy if self.birth_time_known else None,
            disambiguation=self.disambiguation,
            ruleset=self.ruleset,
        )


@dataclass(frozen=True)
class _Snapshot:
    utc: datetime
    jd: float
    bodies: list[swe.Body]
    asc: float


def _snap(inp: BirthInput, local: datetime) -> _Snapshot:
    r = to_utc(local, inp.tz, inp.disambiguation)
    jd = julian_day_ut(r.utc)
    return _Snapshot(r.utc, jd, swe.bodies(jd), swe.ascendant(jd, inp.lat, inp.lon))


def _as_of_instant(as_of: date) -> datetime:
    return datetime.combine(as_of, time(0, 0, 0), tzinfo=UTC)


def compute(inp: BirthInput, as_of: date, today: date | None = None, tz: str | None = None) -> dict[str, Any]:
    """`today` and `tz` are the Today card's day and zone (D93): the viewer's, when known. They
    default to `as_of` and the birth place so tests and fixtures stay deterministic. The gateway
    rebuilds the block for each view from `today_basis` (review sheet A2)."""
    inp = inp.canonical()
    rs = load_ruleset(inp.ruleset)
    mode = swe.init()
    out = _known(rs, inp, as_of, mode) if inp.birth_time_known else _unknown(rs, inp, as_of, mode)
    out["today"] = today_card.today(rs, today_basis(inp), today or as_of, tz or inp.tz)
    out["partnership"] = partnership_card.partnership(rs, _partnership_samples(inp))  # D94
    return out


def today_basis(inp: BirthInput) -> today_card.Basis:
    """D93: the birth-side inputs of the Today card. Known time: the birth time's own margin
    (exact two minutes, and so on); unknown time: the whole birth day, with its noon."""
    inp = inp.canonical()
    swe.init()
    if inp.birth_time_known:
        snap = _snap(inp, inp.local_datetime)
        w = window_minutes(inp)
        ends = [_snap_utc(inp, snap.utc - timedelta(minutes=w)), snap, _snap_utc(inp, snap.utc + timedelta(minutes=w))]
    else:
        a, b = _day_ends(inp, inp.local_datetime.date())
        ends = [a, _noon(inp, a, b), b]
    stars = {angles.nakshatra_index(_body(e, "Moon").longitude) for e in ends}
    return today_card.Basis(tuple(_seed(e) for e in ends), stars.pop() if len(stars) == 1 else None, inp.tz)


def seasons_basis(inp: BirthInput) -> seasons_card.Basis:
    """D95: the partnership planets' roles (only when the rising sign, the Darakaraka and the Upapada
    are all certain) and the Dasha seed at both ends of the birth time's margin."""
    inp = inp.canonical()
    swe.init()
    birth = inp.local_datetime.date()
    if not inp.birth_time_known:  # the rising sign is never certain without a time
        return seasons_card.Basis((), None, birth)
    rs = load_ruleset(inp.ruleset)
    roles = partnership_card.roles(rs, _partnership_samples(inp))
    mid = _snap(inp, inp.local_datetime).utc
    w = timedelta(minutes=window_minutes(inp))
    ends = tuple(_seed(_snap_utc(inp, mid + d)) for d in (-w, w))
    return seasons_card.Basis(ends, roles, birth)


def _seed(snap: _Snapshot) -> tuple[float, Fraction]:
    return _body(snap, "Moon").longitude, dasha.instant(snap.utc)


def _meta(rs: Ruleset, inp: BirthInput, snap: _Snapshot, mode: str) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "engine_version": __version__,
        "swisseph_version": swe.library_version(),
        "ruleset": {"id": rs.id, "version": rs.version, "hash": rs.hash},
        "rulesets": [
            {"id": t.id, "version": t.version, "hash": t.hash}
            for t in (
                load_table(r)
                for r in (
                    allies.ISHTA,
                    allies.COLORS,
                    allies.DAYS,
                    allies.NAMING,
                    aims.AIMS,
                    desire.DESIRE,
                    allies.TREE,
                    today_card.TODAY,
                    partnership_card.PARTNERSHIP,
                )
            )
        ],
        "ayanamsa": "lahiri",
        "ayanamsa_value": swe.ayanamsa(snap.jd),
        "node_type": "mean",
        "house_system": "whole_sign",
        "dasha_year_days": float(rs.dasha_year_days),
        "ephemeris_mode": mode,
        "birth_time_known": inp.birth_time_known,
    }


def _moon_nakshatra(rs: Ruleset, lon: float, with_pada: bool) -> dict[str, Any]:
    i = angles.nakshatra_index(lon)
    n = rs.nakshatras[i]
    return {
        "number": i + 1,
        "name": n.name,
        "pada": angles.pada(lon) if with_pada else None,
        "lord": n.lord,
        "deity": n.deity,
        "symbol": n.symbol,
    }


def _body(snap: _Snapshot, pid: str) -> swe.Body:
    return next(b for b in snap.bodies if b.id == pid)


def _chain(rs: Ruleset, snap: _Snapshot, as_of: date, depth: int) -> list[dict[str, Any]]:
    at = dasha.instant(_as_of_instant(as_of))
    chain = dasha.active_chain(rs, _body(snap, "Moon").longitude, dasha.instant(snap.utc), at, depth)
    return [p.to_dict(now=at) for p in chain]


def _certain_depth(rs: Ruleset, inp: BirthInput, as_of: date) -> int:
    """How many Dasha levels, from the Mahadasha down, are the same across the birth time's margin
    at `as_of`. At least one in practice: a Mahadasha changes only once every several years."""
    at = dasha.instant(_as_of_instant(as_of))
    chains = [dasha.active_chain(rs, moon, birth, at, dasha.MAX_DEPTH) for moon, birth in today_basis(inp).seeds]
    depth = 0
    while all(len(c) > depth for c in chains) and len({c[depth].lord for c in chains}) == 1:
        depth += 1
    return max(depth, 1)


def _near(snap: _Snapshot) -> list[str]:
    out = [f"{b.id.lower()}.longitude" for b in snap.bodies if angles.near_boundary(b.longitude, NEAR_TOL)]
    if angles.near_boundary(snap.asc, NEAR_TOL_LAGNA):
        out.insert(0, "lagna.longitude")
    return out


def window_minutes(inp: BirthInput) -> int:
    return WINDOW_MIN[inp.time_accuracy or "exact"]


def _minute_sensitive(rs: Ruleset, inp: BirthInput, snap: _Snapshot) -> list[dict[str, Any]]:
    """D83: which D1-rising and D9 signs differ within the birth time's margin, with every option.

    The rising degree moves about a degree every four minutes, so it is sampled each minute across
    the margin. A planet moves far less than one navamsa (3°20′) in two hours, so its two ends
    are enough: it can cross at most one edge."""
    w = window_minutes(inp)
    ascs = [swe.ascendant(julian_day_ut(snap.utc + timedelta(minutes=m)), inp.lat, inp.lon) for m in range(-w, w + 1)]
    ends = [_snap_utc(inp, snap.utc - timedelta(minutes=w)), snap, _snap_utc(inp, snap.utc + timedelta(minutes=w))]
    out: list[dict[str, Any]] = []

    def add(fact_id: str, indices: list[int]) -> None:
        values = list(dict.fromkeys(rs.signs[i] for i in indices))
        if len(values) > 1:
            out.append({"fact_id": fact_id, "values": values})

    add("lagna.sign", [angles.sign_index(a) for a in ascs])  # moves every D1 house
    add("d9.lagna.sign", [angles.d9_sign_index(a) for a in ascs])  # moves every D9 house
    for i, b in enumerate(snap.bodies):
        add(f"d9.{b.id.lower()}.sign", [angles.d9_sign_index(e.bodies[i].longitude) for e in ends])
    return out


def _noon(inp: BirthInput, start: _Snapshot, end: _Snapshot) -> _Snapshot:
    """Unknown time: local noon, as always. On the few days when noon itself was skipped or came
    twice (the US 'day of two noons', 18 Nov 1883) the middle of the real day is used instead."""
    try:
        return _snap(inp, inp.local_datetime)
    except BirthTimeError:
        middle = start.utc + timedelta(seconds=(end.utc - start.utc) // timedelta(seconds=1) // 2)
        return _snap_utc(inp, middle)


def _day_ends(inp: BirthInput, day: date) -> tuple[_Snapshot, _Snapshot]:
    start, end = day_bounds_utc(day, inp.tz)
    return _snap_utc(inp, start), _snap_utc(inp, end)


def _partnership_samples(inp: BirthInput) -> list[tuple[list[swe.Body], float | None]]:
    """D94: (bodies, ascendant) across the birth time's margin, both ends and every twenty minutes
    between; with an unknown time, the whole birth day and no ascendant (the rising sign is never
    certain then)."""
    step = timedelta(minutes=load_table(partnership_card.PARTNERSHIP).data["sample_minutes"])
    if inp.birth_time_known:
        mid = _snap(inp, inp.local_datetime).utc
        w = timedelta(minutes=window_minutes(inp))
        start, end, with_asc = mid - w, mid + w, True
    else:
        start, end = day_bounds_utc(inp.local_datetime.date(), inp.tz)
        with_asc = False
    times, t = [], start
    while t < end:
        times.append(t)
        t += step
    times.append(end)
    if inp.birth_time_known:
        times.append(mid)
        times.sort()
    snaps = [_snap_utc(inp, x) for x in times]
    return [(s.bodies, s.asc if with_asc else None) for s in snaps]


def _snap_utc(inp: BirthInput, utc: datetime) -> _Snapshot:
    jd = julian_day_ut(utc)
    return _Snapshot(utc, jd, swe.bodies(jd), swe.ascendant(jd, inp.lat, inp.lon))


def _identity(rs: Ruleset, moon: swe.Body, sun: swe.Body, lagna: float | None) -> dict[str, Any]:
    def part(lon: float, with_deg: bool) -> dict[str, Any]:
        s = angles.sign_index(lon)
        d: dict[str, Any] = {"sign": rs.signs[s], "lord": rs.sign_lords[s]}
        if with_deg:
            d["deg_in_sign"] = angles.deg_in_sign(lon)
            if lagna is not None:
                d["house"] = angles.whole_sign_house(s, angles.sign_index(lagna))
        return d

    known = lagna is not None
    return {
        "lagna": part(lagna, True) if lagna is not None else None,
        "moon": part(moon.longitude, known),
        "sun": part(sun.longitude, known),
    }


def _known(rs: Ruleset, inp: BirthInput, as_of: date, mode: str) -> dict[str, Any]:
    snap = _snap(inp, inp.local_datetime)
    moon, sun = _body(snap, "Moon"), _body(snap, "Sun")
    ak = charts.atmakaraka(snap.bodies)
    rahu = _body(snap, "Rahu")
    lagna_sign = angles.sign_index(snap.asc)
    r_house = angles.whole_sign_house(angles.sign_index(rahu.longitude), lagna_sign)
    ishta = allies.ishta_devta(rs, snap.bodies)
    # Deity depends on exact degrees: flag it if it differs at either end of the birth day (FR-CAL-05).
    day = inp.local_datetime.date()
    ends = _day_ends(inp, day)
    ishta["time_sensitive"] = any(allies.ishta_devta(rs, e.bodies)["main"] != ishta["main"] for e in ends)
    d1 = charts.build_d1(rs, snap.bodies, snap.asc)
    minute = _minute_sensitive(rs, inp, snap)
    four_aims = aims.aims(d1["planets"])  # D93: needs the D1 houses
    four_aims["minute_sensitive"] = any(x["fact_id"] == "lagna.sign" for x in minute)
    m = {
        "meta": _meta(rs, inp, snap, mode),
        "identity": _identity(rs, moon, sun, snap.asc),
        "nakshatra": _moon_nakshatra(rs, moon.longitude, True),
        "naming": allies.naming(moon.longitude, True),
        "d1": d1,
        "d9": charts.build_d9(rs, snap.bodies, snap.asc),
        "purpose": {"atmakaraka": ak, "rahu_ketu_axis": {"rahu_house": r_house, "ketu_house": (r_house + 5) % 12 + 1}},
        "ishta_devta": ishta,
        "colors": allies.colors(rs, snap.bodies, snap.asc),
        "days": allies.days(rs, snap.bodies, snap.asc),
        "elements": heuristics.elements(rs, snap.bodies, snap.asc),
        "doshas": heuristics.doshas(rs, snap.bodies, snap.asc),
        "chakras": heuristics.chakras(rs, snap.bodies),
        # Certain-only (D56, D93): only the levels that are the same across the birth time's margin,
        # the rule the Today card and the Dasha tab follow, so the AI never names a period they hide.
        "dasha": {"as_of": as_of.isoformat(), "active_chain": _chain(rs, snap, as_of, _certain_depth(rs, inp, as_of))},
        "flags": {
            "near_boundary": _near(snap),
            "time_sensitive": [],
            "minute_window": window_minutes(inp),
            "minute_sensitive": minute,
        },
        "aims": four_aims,
        "desire": desire.desire(rs, d1["planets"], True),  # D93: opt-in card, style never a score
        "tree": allies.sacred_tree(angles.nakshatra_index(moon.longitude)),  # D93
    }
    m["facts"] = facts.build(m)
    return m


def _unknown(rs: Ruleset, inp: BirthInput, as_of: date, mode: str) -> dict[str, Any]:
    day = inp.local_datetime.date()
    a, b = _day_ends(inp, day)
    noon = _noon(inp, a, b)
    ts: list[dict[str, Any]] = []
    planets = []
    for pa, pb in zip(a.bodies, b.bodies, strict=False):
        sa, sb = angles.sign_index(pa.longitude), angles.sign_index(pb.longitude)
        na, nb = angles.nakshatra_index(pa.longitude), angles.nakshatra_index(pb.longitude)
        key = pa.id.lower()
        if sa != sb:
            ts.append({"fact_id": f"{key}.sign", "values": [rs.signs[sa], rs.signs[sb]]})
        if na != nb:
            ts.append({"fact_id": f"{key}.nakshatra", "values": [rs.nakshatras[na].name, rs.nakshatras[nb].name]})
        da, db = charts.dignity(rs, pa.id, sa), charts.dignity(rs, pb.id, sb)
        planets.append(
            {
                "id": pa.id,
                "longitude": None,
                "deg_in_sign": None,
                "house": None,
                "pada": None,
                "vargottama": None,
                "sign": rs.signs[sa] if sa == sb else None,
                "nakshatra": rs.nakshatras[na].name if na == nb else None,
                "dignity": da if da == db else None,
                "retrograde": pa.retrograde if pa.retrograde == pb.retrograde else None,
                "speed": None,
            }
        )

    def same(fa: Any, fb: Any) -> Any:
        return fa if fa == fb else None

    ak_a, ak_b = charts.atmakaraka(a.bodies), charts.atmakaraka(b.bodies)
    if ak_a != ak_b:
        ts.append({"fact_id": "ak.planet", "values": [ak_a, ak_b]})

    moon_a, moon_b = _body(a, "Moon"), _body(b, "Moon")
    nak = (
        _moon_nakshatra(rs, moon_a.longitude, False)
        if angles.nakshatra_index(moon_a.longitude) == angles.nakshatra_index(moon_b.longitude)
        else None
    )

    ca, cb = _chain(rs, a, as_of, 2), _chain(rs, b, as_of, 2)
    lords_same = [p["lord"] for p in ca] == [p["lord"] for p in cb]
    if not lords_same:
        ts.append(
            {"fact_id": "dasha.antar", "values": ["-".join(p["lord"] for p in ca), "-".join(p["lord"] for p in cb)]}
        )

    ident_a = _identity(rs, moon_a, _body(a, "Sun"), None)
    ident_b = _identity(rs, moon_b, _body(b, "Sun"), None)

    na, nb = angles.nakshatra_index(moon_a.longitude), angles.nakshatra_index(moon_b.longitude)
    naming = allies.naming(moon_a.longitude, False)
    if na != nb:  # star changes during the day: both rows, never a guess (D56)
        naming["alternatives"] = [allies.naming_for(nb)]
    col = same(allies.colors(rs, a.bodies, None), allies.colors(rs, b.bodies, None))
    dys = same(allies.days(rs, a.bodies, None), allies.days(rs, b.bodies, None))
    m = {
        "meta": _meta(rs, inp, noon, mode),
        "identity": {
            "lagna": None,
            "moon": same(ident_a["moon"], ident_b["moon"]),
            "sun": same(ident_a["sun"], ident_b["sun"]),
        },
        "nakshatra": nak,
        "naming": naming,
        "d1": {"lagna": None, "houses": None, "planets": planets},
        "d9": None,
        "purpose": {"atmakaraka": same(ak_a, ak_b), "rahu_ketu_axis": None},
        "ishta_devta": None,  # needs D9, so a birth time (D56)
        "colors": col,
        "days": dys,
        "elements": same(heuristics.elements(rs, a.bodies, None), heuristics.elements(rs, b.bodies, None)),
        "doshas": same(heuristics.doshas(rs, a.bodies, None), heuristics.doshas(rs, b.bodies, None)),
        "chakras": same(heuristics.chakras(rs, a.bodies), heuristics.chakras(rs, b.bodies)),
        "dasha": {"as_of": as_of.isoformat(), "active_chain": _chain(rs, noon, as_of, 2) if lords_same else None},
        "flags": {"near_boundary": [], "time_sensitive": ts, "minute_window": None, "minute_sensitive": []},
        "aims": None,  # needs houses, so a birth time (D56)
        "desire": desire.desire(rs, planets, False),  # only the facets that are certain all day
        "tree": allies.sacred_tree(na, nb),  # both trees when the star changes during the day (D56)
    }
    m["facts"] = facts.build(m)
    return m


def dasha_seed(inp: BirthInput) -> tuple[float, Fraction]:
    """(Moon longitude, birth instant) for lazy Dasha timelines. Unknown time uses local noon,
    which is only served when the active chain is the same all day (D56)."""
    inp = inp.canonical()
    swe.init()
    snap = _snap(inp, inp.local_datetime)
    return _body(snap, "Moon").longitude, dasha.instant(snap.utc)


def canonical_json(master: dict[str, Any]) -> bytes:
    """Byte-identical output for identical input (ENG-11)."""
    return json.dumps(master, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
