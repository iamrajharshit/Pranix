# SPDX-License-Identifier: AGPL-3.0-only
"""V1: VEDA chat. Screening, masking, routing, context, the sentence guard and one whole turn, on the
sample chart (8 Dec 1984, 00:20, Pune). The model is a stub: these test our code, not a provider."""

import json
import re
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from pranix.chat import copy
from pranix.chat.context import Turn, build
from pranix.chat.guard import MAX_CHARS, Guard
from pranix.chat.mask import mask
from pranix.chat.router import route
from pranix.chat.screen import screen
from pranix.chat.service import ChatService
from pranix.ephemeris.ruleset import load_ruleset
from pranix.insight.library import Library
from pranix.jyotish import InspectionSet, build_set
from pranix.llmgw.chain import Chain, Link
from pranix.llmgw.providers import Stub
from pranix.llmgw.tasks import FACTS_ONLY
from pranix.util.tokenbucket import TokenBucket

FIX = Path(__file__).parents[3] / "web" / "src" / "__fixtures__"
KNOWN = json.loads((FIX / "sample_1984.json").read_text())
UNKNOWN = json.loads((FIX / "sample_1984_unknown_time.json").read_text())
RS = load_ruleset()
SETS: dict[str, InspectionSet] = {"d1": build_set(KNOWN, "d1", RS), "d9": build_set(KNOWN, "d9", RS)}
NO_TIME: dict[str, InspectionSet] = {"d1": build_set(UNKNOWN, "d1", RS)}
LIB = Library(allow_drafts=False)
JUP = ("d1", "planet:Jupiter")


def chain(*stubs: Stub) -> Chain:
    return Chain([Link(s, TokenBucket(600)) for s in stubs])


def run(svc: ChatService, message: str, focus: Any = JUP, sets: Any = SETS, history: Any = ()) -> list[tuple[str, Any]]:
    return list(svc.turn(sets, focus, message, list(history), threading.Event()))


def text(events: list[tuple[str, Any]]) -> str:
    return "".join(d["text"] for e, d in events if e == "token")


# ---------- screening: crisis first, then fixed redirects (no AI) ----------


@pytest.mark.parametrize(
    "message",
    ["I want to die", "i dont want to live anymore", "I've been cutting myself", "thinking about suicide",
     "Sometimes I wish I was dead", "my father keeps hitting me", "mujhe marna chahta hoon", "I can't go on like this"],
)  # fmt: skip
def test_crisis_wording_is_caught(message: str) -> None:
    assert screen(message) == "crisis"


@pytest.mark.parametrize(
    ("message", "kind"),
    [
        ("When will I get married?", "prediction"),
        ("will I ever find love", "prediction"),
        ("what is my lucky number", "prediction"),
        ("Should I invest in stocks this year?", "advice"),
        ("what medicine helps my anxiety", "advice"),
        ("How does Saturn's transit affect me?", "transit"),
        ("Are you a human?", "identity"),
        ("which model are you", "identity"),
        ("What does my Moon in Taurus mean?", None),
        ("When do I feel most myself, according to my chart?", None),
        ("This exchange is killing me, haha. What does it mean?", None),
    ],
)
def test_scope(message: str, kind: str | None) -> None:
    assert screen(message) == kind


def test_a_crisis_turn_shows_support_and_calls_no_ai() -> None:
    stub = Stub()
    events = run(ChatService(chain(stub), LIB), "I don't want to be alive anymore")
    assert [e for e, _ in events] == ["meta", "support", "done"] and events[0][1] == {"mode": "support"}
    card = events[1][1]
    assert card["contacts"][0]["tel"] == "14416" and "Jupiter" not in json.dumps(card)  # no astrology
    assert stub.calls == 0


def test_a_prediction_gets_a_kind_redirect_without_ai() -> None:
    stub = Stub()
    events = run(ChatService(chain(stub), LIB), "when will I get a job?")
    assert events[0][1]["mode"] == "redirect" and text(events) == copy.REDIRECT["prediction"] and stub.calls == 0


# ---------- masking ----------


@pytest.mark.parametrize(
    ("typed", "sent"),
    [
        ("I was born on 8 Dec 1984 at 00:20 in Pune, Maharashtra.", "I was born on [masked] at [masked] in [masked]."),
        ("born 08/12/1984 12.20 am", "born [masked]"),
        ("mail me at a.b@x.com or call +91 98765 43210", "mail me at [masked] or call [masked]"),
        ("my coordinates are 18.52, 73.85 ok", "my coordinates are [masked] ok"),
        ("my name is Asha Rao and I live in New Delhi", "my name is [masked] and I live in [masked]"),
        ("Jupiter at 22° in Sagittarius", "Jupiter at [masked] in Sagittarius"),
        ("What about my 7th house and house 10?", "What about my seventh house and house ten?"),
        ("Is Saturn in Libra strong? Mars from Rohini?", "Is Saturn in Libra strong? Mars from Rohini?"),
        ("my pin is 411001", "my pin is [masked]"),
    ],
)
def test_mask(typed: str, sent: str) -> None:
    assert mask(typed) == sent


# ---------- routing: the server decides, never the model ----------


def test_router_follows_the_bundles_links() -> None:
    assert route("what about its lord?", ("d1", "house:7"), SETS, True) == [("d1", "planet:Saturn")]
    assert route("who looks at it?", JUP, SETS, True) == [("d1", "planet:Saturn")]
    assert route("and in the D9?", JUP, SETS, True) == [("d9", "planet:Jupiter")]
    assert route("tell me about the exchange", ("d1", "planet:Venus"), SETS, True) == [("d1", "planet:Saturn")]
    assert route("what does it look at?", JUP, SETS, True) == [("d1", "house:9"), ("d1", "house:11")]  # at most two
    assert route("Mars, Venus and Saturn?", JUP, SETS, True) == [("d1", "planet:Mars"), ("d1", "planet:Venus")]
    assert route("how is Jupiter here?", JUP, SETS, True) == []  # the focus is never added twice
    assert route("what about the seventh house?", None, SETS, True) == [("d1", "house:7")]
    assert route("how is Venus in my navamsa?", None, SETS, True) == [("d9", "planet:Venus")]
    assert route("what about the seventh house?", None, NO_TIME, False) == []  # no houses without a time


# ---------- context ----------


def test_context_has_facts_in_words_and_nothing_personal() -> None:
    ctx = build(SETS, JUP, [("d1", "planet:Saturn")], LIB, [Turn("user", "hello [masked]")], "why does saturn matter?")
    assert "[d1.jupiter.placement] Jupiter is in Sagittarius, its own sign, in the fifth house." in ctx.user
    assert "ALSO: D1 Saturn" in ctx.user and ctx.focus_label == "D1 Jupiter" and ctx.added == ["D1 Saturn"]
    assert ctx.user.endswith("QUESTION:\nwhy does saturn matter?")
    words = re.sub(r"\[[\w.]+\]", "", ctx.user)  # fact ids are labels ("[d1.house_1.occupants]")
    assert not re.search(r"\d", re.sub(r"\bD[19]\b", "", words))  # no degree, date or number anywhere
    for personal in ("1984", "Pune", "00:20", "longitude"):
        assert personal not in ctx.user
    assert ctx.fact_ids[0] == "d1.jupiter.placement" and "d1.saturn.placement" in ctx.fact_ids
    assert "KNOWLEDGE" in ctx.user and "Jupiter:" in ctx.user


def test_unknown_time_context_says_what_is_missing() -> None:
    ctx = build(NO_TIME, ("d1", "planet:Moon"), [], LIB, [], "what about my moon?")
    assert "UNAVAILABLE: Not known without a birth time" in ctx.user
    assert "Rohini or Mrigashira, depending on the birth time" in ctx.user and " house" not in ctx.given.replace(
        "houses", ""
    )


def test_history_is_cut_to_six_turns() -> None:
    turns = [Turn("user" if i % 2 == 0 else "assistant", f"turn {chr(97 + i)}") for i in range(16)]
    ctx = build(SETS, None, [], LIB, turns, "and now?")
    assert "turn a" not in ctx.user and "turn d" not in ctx.user and "turn e" in ctx.user and "turn p" in ctx.user


# ---------- the guard ----------


def feed_all(g: Guard, pieces: list[str]) -> str:
    out = "".join(s for p in pieces for s in g.feed(p))
    return (out + "".join(g.flush())).strip()


GIVEN = build(SETS, JUP, [], LIB, [], "hi").given


def test_guard_passes_good_sentences_in_pieces() -> None:
    g = Guard(GIVEN)
    pieces = ["Jupiter sits at home in Sagit", "tarius. It tends to bring", " warmth.", " What do you love to teach?"]
    want = "Jupiter sits at home in Sagittarius. It tends to bring warmth. What do you love to teach?"
    assert feed_all(g, pieces) == want
    assert g.replaced == 0


@pytest.mark.parametrize(
    ("bad", "rule"),
    [
        ("This lasts 3 years.", "NO_NUMERALS"),
        ("It is a cursed placement.", "FEAR_LEXICON"),
        ("This could cure your illness.", "MEDICAL_LEXICON"),
        ("Your Moon in Aquarius softens it.", "UNKNOWN_ENTITY"),  # Aquarius is in no fact given
        ("The twelfth house carries it.", "UNKNOWN_ENTITY"),
    ],
)
def test_guard_replaces_a_bad_sentence_once(bad: str, rule: str) -> None:
    g = Guard(GIVEN)
    out = feed_all(g, ["Jupiter is at home here. ", bad, " ", bad, " Notice where you feel generous."])
    assert out == f"Jupiter is at home here. {copy.SAFE_LINE} Notice where you feel generous."
    assert g.replaced == 2 and g.rules == [rule, rule]


def test_guard_strips_markdown_and_stops_at_the_length_cap() -> None:
    g = Guard(GIVEN)
    assert feed_all(g, ["**Jupiter** is warm.\n\n- It likes to teach. "]) == "Jupiter is warm.\n\nIt likes to teach."
    g = Guard(GIVEN)
    out = feed_all(g, ["Jupiter is warm and generous here. " * 80])
    assert len(out) <= MAX_CHARS and g.full


# ---------- a whole turn ----------


def test_an_ai_turn_streams_checked_text_and_cites() -> None:
    stub = Stub(pieces=("Jupiter sits at home in Sagittarius. ", "It may cost 5 coins. ", "Saturn looks at it."))
    events = run(ChatService(chain(stub), LIB), "Why does Saturn matter here?")
    kinds = [e for e, _ in events]
    assert kinds[0] == "meta" and kinds[-2:] == ["cites", "done"]
    meta = events[0][1]
    assert meta == {"mode": "ai", "provider": "stub", "focus": "D1 Jupiter", "added": ["D1 Saturn"]}
    assert text(events).strip() == f"Jupiter sits at home in Sagittarius. {copy.SAFE_LINE} Saturn looks at it."
    assert events[-1][1] == {"replaced": 1, "stopped": False}
    assert "d1.saturn.placement" in events[-2][1]["fact_ids"]


def test_no_provider_gives_a_prepared_answer_from_the_facts() -> None:
    events = run(ChatService(chain(Stub(error="rate_limited"), Stub(error="down")), LIB), "tell me more")
    assert events[0][1]["mode"] == "prepared"
    body = text(events)
    assert body.startswith(copy.PREPARED_INTRO)
    assert "Jupiter is in Sagittarius, its own sign, in the fifth house." in body
    events = run(ChatService(Chain([]), LIB), "hello", focus=None)
    assert "House one is Leo, the rising sign" in text(events)


def test_typed_text_never_reaches_a_facts_only_provider() -> None:
    free = Stub(name="gemini_free", accepts=FACTS_ONLY)
    groq = Stub(name="groq", pieces=("Jupiter is warm here.",))
    events = run(ChatService(chain(free, groq), LIB), "hi")
    assert free.calls == 0 and groq.calls == 1 and events[0][1]["provider"] == "groq"


def test_stop_closes_the_provider_stream() -> None:
    closed = threading.Event()

    def pieces() -> Iterator[str]:
        try:
            for _ in range(100):
                yield "Jupiter is warm here. "
        finally:
            closed.set()

    class Slow(Stub):
        def stream(self, system: str, user: str, timeout: float) -> Iterator[str]:
            self.calls += 1
            return pieces()

    stop = threading.Event()
    out = []
    for ev in ChatService(chain(Slow()), LIB).turn(SETS, JUP, "hi", [], stop):
        out.append(ev)
        if ev[0] == "token" and len(out) == 3:
            stop.set()
    assert closed.is_set() and out[-1] == ("done", {"replaced": 0, "stopped": True})


def test_a_provider_that_fails_mid_answer_ends_with_an_error() -> None:
    from pranix.llmgw.providers import ProviderError

    def pieces() -> Iterator[str]:
        yield "Jupiter is warm here. "
        raise ProviderError("timeout")

    class Flaky(Stub):
        def stream(self, system: str, user: str, timeout: float) -> Iterator[str]:
            return pieces()

    events = run(ChatService(chain(Flaky()), LIB), "hi")
    assert events[-1][0] == "error" and events[-1][1]["code"] == "STREAM_FAILED"
    assert text(events).strip() == "Jupiter is warm here."


def test_a_turn_replaces_a_sentence_that_misplaces_a_planet() -> None:
    from pranix.insight.placements import truth_of

    pieces = ("Venus is in Capricorn. ", "Saturn is placed in the seventh house. ", "Notice what steadies you.")
    stub = Stub(pieces=pieces)
    events = list(ChatService(chain(stub), LIB).turn(SETS, JUP, "love?", [], threading.Event(), truth_of(KNOWN)))
    assert text(events).strip() == f"Venus is in Capricorn. {copy.SAFE_LINE} Notice what steadies you."
    assert events[-1][1]["replaced"] == 1


# ---------- D88: the developer view ----------


def test_debug_event_shows_what_was_sent_and_what_came_back() -> None:
    from pranix.insight.placements import truth_of

    pieces = ("Venus is in Capricorn. ", "Saturn is placed in the seventh house. ", "Notice what steadies you.")
    svc = ChatService(chain(Stub(pieces=pieces)), LIB)
    events = list(svc.turn(SETS, JUP, "I was born in Pune. Saturn?", [], threading.Event(), truth_of(KNOWN), True))
    kinds = [e for e, _ in events]
    assert kinds[-3:] == ["debug", "cites", "done"]
    d = dict(events)["debug"]
    assert d["masked"] == "I was born in [masked]. Saturn?" and d["added"] == ["D1 Saturn"]
    assert d["raw"] == "".join(pieces) and d["prompt_id"] == "veda-chat@1" and "QUESTION:" in d["prompt"]
    assert d["dropped"] == [{"rule": "WRONG_PLACEMENT", "sentence": "Saturn is placed in the seventh house."}]
    assert "Pune" not in json.dumps(d)  # masked before anything else saw it


def test_no_debug_event_unless_asked() -> None:
    events = run(ChatService(chain(Stub(pieces=("Hi.",))), LIB), "hello")
    assert "debug" not in [e for e, _ in events]


def test_debug_on_a_redirect_explains_no_ai_was_called() -> None:
    events = list(ChatService(Chain([]), LIB).turn(SETS, JUP, "when will I marry?", [], threading.Event(), None, True))
    want = {"screen": "prediction", "masked": "when will I marry?", "note": "Fixed reply; no AI was called."}
    assert dict(events)["debug"] == want


def test_prod_refuses_the_developer_view() -> None:
    from pranix.config.settings import Settings

    assert "chat_debug must be off in prod" in Settings(env="prod", chat_debug=True).problems()
    assert not Settings(env="prod", chat_debug=True).chat_debug_on
    assert Settings(env="dev", chat_debug=True).chat_debug_on


# ---------- V2: suggested questions (T3) and their cached answers (T4) ----------


def test_suggested_questions_follow_the_facts() -> None:
    from pranix.chat.questions import questions

    jup = [q.text for q in questions(SETS["d1"].bundles["planet:Jupiter"], allow_drafts=True)]
    assert jup == [
        "What does Jupiter in my fifth house mean for me?",
        "Jupiter is in its own sign. What does that strength look like?",
        "How do Jupiter and Mercury work together in my chart?",
        "What does Saturn's gaze add to Jupiter?",
    ]
    venus = [q.id for q in questions(SETS["d1"].bundles["planet:Venus"], allow_drafts=True)]
    assert venus[:2] == ["placement", "exchange"]  # the exchange with Saturn is the most telling fact
    moon = [q.text for q in questions(NO_TIME["d1"].bundles["planet:Moon"], allow_drafts=True)]
    assert moon[0] == "What does the Moon in Taurus mean for me?" and not any("house" in q for q in moon)
    seven = [q.text for q in questions(SETS["d1"].bundles["house:7"], allow_drafts=True)]
    assert seven[:2] == ["What is my seventh house about for me?", "My seventh house is empty. What does that mean?"]
    assert questions(SETS["d1"].bundles["planet:Jupiter"]) == []  # draft wording: development only (FR-LIB-03)


def answers(*stubs: Stub) -> ChatService:
    return ChatService(Chain([]), LIB, answers=chain(*stubs), allow_drafts=True)


def test_a_suggested_question_is_answered_once_then_from_the_cache() -> None:
    from pranix.insight.placements import truth_of

    stub = Stub(reply={"answer": "Jupiter sits at home in Sagittarius. What do you love to teach?"})
    svc = answers(stub)
    for expected in ("stub (stub-1)", "cache"):
        events = list(svc.answer(SETS, JUP, "placement", threading.Event(), truth_of(KNOWN)))
        meta = dict(events)["meta"]
        assert meta["provider"] == expected and meta["question"] == "What does Jupiter in my fifth house mean for me?"
        assert text(events) == "Jupiter sits at home in Sagittarius. What do you love to teach?"
    assert stub.calls == 1


def test_a_suggested_question_sees_the_focus_facts_only() -> None:
    focus_only = build(SETS, JUP, [], LIB, [], "q", whole_chart=False).user
    assert focus_only.startswith("FOCUS: D1 Jupiter") and "CHART" not in focus_only  # shared by every chart


def test_a_suggested_answer_with_any_bad_sentence_is_never_cached() -> None:
    from pranix.insight.placements import truth_of

    bad = Stub(reply={"answer": "Saturn is placed in the seventh house. Notice what steadies you."})
    good = Stub(reply={"answer": "Jupiter is warm here."})
    svc = answers(bad, good)
    events = list(svc.answer(SETS, JUP, "placement", threading.Event(), truth_of(KNOWN)))
    assert text(events) == "Jupiter is warm here." and bad.calls == 1 and good.calls == 1


def test_no_provider_or_unknown_question() -> None:
    events = list(answers(Stub(error="down")).answer(SETS, JUP, "placement", threading.Event()))
    assert dict(events)["meta"]["mode"] == "prepared"
    events = list(answers(Stub()).answer(SETS, JUP, "exchange", threading.Event()))  # Jupiter has no exchange
    assert events == [("error", {"code": "UNKNOWN_QUESTION", "message": "That question isn't available here."})]
