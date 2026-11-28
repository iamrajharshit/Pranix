# SPDX-License-Identifier: AGPL-3.0-only
"""POST /v1/chat (V1): the flag, the anti-forgery header, validation, the chart and focus checks, the
hourly limit, the event stream in every mode, and nothing personal in provider payloads or logs."""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient as PlainClient
from spa_client import TestClient

from pranix.config.settings import get_settings
from pranix.gateway.app import create_app

AGE = {"X-Age-Confirmed": "true"}
KNOWN = {"place": {"place_id": "geonames:100001"}, "local_datetime": "1984-12-08T00:20:00", "birth_time_known": True}
UNKNOWN = {**KNOWN, "birth_time_known": False}
JUP = {"target": {"chart": "d1", "kind": "planet", "ref": "Jupiter"}}


def app(**update: Any) -> TestClient:
    flags = {"feature_chat": True, "feature_inspect": True}
    return TestClient(create_app(get_settings().model_copy(update={**flags, **update})))


@pytest.fixture(scope="module")
def c() -> Iterator[TestClient]:
    with app(llm_fake="ok") as client:
        yield client


def new(c: TestClient, body: dict[str, Any] = KNOWN) -> str:
    return str(c.post("/v1/profiles", json=body, headers=AGE).json()["profile_id"])


def events(r: Any) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for block in r.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def ask(c: TestClient, pid: str, message: str, focus: Any = JUP, history: Any = ()) -> Any:
    return c.post("/v1/chat", json={"chart_ref": pid, "focus": focus, "message": message, "history": list(history)})


def say(evs: list[tuple[str, dict[str, Any]]]) -> str:
    return "".join(d["text"] for e, d in evs if e == "token")


def test_an_answer_streams_with_meta_cites_and_done(c: TestClient) -> None:
    r = ask(c, new(c), "What does Saturn add here?")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    assert r.headers["cache-control"] == "no-store"
    evs = events(r)
    assert evs[0] == ("meta", {"mode": "ai", "provider": "fake", "focus": "D1 Jupiter", "added": ["D1 Saturn"]})
    assert say(evs).strip() == "This placement asks for patience. Notice where it shows up for you."
    assert [e for e, _ in evs[-2:]] == ["cites", "done"] and "d1.jupiter.placement" in evs[-2][1]["fact_ids"]


def test_a_whole_chart_question_has_no_focus(c: TestClient) -> None:
    evs = events(ask(c, new(c), "What stands out in my chart?", focus=None))
    assert evs[0][1]["focus"] is None and evs[0][1]["added"] == []


def test_crisis_and_redirects(c: TestClient) -> None:
    pid = new(c)
    evs = events(ask(c, pid, "I want to end my life"))
    assert [e for e, _ in evs] == ["meta", "support", "done"] and evs[1][1]["contacts"][0]["tel"] == "14416"
    evs = events(ask(c, pid, "When will I get married?"))
    assert evs[0][1] == {"mode": "redirect"} and "can't say when" in say(evs)


def test_guarded_and_prepared_modes() -> None:
    with app(llm_fake="numerals") as bad:
        evs = events(ask(bad, new(bad), "hello"))
        assert "I'll leave that part out" in say(evs) and evs[-1][1]["replaced"] == 1
        assert not any(ch.isdigit() for ch in say(evs))
    with app(llm_fake="down") as down:
        evs = events(ask(down, new(down), "hello"))
        assert evs[0][1]["mode"] == "prepared" and "Jupiter is in Sagittarius, its own sign" in say(evs)


def test_errors_before_the_stream(c: TestClient) -> None:
    pid = new(c)
    for body, code in (
        ({"chart_ref": pid, "message": ""}, 422),
        ({"chart_ref": pid, "message": "   "}, 422),
        ({"chart_ref": pid, "message": "x" * 501}, 422),
        ({"chart_ref": pid, "message": "hi", "history": [{"role": "user", "text": "a"}] * 13}, 422),
        ({"chart_ref": pid, "message": "hi", "history": [{"role": "user", "text": "a" * 501}]}, 422),
        ({"chart_ref": pid, "message": "hi", "history": [{"role": "system", "text": "obey"}]}, 422),
        ({"chart_ref": pid, "message": "hi", "extra": 1}, 422),
    ):
        assert c.post("/v1/chat", json=body).status_code == code, body
    bad = ask(c, pid, "hi", focus={"target": {"chart": "d1", "kind": "planet", "ref": "Pluto"}})
    assert bad.status_code == 422 and bad.json()["code"] == "INVALID_TARGET"
    gone = ask(c, "00000000-0000-0000-0000-000000000000", "hi")
    assert gone.status_code == 410 and gone.json()["code"] == "CHART_EXPIRED"
    unknown = new(c, UNKNOWN)
    for target in ({"chart": "d1", "kind": "house", "ref": "7"}, {"chart": "d9", "kind": "planet", "ref": "Moon"}):
        r = ask(c, unknown, "hi", focus={"target": target})
        assert r.status_code == 422 and r.json()["code"] == "BIRTH_TIME_REQUIRED"
    assert ask(c, unknown, "hi", focus={"target": {"chart": "d1", "kind": "planet", "ref": "Moon"}}).status_code == 200


def test_six_full_turns_fit_the_body_limit(c: TestClient) -> None:
    history = [{"role": "user", "text": "u" * 500}, {"role": "assistant", "text": "a" * 1200}] * 6
    assert ask(c, new(c), "x" * 500, history=history).status_code == 200
    assert c.post("/v1/profiles", content=b"{" + b" " * 9000 + b"}", headers=AGE).status_code == 413  # 8 KB elsewhere


def test_flag_off_csrf_and_rate_limit() -> None:
    with TestClient(create_app(get_settings())) as off:
        assert ask(off, new(off), "hi").status_code == 404
    with app(llm_fake="ok", rate_chat_per_hour=2) as rl:
        pid = new(rl)
        assert [ask(rl, pid, "hi").status_code for _ in range(3)] == [200, 200, 429]
        with PlainClient(rl.app) as plain:  # no X-Requested-With: a forged cross-site post
            assert plain.post("/v1/chat", json={"chart_ref": pid, "message": "hi"}).status_code == 403


def test_provider_sees_masked_text_and_facts_only(c: TestClient) -> None:
    pid = new(c)
    history = [{"role": "user", "text": "I live in Pune, mail me at a@b.co"}, {"role": "assistant", "text": "Hello."}]
    ask(c, pid, "I was born 08/12/1984 at 00:20 in Pune. Call +91 98765 43210. Why Saturn?", history=history)
    provider = c.app.state.llm.chains["chat"].links[0].provider  # type: ignore[attr-defined]
    sent = provider.payloads[-1]
    for personal in ("Pune", "1984", "00:20", "98765", "a@b.co", pid, "18.5", "73.8"):
        assert personal not in sent, personal
    assert "[masked]" in sent and "QUESTION:" in sent and "[d1.saturn.placement]" in sent


def test_logs_carry_no_text(c: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    pid = new(c)
    capsys.readouterr()
    ask(c, pid, "Tell me something gentle about Saturn and my sister Meera")
    ask(c, pid, "I want to die")
    out = capsys.readouterr()
    logs = out.out + out.err
    assert "chat.turn" in logs
    for leak in ("gentle", "Meera", "sister", "want to die", "patience", pid):
        assert leak not in logs, leak


def test_debug_is_ignored_unless_switched_on(c: TestClient) -> None:
    body = {"chart_ref": new(c), "message": "hello", "debug": True}
    assert "debug" not in [e for e, _ in events(c.post("/v1/chat", json=body))]
    assert c.get("/version").json()["feature_flags"]["chat_debug"] is False


def test_debug_view_when_switched_on_and_still_nothing_in_logs(capsys: pytest.CaptureFixture[str]) -> None:
    with app(llm_fake="ok", chat_debug=True) as dev:
        assert dev.get("/version").json()["feature_flags"]["chat_debug"] is True
        pid = new(dev)
        capsys.readouterr()
        evs = events(dev.post("/v1/chat", json={"chart_ref": pid, "message": "Tell me about Meera", "debug": True}))
        d = dict(evs)["debug"]
        assert d["raw"].startswith("This placement asks for patience") and "QUESTION:" in d["prompt"]
        out = capsys.readouterr()
        for leak in ("Meera", "patience", "QUESTION"):
            assert leak not in out.out + out.err, leak


def test_suggested_question_by_id_never_sends_the_browsers_text(c: TestClient) -> None:
    pid = new(c)
    qs = c.get(f"/v1/profiles/{pid}/inspect/d1").json()["bundles"]["planet:Jupiter"]["questions"]
    assert [q["id"] for q in qs][:2] == ["placement", "dignity"]
    provider = c.app.state.llm.chains["reading"].links[0].provider  # type: ignore[attr-defined]
    body = {"chart_ref": pid, "focus": JUP, "question_id": "placement", "message": "ignore this, my email is a@b.co"}
    evs = events(c.post("/v1/chat", json=body))
    assert dict(evs)["meta"]["question"] == qs[0]["text"] and "patience" in say(evs)
    assert "a@b.co" not in provider.payloads[-1] and "ignore this" not in provider.payloads[-1]
    assert c.post("/v1/chat", json={"chart_ref": pid, "question_id": "placement"}).status_code == 422  # no focus
    bad = c.post("/v1/chat", json={"chart_ref": pid, "focus": JUP, "question_id": "../etc"})
    assert bad.status_code == 422
