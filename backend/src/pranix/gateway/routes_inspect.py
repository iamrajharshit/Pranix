# SPDX-License-Identifier: AGPL-3.0-only
"""Chart Inspector: GET /v1/profiles/{id}/inspect/{chart} (plan §8, D81, I1) and the Reading of one
target, GET /v1/profiles/{id}/inspect/reading (I6, plan §6.1).

One call returns every target of one chart, so clicks never wait on the network. The set is built in
milliseconds from the held Master JSON and is deterministic, so its hash is the ETag (304 on a match).
The Reading is curated text, or AI text that passed every check (badge says which).
Nothing about the person is logged: only the chart, the level, the kind, counts and the time taken.
"""

from __future__ import annotations

import time
from typing import Literal

import structlog
from fastapi import APIRouter, Header, Request, Response

from ..ephemeris.ruleset import load_ruleset
from ..insight.inspect_reading import InspectReading
from ..insight.inspect_text import with_text
from ..insight.placements import truth_of
from ..jyotish import InspectionSet, build_set
from .guest_store import GuestChart
from .problems import ProblemError
from .ratelimit import enforce
from .routes_charts import _chart

router = APIRouter(tags=["inspect"])
log = structlog.get_logger()
PLANETS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")


def _built(request: Request, item: GuestChart, chart: Literal["d1", "d9"]) -> InspectionSet:
    """The dressed set for one chart. ValueError (no birth time for this chart) becomes a 422."""
    m = item.master
    try:
        return with_text(
            build_set(m, chart, load_ruleset(m["meta"]["ruleset"]["id"] + "@" + str(m["meta"]["ruleset"]["version"]))),
            allow_drafts=request.app.state.settings.allow_drafts,  # approved library text only in prod (FR-LIB-03)
        )
    except ValueError:
        raise ProblemError(422, "BIRTH_TIME_REQUIRED", "The D9 chart needs your birth time.") from None


def _switched_on(request: Request) -> None:
    if not request.app.state.settings.feature_inspect:
        raise ProblemError(404, "NOT_FOUND", "This feature is not switched on.")


# Declared before /inspect/{chart}, so "reading" is never taken for a chart name.
@router.get("/v1/profiles/{profile_id}/inspect/reading", response_model=InspectReading)
def inspect_reading(
    request: Request,
    profile_id: str,
    chart: Literal["d1", "d9"],
    kind: Literal["planet", "house"],
    ref: str,
) -> InspectReading:
    _switched_on(request)
    settings = request.app.state.settings
    enforce(request.app.state.limits["inspect_reading"], request, settings.trust_proxy)
    if (kind == "planet" and ref not in PLANETS) or (kind == "house" and ref not in {str(h) for h in range(1, 13)}):
        raise ProblemError(422, "INVALID_TARGET", "There is no such planet or house.")
    item = _chart(request, profile_id)
    data = _built(request, item, chart)
    bundle = data.bundles.get(f"{kind}:{ref}")
    if bundle is None:  # a house without a birth time (D56)
        raise ProblemError(422, "BIRTH_TIME_REQUIRED", "Houses need your birth time.")
    started = time.perf_counter()
    out: InspectReading = request.app.state.inspect_readings.reading(bundle, truth_of(item.master))
    log.info(
        "inspect.reading",
        chart=chart,
        kind=kind,
        level=data.level,
        badge=out.badge,
        ms=round((time.perf_counter() - started) * 1000, 1),
    )
    return out


@router.get("/v1/profiles/{profile_id}/inspect/{chart}", response_model=InspectionSet)
def inspect_chart(
    request: Request,
    response: Response,
    profile_id: str,
    chart: Literal["d1", "d9"],
    if_none_match: str | None = Header(default=None),
) -> InspectionSet | Response:
    _switched_on(request)
    settings = request.app.state.settings
    enforce(request.app.state.limits["inspect"], request, settings.trust_proxy)
    item = _chart(request, profile_id)
    started = time.perf_counter()
    data = _built(request, item, chart)
    etag = data.etag()
    log.info(
        "inspect.built",
        chart=chart,
        level=data.level,
        targets=len(data.bundles),
        ms=round((time.perf_counter() - started) * 1000, 2),
    )
    headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
    if if_none_match == etag:
        return Response(status_code=304, headers=headers)
    response.headers.update(headers)
    return data
