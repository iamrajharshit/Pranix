// SPDX-License-Identifier: AGPL-3.0-only
// The Dasha tab (owner, 15 Dec 2026): only the periods running now, one per level, from the
// Mahadasha down to Prana. Past and future periods stay on the server (the engine and the AI use
// them); the person sees what is current. A level is named only when it is the same across the
// birth time's margin (D56, D93), the same rule the Today card follows.
import { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type { DashaNowLevel } from "../api/types";
import { shortDate, span } from "../lib/format";
import { PLANET_COLOR } from "./config";
import { gem, gemBar } from "./gem";

// All five rows share one width and one grid; a gold thread down the left joins them, each level's
// gem sitting on it (owner, 15 Dec 2026: no sideways steps). A level that is not certain shows a
// hollow ring on the thread.
function Row({ l, now }: { l: DashaNowLevel; now: number }) {
  if (!l.certain || !l.lord || !l.end) {
    const between = l.possible && l.possible.length === 2 ? `${l.possible[0]} or ${l.possible[1]}, depending on your exact birth minute.` : "This level changes within minutes of birth time.";
    return (
      <li className="dnow unsure">
        <span className="dnow-node" aria-hidden="true"><span className="dnow-ring" /></span>
        <span className="dnow-level">{l.name}</span>
        <span className="dnow-lord dnow-muted">Not certain</span>
        <span className="dnow-dates">{between}</span>
      </li>
    );
  }
  const from = l.start ?? l.period_start ?? l.end;
  const s = new Date(from).getTime(), e = new Date(l.end).getTime();
  const pct = Math.max(0, Math.min(100, ((now - s) / (e - s)) * 100));
  const colour = PLANET_COLOR[l.lord];
  return (
    <li className="dnow">
      <span className="dnow-node" aria-hidden="true"><span style={gem(colour, 16, false)} /></span>
      <span className="dnow-level">{l.name}</span>
      <span className="dnow-lord">{l.lord}</span>
      <span className="dnow-dates">{l.from_birth ? `From birth to ${shortDate(l.end)}` : `${shortDate(from)} to ${shortDate(l.end)}`}</span>
      <span className="dnow-track" role="progressbar" aria-label={`${l.lord} ${l.name}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pct)}>
        <span style={{ width: `${pct}%`, ...gemBar(colour) }} />
      </span>
      <span className="dnow-left">{span(new Date(now).toISOString(), l.end)} left</span>
    </li>
  );
}

export default function DashaTimeline({ profileId, onExpired, onAddTime, unknownTime = false }: { profileId: string; onExpired(): void; onAddTime?(): void; unknownTime?: boolean }) {
  const [levels, setLevels] = useState<DashaNowLevel[] | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    let live = true;
    setLevels(null); setErr("");
    api.dashaNow(profileId).then((r) => {
      if (!live) return;
      if (!r || !Array.isArray(r.levels) || r.levels.length === 0) { setErr("We could not load your periods just now."); return; }
      setLevels(r.levels);
    }).catch((e: ApiError) => {
      if (!live) return;
      if (e.status === 410) onExpired(); else setErr("We could not load your periods just now.");
    });
    return () => { live = false; };
  }, [profileId]); // eslint-disable-line react-hooks/exhaustive-deps

  if (err) return <p className="lead">{err}</p>;
  if (!levels) return <div className="skel" style={{ width: "60%" }} />;
  const now = Date.now();
  const named = levels.filter((l) => l.certain && l.lord);
  const shift = Math.max(0, ...named.map((l) => l.shift_days ?? 0));
  const someUnsure = named.length < levels.length;

  return (
    <div id="dasha" style={{ display: "flex", flexDirection: "column", gap: 18, background: "radial-gradient(80% 60% at 0% 0%,rgba(139,124,246,.1),transparent 60%),#12123A", border: "1px solid rgba(255,255,255,.14)", borderRadius: 24, padding: 24 }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <strong style={{ font: "600 24px var(--serif)", color: "#fff" }}>Your periods now (Vimshottari Dasha)</strong>
        <span style={{ fontSize: 14, lineHeight: 1.55, color: "var(--muted)" }}>The periods running today, from the longest to the shortest. Each one sits inside the one above it.</span>
      </div>
      {named.length === 0 ? (
        // Nothing certain (an unknown or rough birth time on a period boundary): one clear note,
        // in the Today card's words, instead of five identical "not certain" rows.
        <div role="note" className="dnow-none">
          <strong>Your periods are not certain from the birth details given, so they are left out.</strong>
          {levels[0].possible && levels[0].possible.length === 2 && <span>Your main period is {levels[0].possible[0]} or {levels[0].possible[1]}, depending on your birth time.</span>}
          {unknownTime && onAddTime && <button type="button" className="btn btn-ghost btn-sm" onClick={onAddTime}>Add a birth time</button>}
        </div>
      ) : (
        <ol className="dnow-list" aria-label="Your Dasha periods now">
          {levels.map((l) => <Row key={l.level} l={l} now={now} />)}
        </ol>
      )}
      <ul style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 6, fontSize: 14, lineHeight: 1.55, color: "var(--text2)" }}>
        {named.length > 0 && <li>Your current chain: {named.map((l) => l.lord).join(" → ")}.</li>}
        <li>Periods describe themes to reflect on, not events. Dates use a year of 365.25 days.</li>
        {shift >= 1 && <li>With the birth time you gave, these dates can move by about {shift} {shift === 1 ? "day" : "days"} either way.</li>}
        {someUnsure && named.length > 0 && <li>A period is named only when it is the same across your birth time's margin. The shortest ones change within minutes of birth time, so they need an exact birth minute.</li>}
      </ul>
    </div>
  );
}
