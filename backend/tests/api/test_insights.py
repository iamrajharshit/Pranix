# SPDX-License-Identifier: AGPL-3.0-only
import json
from collections.abc import Iterator

import pytest
from spa_client import TestClient

from pranix.config.settings import Settings, get_settings
from pranix.gateway.app import create_app
from pranix.insight.cards import MODULES, OPT_IN

DEFAULT = [m for m in MODULES if m not in OPT_IN]  # opt-in cards come only when asked for (D93)

AGE = {"X-Age-Confirmed": "true"}
BODY = {"place": {"place_id": "geonames:100001"}, "local_datetime": "1984-12-08T00:20:00", "birth_time_known": True}


def events(text: str) -> list[tuple[str, str | None, dict]]:
    out = []
    for block in text.strip().split("\n\n"):
        name = eid = data = None
        for line in block.splitlines():
            k, _, v = line.partition(": ")
            if k == "event":
                name = v
            elif k == "id":
                eid = v
            elif k == "data":
                data = json.loads(v)
        out.append((name, eid, data))
    return out


@pytest.fixture(scope="module")
def c() -> Iterator[TestClient]:
    with TestClient(create_app(get_settings())) as client:
        yield client


def test_full_stream(c: TestClient) -> None:
    pid = c.post("/v1/profiles", json=BODY, headers=AGE).json()["profile_id"]
    r = c.get(f"/v1/profiles/{pid}/insights")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    ev = events(r.text)
    assert ev[0][0] == "plan" and ev[0][2] == {"modules": DEFAULT, "chart_ref": pid}
    cards = [e for e in ev if e[0] == "insight"]
    assert sorted(e[1] for e in cards) == sorted(DEFAULT)
    assert all(e[2]["chart_ref"] == pid and e[2]["module_id"] == e[1] for e in cards)
    assert all(e[2]["state"] == "ready" for e in cards)
    assert ev[-1] == ("done", None, {"degraded": False})


def test_subset_and_errors(c: TestClient) -> None:
    pid = c.post("/v1/profiles", json=BODY, headers=AGE).json()["profile_id"]
    ev = events(c.get(f"/v1/profiles/{pid}/insights", params={"modules": "deity,season"}).text)
    assert ev[0][2]["modules"] == ["season", "deity"] and len(ev) == 4
    assert c.get(f"/v1/profiles/{pid}/insights", params={"modules": "tarot"}).status_code == 422
    r = c.get("/v1/profiles/00000000-0000-0000-0000-000000000000/insights")
    assert r.status_code == 410 and r.json()["code"] == "CHART_EXPIRED"


def test_desire_is_opt_in_and_never_an_image(c: TestClient) -> None:
    # D93: not in the default stream; streamed when the person taps Show; never rendered as a card image
    pid = c.post("/v1/profiles", json=BODY, headers=AGE).json()["profile_id"]
    assert "desire" not in events(c.get(f"/v1/profiles/{pid}/insights").text)[0][2]["modules"]
    ev = events(c.get(f"/v1/profiles/{pid}/insights", params={"modules": "desire"}).text)
    assert ev[0][2]["modules"] == ["desire"] and ev[1][2]["state"] == "ready"
    assert "desire" in c.get("/version").json()["modules"]  # offered here: drafts are served in tests
    assert c.get(f"/v1/profiles/{pid}/cards/desire.png").status_code == 404


def test_version_lists_no_providers_without_keys(c: TestClient) -> None:
    assert c.get("/version").json()["ai_providers"] == []


def test_insights_rate_limit() -> None:
    s = Settings(rate_insights_per_min=1, geo_db_path=get_settings().geo_db_path)
    with TestClient(create_app(s)) as client:
        pid = client.post("/v1/profiles", json=BODY, headers=AGE).json()["profile_id"]
        assert client.get(f"/v1/profiles/{pid}/insights").status_code == 200
        assert client.get(f"/v1/profiles/{pid}/insights").status_code == 429


def _today_in(zone: str) -> set[str]:
    from datetime import UTC, datetime, timedelta
    from zoneinfo import ZoneInfo

    now = datetime.now(UTC)  # a request can straddle midnight: accept the day on either side of it
    return {(now + d).astimezone(ZoneInfo(zone)).date().isoformat() for d in (timedelta(0), timedelta(seconds=5))}


def test_today_is_the_viewers_day_in_their_zone(c: TestClient) -> None:
    """Review sheet A2: the Today card follows where the viewer is now, rebuilt on every view."""
    east = c.post("/v1/profiles?tz=Pacific/Kiritimati", json=BODY, headers=AGE).json()  # UTC+14
    pid = east["profile_id"]
    assert east["master"]["today"]["date"] in _today_in("Pacific/Kiritimati")
    west = c.get(f"/v1/profiles/{pid}?tz=Pacific/Pago_Pago").json()["master"]["today"]  # UTC-11: always a day earlier
    assert west["date"] in _today_in("Pacific/Pago_Pago") and west["date"] != east["master"]["today"]["date"]
    # No zone, or one we don't know: the birth place's day (Asia/Kolkata).
    for q in ("", "?tz=Mars/Olympus_Mons"):
        assert c.get(f"/v1/profiles/{pid}{q}").json()["master"]["today"]["date"] in _today_in("Asia/Kolkata")
    assert c.get(f"/v1/profiles/{pid}?tz=../etc/passwd").status_code == 422
    # The card itself uses the same day: its headline names that zone's weekday.
    r = c.get(f"/v1/profiles/{pid}/insights?modules=today&tz=Pacific/Pago_Pago")
    card = next(d for n, _, d in events(r.text) if n == "insight")
    assert card["headline"].startswith(f"Today, {west['weekday']}")
