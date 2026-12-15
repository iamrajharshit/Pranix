// SPDX-License-Identifier: AGPL-3.0-only
// Charts section (FR-DASH-22): D1 / D9 / Dasha tabs; North Indian chart with two-way highlight and
// a planet table. Unknown birth time (D56): no charts, only what held all day, both options shown.
import { lazy, Suspense, useEffect, useState } from "react";
import type { Master } from "../api/types";
import { useInspectSet, prefetchInspect } from "../features/inspector/api";
import { formatTarget, normaliseTarget, PARAM, parseTarget, withChart, type InspectTarget } from "../features/inspector/urlState";
import { ABBR, dm } from "../lib/format";
import { Skeleton } from "../ui/Skeleton";
import type { SheetSize } from "../ui/Sheet";
import { NARROW, useMediaQuery } from "../ui/useMediaQuery";
import { useQueryParam } from "../ui/useUrlState";

// The panel, its model and the sheet load on first open, so the dashboard stays light (owner, 26 Nov).
import type { AskVeda } from "../features/inspector/InspectorPanel";
const InspectorPanel = lazy(() => import("../features/inspector/InspectorPanel").then((x) => ({ default: x.InspectorPanel })));
import DashaTimeline from "./DashaTimeline";
import NorthChart, { type ChartPlanet } from "./NorthChart";

export type ChartTab = "d1" | "d9" | "dasha";

const cap = (x: string) => x[0].toUpperCase() + x.slice(1);
const options = (v: string[]) => (v.length === 2 ? `${v[0]} or ${v[1]}` : `any of ${v.length} signs from ${v[0]} to ${v[v.length - 1]}`);

export default function ChartsSection({ m, profileId, tab, setTab, selected, setSelected, onExpired, onAddTime, inspect = false, onAskVeda, aiOn = false }: {
  m: Master; profileId: string; tab: ChartTab; setTab(t: ChartTab): void; selected: string | null; setSelected(id: string | null): void;
  onExpired(): void; onAddTime(): void; inspect?: boolean;
  onAskVeda?: AskVeda;
  aiOn?: boolean;                    // D92: an AI is configured, so a curated reading may be asked again
}) {
  const known = m.meta.birth_time_known;
  // Chart Inspector (I1, behind PRANIX_FEATURE_INSPECT): the open target lives in the address bar.
  const narrow = useMediaQuery(NARROW);
  const [raw, setRaw] = useQueryParam(PARAM);
  const [size, setSize] = useState<SheetSize>("half");
  const [nonce, setNonce] = useState(0);
  const parsed = inspect ? parseTarget(raw) : null;
  const norm = parsed ? normaliseTarget(parsed, known) : null;
  const target: InspectTarget | null = norm?.target ?? null;
  const housesNeedTime = norm?.note === "HOUSES_NEED_TIME" && parsed?.kind === "house" ? parsed : null; // D81 §5
  const load = useInspectSet(target ? profileId : null, target ? target.chart : null, nonce, onExpired);
  const open = (t: InspectTarget | null) => setRaw(t ? formatTarget(t) : null);
  useEffect(() => { if (inspect) prefetchInspect(profileId, "d1"); }, [inspect, profileId]);       // instant first click
  useEffect(() => { if (target && tab !== "dasha" && tab !== target.chart && known) setTab(target.chart); }, [target?.chart]); // eslint-disable-line react-hooks/exhaustive-deps
  const effSelected = inspect ? (target?.kind === "planet" ? target.ref : null) : selected;
  const selectedHouse = inspect && target?.kind === "house" ? target.ref : null;
  // I3: dashed outlines on the houses the selected planet looks at. Read from the engine's bundle, never computed here.
  const seen = target?.kind === "planet" && load.state === "ready" && load.data.chart === target.chart
    ? load.data.bundles[`planet:${target.ref}`]?.aspects_out : null;
  const looks = target && seen?.length ? { from: String(target.ref), houses: seen.map((h) => h.house) } : null;
  const pickHouse = (h: number) => {
    if (target?.kind === "house" && target.ref === h) { open(null); return; }
    open({ chart: tab === "d9" ? "d9" : "d1", kind: "house", ref: h });
  };
  // Phones: the half sheet covers the lower screen, so lift the chart above it (owner review, 26 Nov).
  const sheetUp = !!(target || housesNeedTime) && narrow;
  useEffect(() => {
    if (!sheetUp) return;
    const chart = document.querySelector<HTMLElement>("#charts .ni");
    if (!chart) return;
    const top = chart.getBoundingClientRect().top + window.scrollY - 12;
    const free = window.innerHeight * 0.54 - 24;               // the part of the screen above a half sheet
    const lift = Math.max(0, chart.offsetHeight - free);        // a tall chart: keep its lower half in view
    window.scrollTo({ top: top + lift, behavior: "smooth" });
  }, [sheetUp, target?.ref]); // eslint-disable-line react-hooks/exhaustive-deps
  const pick = (id: string) => {
    if (!inspect) { setSelected(selected === id ? null : id); return; }
    if (target?.ref === id) { open(null); return; }
    open({ chart: tab === "d9" ? "d9" : "d1", kind: "planet", ref: id as InspectTarget["ref"] } as InspectTarget);
  };
  const changeTab = (t: ChartTab) => {
    setTab(t);
    if (!target) return;
    if (t === "dasha") open(null);                       // plan §16.3: the Dasha tab closes the Inspector
    else open(withChart(target, t));                     // D1/D9 keeps the target (D81)
  };
  const panel = (target || housesNeedTime) && (
    <Suspense fallback={<Skeleton label="Opening the inspector" widths={["50%", "90%", "70%"]} />}>
    <InspectorPanel profileId={profileId} target={(target ?? housesNeedTime)!} needsTimeOnly={!!housesNeedTime} note={norm && norm.note === "D9_NEEDS_TIME" ? norm.note : null} load={load} size={size} onSize={setSize}
      onGo={(t) => open(t)} onClose={() => open(null)} onAddTime={onAddTime} onRetry={() => setNonce((n) => n + 1)} onAskVeda={onAskVeda} aiOn={aiOn} onExpired={onExpired} />
    </Suspense>
  );
  const ts = Object.fromEntries(m.flags.time_sensitive.map((t) => [t.fact_id, t.values]));

  const d1Planets: ChartPlanet[] = known ? m.d1.planets.map((p) => ({
    id: p.id, house: p.house!, label: `${ABBR[p.id]} ${Math.floor(p.deg_in_sign!)}°${p.retrograde && p.id !== "Rahu" && p.id !== "Ketu" ? " ℞" : ""}`,
    aria: `${p.id} in ${p.sign}, house ${p.house}${p.retrograde && p.id !== "Rahu" && p.id !== "Ketu" ? ", retrograde" : ""}`,
  })) : [];
  const d9Planets: ChartPlanet[] = m.d9 ? m.d9.planets.map((p) => ({
    id: p.id, house: p.house, label: `${ABBR[p.id]}${p.retrograde && p.id !== "Rahu" && p.id !== "Ketu" ? " ℞" : ""}`, aria: `${p.id} in ${p.sign}, house ${p.house}`,
  })) : [];

  const notes: string[] = [];
  if (known && tab === "d9" && m.d9) {
    // D9 caption fix (plan §9, F4): on the D9 tab, describe the D9 chart, not the D1 rising sign.
    notes.push(`D9 rising sign ${m.d9.lagna.sign}. House one is the top centre diamond; houses run anticlockwise.`);
    const strong9 = m.d9.planets.filter((p) => p.dignity === "exalted" || p.dignity === "own").map((p) => `${p.id} (${p.dignity})`);
    if (strong9.length) notes.push(`Strong in D9: ${strong9.join(", ")}.`);
    const varg = m.d1.planets.filter((p) => p.vargottama).map((p) => p.id);
    if (varg.length) notes.push(`Same sign in D1 and D9 (vargottama): ${varg.join(", ")}.`);
    // D83: the D9 is checked across the birth time's own margin by the engine; say exactly what could move
    const win = m.flags.minute_window ?? 2, ms = m.flags.minute_sensitive ?? [];
    const r9 = ms.find((x) => x.fact_id === "d9.lagna.sign");
    const p9 = ms.filter((x) => x.fact_id.startsWith("d9.") && x.fact_id !== "d9.lagna.sign").map((x) => cap(x.fact_id.split(".")[1]));
    notes.push(r9
      ? `Within ±${win} minutes of your birth time, the D9 rising sign could be ${options(r9.values)}, which would move every D9 house.`
      : `The D9 depends on the exact birth minute. Within ±${win} minutes of your birth time, its rising sign stays ${m.d9.lagna.sign}.`);
    if (p9.length) notes.push(`Within that margin, the D9 sign could also change for ${p9.join(", ")}.`);
  } else if (known && m.d1.lagna) {
    const lg = m.d1.lagna;
    notes.push(`Rising sign ${lg.sign} at ${dm(lg.deg_in_sign)}, in ${lg.nakshatra} pada ${lg.pada}. House one is the top centre diamond; houses run anticlockwise.`);
    const strong = m.d1.planets.filter((p) => p.dignity === "exalted" || p.dignity === "own").map((p) => `${p.id} (${p.dignity})`);
    if (strong.length) notes.push(`Strong placements: ${strong.join(", ")}.`);
    const varg = m.d1.planets.filter((p) => p.vargottama).map((p) => p.id);
    if (varg.length) notes.push(`Same sign in D1 and D9 (vargottama): ${varg.join(", ")}.`);
    const r1 = (m.flags.minute_sensitive ?? []).find((x) => x.fact_id === "lagna.sign");
    if (r1) notes.push(`Within ±${m.flags.minute_window ?? 2} minutes of your birth time, the rising sign could be ${options(r1.values)}, which would move every house.`);
  }

  return (
    <section id="charts" aria-labelledby="charts-h" style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
        <svg width="92" height="28" viewBox="0 0 92 28" aria-hidden="true"><rect x="30" y="2" width="24" height="24" fill="none" stroke="#F4C566" strokeOpacity=".7" transform="rotate(45 42 14)" /><circle cx="42" cy="14" r="3" fill="#F4C566" className="tw" /></svg>
        <div style={{ display: "flex", flexDirection: "column", gap: 4 }}><div className="eyebrow" style={{ color: "var(--gold)" }}>Your kundli</div><h2 className="h2g" id="charts-h">Your birth charts</h2></div>
        <p style={{ margin: 0, fontSize: 15, color: "var(--muted)", flexBasis: "100%", maxWidth: 700 }}>
          {known ? "Your D1 birth chart shows where each planet stood; the D9 navamsa chart refines it. Tap a planet to find it in both." : "Without a birth time we cannot draw your charts. Below is what stayed true for your whole birth day."}
        </p>
      </div>
      <div role="tablist" aria-label="Chart" style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
        <button type="button" role="tab" className="tab" aria-selected={tab === "d1"} onClick={() => changeTab("d1")}>{known ? "D1 · Birth chart" : "Signs and stars"}</button>
        {known && <button type="button" role="tab" className="tab" aria-selected={tab === "d9"} onMouseEnter={() => inspect && prefetchInspect(profileId, "d9")} onFocus={() => inspect && prefetchInspect(profileId, "d9")} onClick={() => changeTab("d9")}>D9 · Navamsa</button>}
        <button type="button" role="tab" className="tab" aria-selected={tab === "dasha"} onClick={() => changeTab("dasha")}>Dasha now</button>
      </div>

      {tab === "dasha" ? <DashaTimeline profileId={profileId} onExpired={onExpired} onAddTime={onAddTime} unknownTime={!known} /> : (
        <div className="chart-card">
          {known && m.d1.lagna ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              {tab === "d1"
                ? <NorthChart firstSign={m.d1.lagna.sign} planets={d1Planets} mark="ASC" selected={effSelected} onPick={pick} onPickHouse={inspect ? pickHouse : undefined} selectedHouse={selectedHouse} looks={tab === "d1" ? looks : null} aria={`D1 birth chart, ${m.d1.lagna.sign} rising`} />
                : <NorthChart firstSign={m.d9!.lagna.sign} planets={d9Planets} mark="ASC" selected={effSelected} onPick={pick} onPickHouse={inspect ? pickHouse : undefined} selectedHouse={selectedHouse} looks={tab === "d9" ? looks : null} aria={`D9 navamsa chart, ${m.d9!.lagna.sign} rising`} />}
              <p className="hint" style={{ margin: 0, fontSize: 12, textAlign: "center" }}>Numbers in the chart are sign numbers (1 Aries … 12 Pisces). ℞ retrograde.</p>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 14, alignItems: "flex-start", padding: "8px 4px" }}>
              <strong style={{ font: "600 26px var(--serif)", color: "#fff" }}>Your charts need your birth time</strong>
              <p style={{ margin: 0, fontSize: 15, lineHeight: 1.65, color: "var(--text2)" }}>A birth chart is built on the rising sign, which changes every couple of hours, and the D9 chart changes even faster. Without your birth time we would be guessing, so we do not draw them.</p>
              <button type="button" className="btn btn-ghost" onClick={onAddTime}>Add a birth time</button>
            </div>
          )}
          {panel && !narrow ? panel : (
          <div style={{ display: "flex", flexDirection: "column", gap: 14, minWidth: 0 }}>
            <div className="tbl-scroll" tabIndex={0} role="region" aria-label="Planet table">
              <table className="pt">
                <caption style={{ textAlign: "left", font: "600 20px var(--serif)", color: "#fff", paddingBottom: 8 }}>{tab === "d9" ? "Planets in your D9" : known ? "Planets in your D1" : "What held all day"}</caption>
                <thead><tr><th scope="col">Planet</th><th scope="col">Sign</th>{known && tab === "d1" && <th scope="col">Degree</th>}{known && <th scope="col">House</th>}{tab !== "d9" && <th scope="col">Star</th>}<th scope="col">Dignity</th></tr></thead>
                <tbody>
                  {(tab === "d9" && m.d9 ? m.d9.planets.map((p) => ({ id: p.id, sign: p.sign, deg: "", house: p.house, star: "", dignity: p.dignity, retro: p.retrograde }))
                    : m.d1.planets.map((p) => ({
                      id: p.id, sign: p.sign ?? (ts[`${p.id.toLowerCase()}.sign`] ?? []).join(" or "), deg: p.deg_in_sign !== null ? dm(p.deg_in_sign) : "",
                      house: p.house, star: p.nakshatra ? `${p.nakshatra}${p.pada ? ` ${p.pada}` : ""}` : (ts[`${p.id.toLowerCase()}.nakshatra`] ?? []).join(" or "),
                      dignity: p.dignity, retro: p.retrograde,
                    }))).map((r) => (
                    <tr key={r.id} className={`rowbtn ${effSelected === r.id ? "on" : ""}`} onClick={() => (known || inspect) && pick(r.id)}>
                      <td><strong style={{ color: "#fff" }}>{r.id}</strong> {r.retro && r.id !== "Rahu" && r.id !== "Ketu" ? "℞" : ""}</td>
                      <td>{r.sign}</td>{known && tab === "d1" && <td>{r.deg}</td>}{known && <td>{r.house}</td>}{tab !== "d9" && <td>{r.star}</td>}<td>{r.dignity ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {notes.length > 0 && <ul style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 6, fontSize: 14, lineHeight: 1.55, color: "var(--text2)" }}>{notes.map((n) => <li key={n}>{n}</li>)}</ul>}
            <p className="hint" style={{ margin: 0, fontSize: 12 }}>Sidereal zodiac, Lahiri ayanamsa {dm(m.meta.ayanamsa_value)} · whole-sign houses · mean node · degrees truncated, never rounded.</p>
          </div>
          )}
          {panel && narrow ? panel : null}
          {sheetUp && <div aria-hidden="true" style={{ height: "var(--sheet-half)" }} />}
        </div>
      )}
    </section>
  );
}
