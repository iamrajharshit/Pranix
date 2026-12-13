# SPDX-License-Identifier: AGPL-3.0-only
"""D91: Gemma from OpenRouter's free tier, behind one switch (PRANIX_GEMMA_SOURCE)."""

from typing import Any

import httpx
import pytest

from pranix.config.llm_cli import _gemma_line
from pranix.config.settings import Settings
from pranix.llmgw import build, providers
from pranix.llmgw.chain import Chain, Link
from pranix.llmgw.providers import OpenRouter, Stub
from pranix.llmgw.tasks import TASKS, RoutingError, check_routing
from pranix.util.tokenbucket import TokenBucket

OR = {"gemma_source": "openrouter", "openrouter_api_key": "sk-or-secret"}


class Recorder:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def __call__(self, url: str, headers: dict[str, str], json: dict[str, Any], timeout: Any) -> httpx.Response:
        self.calls.append({"url": url, "headers": headers, "json": json})
        body = {
            "choices": [{"message": {"content": '{"ok": true}'}}],
            "usage": {"prompt_tokens": 9, "completion_tokens": 3},
        }
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))


@pytest.fixture
def rec(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    r = Recorder()
    monkeypatch.setattr(providers.httpx, "post", r)
    return r


# ---------- settings ----------


@pytest.mark.parametrize("name", ["local", "ollama", "Ollama", "llamacpp"])
def test_ollama_and_llamacpp_are_names_for_local(name: str) -> None:
    assert Settings(env="test", gemma_source=name).gemma_source == "local"


def test_key_is_read_from_openrouters_own_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PRANIX_OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-from-dotenv")
    s = Settings(env="test")
    assert s.openrouter_api_key is not None and s.openrouter_api_key.get_secret_value() == "sk-or-from-dotenv"


def test_blank_key_means_not_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    assert Settings(env="test").openrouter_api_key is None


def test_prod_refuses_openrouter_without_a_key() -> None:
    prod = {"env": "prod", "log_pepper": "p" * 40, "chart_key_pepper": "c" * 40, "gemma_source": "openrouter"}
    assert "gemma_source=openrouter needs OPENROUTER_API_KEY" in Settings(**prod, openrouter_api_key=None).problems()
    assert "gemma_source=openrouter needs OPENROUTER_API_KEY" not in Settings(**prod, openrouter_api_key="k").problems()


def test_local_key_rule_only_applies_to_the_local_source() -> None:
    prod = {"env": "prod", "log_pepper": "p" * 40, "chart_key_pepper": "c" * 40}
    rule = "local_llm_api_key is required in prod when local_llm_url is set"
    url = {"local_llm_url": "http://llm:8080/v1"}
    assert rule in Settings(**prod, **url).problems()
    assert rule not in Settings(**prod, **url, **OR).problems()


# ---------- the provider ----------


def test_request_goes_to_openrouter_with_the_key_and_reasoning_off(rec: Recorder) -> None:
    p = OpenRouter("https://openrouter.ai/api/v1", "google/gemma-4-26b-a4b-it:free", "sk-or-secret")
    text, usage = p.generate("sys", "facts", 30)
    assert text == '{"ok": true}' and usage.tokens_out == 3
    call = rec.calls[0]
    assert call["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert call["headers"]["authorization"] == "Bearer sk-or-secret"
    assert call["json"]["model"] == "google/gemma-4-26b-a4b-it:free"
    assert call["json"]["reasoning"] == {"enabled": False}
    assert call["json"]["response_format"] == {"type": "json_object"}


def test_reasoning_on_never_returns_the_reasoning_text(rec: Recorder) -> None:
    OpenRouter("https://openrouter.ai/api/v1", "m", "k", reasoning=True).generate("s", "u", 30)
    assert rec.calls[0]["json"]["reasoning"] == {"effort": "low", "exclude": True}


def test_ollama_requests_carry_no_openrouter_fields(rec: Recorder) -> None:
    providers.OpenAICompatible("http://localhost:11434/v1", "gemma4:e2b").generate("s", "u", 30)
    assert "reasoning" not in rec.calls[0]["json"]


def test_openrouter_accepts_facts_only() -> None:
    assert OpenRouter("https://x/v1", "m", "k").accepts == frozenset({"facts"})


# ---------- routing ----------


def test_openrouter_serves_readings_never_chat() -> None:
    r = build.router(Settings(env="test", groq_api_key="g", **OR))
    assert [li.provider.name for li in r.chains["reading"].links][-1] == "openrouter"
    assert "openrouter" not in [li.provider.name for li in r.chains["chat"].links]


def test_openrouter_alone_leaves_chat_to_prepared_answers() -> None:
    r = build.router(Settings(env="test", **OR))
    assert [li.provider.name for li in r.chains["reading"].links] == ["openrouter"]
    assert r.chains["chat"].links == []


def test_dev_mode_with_openrouter_is_readings_only() -> None:
    r = build.router(Settings(env="test", llm_chains="dev", **OR))
    assert [li.provider.name for li in r.chains["reading"].links] == ["openrouter"]
    assert r.chains["chat"].links == []


def test_forcing_openrouter_into_chat_is_refused_at_start_up() -> None:
    link = Link(OpenRouter("https://x/v1", "m", "k"), TokenBucket(60))
    problems = check_routing({"reading": Chain([link]), "chat": Chain([link])}, TASKS)
    assert any("veda_chat" in p and "openrouter" in p for p in problems)
    with pytest.raises(RoutingError):
        raise RoutingError("; ".join(problems))


def test_no_background_rewording_with_openrouter() -> None:
    s = Settings(env="test", local_llm_url="http://localhost:11434/v1", **OR)
    live = build.insights_chain(s)
    assert build.background_chain(s, live) is None


def test_switching_back_to_local_uses_ollama() -> None:
    s = Settings(env="test", local_llm_url="http://localhost:11434/v1", gemma_source="ollama", openrouter_api_key="k")
    names = [li.provider.name for li in build.insights_chain(s).links]
    assert names == ["gemma"] and build.background_chain(s, build.insights_chain(s)) is not None


def test_off_means_no_gemma() -> None:
    s = Settings(env="test", local_llm_url="http://localhost:11434/v1", gemma_source="off", openrouter_api_key="k")
    assert build.insights_chain(s).links == []


def test_openrouter_without_a_key_adds_nothing() -> None:
    assert build.insights_chain(Settings(env="test", gemma_source="openrouter", openrouter_api_key=None)).links == []


# ---------- the daily cap ----------


def test_daily_cap_stops_calls_when_the_day_is_used_up() -> None:
    now = [0.0]
    daily = TokenBucket(3 / 1440, burst=3, clock=lambda: now[0])
    link = Link(Stub({"ok": True}), TokenBucket(60, clock=lambda: now[0]), daily=daily)
    chain = Chain([link], clock=lambda: now[0])
    served = sum(chain.generate("s", "u", module="t", task=TASKS["card_reading"]) is not None for _ in range(5))
    assert served == 3
    now[0] += 24 * 3600 / 3 + 1  # a third of a day later: one more request's worth has refilled
    assert chain.generate("s", "u", module="t", task=TASKS["card_reading"]) is not None
    assert chain.generate("s", "u", module="t", task=TASKS["card_reading"]) is None


def test_openrouter_link_carries_both_caps() -> None:
    link = build.openrouter_link(Settings(env="test", openrouter_rpd=1000, **OR))
    assert link is not None and link.daily is not None
    assert link.bucket.capacity == 20 and link.daily.capacity == 1000


# ---------- what the check command prints ----------


def test_check_line_names_the_source_and_never_the_key() -> None:
    line = _gemma_line(Settings(env="test", **OR))
    assert "openrouter" in line and "never chat" in line and "sk-or-secret" not in line
    assert "not set" in _gemma_line(Settings(env="test", gemma_source="openrouter", openrouter_api_key=None))
    assert _gemma_line(
        Settings(env="test", gemma_source="local", local_llm_url="http://localhost:11434/v1")
    ).startswith("local gemma4:e2b at localhost:11434")
