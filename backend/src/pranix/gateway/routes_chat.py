# SPDX-License-Identifier: AGPL-3.0-only
"""POST /v1/chat: VEDA (V1, plan §6.2, AI routing design §4). Server-sent events.

Checked before the stream starts (plain problem+json answers): the feature flag (404), the anti-forgery
header (the Csrf middleware, 403), the hourly limit (429), the request's shape (422), the chart (410) and
the focus (422 INVALID_TARGET or BIRTH_TIME_REQUIRED). Then the turn runs on the chat pool, and the
event loop only relays its events, so a slow provider never holds one of the server's request threads.
When the person presses Stop or leaves, the stream to the provider is closed.

Never logged: the message, the history, the answer, the focus together with anything about the person.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator, Iterator
from typing import Any, Literal

import structlog
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..chat.context import Turn
from ..chat.mask import mask
from ..chat.router import Key
from ..chat.service import Event
from ..ephemeris.ruleset import load_ruleset
from ..insight.placements import truth_of
from ..jyotish import InspectionSet, build_set
from .problems import ProblemError
from .ratelimit import enforce
from .routes_charts import _chart
from .routes_insights import _event
from .routes_inspect import PLANETS

router = APIRouter(tags=["chat"])
log = structlog.get_logger()


class ChatTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chart: Literal["d1", "d9"]
    kind: Literal["planet", "house"]
    ref: str = Field(max_length=8)


class ChatFocus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: ChatTarget | None = None


class ChatTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=1200)  # VEDA's answers are capped by the guard


class ChatRequest(BaseModel):
    """What the browser sends (AI routing design §4.1): nothing it could get wrong."""

    model_config = ConfigDict(extra="forbid")
    chart_ref: str = Field(max_length=64)
    focus: ChatFocus | None = None
    message: str = Field(default="", max_length=500)  # FR-CHAT-05; may be empty with a question_id
    question_id: str | None = Field(default=None, max_length=32, pattern=r"^[a-z_]+$")  # V2 suggested question
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)  # six turns (FR-LLM-13)
    debug: bool = False  # D88: honoured only when PRANIX_CHAT_DEBUG is on outside prod; ignored otherwise

    @field_validator("message")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @model_validator(mode="after")
    def _something_to_answer(self) -> ChatRequest:
        if not self.message and self.question_id is None:
            raise ValueError("The message is empty.")
        if self.question_id is not None and (self.focus is None or self.focus.target is None):
            raise ValueError("A suggested question needs a focus.")
        return self

    @field_validator("history")
    @classmethod
    def _turns(cls, v: list[ChatTurn]) -> list[ChatTurn]:
        if any(t.role == "user" and len(t.text) > 500 for t in v):
            raise ValueError("A message in the history is longer than five hundred characters.")
        return v


def _sets(master: dict[str, Any]) -> dict[str, InspectionSet]:
    """D1 always; the D9 only with a birth time (build_set refuses it otherwise, D56)."""
    rs = load_ruleset(master["meta"]["ruleset"]["id"] + "@" + str(master["meta"]["ruleset"]["version"]))
    out = {"d1": build_set(master, "d1", rs)}
    try:
        out["d9"] = build_set(master, "d9", rs)
    except ValueError:
        pass
    return out


def _focus(req: ChatRequest, sets: dict[str, InspectionSet]) -> Key | None:
    t = req.focus.target if req.focus else None
    if t is None:
        return None
    if (t.kind == "planet" and t.ref not in PLANETS) or (
        t.kind == "house" and t.ref not in {str(h) for h in range(1, 13)}
    ):
        raise ProblemError(422, "INVALID_TARGET", "There is no such planet or house.")
    key = f"{t.kind}:{t.ref}"
    if t.chart not in sets or key not in sets[t.chart].bundles:
        raise ProblemError(422, "BIRTH_TIME_REQUIRED", "That part of the chart needs your birth time.")
    return (t.chart, key)


async def _relay(turn: Iterator[Event], stop: threading.Event, pool: object) -> AsyncIterator[str]:
    """Run the blocking turn on the chat pool; pass its events to the event loop as they come."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[Event | None] = asyncio.Queue()

    def put(item: Event | None) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, item)
        except RuntimeError:  # the loop is gone (server shutting down); nothing is listening
            stop.set()

    def produce() -> None:
        try:
            for ev in turn:
                put(ev)
                if stop.is_set():
                    break
        except Exception as e:
            log.error("chat.failed", error_type=type(e).__name__)
            put(("error", {"code": "INTERNAL_ERROR", "message": "Something went wrong on our side. Try again."}))
        finally:
            put(None)

    loop.run_in_executor(pool, produce)  # type: ignore[arg-type]
    try:
        while (ev := await queue.get()) is not None:
            yield _event(*ev)
    finally:
        stop.set()  # Stop pressed or the page closed: the turn closes the provider's stream


@router.post("/v1/chat", response_class=StreamingResponse)
async def chat(request: Request, body: ChatRequest) -> StreamingResponse:
    settings = request.app.state.settings
    if not settings.feature_chat:
        raise ProblemError(404, "NOT_FOUND", "This feature is not switched on.")
    enforce(request.app.state.limits["chat"], request, settings.trust_proxy)
    item = _chart(request, body.chart_ref)
    sets = await asyncio.get_running_loop().run_in_executor(request.app.state.chat_pool, _sets, item.master)
    focus = _focus(body, sets)
    history = [Turn(t.role, mask(t.text)) for t in body.history]
    stop = threading.Event()
    debug = body.debug and settings.chat_debug_on  # D88
    truth = truth_of(item.master)
    if body.question_id is not None and focus is not None:
        # V2: the server writes the question from the chart; the browser's text is never sent anywhere
        turn = request.app.state.chat.answer(sets, focus, body.question_id, stop, truth, debug)
    else:
        turn = request.app.state.chat.turn(sets, focus, body.message, history, stop, truth, debug)
    return StreamingResponse(
        _relay(turn, stop, request.app.state.chat_pool),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
