# SPDX-License-Identifier: AGPL-3.0-only
"""GET /v1/profiles/{id}/inspect/{chart} (I1) and /inspect/reading (I6): flag, ETag, unknown time, expiry,
rate limit, AI and curated readings, no PII in logs or provider payloads."""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from spa_client import TestClient

from pranix.config.settings import get_settings
from pranix.gateway.app import create_app

AGE = {"X-Age-Confirmed": "true"}
KNOWN = {"place": {"place_id": "geonames:100001"}, "local_datetime": "1984-12-08T00:20:00", "birth_time_known": True}
UNKNOWN = {**KNOWN, "birth_time_known": False}


@pytest.fixture(scope="module")
def c() -> Iterator[TestClient]:
    with TestClient(create_app(get_settings().model_copy(update={"feature_inspect": True}))) as client:
        yield client


def new(c: TestClient, body: dict) -> str:
    return str(c.post("/v1/profiles", json=body, headers=AGE).json()["profile_id"])


def test_set_for_both_charts(c: TestClient) -> None:
    pid = new(c, KNOWN)
    r = c.get(f"/v1/profiles/{pid}/inspect/d1")
    assert r.status_code == 200 and r.headers["etag"].startswith('"')
    s = r.json()
    assert s["chart"] == "d1" and s["level"] == "house" and len(s["bundles"]) == 21  # nine planets, twelve houses
    assert s["bundles"]["house:7"]["lord"]["planet"] == "Saturn" and s["bundles"]["house:7"]["house"]["occupants"] == []
    jup = s["bundles"]["planet:Jupiter"]
    assert jup["summary"] == "Jupiter in your fifth house, in Sagittarius, its own sign."
    assert [h["house"] for h in jup["houses_ruled"]] == [5, 8] and jup["sits_with"] == ["Mercury"]
    assert jup["other_chart"]["sign"] == "Libra" and [a["house"] for a in jup["aspects_out"]] == [9, 11, 1]
    assert jup["aspects_in"] == ["Saturn"] and s["rules"]["id"] == "jyotish-core"
    d9 = c.get(f"/v1/profiles/{pid}/inspect/d9").json()
    assert d9["bundles"]["planet:Venus"]["dispositor"]["cycle_members"] == ["Venus", "Saturn", "Mercury"]


def test_etag_gives_304(c: TestClient) -> None:
    pid = new(c, KNOWN)
    first = c.get(f"/v1/profiles/{pid}/inspect/d1")
    again = c.get(f"/v1/profiles/{pid}/inspect/d1", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304 and again.content == b""
    other = c.get(f"/v1/profiles/{new(c, KNOWN)}/inspect/d1")
    assert other.headers["etag"] == first.headers["etag"]  # same chart, same bytes (rule 4)


def test_unknown_time(c: TestClient) -> None:
    pid = new(c, UNKNOWN)
    s = c.get(f"/v1/profiles/{pid}/inspect/d1").json()
    assert s["level"] == "sign" and s["bundles"]["planet:Moon"]["placement"]["house"] is None
    assert len(s["bundles"]) == 9  # no houses without a birth time
    r = c.get(f"/v1/profiles/{pid}/inspect/d9")
    assert r.status_code == 422 and r.json()["code"] == "BIRTH_TIME_REQUIRED"


def test_expired_and_bad_chart(c: TestClient) -> None:
    r = c.get("/v1/profiles/00000000-0000-0000-0000-000000000000/inspect/d1")
    assert r.status_code == 410 and r.json()["code"] == "CHART_EXPIRED"
    assert c.get(f"/v1/profiles/{new(c, KNOWN)}/inspect/d3").status_code == 422


def test_flag_off_hides_the_route() -> None:
    with TestClient(create_app(get_settings())) as off:
        pid = new(off, KNOWN)
        r = off.get(f"/v1/profiles/{pid}/inspect/d1")
        assert r.status_code == 404 and off.get("/version").json()["feature_flags"]["inspect"] is False


def test_rate_limited() -> None:
    s = get_settings().model_copy(update={"feature_inspect": True, "rate_inspect_per_min": 2})
    with TestClient(create_app(s)) as rl:
        pid = new(rl, KNOWN)
        codes = [rl.get(f"/v1/profiles/{pid}/inspect/d1").status_code for _ in range(4)]
        assert codes[:2] == [200, 200] and 429 in codes


def test_logs_carry_no_target_or_person(c: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    pid = new(c, KNOWN)
    capsys.readouterr()
    c.get(f"/v1/profiles/{pid}/inspect/d1")
    out = capsys.readouterr().out + capsys.readouterr().err
    assert "inspect.built" in out or out == ""  # structlog may be silenced in tests
    for leak in ("Jupiter", "Sagittarius", "1984", "Pune", pid):
        assert leak not in out


# ---------- I6: GET /v1/profiles/{id}/inspect/reading ----------


def reading(c: TestClient, pid: str, chart: str = "d1", kind: str = "planet", ref: str = "Jupiter") -> Any:
    return c.get(f"/v1/profiles/{pid}/inspect/reading", params={"chart": chart, "kind": kind, "ref": ref})


def test_reading_is_curated_without_ai(c: TestClient) -> None:
    pid = new(c, KNOWN)
    r = reading(c, pid)
    assert r.status_code == 200 and r.headers["cache-control"] == "private, no-store"
    body = r.json()
    assert body["badge"] == "curated" and body["prompt_version"] is None
    assert body["headline"] == "Jupiter in your fifth house, in Sagittarius, its own sign."
    assert body["target"] == {"kind": "planet", "ref": "Jupiter"} and "d1.jupiter.placement" in body["fact_ids"]
    house = reading(c, pid, kind="house", ref="7").json()
    assert house["headline"] == "House seven is Aquarius." and house["core"].startswith("The seventh house")
    assert reading(c, pid, chart="d9", ref="Venus").json()["chart"] == "d9"


def test_reading_errors(c: TestClient) -> None:
    pid = new(c, KNOWN)
    for kind, ref in (("planet", "Pluto"), ("house", "13"), ("house", "0"), ("house", "seven")):
        r = reading(c, pid, kind=kind, ref=ref)
        assert r.status_code == 422 and r.json()["code"] == "INVALID_TARGET", (kind, ref)
    assert reading(c, pid, kind="sign").status_code == 422
    assert reading(c, pid, chart="d3").status_code == 422
    gone = reading(c, "00000000-0000-0000-0000-000000000000")
    assert gone.status_code == 410 and gone.json()["code"] == "CHART_EXPIRED"
    unknown = new(c, UNKNOWN)
    assert reading(c, unknown).json()["level"] == "sign"  # planets still have a sign-level reading (D56)
    for chart, kind, ref in (("d1", "house", "1"), ("d9", "planet", "Moon")):
        r = reading(c, unknown, chart=chart, kind=kind, ref=ref)
        assert r.status_code == 422 and r.json()["code"] == "BIRTH_TIME_REQUIRED"


def test_reading_is_not_mistaken_for_a_chart_and_hides_with_the_flag() -> None:
    with TestClient(create_app(get_settings())) as off:
        assert reading(off, new(off, KNOWN)).status_code == 404


@pytest.fixture(scope="module")
def fake() -> Iterator[TestClient]:
    s = get_settings().model_copy(update={"feature_inspect": True, "llm_fake": "ok"})
    with TestClient(create_app(s)) as client:
        yield client


def test_reading_with_ai_sends_only_de_identified_facts(fake: TestClient) -> None:
    pid = new(fake, KNOWN)
    body = reading(fake, pid).json()
    assert body["badge"] == "ai" and body["prompt_version"] == "inspect@1"
    provider = fake.app.state.llm.chains["reading"].links[0].provider  # type: ignore[attr-defined]
    sent = [p for p in provider.payloads if '"focus"' in p]
    assert sent and json.loads(sent[-1])["focus"] == "D1 Jupiter"
    for personal in ("1984", "12-08", "00:20", "Pune", "geonames", pid, "18.5", "73.8"):
        assert personal not in sent[-1]
    calls = len(provider.payloads)
    assert reading(fake, new(fake, KNOWN)).json()["badge"] == "ai"
    assert len(provider.payloads) == calls  # the second chart with the same facts is served from the cache


def test_a_rejected_ai_answer_gives_curated_text() -> None:
    s = get_settings().model_copy(update={"feature_inspect": True, "llm_fake": "numerals"})
    with TestClient(create_app(s)) as bad:
        body = reading(bad, new(bad, KNOWN)).json()
        assert body["badge"] == "curated" and not any(ch.isdigit() for ch in body["headline"])


def test_reading_rate_limited() -> None:
    s = get_settings().model_copy(update={"feature_inspect": True, "rate_inspect_reading_per_min": 2})
    with TestClient(create_app(s)) as rl:
        pid = new(rl, KNOWN)
        codes = [reading(rl, pid).status_code for _ in range(4)]
        assert codes[:2] == [200, 200] and codes[-1] == 429
        assert rl.get(f"/v1/profiles/{pid}/inspect/d1").status_code == 200  # its own budget


def test_reading_logs_carry_no_person(fake: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    pid = new(fake, KNOWN)
    capsys.readouterr()
    reading(fake, pid, ref="Saturn")
    out = capsys.readouterr().out + capsys.readouterr().err
    for leak in ("Saturn", "Libra", "1984", "Pune", pid):
        assert leak not in out
