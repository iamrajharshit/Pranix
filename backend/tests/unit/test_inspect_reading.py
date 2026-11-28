# SPDX-License-Identifier: AGPL-3.0-only
"""I6: the Inspector Reading. FACTS sentences, curated composition, the checks on AI text, the meaning
cache and background re-wording, on the sample chart (8 Dec 1984, 00:20, Pune)."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from pranix.ephemeris.ruleset import load_ruleset
from pranix.insight.inspect_facts import fact_lines, facts_block
from pranix.insight.inspect_reading import (
    LIMITS,
    SECTIONS,
    InspectReadingService,
    ReadingText,
    check_reading,
    curated,
    unknown_names,
)
from pranix.insight.inspect_text import with_text
from pranix.insight.library import Library
from pranix.insight.rewording import Rewording
from pranix.insight.validators import GuardrailError
from pranix.jyotish import build_set
from pranix.llmgw.chain import Chain, Link
from pranix.llmgw.providers import Stub
from pranix.util.tokenbucket import TokenBucket

FIX = Path(__file__).parents[3] / "web" / "src" / "__fixtures__"
KNOWN = json.loads((FIX / "sample_1984.json").read_text())
UNKNOWN = json.loads((FIX / "sample_1984_unknown_time.json").read_text())
LIB = Library(allow_drafts=True)


def dressed(chart: str, master: dict = KNOWN):  # type: ignore[no-untyped-def]
    return with_text(build_set(master, chart, load_ruleset()), allow_drafts=True)  # type: ignore[arg-type]


SETS = {"d1": dressed("d1"), "d9": dressed("d9"), "unknown": dressed("d1", UNKNOWN)}
ALL = [(name, k, b) for name, s in SETS.items() for k, b in s.bundles.items()]
JUP = SETS["d1"].bundles["planet:Jupiter"]
GOOD = {
    "headline": "Wisdom that grows by sharing",
    "core": "Jupiter sits at home in Sagittarius in your fifth house, so learning, teaching and making things "
    "are where your generosity shows most naturally.",
    "lord_and_chain": "Jupiter answers to no other planet here: it is its own final dispositor.",
    "interactions": "Mercury sits with Jupiter, and Saturn looks at the fifth house, adding patience.",
    "bridge": "In the D9, Jupiter is in Libra, an enemy's sign, so steadiness takes conscious care.",
    "try_this": ["Teach one thing you love to someone this week", "Keep a notebook of questions"],
}


def chain(*stubs: Stub) -> Chain:
    return Chain([Link(s, TokenBucket(600)) for s in stubs])


def service(*stubs: Stub, **kw: Any) -> InspectReadingService:
    return InspectReadingService(LIB, chain(*stubs), allow_drafts=True, **kw)


# ---------- FACTS ----------


def test_jupiter_facts_say_what_the_engine_found() -> None:
    facts = dict(fact_lines(JUP))
    assert facts["d1.jupiter.placement"] == (
        "Jupiter is in Sagittarius, its own sign, in the fifth house. Its star is Purva Ashadha."
    )
    assert facts["d1.jupiter.houses_ruled"] == (
        "Jupiter rules the fifth house (Sagittarius, with Mercury and Jupiter) and the eighth house (Pisces, empty)."
    )
    assert facts["d1.jupiter.aspects"].endswith("Saturn looks at Jupiter's house.")
    assert facts["d1.jupiter.other_chart"] == "In the D9, Jupiter is in Libra, an enemy's sign, in the first house."
    assert facts["d1.jupiter.dispositor"] == "Jupiter is in its own sign, so it is its own final dispositor."


@pytest.mark.parametrize(("name", "key", "b"), ALL, ids=[f"{n}:{k}" for n, k, _ in ALL])
def test_every_target_has_a_sentence_per_fact_and_no_digit(name: str, key: str, b: Any) -> None:
    facts = dict(fact_lines(b))
    assert set(b.fact_ids) <= set(facts)  # every fact the Snapshot cites has a sentence
    text = " ".join(facts.values())
    assert not re.search(r"\d", re.sub(r"\bD[19]\b", "", text))  # rule 2: words, not digits
    if b.level == "sign":  # D56: no houses or D9 placements without a birth time, only the note saying so
        rest = text.replace("Not known without a birth time: houses, degrees and the D9.", "")
        assert " house" not in rest and "D9" not in rest


def test_unknown_time_facts_give_both_options() -> None:
    moon = dict(fact_lines(SETS["unknown"].bundles["planet:Moon"]))
    assert "Rohini or Mrigashira, depending on the birth time" in moon["d1.moon.placement"]
    assert moon["d1.unavailable"] == "Not known without a birth time: houses, degrees and the D9."


def test_the_payload_holds_facts_and_approved_text_only() -> None:
    stub = Stub(reply=GOOD)
    svc = service(stub)
    job = svc._job(JUP, curated(JUP, allow_drafts=True))
    payload = json.loads(job.user)
    assert set(payload) == {"focus", "level", "facts", "draft", "knowledge"}
    assert payload["focus"] == "D1 Jupiter" and set(payload["knowledge"]) == {"planets", "signs"}
    # no degree, date or number: the only digits are chart names, in the text and in fact ids ("d1.jupiter")
    assert not re.search(r"\d", re.sub(r"\b[dD][19]\b", "", job.user))
    for personal in ("1984", "Pune", "00:20", "deg", "longitude", "profile"):
        assert personal not in job.user


# ---------- curated ----------


@pytest.mark.parametrize(("name", "key", "b"), ALL, ids=[f"{n}:{k}" for n, k, _ in ALL])
def test_every_curated_reading_passes_the_checks_and_names_only_facts(name: str, key: str, b: Any) -> None:
    r = curated(b, allow_drafts=True)
    check_reading(r)
    for f in ("headline", *SECTIONS):
        assert len(getattr(r, f) or "") <= LIMITS[f]
    prose = " ".join(filter(None, [r.headline, r.core, r.lord_and_chain, r.interactions, r.bridge]))
    assert unknown_names(prose, json.dumps([dict(fact_lines(b)), r.model_dump()])) == []


def test_curated_jupiter_and_house_seven() -> None:
    r = curated(JUP)
    assert r.headline == "Jupiter in your fifth house, in Sagittarius, its own sign."
    assert r.core.startswith("Jupiter in the fifth house brings wisdom") and "Own sign:" in r.core
    assert r.lord_and_chain and r.lord_and_chain.startswith("Final dispositor")
    assert r.bridge and "D9" in r.bridge and r.try_this == []
    seven = curated(SETS["d1"].bundles["house:7"])
    assert seven.headline == "House seven is Aquarius." and seven.core.startswith("The seventh house is partnership")
    assert seven.lord_and_chain and seven.lord_and_chain.startswith("With the lord of the seventh house in the third")


def test_with_no_ai_configured_the_reading_is_curated() -> None:
    out = InspectReadingService(LIB, Chain([])).reading(JUP)
    assert out.badge == "curated" and out.prompt_version is None and out.fact_ids == JUP.fact_ids


# ---------- AI answers ----------


def test_a_good_answer_is_used_and_cached_by_meaning() -> None:
    stub = Stub(reply=GOOD)
    svc = service(stub)
    first = svc.reading(JUP)
    assert first.badge == "ai" and first.prompt_version == "inspect@1" and first.headline == GOOD["headline"]
    assert first.try_this == GOOD["try_this"] and first.target.ref == "Jupiter"
    again = service(stub, cache=svc.cache).reading(SETS["d1"].bundles["planet:Jupiter"])  # another reader
    assert again.headline == first.headline and stub.calls == 1  # one call serves every chart with these facts
    svc.reading(SETS["d1"].bundles["planet:Saturn"])
    assert stub.calls == 2  # a different meaning is a different key


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"headline": "Your fifth house in 3 ways"}, "a digit"),
        ({"core": "This placement is a curse that brings disaster."}, "fear words"),
        ({"interactions": "The Moon softens everything here."}, "a planet the facts never mention"),
        ({"core": "Jupiter also shines through your tenth house career."}, "a house the facts never mention"),
        ({"bridge": "In Scorpio it turns inward."}, "a sign the facts never mention"),
        ({"core": ""}, "an empty core"),
        ({"try_this": ["Wear yellow on Thursdays, it is lucky"]}, "luck"),
    ],
)
def test_a_bad_answer_falls_back_to_curated(change: dict[str, Any], why: str) -> None:
    out = service(Stub(reply={**GOOD, **change})).reading(JUP)
    assert out.badge == "curated", why
    assert out.headline == curated(JUP, allow_drafts=True).headline


def test_the_next_provider_is_tried_after_a_refused_answer() -> None:
    bad, good = Stub(reply={**GOOD, "core": "The Moon is everything here."}), Stub(reply=GOOD)
    out = service(bad, good).reading(JUP)
    assert out.badge == "ai" and bad.calls == 1 and good.calls == 1


def test_unknown_names_reads_house_lists_and_charts() -> None:
    given = "the fifth house, the ninth house and the first house, in the D1"
    assert unknown_names("Your fifth and ninth houses glow.", given) == []
    assert unknown_names("Your fifth, ninth and tenth houses glow.", given) == ["tenth house"]
    assert unknown_names("House twelve is quiet.", given) == ["house twelve"]
    assert unknown_names("In the D9 it changes.", given) == ["D9"]
    assert unknown_names("Your first step matters.", given) == []  # an ordinal that isn't a house


def test_reading_text_keeps_three_ideas_and_treats_blank_as_none() -> None:
    r = ReadingText.model_validate({**GOOD, "bridge": "  ", "try_this": ["One", "Two", "Three", "Four"]})
    assert r.bridge is None and r.try_this == ["One", "Two", "Three"]
    with pytest.raises(GuardrailError):
        check_reading(r.model_copy(update={"headline": "Born on the 8th"}))


# ---------- background re-wording (D77), shared with the cards ----------


def test_a_curated_serve_is_reworded_later_on_the_shared_worker() -> None:
    bg = Stub(reply=GOOD)
    shared = Rewording(run=lambda job: None, store=lambda job, out: svc.cache.put(job.key, out, 60),
                       is_cached=lambda key: svc.cache.get(key) is not None, gap_s=0.0, autostart=False)  # fmt: skip
    svc = service(Stub(error="rate_limited"), rewording=shared, background=chain(bg))
    assert svc.reading(JUP).badge == "curated" and shared.stats.pending == 1
    assert shared.run_pending() == 1 and bg.calls == 1  # the job's own run, not the card runner
    assert svc.reading(JUP).badge == "ai"


def test_sign_level_reading_works_without_a_birth_time() -> None:
    moon = SETS["unknown"].bundles["planet:Moon"]
    out = service(Stub(error="down")).reading(moon)
    assert out.badge == "curated" and out.level == "sign" and out.headline == "Moon in Taurus, where it is exalted."
    assert facts_block(moon)["focus"] == "D1 Moon"


def test_a_reading_that_misplaces_a_planet_falls_back_to_curated() -> None:
    from pranix.insight.placements import truth_of

    bad = {**GOOD, "interactions": "Mercury sits with Jupiter, and Saturn is in the fifth house too."}
    assert service(Stub(reply=bad)).reading(JUP, truth_of(KNOWN)).badge == "curated"
    assert service(Stub(reply=GOOD)).reading(JUP, truth_of(KNOWN)).badge == "ai"
