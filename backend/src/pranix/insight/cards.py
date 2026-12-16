# SPDX-License-Identifier: AGPL-3.0-only
"""Curated card builders for the dashboard modules (FR-INS-07, FR-DASH; sixteen planned, D93).

Text comes only from library entries and engine facts; there are no numerals in any text
(numbers on screen come from the Master JSON). Every card passes the same validators as
AI-phrased text. Unknown birth time follows the certain-only rule (D56).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from .library import Library, LibraryGap
from .validators import LIMITS

MODULES = (
    "identity",
    "birthstar",
    "nameletter",
    "today",
    "elements",
    "doshas",
    "chakras",
    "partnership",  # D94: before Desire, so the four default cards sit together and opt-in Desire is last
    "desire",
    "motive",
    "season",
    "growth",
    "aims",
    "deity",
    "colors",
    "days",
    "tree",
)
# The engine's rules choose what these cards show (star, syllables, deity, colours, days); since D80
# their wording is AI-synthesised too, like the other seven. Selection never comes from the AI.
RULE_SELECTED = frozenset({"birthstar", "nameletter", "deity", "colors", "days"})
SYNTHESIS = frozenset(MODULES)
# New cards (D93) are offered only once their library text may be served: drafts show in
# development, and the live site gets the card when the owner approves the review sheet.
GATED = {
    "aims": ("aims",),
    "desire": ("desire",),
    "tree": ("tree",),
    "today": ("today",),
    "partnership": ("partnership",),
}
# Opt-in cards (D93): never in the default stream and never a card image; the person asks for them.
OPT_IN = frozenset({"desire"})
PROMPT_VERSION = "library@1"
ORDINAL = {1: "first", 2: "second", 3: "third", 4: "fourth"}
Master = Mapping[str, Any]


def _card(
    module: str,
    headline: str,
    summary: str,
    detail: str,
    sections: list[dict[str, Any]],
    fact_ids: list[str],
    master: Master,
    entries: list[dict[str, Any]] | None = None,
    max_entries: int = 4,
) -> dict[str, Any]:
    card: dict[str, Any] = {
        "module_id": module,
        "headline": headline,
        "summary": summary,
        "detail": detail,
        "sections": [s for s in sections if s["items"]][:4],
        "badge": "curated",
        "fact_ids": [f for f in fact_ids if f in master["facts"]],
        "state": "ready",
        "reason": None,
        "degraded": False,
        "prompt_version": PROMPT_VERSION,
    }
    if entries is not None:
        card["entries"] = entries[:max_entries]
    return card


def unavailable(module: str, headline: str, summary: str | None = None) -> dict[str, Any]:
    return {
        "module_id": module,
        "headline": headline,
        "summary": summary or "This card needs your birth time to be accurate, so we have left it out.",
        "detail": "",
        "sections": [],
        "badge": "curated",
        "fact_ids": [],
        "state": "unavailable",
        "reason": "BIRTH_TIME_REQUIRED",
        "degraded": False,
        "prompt_version": PROMPT_VERSION,
    }


def error_card(module: str) -> dict[str, Any]:
    return {
        "module_id": module,
        "headline": "This card did not load",
        "summary": "We could not prepare this reading just now.",
        "detail": "",
        "sections": [],
        "badge": "curated",
        "fact_ids": [],
        "state": "error",
        "reason": None,
        "degraded": True,
        "prompt_version": PROMPT_VERSION,
    }


def _ts(master: Master, fact_id: str) -> list[str] | None:
    for t in master["flags"]["time_sensitive"]:
        if t["fact_id"] == fact_id:
            return list(t["values"])
    return None


def _join(*parts: str) -> str:
    return " ".join(p.strip() for p in parts if p and p.strip())


def _planet(p: str) -> str:
    return f"the {p}" if p in ("Sun", "Moon") else p


def _list(items: list[str]) -> str:
    """'a', 'a and b', 'a, b and c'."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _sec(kind: str, items: list[str]) -> dict[str, Any]:
    return {"kind": kind, "items": [i for i in items if i][:3]}


# ---------- Constellation I: who you are ----------


def identity(m: Master, lib: Library) -> dict[str, Any]:
    known = m["meta"]["birth_time_known"]
    moon_sign = m["identity"]["moon"]["sign"] if m["identity"]["moon"] else None
    sun_sign = m["identity"]["sun"]["sign"] if m["identity"]["sun"] else None
    moon_opts = _ts(m, "moon.sign")
    moon_label = moon_sign or " or ".join(moon_opts or [])
    moon_e = lib.get("signs", moon_sign) if moon_sign else None
    sun_e = lib.get("signs", sun_sign) if sun_sign else None
    if known:
        lagna = m["identity"]["lagna"]["sign"]
        le = lib.get("signs", lagna)
        headline = f"{lagna} rising, Moon in {moon_label}"
        summary = _join(le["rising"], moon_e["moon"] if moon_e else "")
        detail = _join(
            le["rising"],
            moon_e["moon"] if moon_e else "",
            sun_e["sun"] if sun_e else "",
            "Together these three describe how you meet the world, what you need inside, and the energy at your core.",
        )
        strengths = list(le["strengths"])
    else:
        headline = f"Moon in {moon_label}, Sun in {sun_sign or 'two signs'}"
        summary = _join(
            moon_e["moon"] if moon_e else "Your Moon changed sign during your birth day.", sun_e["sun"] if sun_e else ""
        )
        detail = _join(summary, "Your rising sign needs a birth time, so this reading leaves it out.")
        strengths = list(moon_e["strengths"]) if moon_e else []
    sections = [
        _sec("strengths", strengths),
        _sec("watch_points", list(moon_e["watch"])[:2] if moon_e else []),
        _sec("try_this", list(sun_e["try"])[:2] if sun_e else []),
    ]
    return _card("identity", headline, summary, detail, sections, ["lagna.sign", "moon.sign", "sun.sign"], m)


def birthstar(m: Master, lib: Library) -> dict[str, Any]:
    n = m["nakshatra"]
    if n is None:
        a, b = _ts(m, "moon.nakshatra") or ["", ""]
        ea, eb = lib.get("nakshatras", a), lib.get("nakshatras", b)
        return _card(
            "birthstar",
            f"{a} or {b}",
            f"The Moon moved from {a} into {b} on your birth day, so both stars are shown.",
            _join(ea["essence"], eb["essence"], "A birth time would tell us which one is yours."),
            [_sec("about_star", [f"{a}: {ea['strength']}", f"{b}: {eb['strength']}"])],
            [],
            m,
        )
    e = lib.get("nakshatras", n["name"])
    quarter = f" You were born in its {ORDINAL[n['pada']]} quarter." if n["pada"] else ""
    detail = _join(
        e["essence"],
        f"Its symbol is the {n['symbol'].lower()}, its deity is {n['deity']}, "
        f"and its ruling planet is {n['lord']}.{quarter}",
        f"At its best it shows up as: {e['strength'].lower()}. It can also mean: {e['watch'].lower()}.",
    )
    sections = [
        _sec("about_star", [f"Symbol: {n['symbol']}", f"Deity: {n['deity']}", f"Ruling planet: {n['lord']}"]),
        _sec("strengths", [e["strength"]]),
        _sec("watch_points", [e["watch"]]),
    ]
    return _card(
        "birthstar", f"Born under {n['name']}", e["essence"], detail, sections, ["moon.nakshatra", "naming.pada"], m
    )


def nameletter(m: Master, lib: Library) -> dict[str, Any]:
    nm = m["naming"]
    text = lib.get("naming")
    if nm["pada"]:
        state = text["known"]
    elif nm["alternatives"]:
        state = text["changed"]
    else:
        state = text["unknown"]
    entries = []
    for s in nm["syllables"]:
        mine = nm["pada"] == s["pada"]
        entries.append(
            {
                "ref": f"pada:{s['pada']}",
                "title": f"{s['latin']} ({s['deva']})",
                "text": f"The {ORDINAL[s['pada']]} quarter of {nm['nakshatra']}."
                + (" This is your quarter." if mine else ""),
                "tags": ["yours"] if mine else [],
            }
        )
    sections = [_sec("tradition", [text["intro"]])]
    for alt in nm["alternatives"]:
        sections.append(
            _sec(
                "variant",
                [f"{alt['nakshatra']}: " + ", ".join(f"{s['latin']} ({s['deva']})" for s in alt["syllables"])],
            )
        )
    head = f"Sounds of {nm['nakshatra']}"
    return _card(
        "nameletter",
        head,
        _join(text["intro"], state),
        _join(text["intro"], state),
        sections,
        ["naming.pada", "moon.nakshatra"],
        m,
        entries,
    )


# ---------- Constellation II: your nature ----------


def elements(m: Master, lib: Library) -> dict[str, Any]:
    if m["elements"] is None:
        return unavailable("elements", "Your elements")
    pct = m["elements"]["percent"]
    ranked = sorted(pct, key=lambda k: (-pct[k], k))
    top, low = ranked[0], ranked[-1]
    te, le = lib.get("nature", "elements", top), lib.get("nature", "elements", low)
    second = lib.get("nature", "elements", ranked[1])
    detail = _join(
        te["high"],
        second["high"].replace("runs strong", "also runs well"),
        le["low"],
        "These proportions are our own way of summarising the chart, not a classical measure.",
    )
    return _card(
        "elements",
        f"{top} leads your elements",
        _join(te["high"], le["low"]),
        detail,
        [
            _sec("strengths", [f"{top} energy", f"{ranked[1]} support"]),
            _sec("try_this", [f"Bring a little more {low.lower()} into your week"]),
        ],
        [],
        m,
    )


def doshas(m: Master, lib: Library) -> dict[str, Any]:
    if m["doshas"] is None:
        return unavailable("doshas", "Body-mind tendencies")
    d = m["doshas"]
    lead = d["dominant"]
    head = (
        f"{lead[0]} leads"
        if d["label"] == "mono"
        else (f"{lead[0]} and {lead[1]} share the lead" if d["label"] == "dual" else "A balanced mix")
    )
    entries = [lib.get("nature", "doshas", x) for x in lead]
    label = lib.raw("nature", "doshas", "labels", d["label"])
    detail = _join(
        label,
        *[e["nature"] for e in entries],
        *[e["balance"] for e in entries],
        "These describe tendencies for reflection, not health advice.",
    )
    return _card(
        "doshas",
        head,
        _join(label, entries[0]["nature"]),
        detail,
        [_sec("try_this", [e["balance"] for e in entries])],
        [],
        m,
    )


def chakras(m: Master, lib: Library) -> dict[str, Any]:
    if m["chakras"] is None:
        return unavailable("chakras", "Energy centres")
    states = lib.raw("nature", "chakra_states")
    names = {c["id"]: lib.get("nature", "chakras", c["id"]) for c in m["chakras"]}
    dom = [names[c["id"]]["name"] for c in m["chakras"] if c["class"] == "dominant"]
    quiet = [names[c["id"]] for c in m["chakras"] if c["class"] == "low_activity"]
    lines = [f"{names[c['id']]['name']} ({names[c['id']]['about']}) {states[c['class']]}." for c in m["chakras"]]
    head = f"Strong {_list(dom[:2])}" if dom else "Steady energy centres"
    summary = f"Your {_list(dom).lower()} centres flow strongly." if dom else "Your energy centres are fairly even."
    if quiet:
        plural = "centres" if len(quiet) > 1 else "centre"
        summary += f" Your {_list([q['name'].lower() for q in quiet])} {plural} may welcome attention."
    return _card(
        "chakras",
        head[:60],
        summary,
        _join(*lines),
        [_sec("strengths", dom), _sec("try_this", [f"Give some time to {q['about']}" for q in quiet])],
        [],
        m,
    )


def _fit(*options: str) -> str:
    """The first option within the summary limit; the full text is always in the detail."""
    return next((o for o in options if len(o) <= LIMITS["summary"]), options[-1])


def partnership(m: Master, lib: Library) -> dict[str, Any]:
    """Love and partnership (D94, D95): the partner you resonate with (and, from the Navamsa, what
    they bring over time), where connection often grows, how commitment takes shape, what keeps a
    bond steady, and how a lasting bond shapes you; each part only when certain. Seasons are not in
    the card: the app draws them from /partnership/seasons. Nothing certain: with no birth time, the
    card is "unavailable" with E4 (the dashboard adds "Add a birth time"); with any known time, a
    ready card with the boundary note E4b and no button."""
    p = m.get("partnership")
    t = lib.get("partnership", "text")
    if p is None:
        return unavailable("partnership", t["headline"], t["none"])
    partner, bond = p.get("partner"), p.get("bond")
    if partner is None and bond is None:
        if not m["meta"]["birth_time_known"]:
            return unavailable("partnership", t["headline"], t["none"])
        return _card(
            "partnership", t["headline"], t["none_imprecise"], _join(t["intro"], t["none_imprecise"]), [], [], m
        )
    titles = t["titles"]
    nav, where, shapes = p.get("partner_navamsa"), p.get("setting"), p.get("navamsa_bond")
    entries: list[dict[str, Any]] = []
    first: list[str] = []  # the D94 lines, which make the summary as approved
    if partner:
        line = lib.get("partnership", "partner", partner["planet"])["line"]
        first.append(line)
        if nav:  # D95 F
            line = _join(line, lib.get("partnership", "partner_navamsa", nav["sign"])["line"])
        entries.append({"ref": "partner", "title": titles["partner"], "text": line, "tags": [partner["planet"]]})
    if where:  # D95 G
        text = lib.get("partnership", "where", f"h{where['house']}")["line"]
        entries.append({"ref": "where", "title": titles["where"], "text": text, "tags": [where["planet"]]})
    if bond:
        text = lib.get("partnership", "bond", bond["sign"])["line"]
        first.append(text)
        entries.append({"ref": "bond", "title": titles["bond"], "text": text, "tags": [bond["sign"]]})
        sustain = lib.get("partnership", "sustain", bond["second_sign"])["line"]
        entries.append({"ref": "sustain", "title": titles["sustain"], "text": sustain, "tags": [bond["second_sign"]]})
    if shapes:  # D95 H and I
        text = _join(
            lib.get("partnership", "shapes_self", shapes["lagna_sign"])["line"],
            lib.get("partnership", "shapes_bond", shapes["seventh_lord"])["line"],
        )
        entries.append(
            {
                "ref": "shapes",
                "title": titles["shapes"],
                "text": text,
                "tags": [shapes["lagna_sign"], shapes["seventh_lord"]],
            }
        )
    notes = [t["no_bond"]] if not bond else [t["no_partner"]] if not partner else []
    return _card(
        "partnership",
        t["headline"],
        _fit(_join(*first[:2], *notes), _join(first[0], *notes), first[0]),
        _upto(LIMITS["detail"], t["intro"], [e["text"] for e in entries], notes),
        [],
        [f"{partner['planet'].lower()}.sign"] if partner else [],
        m,
        entries,
        max_entries=5,
    )


def _upto(limit: int, head: str, lines: list[str], tail: list[str]) -> str:
    """The head, then as many lines as fit in order, then the notes: never cut mid-line (D95). The
    sections carry every line in full."""
    kept: list[str] = []
    for line in lines:
        if len(_join(head, *kept, line, *tail)) > limit:
            break
        kept.append(line)
    return _join(head, *kept, *tail)


def desire(m: Master, lib: Library) -> dict[str, Any]:
    """Desire and creativity (D93, opt-in): style, never a score."""
    d = m.get("desire")
    if d is None:
        return unavailable("desire", "Desire and creativity")
    t = lib.get("desire", "text")
    entries, lines = [], []
    for facet in ("draws", "pursues", "feels"):
        f = d.get(facet)
        if f:
            e = lib.get("desire", facet, f["element"])
            entries.append({"ref": facet, "title": e["title"], "text": e["line"], "tags": [f["planet"]]})
            lines.append(e["line"])
    if d.get("where"):
        w = lib.get("desire", "where")
        lead = d["where"]["lead"]
        text = _join(*(w[str(h)] for h in lead)) if lead else w["none"]
        entries.append({"ref": "where", "title": w["title"], "text": text, "tags": []})
        lines.append(text)
    tending = lib.get("desire", "tending")[d["sacral"]["class"]] if d.get("sacral") else ""
    return _card(
        "desire",
        t["headline"],
        _join(*lines[:2]),
        _join(t["intro"], *lines, tending, t["note"]),
        [_sec("try_this", [tending] if tending else [])],
        [f"{p}.sign" for p in ("venus", "mars", "moon")],
        m,
        entries,
    )


# ---------- Constellation III: your path ----------


def aims(m: Master, lib: Library) -> dict[str, Any]:
    """Four aims of life (D93): which house groups hold most of the planets."""
    a = m.get("aims")
    if a is None:
        return unavailable("aims", "Four aims of life")
    e = {g["aim"]: lib.get("aims", g["aim"]) for g in a["groups"]}
    labels = lib.get("aims", "labels")
    lead = [e[x] for x in a["lead"]]
    names = [x["name"] for x in lead]
    if a["label"] == "one":
        head = f"{names[0]} leads your aims"
    elif a["label"] == "shared":
        head = f"{names[0]} and {names[1]} share the lead"
    else:
        head = "Your aims are in balance"
    quiet = [e[g["aim"]] for g in a["groups"] if not g["planets"]]
    detail = _join(
        labels["about"],
        *([x["lead"] for x in lead] if a["label"] != "spread" else [labels["spread"]]),
        *[x["quiet"] for x in quiet],
        labels["heuristic"],
        labels["minute"] if a["minute_sensitive"] else "",
    )
    lead_planets = [p for g in a["groups"] if g["aim"] in a["lead"] for p in g["planets"]]
    if a["label"] == "one":
        summary = lead[0]["lead"]
    else:
        summary = _join(labels[a["label"]], lead[0]["lead"] if a["label"] == "shared" else "")
    return _card(
        "aims",
        head,
        summary,
        detail,
        [
            _sec("strengths", [f"{x['name']}: {x['gloss']}" for x in lead][:3]),
            _sec("try_this", [x["practice"] for x in (lead if a["label"] != "spread" else quiet or lead)][:3]),
        ],
        [f"{p.lower()}.house" for p in lead_planets][:3],
        m,
    )


def motive(m: Master, lib: Library) -> dict[str, Any]:
    ak = m["purpose"]["atmakaraka"]
    if ak is None:
        return unavailable("motive", "Core motive")
    p = lib.get("planets", ak)
    axis = m["purpose"]["rahu_ketu_axis"]
    grow = lib.get("axis", f"house_{axis['rahu_house']}") if axis else None
    summary = _join(
        f"Your soul planet is {ak}, pointing to a deep pull toward {p['motive']}.", grow["grow"] if grow else ""
    )
    detail = _join(
        summary,
        f"Its gift is {p['gift'].lower()}; its challenge can be {p['edge'].lower()}.",
        grow["natural"] if grow else "",
    )
    return _card(
        "motive",
        f"Soul planet: {ak}",
        summary,
        detail,
        [_sec("strengths", [p["gift"]]), _sec("watch_points", [p["edge"]])],
        ["ak.planet", "rahu.house", "ketu.house"],
        m,
    )


def season(m: Master, lib: Library) -> dict[str, Any]:
    chain = m["dasha"]["active_chain"]
    if not chain:
        return unavailable("season", "Your life season now")
    maha, antar = chain[0]["lord"], chain[1]["lord"] if len(chain) > 1 else None
    pm = lib.get("planets", maha)
    pa = lib.get("planets", antar) if antar else None
    head = f"{maha} period, {antar} sub-period" if antar else f"{maha} period"
    summary = _join(
        f"You are in a {maha} period.", pm["period"], f"Within it, {antar} adds its own note." if antar else ""
    )
    detail = _join(
        summary, pa["period"] if pa else "", "Periods describe themes to work with, not events that will happen."
    )
    return _card(
        "season",
        head,
        summary,
        detail,
        [_sec("this_season", [pm["gift"], pa["gift"] if pa else ""])],
        ["dasha.maha", "dasha.antar"],
        m,
    )


def growth(m: Master, lib: Library) -> dict[str, Any]:
    items: list[str] = []
    if m["chakras"]:
        for c in m["chakras"]:
            if c["class"] == "low_activity":
                items.append(f"Give time to {lib.get('nature', 'chakras', c['id'])['about']}")
    axis = m["purpose"]["rahu_ketu_axis"]
    grow = lib.get("axis", f"house_{axis['rahu_house']}")["grow"] if axis else ""
    ak = m["purpose"]["atmakaraka"]
    edge = lib.get("planets", ak)["edge"] if ak else ""
    if not (items or grow or edge):
        return unavailable("growth", "Growth edges")
    summary = _join(grow, f"A gentle edge to watch is {edge.lower()}." if edge else "")
    return _card(
        "growth",
        "Your growth edges",
        summary or "Small, steady steps help you grow.",
        _join(summary, "Growth edges are invitations, not faults."),
        [_sec("try_this", items or ["Try one small new habit this week"])],
        ["rahu.house", "ak.planet"],
        m,
    )


# ---------- Constellation IV: your allies ----------


def deity(m: Master, lib: Library) -> dict[str, Any]:
    d = m["ishta_devta"]
    if d is None:
        return unavailable("deity", "Your deity")
    e = lib.get("deities", d["main"].split(" ")[0])
    detail = _join(
        e["essence"],
        f"In this tradition it is found through your soul planet and its place in "
        f"your Navamsa chart, which points here through {_planet(d['deciding_planet'])}.",
        "This depends on your exact birth time." if d["time_sensitive"] else "",
        "Traditions differ; choose the form that draws your mind.",
    )
    sections = [
        _sec("qualities_to_grow", list(e["qualities"])),
        _sec("practice", [e["practice"]]),
        _sec("other_forms", [", ".join(d["others"])] if d["others"] else []),
    ]
    return _card("deity", f"Your deity: {d['main']}", e["essence"], detail, sections, ["deity.planet", "ak.planet"], m)


def _role_line(lib: Library, roles: list[str]) -> str:
    who = [lib.get("allies", "roles", r)["who"] for r in roles]
    return "Chosen through " + " and ".join(who) + "."


def colors(m: Master, lib: Library) -> dict[str, Any]:
    if m["colors"] is None:
        return unavailable("colors", "Power colours")
    sw = m["colors"]["swatches"]
    entries, ideas = [], []
    for s in sw:
        c = lib.get("allies", "colours", s["name"])
        entries.append(
            {
                "ref": s["name"],
                "title": s["name"],
                "text": _join(c["text"], _role_line(lib, s["roles"]))[:400],
                "tags": list(c["tags"]),
            }
        )
        ideas.append(c["ideas"][0])
    names = ", ".join(s["name"] for s in sw)
    detail = "These are traditional associations to use for reflection and mood, not guarantees."
    if len(sw) == 1:
        # D65: every deciding planet is the same planet, which has one traditional colour (Mars, Mercury).
        # Show it alone and say why, rather than padding with a colour the tradition does not give.
        p = _planet(sw[0]["planets"][0])
        head = f"Your colour: {names}"
        summary = f"{names}: the traditional colour linked with {p}, which guides your chart."
        detail = _join(
            f"Every planet that chooses your colours is {p}, and tradition gives {p} one colour, "
            "so it stands alone here.",
            detail,
        )
    else:
        head = f"Your colours: {names}"
        summary = f"{names}: traditional colours linked with the planets that guide your chart."
    return _card(
        "colors",
        head[:60],
        summary,
        detail,
        [_sec("how_to_use", ideas)],
        [f"colors.swatch_{i}" for i in range(1, len(sw) + 1)],
        m,
        entries,
    )


def days(m: Master, lib: Library) -> dict[str, Any]:
    if m["days"] is None:
        return unavailable("days", "Power days")
    items = m["days"]["items"]
    entries, ideas = [], []
    for d in items:
        w = lib.get("allies", "weekdays", d["weekday"])
        entries.append(
            {
                "ref": d["weekday"],
                "title": d["weekday"],
                "text": _join(w["text"], _role_line(lib, d["roles"]))[:400],
                "tags": list(w["tags"]),
            }
        )
        ideas.append(w["ideas"][0])
    names = ", ".join(d["weekday"] for d in items)
    return _card(
        "days",
        f"Supportive days: {names}"[:60],
        f"{names}: days traditionally linked with the planets that guide your chart.",
        "Use them for things that matter to you. They are supportive days, not rules.",
        [_sec("ideas_for_the_day", ideas)],
        [f"days.item_{i}" for i in range(1, len(items) + 1)],
        m,
        entries,
    )


def _tree_name(t: Mapping[str, Any]) -> str:
    return t["name"] if t["regional"] == t["name"] else f"{t['name']} ({t['regional']})"


def tree(m: Master, lib: Library) -> dict[str, Any]:
    """Your sacred tree (D93): the tree tradition links with the birth star; both when it changed."""
    tr = m.get("tree")
    if tr is None:
        return unavailable("tree", "Your sacred tree")
    t = lib.get("tree", "text")
    every = [tr, *tr["alternatives"]]
    if tr["alternatives"]:
        head = "Your sacred trees"
        summary = _join(t["both"], f"{_tree_name(tr)} for {tr['nakshatra']}, or "
                        f"{_tree_name(every[1])} for {every[1]['nakshatra']}.")  # fmt: skip
    else:
        head = f"Your sacred tree: {tr['name']}"
        summary = f"Tradition links your birth star, {tr['nakshatra']}, with {_tree_name(tr)}."
    return _card(
        "tree",
        head,
        summary,
        _join(t["intro"], summary, t["note"]),
        [
            _sec("tradition", [f"{x['name']}: {x['botanical']}" for x in every]),
            _sec("practice", list(t["practice"])[:3]),
        ],
        ["moon.nakshatra"],
        m,
    )


def _periods_line(lords: list[str]) -> str:
    """D8 (review sheet v3). Every period opens with its own planet's sub-period, so a planet often
    repeats down the levels (about one chart in three on a given day); say so in words, never
    "Venus and Venus"."""
    head = f"You are in the {lords[0]} period"
    if len(lords) == 1:
        return f"{head}."
    maha, antar = lords[0], lords[1]
    sub = f"its own {antar}" if antar == maha else f"its {antar}"
    if len(lords) == 2:
        return f"{head}, moving through {sub} sub-period."
    if lords[2] == antar:  # the pratyantar opens the sub-period: its first stretch
        return f"{head}, near the start of {sub} sub-period."
    if antar == maha:
        return f"{head}, moving through {sub} and {lords[2]} sub-periods."
    # All different, and A > B > A (the smaller period's planet is the main period's): one list
    # with two different planets reads fine.
    return f"{head}, moving through its {antar} and {lords[2]} sub-periods."


def today(m: Master, lib: Library) -> dict[str, Any]:
    """Today (D93): the certain periods, today's Moon from the birth star (tara), the day's colour.
    The colour is always known, so the card is never unavailable; missing parts say why."""
    td = m.get("today")
    if td is None:
        return unavailable("today", "Today")
    t = lib.get("today", "text")
    lords = [p["lord"] for p in td["periods"]]
    deepest = lib.get("planets", lords[-1]) if lords else None
    colour = td["colour"]
    if lords:
        period = _periods_line(lords)
        about = _join(period, t["periods_partial"] if len(lords) < len(m["dasha"]["active_chain"] or []) else "")
    else:
        period, about = "", t["no_periods"]
    tara = lib.get("today", "taras", td["tara"]["name"]) if td["tara"] else None
    head = f"Today, {td['weekday']}: {tara['label'].lower()}" if tara else f"Today, {td['weekday']}"
    summary = _join(
        period,
        tara["line"] if tara else "",
        f"The colour for {td['weekday']} is {colour['name'].lower()}, linked with {colour['planet']}.",
    )
    star = f"Today's Moon is in {td['tara']['today_star']}." if td["tara"] else t["no_tara"]
    detail = _join(t["intro"], about, star, t["note"])
    # A7: strength and edge from the deepest certain period; with none, the weekday's planet gives
    # the day's quality, and the edge (which belongs to a period) is left out.
    day_planet = lib.get("planets", colour["planet"])
    items = [
        f"Strength to lean on: {deepest['gift'].lower()}"
        if deepest
        else f"{td['weekday']}'s quality: {day_planet['gift'].lower()}",
        f"Gentle edge to watch: {deepest['edge'].lower()}" if deepest else "",
        f"Wear or keep something {colour['name'].lower()} nearby",
    ]
    return _card(
        "today",
        head[:60],
        summary[:280],
        detail,
        [_sec("today", items), _sec("reflect", [tara["reflect"] if tara else t["no_tara_reflect"]])],
        # Period chips only: a "Moon in <birth star>" chip beside today's Moon star reads as a contradiction.
        ["dasha.maha", "dasha.antar"],
        m,
    )


BUILDERS: dict[str, Callable[[Master, Library], dict[str, Any]]] = {
    "identity": identity,
    "birthstar": birthstar,
    "nameletter": nameletter,
    "today": today,
    "elements": elements,
    "doshas": doshas,
    "chakras": chakras,
    "partnership": partnership,
    "desire": desire,
    "motive": motive,
    "season": season,
    "growth": growth,
    "aims": aims,
    "deity": deity,
    "colors": colors,
    "days": days,
    "tree": tree,
}


def offered(lib: Library) -> tuple[str, ...]:
    """The modules this server serves: every card, minus new ones whose text is still a draft here."""
    return tuple(mod for mod in MODULES if mod not in GATED or lib.servable(*GATED[mod]))


def default_plan(lib: Library) -> tuple[str, ...]:
    """What a dashboard gets without asking: every served card except the opt-in ones."""
    return tuple(mod for mod in offered(lib) if mod not in OPT_IN)


def build(module: str, master: Master, lib: Library) -> dict[str, Any]:
    """Curated card for one module; raises LibraryGap if an entry is missing or unapproved."""
    try:
        return BUILDERS[module](master, lib)
    except KeyError as e:
        raise LibraryGap(str(e)) from e
