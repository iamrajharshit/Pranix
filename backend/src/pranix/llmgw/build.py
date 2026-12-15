# SPDX-License-Identifier: AGPL-3.0-only
"""Build the AI chains from configuration (D19, D71, D77, D82, §8.3).

Chains by mode (`PRANIX_LLM_CHAINS`):

    mode     reading (facts: cards, Inspector)        chat (typed text: VEDA, V1)
    default  Gemini free -> Groq -> Gemma             Groq -> Gemma (local only)
    cloud    Gemini free -> Groq                      Groq
    dev      Gemma only                               Gemma (local only)

then the caller's own fallback (curated text, prepared answers). `background` (D77) is the local link
alone, for re-wording curated serves later.

Each provider's link is built once and shared by every chain, so its breaker and rate bucket are one.
Groq's quota is split between chat and readings (`groq_chat_share`), so readings can't starve chat.
`router()` checks the routing at start-up: Gemini free can never end up serving typed text (D32).

Gemma comes from one place, chosen by `PRANIX_GEMMA_SOURCE` (D91):

    local       an `OpenAICompatible` server: Ollama on the PC or llama.cpp on the Oracle VM. Moving
                from one to the other changes PRANIX_LOCAL_LLM_URL (and the key), nothing else.
    openrouter  `OpenRouter`, Gemma on OpenRouter's free tier. Facts only, so it serves readings but
                never chat (typed text), and it does no background re-wording: its small daily quota
                is kept for live readers. Capped per minute and per day.
    off         no Gemma.

Chat chains are built from the providers that accept typed text, so a facts-only provider can't slip
into one; `check_routing` would stop start-up if it did.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..config.settings import Settings
from ..util.tokenbucket import TokenBucket
from .chain import Chain, Link
from .providers import Fake, Gemini, Groq, OpenAICompatible, OpenRouter
from .tasks import TASKS, USER_TEXT, RoutingError, check_routing


def gemma_link(s: Settings) -> Link | None:
    """Gemma, from wherever `gemma_source` says (D91). None when it's off or not configured."""
    if s.gemma_source == "openrouter":
        return openrouter_link(s)
    if s.gemma_source == "local":
        return local_link(s)
    return None


def openrouter_link(s: Settings) -> Link | None:
    if s.openrouter_api_key is None:
        return None
    provider = OpenRouter(
        s.openrouter_base_url,
        s.openrouter_model,
        s.openrouter_api_key.get_secret_value(),
        max_concurrent=4,  # a cloud model: a few at once, within the per-minute cap
        reasoning=s.openrouter_reasoning,
    )
    # per minute, and per day: the day's allowance refills evenly over the day, never all at once
    daily = TokenBucket(s.openrouter_rpd / 1440, burst=s.openrouter_rpd)
    return Link(
        provider,
        TokenBucket(s.openrouter_rpm),
        timeout=s.openrouter_timeout_s,
        daily=daily,
        max_inflight=s.llm_max_inflight,
    )


def local_link(s: Settings) -> Link | None:
    if not s.local_llm_url:
        return None
    key = s.local_llm_api_key.get_secret_value() if s.local_llm_api_key is not None else None
    dev = s.llm_chains == "dev"
    provider = OpenAICompatible(
        s.local_llm_url,
        s.local_llm_model,
        key,
        name="gemma",
        max_concurrent=s.local_llm_concurrency,
        # dev: Gemma is the only AI, so cards queue for it rather than falling back to library text
        wait_s=600.0 if dev else 0.0,
    )
    bucket = TokenBucket(100_000) if dev else TokenBucket(s.local_llm_rpm)  # no rate cap on your own laptop
    return Link(provider, bucket, timeout=s.local_llm_timeout_s)


def cloud_links(s: Settings) -> list[Link]:
    links: list[Link] = []
    if s.gemini_api_key is not None:
        key = s.gemini_api_key.get_secret_value()
        links += [
            Link(Gemini(key, m, s.gemini_thinking_level), TokenBucket(s.gemini_rpm), max_inflight=s.llm_max_inflight)
            for m in s.gemini_models
        ]
    if s.groq_api_key is not None:
        links += [groq_link(s, m) for m in s.groq_models]
    return links


def groq_link(s: Settings, model: str) -> Link:
    """One link per Groq model: the free plan limits each model separately. Requests and tokens a minute
    are both split between chat and readings, so readings can't use up what VEDA needs (D82, D87)."""
    assert s.groq_api_key is not None
    chat = round(s.groq_rpm * s.groq_chat_share)
    shares = {"chat": TokenBucket(max(chat, 1)), "reading": TokenBucket(max(s.groq_rpm - chat, 1))}
    chat_t = round(s.groq_tpm * s.groq_chat_token_share)
    tokens = {
        "chat": TokenBucket(max(chat_t, 1), burst=max(chat_t, 1)),
        "reading": TokenBucket(max(s.groq_tpm - chat_t, 1), burst=max(s.groq_tpm - chat_t, 1)),
    }
    provider = Groq(s.groq_api_key.get_secret_value(), model, s.groq_reasoning_effort)
    return Link(provider, TokenBucket(s.groq_rpm), shares=shares, tokens=tokens, max_inflight=s.llm_max_inflight)


@dataclass
class Router:
    """The named chains every AI task runs on (tasks.TASKS says which)."""

    chains: dict[str, Chain]
    background: Chain | None

    def chain(self, task_id: str) -> Chain:
        return self.chains[TASKS[task_id].chain]


def router(s: Settings) -> Router:
    reading = insights_chain(s)
    if s.llm_fake != "off":
        chat = Chain(list(reading.links))  # the same fake link
    else:  # typed text: only providers that accept it (Groq, a local model); never a free cloud tier (D32)
        chat = Chain([li for li in reading.links if USER_TEXT in getattr(li.provider, "accepts", ())])
    chains = {"reading": reading, "chat": chat}
    problems = check_routing(chains)
    if problems:
        raise RoutingError("; ".join(problems))
    return Router(chains, background_chain(s, reading))


def insights_chain(s: Settings) -> Chain:
    if s.llm_fake != "off":  # tests, end-to-end and load runs only (refused in prod)
        return Chain([Link(Fake(s.llm_fake, s.llm_fake_delay_ms), TokenBucket(100_000))])
    gemma = gemma_link(s)
    if s.llm_chains == "dev":
        return Chain([gemma] if gemma else [])
    links = cloud_links(s)
    if s.llm_chains == "default" and gemma:
        links.append(gemma)
    return Chain(links)


def background_chain(s: Settings, live: Chain) -> Chain | None:
    """The local link of the live chain, shared (same one-slot provider and the same rate bucket), so
    background work never runs a second Gemma call beside a live one or exceeds its rate (D77)."""
    if not s.background_reword or s.llm_fake != "off":
        return None
    for li in live.links:
        # our own model only: OpenRouter's daily quota is kept for live readers (D91)
        if isinstance(li.provider, OpenAICompatible) and not isinstance(li.provider, OpenRouter):
            return Chain([Link(li.provider, li.bucket, timeout=li.timeout)])
    return None


def reword_gap_s(s: Settings) -> float:
    """Seconds between background jobs: the local model's own pace."""
    return 60.0 / s.local_llm_rpm


def describe(chain: Chain) -> list[dict[str, str]]:
    """Provider, model and host for logs and `pranix-ctl llm check`; never a key or a path with secrets."""
    out = []
    for li in chain.links:
        p = li.provider
        row = {"provider": p.name, "model": p.model}
        base = getattr(p, "base_url", None) or getattr(p, "base", None)
        if isinstance(base, str):
            row["host"] = base.split("//", 1)[-1].split("/", 1)[0]
        out.append(row)
    return out
