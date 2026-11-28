# SPDX-License-Identifier: AGPL-3.0-only
"""The Inspector Reading (I6, plan §6.1, AI task T2): a short reading of one planet or house.

Curated first: the approved library lines the Snapshot already shows, joined in a fixed order. That
always works, offline and with no AI. When a provider answers, its words replace the curated ones,
but only after the same checks as the cards (shape and lengths, no numerals, no fear or medical words)
plus a stricter entity check: every planet, sign, star, house and chart named must be in the FACTS.

The model gets the FACTS sentences for this target (insight.inspect_facts), the curated draft and
reviewed background on the target's planet and sign. Never a degree, a date, a name or a place.
Cache key: the prompt version plus that exact payload, so one answer serves every chart with the same
facts, and editing a library line or the prompt retires old answers. No profile id is in the key.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import weakref
from functools import cache
from importlib import resources
from typing import Annotated, Any, Literal

import structlog
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator

from ..jyotish.bundle import InspectionBundle, Target
from ..llmgw.chain import Chain
from ..llmgw.tasks import TASKS
from ..store.cache import CacheStore, MemoryCacheStore
from .entities import unknown_entities
from .inspect_facts import NODES, facts_block
from .inspect_text import _Text
from .library import Library
from .placements import Truth, wrong_claims
from .rewording import Job, Rewording
from .validators import GuardrailError, check_text

log = structlog.get_logger()

TASK = TASKS["inspect_reading"]
PROMPT_ID = TASK.prompt_id  # "inspect@1"
SCHEMA_VERSION = "1"
CACHE_TTL = 30 * 86_400
SECTIONS = ("core", "lord_and_chain", "interactions", "bridge")
# Lengths fit both the AI (the prompt asks for less) and the longest curated join the library makes.
LIMITS = {"headline": 90, "core": 900, "lord_and_chain": 600, "interactions": 600, "bridge": 400, "try_this": 160}

Item = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=LIMITS["try_this"])]


@cache
def system_prompt() -> str:
    return resources.files("pranix.prompts").joinpath(f"{PROMPT_ID}.md").read_text(encoding="utf-8")


class ReadingText(BaseModel):
    """What the AI writes (and the curated draft, in the same shape)."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    headline: str = Field(min_length=1, max_length=LIMITS["headline"])
    core: str = Field(min_length=1, max_length=LIMITS["core"])
    lord_and_chain: str | None = Field(default=None, max_length=LIMITS["lord_and_chain"])
    interactions: str | None = Field(default=None, max_length=LIMITS["interactions"])
    bridge: str | None = Field(default=None, max_length=LIMITS["bridge"])
    try_this: list[Item] = Field(default_factory=list, max_length=3)

    @field_validator("lord_and_chain", "interactions", "bridge", mode="before")
    @classmethod
    def _blank(cls, v: Any) -> Any:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("try_this", mode="before")
    @classmethod
    def _cap(cls, v: Any) -> Any:
        return list(v)[:3] if isinstance(v, list) else v  # a fourth idea is dropped, not a reason to reject


class InspectReading(ReadingText):
    """GET /v1/profiles/{id}/inspect/reading."""

    model_config = ConfigDict(extra="forbid")

    target: Target
    chart: Literal["d1", "d9"]
    level: Literal["house", "sign"]
    badge: Literal["ai", "curated"]
    prompt_version: str | None = None
    fact_ids: list[str]


# ---------- curated composition (no AI) ----------

_GROUPS = {
    "planet": {"core": ("summary", "placement"), "lord_and_chain": ("rules", "chain"),
               "interactions": ("with", "lookedby"), "bridge": ("other",)},
    "house": {"core": (), "lord_and_chain": ("lord",), "interactions": ("occupants", "lookedby"), "bridge": ()},
}  # fmt: skip
_HOUSE_SENTENCE = re.compile(r"House [a-z]+ is [^.]+\.")


def _join(parts: list[str | None]) -> str | None:
    text = " ".join(p for p in parts if p)
    return text or None


def curated(b: InspectionBundle, locale: str = "en", allow_drafts: bool = False) -> ReadingText:
    """The Reading from approved lines only, in a fixed order. `b` is a dressed bundle (with_text)."""
    groups = _GROUPS[b.target.kind]
    pick = {s: [ln.text for ln in b.lines if ln.group in groups[s]] for s in SECTIONS}
    summary = b.summary or ""
    if b.target.kind == "house":
        m = _HOUSE_SENTENCE.search(summary)
        headline = m.group(0) if m else summary
        core = _join([b.about.arena, b.about.healthy, b.about.growth] if b.about else [summary])
    else:
        headline = summary
        gloss = b.placement.dignity_gloss if b.placement else None
        if b.target.ref in NODES:  # the node line explains "acts through" better than the short gloss
            node = _Text(locale, allow_drafts).entry("signals", "node.acts_through")
            pick["lord_and_chain"].insert(0, node["text"] if node else gloss or "")
            gloss = None
        core = _join([*pick["core"], gloss]) or summary
    return ReadingText(
        headline=headline,
        core=core or summary,
        lord_and_chain=_join(list(pick["lord_and_chain"])),
        interactions=_join(list(pick["interactions"])),
        bridge=_join(list(pick["bridge"])),
        try_this=[],
    )


# ---------- checks ----------

_ORDINAL_HOUSE = re.compile(r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth)"
                            r"(?: and (?:the )?(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|"
                            r"eleventh|twelfth)| ?, ?(?:the )?(?:first|second|third|fourth|fifth|sixth|seventh|eighth|"
                            r"ninth|tenth|eleventh|twelfth))* houses?\b", re.I)  # fmt: skip
_ORD = re.compile(r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth)\b", re.I)
_HOUSE_WORD = re.compile(r"\bhouse (one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b", re.I)
_CHART = re.compile(r"\bD[19]\b")


def unknown_names(answer: str, given: str) -> list[str]:
    """Planets, signs and stars (entities.unknown_entities), plus houses and charts, that the answer
    names but the facts never did. "The tenth house" when no fact mentions a tenth house is invented."""
    out = unknown_entities(answer, given)
    low = given.lower()
    for m in _ORDINAL_HOUSE.finditer(answer):
        for o in _ORD.findall(m.group(0)):
            if f"{o.lower()} house" not in low:
                out.append(f"{o.lower()} house")
    for m in _HOUSE_WORD.finditer(answer):
        if m.group(0).lower() not in low:
            out.append(m.group(0).lower())
    out += [c for c in dict.fromkeys(_CHART.findall(answer)) if c not in given]
    return list(dict.fromkeys(out))


def check_reading(r: ReadingText) -> None:
    """The card guardrails on every field (NO_NUMERALS, fear, medical, template tokens)."""
    for f in ("headline", *SECTIONS):
        text = getattr(r, f)
        if text:
            check_text(f, text)
    for item in r.try_this:
        check_text("try_this", item)


def _prose(r: ReadingText) -> str:
    return " ".join([r.headline, r.core, r.lord_and_chain or "", r.interactions or "", r.bridge or "", *r.try_this])


# ---------- the service ----------


def _answer(b: InspectionBundle, text: ReadingText, badge: Literal["ai", "curated"]) -> InspectReading:
    return InspectReading(
        **text.model_dump(),
        target=b.target,
        chart=b.chart,
        level=b.level,
        badge=badge,
        prompt_version=PROMPT_ID if badge == "ai" else None,
        fact_ids=list(b.fact_ids),
    )


class InspectReadingService:
    def __init__(
        self,
        lib: Library,
        chain: Chain,
        locale: str = "en",
        cache: CacheStore | None = None,
        rewording: Rewording | None = None,
        background: Chain | None = None,
        allow_drafts: bool = False,
    ) -> None:
        self.lib, self.chain, self.locale, self.allow = lib, chain, locale, allow_drafts
        self.cache: CacheStore = cache if cache is not None else MemoryCacheStore()
        self.rewording, self.background = rewording, background  # shared with the cards: one local call at a time
        self._flights: weakref.WeakValueDictionary[str, Any] = weakref.WeakValueDictionary()
        self._flights_lock = threading.Lock()

    def reading(self, b: InspectionBundle, truth: Truth | None = None) -> InspectReading:
        """`b` is a dressed bundle. Raises GuardrailError only if the curated text itself fails (a library bug)."""
        draft = curated(b, self.locale, self.allow)
        check_reading(draft)
        if not self.chain.configured:
            return _answer(b, draft, "curated")
        job = self._job(b, draft)
        job.truth = truth
        hit = self.cache.get(job.key)
        if hit is None:
            with self._flight(job.key):  # single-flight: one call per meaning at a time
                hit = self.cache.get(job.key)
                if hit is None:
                    hit = self._attempt(job, self.chain)
                    if hit is not None:
                        self.cache.put(job.key, hit, CACHE_TTL)
                    elif self.rewording is not None and self.background is not None:
                        self.rewording.offer(job)
        if hit is None:
            return _answer(b, draft, "curated")
        return _answer(b, ReadingText.model_validate(hit), "ai")

    def _job(self, b: InspectionBundle, draft: ReadingText) -> Job:
        payload: dict[str, Any] = {**facts_block(b, self.locale), "draft": draft.model_dump()}
        knowledge = self._knowledge(b)
        if knowledge:
            payload["knowledge"] = knowledge
        user = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        key = hashlib.sha256(json.dumps([TASK.id, PROMPT_ID, SCHEMA_VERSION, self.locale, user]).encode()).hexdigest()
        # Names the answer may use: the facts and the draft only. Background knowledge is not ground
        # truth about this chart, so a planet it happens to mention can't be named because of it.
        given = json.dumps([payload["facts"], payload["draft"]], ensure_ascii=False)
        bg = self.background
        run = (lambda j: self._attempt(j, bg)) if bg is not None else None
        return Job(f"inspect.{b.target.kind}", key, user, given, draft.model_dump(), tuple(b.fact_ids), run=run)

    def _knowledge(self, b: InspectionBundle) -> dict[str, dict[str, dict[str, str]]]:
        planets: list[str] = []
        signs: list[str] = []
        if b.target.kind == "planet" and b.placement is not None:
            planets.append(b.target.ref)
            if b.placement.sign:
                signs.append(b.placement.sign)
        elif b.house is not None and b.lord is not None:
            planets.append(b.lord.planet)
            signs.append(b.house.sign)
        out: dict[str, dict[str, dict[str, str]]] = {}
        for group, kind, names in (("planets", "planet_deep", planets), ("signs", "sign_deep", signs)):
            found = {n: e for n in names if (e := self.lib.deep(kind, n))}
            if found:
                out[group] = found
        return out

    def _attempt(self, job: Job, chain: Chain) -> dict[str, Any] | None:
        out: dict[str, Any] = {}

        def accept(text: str) -> bool:
            try:
                r = ReadingText.model_validate_json(text)
                check_reading(r)
            except ValidationError as e:
                err = e.errors()[0]
                return self._reject("SCHEMA", ".".join(str(x) for x in err["loc"]) or err["type"])
            except GuardrailError as e:
                return self._reject(e.rule, e.field)
            except (ValueError, KeyError, TypeError):
                return self._reject("BAD_JSON", "")
            names = unknown_names(_prose(r), job.given)
            if names:
                return self._reject("UNKNOWN_ENTITY", ", ".join(names))
            if job.truth is not None and wrong_claims(_prose(r), job.truth):
                return self._reject("WRONG_PLACEMENT", "prose")
            out.update(r.model_dump())
            return True

        result = chain.generate(system_prompt(), job.user, module=job.module, accept=accept, task=TASK)
        return out if result is not None else None

    def _reject(self, rule: str, where: str) -> bool:
        # the rule and the field or name only, never the answer text (rule 3)
        log.info("inspect.rejected", rule=rule, where=where if rule != "UNKNOWN_ENTITY" else "names")
        return False

    def _flight(self, key: str) -> Any:
        from .pipeline import _KeyLock

        with self._flights_lock:
            lock = self._flights.get(key)
            if lock is None:
                lock = self._flights[key] = _KeyLock()
            return lock
