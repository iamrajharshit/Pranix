// SPDX-License-Identifier: AGPL-3.0-only
// Inspector data (I1): one call per chart returns every target (plan §8). Kept in memory per
// "profile|chart" and revalidated with the ETag, so reopening is instant and a 304 costs nothing.
import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import type { components } from "../../api/schema.gen";
import type { ChartId, InspectTarget } from "./urlState";

export type InspectionSet = components["schemas"]["InspectionSet"];
export type InspectionBundle = components["schemas"]["InspectionBundle"];
export type InspectReading = components["schemas"]["InspectReading"];

const cache = new Map<string, { etag: string; data: InspectionSet }>();
const inflight = new Map<string, Promise<InspectionSet>>();
const readings = new Map<string, InspectReading>();

export function clearInspectCache(): void { cache.clear(); inflight.clear(); readings.clear(); }

/** D92: forget one curated reading, so the next load asks the server (and so the AI) again. */
export function forgetReading(profileId: string, target: InspectTarget): void {
  readings.delete(`${profileId}|${target.chart}|${target.kind}|${target.ref}`);
}

export async function loadInspectSet(profileId: string, chart: ChartId): Promise<InspectionSet> {
  const key = `${profileId}|${chart}`;
  const pending = inflight.get(key);
  if (pending) return pending;               // a click during prefetch shares the same request
  const hit = cache.get(key);
  const p = (async () => {
    let res: Response;
    try {
      res = await fetch(`/v1/profiles/${encodeURIComponent(profileId)}/inspect/${chart}`, {
        headers: { "x-requested-with": "pranix-spa", ...(hit ? { "if-none-match": hit.etag } : {}) },
      });
    } catch { throw new ApiError(0, null); }
    if (res.status === 304 && hit) return hit.data;
    if (!res.ok) {
      let problem = null;
      try { problem = await res.json(); } catch { /* not JSON */ }
      throw new ApiError(res.status, problem);
    }
    const data = (await res.json()) as InspectionSet;
    cache.set(key, { etag: res.headers.get("etag") ?? "", data });
    return data;
  })().finally(() => inflight.delete(key));
  inflight.set(key, p);
  return p;
}

/** Warm the cache when the dashboard is idle (plan §16.2). Errors are ignored: a click retries. */
export function prefetchInspect(profileId: string, chart: ChartId): void {
  loadInspectSet(profileId, chart).catch(() => {});
}

export type Load = { state: "idle" | "loading" } | { state: "ready"; data: InspectionSet } | { state: "error"; error: ApiError };

/** Forget everything held for one chart id: after a 410 the server no longer has it (FR-DASH-19). */
function forgetProfile(profileId: string): void {
  for (const m of [cache, readings] as Map<string, unknown>[]) for (const k of [...m.keys()]) if (k.startsWith(`${profileId}|`)) m.delete(k);
}

/** onExpired: the server restarted or the guest chart timed out (410 CHART_EXPIRED). The dashboard
 *  re-creates the chart silently; meanwhile this stays "loading" instead of showing an error (owner's
 *  video, 13 Dec: the panel flipped between the saved copy and "We could not load this right now"). */
export function useInspectSet(profileId: string | null, chart: ChartId | null, retryKey = 0, onExpired?: () => void): Load {
  const [load, setLoad] = useState<Load>({ state: "idle" });
  const expired = useRef(onExpired);
  expired.current = onExpired;
  useEffect(() => {
    if (!profileId || !chart) { setLoad({ state: "idle" }); return; }
    let live = true;                         // last request wins (stale responses are dropped)
    const hit = cache.get(`${profileId}|${chart}`);
    setLoad(hit ? { state: "ready", data: hit.data } : { state: "loading" });
    loadInspectSet(profileId, chart)
      .then((data) => { if (live) setLoad({ state: "ready", data }); })
      .catch((error: ApiError) => {
        if (!live) return;
        if (error.status === 410) { forgetProfile(profileId); setLoad({ state: "loading" }); expired.current?.(); return; }
        // The chart is deterministic, so a copy we already hold is still right: keep it on a failed re-check.
        if (!hit) setLoad({ state: "error", error });
      });
    return () => { live = false; };
  }, [profileId, chart, retryKey]);
  return load;
}

// ---------- I6: the Reading of one target ----------

export type ReadingLoad = { state: "idle" | "loading" } | { state: "ready"; data: InspectReading } | { state: "error"; error: ApiError };

const READING_TIMEOUT_MS = 30_000; // an AI answer may try more than one provider before curated text

/** Fetched only when the Reading tab is open (plan §9). Kept per target for the tab's life; a new target
 *  cancels the request in flight, so the last click wins (plan §16.2). */
export function useInspectReading(profileId: string | null, target: InspectTarget | null, retryKey = 0, onExpired?: () => void): ReadingLoad {
  const [load, setLoad] = useState<ReadingLoad>({ state: "idle" });
  const expired = useRef(onExpired);
  expired.current = onExpired;
  const key = profileId && target ? `${profileId}|${target.chart}|${target.kind}|${target.ref}` : null;
  useEffect(() => {
    if (!key || !profileId || !target) { setLoad({ state: "idle" }); return; }
    const hit = readings.get(key);
    if (hit) { setLoad({ state: "ready", data: hit }); return; }
    setLoad({ state: "loading" });
    const ctl = new AbortController();
    let live = true;                         // false once the target changes or the tab closes
    const timer = setTimeout(() => ctl.abort(), READING_TIMEOUT_MS);
    const q = new URLSearchParams({ chart: target.chart, kind: target.kind, ref: String(target.ref) });
    (async () => {
      try {
        const res = await fetch(`/v1/profiles/${encodeURIComponent(profileId)}/inspect/reading?${q}`, {
          headers: { "x-requested-with": "pranix-spa" }, signal: ctl.signal,
        });
        if (!res.ok) {
          let problem = null;
          try { problem = await res.json(); } catch { /* not JSON */ }
          if (live && res.status === 410) { forgetProfile(profileId); expired.current?.(); return; } // stays "loading"
          if (live) setLoad({ state: "error", error: new ApiError(res.status, problem) });
          return;
        }
        const data = (await res.json()) as InspectReading;
        readings.set(key, data);
        if (live) setLoad({ state: "ready", data });
      } catch {
        if (live) setLoad({ state: "error", error: new ApiError(0, null) }); // network, or our own timeout
      } finally {
        clearTimeout(timer);
      }
    })();
    return () => { live = false; clearTimeout(timer); ctl.abort(); };
  }, [key, retryKey]); // eslint-disable-line react-hooks/exhaustive-deps
  return load;
}
