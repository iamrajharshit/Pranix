# SPDX-License-Identifier: AGPL-3.0-only
"""One VEDA turn, as a sequence of events (AI routing design §4.2; plan §16.2).

Events: `meta` (mode, provider, focus, added targets; never text), `token` (checked text), `support`
(the crisis card), `cites` (fact ids), `error`, `done`. Modes:
  support    crisis wording: the support card, no AI, no astrology (FR-CHAT-04)
  redirect   a prediction, advice, transit or identity question: a fixed kind reply, no AI
  ai         a provider answered; every sentence passed the guard or was replaced
  prepared   no provider could answer: the focus facts in plain sentences (FR-CHAT-06)

Typed text only ever goes to providers that accept it (Groq, the local model): the gateway refuses
any other (D32, D82). Nothing typed is cached, stored or logged.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from collections.abc import Iterator
from functools import cache
from importlib import resources
from typing import Any

import structlog

from ..insight.library import Library
from ..insight.placements import Truth
from ..jyotish.bundle import InspectionSet
from ..llmgw.chain import Chain
from ..llmgw.providers import ProviderError
from ..llmgw.tasks import TASKS
from ..store.cache import CacheStore, MemoryCacheStore
from . import copy
from .context import Turn, build
from .guard import Guard
from .mask import mask
from .questions import find
from .router import Key, route
from .screen import screen

log = structlog.get_logger()
TASK = TASKS["veda_chat"]
Event = tuple[str, dict[str, Any]]


ANSWER = TASKS["veda_answer"]
ANSWER_TTL = 30 * 86_400


@cache
def answer_prompt() -> str:
    return resources.files("pranix.prompts").joinpath(f"{ANSWER.prompt_id}.md").read_text(encoding="utf-8")


def _pieces(text: str) -> Iterator[str]:
    """A cached answer goes out a sentence at a time, like a live one."""
    for para_i, para in enumerate(text.split("\n\n")):
        sentences = re.split(r"(?<=[.!?])\s+", para.strip())
        for i, sentence in enumerate(sentences):
            lead = "\n\n" if para_i and i == 0 else ""
            yield lead + sentence + ("" if i == len(sentences) - 1 else " ")


@cache
def system_prompt() -> str:
    return resources.files("pranix.prompts").joinpath(f"{TASK.prompt_id}.md").read_text(encoding="utf-8")


class ChatService:
    def __init__(
        self,
        chain: Chain,
        lib: Library,
        answers: Chain | None = None,
        cache: CacheStore | None = None,
        allow_drafts: bool = False,
    ) -> None:
        """`chain`: typed chat (Groq, local; never Gemini free). `answers`: suggested questions (V2, T4):
        the server writes those from chart facts, nobody typed them, so they may use the reading chain."""
        self.chain, self.lib = chain, lib
        self.answers = answers if answers is not None else Chain([])
        self.cache: CacheStore = cache if cache is not None else MemoryCacheStore()
        self.allow = allow_drafts

    def answer(
        self,
        sets: dict[str, InspectionSet],
        focus: Key,
        qid: str,
        stop: threading.Event,
        truth: Truth | None = None,
        debug: bool = False,
    ) -> Iterator[Event]:
        """A tapped suggested question (V2, T4). The question comes from the chart, not the browser; the
        answer is checked like any chat sentence (a single failing sentence rejects it here, so a cached
        answer is clean), then cached by meaning: every chart with the same focus facts gets it at once."""
        started = time.perf_counter()
        bundle = sets[focus[0]].bundles[focus[1]]
        q = find(bundle, qid, allow_drafts=self.allow)
        if q is None:
            yield "error", {"code": "UNKNOWN_QUESTION", "message": "That question isn't available here."}
            return
        ctx = build(sets, focus, [], self.lib, [], q.text, whole_chart=False)
        meta: dict[str, Any] = {"focus": ctx.focus_label, "added": [], "question": q.text}
        key = hashlib.sha256(json.dumps([ANSWER.id, ANSWER.prompt_id, "en", qid, ctx.user]).encode()).hexdigest()
        hit = self.cache.get(key)
        provider, raw, dropped = "cache", "", []
        if hit is None and self.answers.configured:
            out: dict[str, Any] = {}

            def accept(text: str) -> bool:
                try:
                    answer = str(json.loads(text)["answer"]).strip()
                except (ValueError, KeyError, TypeError):
                    return False
                g = Guard(ctx.given, truth, keep=True)
                checked = "".join([*g.feed(answer + " "), *g.flush()]).strip()
                dropped.extend(g.dropped or [])
                if g.replaced or g.full or not checked:
                    log.info("chat.answer_rejected", qid=qid, rules=g.rules, full=g.full)
                    return False
                out["text"] = checked
                return True

            result = self.answers.generate(answer_prompt(), ctx.user, module="veda_answer", accept=accept, task=ANSWER)
            if result is not None:
                hit, provider, raw = out, f"{result.provider} ({result.model})", result.text
                self.cache.put(key, hit, ANSWER_TTL)
        if hit is None:
            yield from self._prepared(ctx, meta, debug, q.text)
            log.info("chat.turn", mode="prepared", question=qid)
            return
        yield "meta", {"mode": "ai", "provider": provider if provider != "cache" else "cache", **meta}
        for paragraph_or_sentence in _pieces(str(hit["text"])):
            if stop.is_set():
                break
            yield "token", {"text": paragraph_or_sentence}
        log.info("chat.turn", mode="ai", question=qid, cache="hit" if provider == "cache" else "miss",
                 ms=round((time.perf_counter() - started) * 1000))  # fmt: skip
        if debug:
            yield "debug", {"screen": None, "masked": q.text, "added": [], "prompt_id": ANSWER.prompt_id,
                            "prompt": ctx.user, "provider": provider, "raw": raw, "dropped": dropped,
                            "note": "Suggested question: cached by meaning, so a cache hit calls no AI."}  # fmt: skip
        yield "cites", {"fact_ids": ctx.fact_ids}
        yield "done", {"replaced": 0, "stopped": stop.is_set()}

    def turn(
        self,
        sets: dict[str, InspectionSet],
        focus: Key | None,
        message: str,
        history: list[Turn],
        stop: threading.Event,
        truth: Truth | None = None,
        debug: bool = False,
    ) -> Iterator[Event]:
        """`debug` (D88, development only): add a `debug` event before `done` with what this turn sent
        and received. It goes to the browser that asked and nowhere else: never logged or stored."""
        started = time.perf_counter()
        kind = screen(message)
        masked = mask(message)
        if kind == "crisis":
            log.info("chat.turn", mode="support")
            yield "meta", {"mode": "support"}
            yield "support", copy.SUPPORT
            if debug:
                yield "debug", {"screen": kind, "masked": masked, "note": "Support card shown; no AI was called."}
            yield "done", {"replaced": 0}
            return
        if kind is not None:
            log.info("chat.turn", mode="redirect", kind=kind)
            yield "meta", {"mode": "redirect"}
            yield "token", {"text": copy.REDIRECT[kind]}
            if debug:
                yield "debug", {"screen": kind, "masked": masked, "note": "Fixed reply; no AI was called."}
            yield "done", {"replaced": 0}
            return

        added = route(message, focus, sets, known_time=sets["d1"].level == "house")
        ctx = build(sets, focus, added, self.lib, history, masked)
        meta = {"focus": ctx.focus_label, "added": ctx.added}
        stream = (
            self.chain.stream(system_prompt(), ctx.user, task=TASK, module="chat") if self.chain.configured else None
        )
        if stream is None:
            yield from self._prepared(ctx, meta, debug, masked)
            log.info("chat.turn", mode="prepared", added=len(added))
            return

        yield "meta", {"mode": "ai", "provider": stream.provider, **meta}
        guard = Guard(ctx.given, truth, keep=debug)
        raw: list[str] = []
        first_ms = None
        outcome = "done"
        try:
            for piece in stream.pieces:
                if stop.is_set():
                    outcome = "stopped"
                    break
                if debug:
                    raw.append(piece)
                for sentence in guard.feed(piece):
                    first_ms = first_ms or round((time.perf_counter() - started) * 1000)
                    yield "token", {"text": sentence}
                if guard.full:
                    break
            else:
                for sentence in guard.flush():
                    yield "token", {"text": sentence}
        except ProviderError as e:
            outcome = f"error:{e.kind}"
        finally:
            close = getattr(stream.pieces, "close", None)
            if close is not None:
                close()  # stops the provider's HTTP stream when the person pressed Stop or left
        log.info("chat.turn", mode="ai", provider=stream.provider, depth=stream.depth, outcome=outcome,
                 added=len(added), replaced=guard.replaced, first_token_ms=first_ms,
                 ms=round((time.perf_counter() - started) * 1000))  # fmt: skip
        if debug:
            yield (
                "debug",
                {
                    "screen": None,
                    "masked": masked,
                    "added": ctx.added,
                    "prompt_id": TASK.prompt_id,
                    "prompt": ctx.user,
                    "provider": f"{stream.provider} ({stream.model})",
                    "raw": "".join(raw),
                    "dropped": guard.dropped or [],
                    "first_token_ms": first_ms,
                    "ms": round((time.perf_counter() - started) * 1000),
                },
            )
        if outcome.startswith("error"):
            yield "error", {"code": "STREAM_FAILED", "message": "The answer stopped part way. Try again."}
            return
        yield "cites", {"fact_ids": ctx.fact_ids}
        yield "done", {"replaced": guard.replaced, "stopped": outcome == "stopped"}

    def _prepared(self, ctx: Any, meta: dict[str, Any], debug: bool = False, masked: str = "") -> Iterator[Event]:
        """No provider answered: the facts themselves, plainly (FR-CHAT-06). Honest, never invented."""
        yield "meta", {"mode": "prepared", **meta}
        ids = ctx.fact_ids[:3] or [i for i in ctx.sentences if i.endswith((".occupants", "sun.placement",
                                                                         "moon.placement"))][:3]  # fmt: skip
        yield "token", {"text": copy.PREPARED_INTRO + "\n\n"}
        for i in ids:
            yield "token", {"text": ctx.sentences[i] + " "}
        yield "token", {"text": "\n\n" + copy.PREPARED_OUTRO}
        yield "cites", {"fact_ids": ids}
        if debug:
            note = "No AI provider could answer, so these are the facts themselves."
            yield "debug", {"screen": None, "masked": masked, "added": meta["added"], "prompt": ctx.user, "note": note}
        yield "done", {"replaced": 0}
