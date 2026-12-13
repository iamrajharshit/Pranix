// SPDX-License-Identifier: AGPL-3.0-only
// The Chart Inspector panel (I1): renders what the server sends, in the D81 order. No astrology here.
// Tabs: Snapshot (the engine's facts) and Reading (I6, fetched only when opened). Ask VEDA joins in V2.
import { Fragment, useRef, useState } from "react";
import { Chip, ChipLink, Sheet, Skeleton, TabPanel, Tabs, type SheetSize } from "../../ui";
import { forgetReading, useInspectReading, type Load } from "./api";
import { HOUSE_WORDS, needsTime, summaryLines, titleOf, toSnapshot } from "./model";
import { ReadingView } from "./ReadingView";
import { stepTarget, type InspectTarget } from "./urlState";

type View = "snapshot" | "reading" | "veda";
export type AskVeda = (q: { id: string; text: string } | null) => void;

export function InspectorPanel({ profileId, target, needsTimeOnly = false, note, load, size, onSize, onGo, onClose, onAddTime, onRetry, forceLayout, onAskVeda, aiOn = false, onExpired }: {
  profileId: string;
  target: InspectTarget;
  needsTimeOnly?: boolean;           // a house link on an unknown-time profile (D81 §5): no data, just the reason
  note: "D9_NEEDS_TIME" | null;
  load: Load;
  size: SheetSize;
  onSize(s: SheetSize): void;
  onGo(t: InspectTarget): void;
  onClose(): void;
  onAddTime(): void;
  onRetry(): void;
  forceLayout?: "side" | "bottom";
  onAskVeda?: AskVeda;               // V2: set when VEDA is on and ready; otherwise the tab is hidden (VEDA-01)
  aiOn?: boolean;                    // D92: an AI is configured, so a curated reading may be asked again
  onExpired?(): void;                // 410: the dashboard re-creates the chart (FR-DASH-19)
}) {
  const bundle = load.state === "ready" ? load.data.bundles[`${target.kind}:${target.ref}`] : undefined;
  const [view, setView] = useState<View>("snapshot");      // kept while stepping through targets
  const [again, setAgain] = useState(0);
  const reading = useInspectReading(view === "reading" && bundle ? profileId : null, target, again, onExpired);
  // D92: ask the AI again for a curated reading. A few asks per target, with a pause between them.
  const asks = useRef<Record<string, { n: number; at: number }>>({});
  const [asked, setAsked] = useState<string | null>(null);   // the target last asked for, for the "still busy" note
  const [askNote, setAskNote] = useState("");
  const targetKey = `${target.chart}|${target.kind}|${target.ref}`;
  const askAi = () => {
    const r = asks.current[targetKey] ?? { n: 0, at: 0 };
    if (r.n >= 3) { setAskNote("We've asked the AI a few times for this one. Please try again later."); return; }
    const wait = 20_000 - (Date.now() - r.at);
    if (wait > 0) { setAskNote(`Give it ${Math.ceil(wait / 1000)} seconds before asking again.`); return; }
    asks.current[targetKey] = { n: r.n + 1, at: Date.now() };
    setAskNote(""); setAsked(targetKey);
    forgetReading(profileId, target);
    setAgain((n) => n + 1);
  };
  const stillBusy = asked === targetKey && reading.state === "ready" && reading.data.badge !== "ai";
  const signLevel = load.state === "ready" && load.data.level === "sign";
  const name = titleOf(bundle, target.kind, target.ref);
  const prev = stepTarget(target, -1), next = stepTarget(target, 1);
  const label = (t: InspectTarget) => (t.kind === "planet" ? t.ref : `house ${HOUSE_WORDS[t.ref]}`);
  const arrow = (d: string) => <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d={d} /></svg>;

  return (
    <Sheet open title={name} label="Inspector" size={size} onSize={onSize} onClose={onClose} forceLayout={forceLayout}
      eyebrow={`${target.kind === "planet" ? "Planet" : "House"} · ${signLevel || needsTimeOnly ? "sign level" : target.chart.toUpperCase()}`}
      actions={needsTimeOnly ? undefined : <>
        <button type="button" className="iconbtn" aria-label={`Previous: ${label(prev)}`} onClick={() => onGo(prev)}>{arrow("M15 6l-6 6 6 6")}</button>
        <button type="button" className="iconbtn" aria-label={`Next: ${label(next)}`} onClick={() => onGo(next)}>{arrow("M9 6l6 6-6 6")}</button>
      </>}>
      {needsTimeOnly ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 10, alignItems: "flex-start" }}>
          <p style={{ margin: 0, fontSize: 15, lineHeight: 1.6, color: "var(--text2)" }}>Houses are counted from the rising sign, which needs your birth time. Without it we would be guessing, so we do not show houses.</p>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onAddTime}>Add a birth time</button>
        </div>
      ) : <>
      {note === "D9_NEEDS_TIME" && <p className="hint" style={{ margin: 0 }}>The D9 needs your birth time, so this is what we can say from the sign alone.</p>}
      {load.state === "loading" || load.state === "idle" ? <Skeleton label={`Loading ${name}`} widths={["90%", "60%", "75%", "40%", "70%"]} heading={false} />
        : load.state === "error" ? (
          <div role="alert" style={{ display: "flex", flexDirection: "column", gap: 10, alignItems: "flex-start" }}>
            <p style={{ margin: 0, color: "var(--text2)" }}>{load.error.status === 429 ? "Slow down a moment, then try again." : "We could not load this right now."}</p>
            <button type="button" className="btn btn-ghost btn-sm" onClick={onRetry}>Try again</button>
          </div>
        ) : !bundle ? <p style={{ margin: 0, color: "var(--text2)" }}>This view is not available yet.</p> : (
          <>
            <Tabs<View> label="Inspector views" idBase="insp" value={view} onChange={setView}
              tabs={[{ id: "snapshot", label: "Snapshot" }, { id: "reading", label: "Reading" },
                ...(onAskVeda ? [{ id: "veda" as const, label: "Ask VEDA" }] : [])]} />
            {onAskVeda && (
              <TabPanel idBase="insp" id="veda" value={view}>
                <AskVedaView questions={bundle.questions ?? []} onAsk={onAskVeda} />
              </TabPanel>
            )}
            <TabPanel idBase="insp" id="reading" value={view}>
              <ReadingView target={target} load={reading} onRetry={() => setAgain((n) => n + 1)}
                canAsk={aiOn} onAsk={askAi}
                note={askNote || (stillBusy ? "The free AI models are busy right now, so this is still our reviewed text. Try again in a minute." : "")} />
            </TabPanel>
            <TabPanel idBase="insp" id="snapshot" value={view}>
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            {bundle.summary && <p style={{ margin: 0, fontSize: 16, lineHeight: 1.55, color: "var(--text)" }}>{bundle.summary}</p>}
            {bundle.about && (
              // I5: what this house is about (approved library, D78)
              <div className="about" aria-label="About this house">
                <p>{bundle.about.arena}</p>
                <p className="soft">{bundle.about.healthy} {bundle.about.growth}</p>
              </div>
            )}
            {summaryLines(bundle).map((t, i) => <p key={i} className="about-line">{t}</p>)}
            {load.state === "ready" && (load.data.minute_note || bundle.minute_note) && (
              // D83: calm and specific: what could differ within the birth time's own margin (server wording)
              <div className="minute-note" role="note">
                <span className="eyebrow" style={{ color: "var(--lav)", fontSize: 11 }}>Depends on the birth minute</span>
                <p style={{ margin: 0, fontSize: 13, lineHeight: 1.55, color: "var(--text2)" }}>
                  {[load.data.minute_note, bundle.minute_note].filter(Boolean).join(" ")}
                </p>
              </div>
            )}
            {toSnapshot(bundle).map((g) => (
              <Fragment key={g.id}>
                {g.head && <span style={{ font: "600 16px var(--serif)", color: "var(--lav)", borderTop: "1px solid rgba(255,255,255,.10)", paddingTop: 10 }}>{g.head}</span>}
                <section aria-label={g.title} style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <span className="eyebrow" style={{ color: "var(--muted)", fontSize: 11 }}>{g.title}</span>
                  {g.chips.length > 0 && (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                      {g.chips.map((ch, i) => ch.target
                        ? <ChipLink key={i} label={ch.aria} onClick={() => onGo(ch.target!)}>{ch.label}</ChipLink>
                        : <Chip key={i}>{ch.label}</Chip>)}
                    </div>
                  )}
                  {g.note && <span style={{ fontSize: 13, lineHeight: 1.5, color: "var(--muted)" }}>{g.note}</span>}
                  {g.lines?.map((t, i) => <p key={i} className="group-line">{t}</p>)}
                </section>
              </Fragment>
            ))}
            {signLevel && needsTime(bundle) && (
              <div style={{ display: "flex", flexDirection: "column", gap: 8, padding: 14, borderRadius: 16, border: "1px dashed rgba(201,192,255,.45)", background: "rgba(201,192,255,.05)" }}>
                <span className="eyebrow" style={{ color: "var(--lav)", fontSize: 11 }}>Needs your birth time</span>
                <p style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: "var(--text2)" }}>{needsTime(bundle)}</p>
                <button type="button" className="btn btn-ghost btn-sm" style={{ alignSelf: "flex-start" }} onClick={onAddTime}>Add a birth time</button>
              </div>
            )}
            </div>
            </TabPanel>
          </>
        )}
      </>}
    </Sheet>
  );
}

/** V2: suggested questions for this target (chosen by fixed rules on the server), or a free question. */
function AskVedaView({ questions, onAsk }: { questions: { id: string; text: string }[]; onAsk: AskVeda }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <p style={{ margin: 0, fontSize: 14, lineHeight: 1.6, color: "var(--text2)" }}>
        VEDA is an AI guide that talks this placement through with you, using only your chart's facts.
      </p>
      {questions.length > 0 && (
        <ul aria-label="Suggested questions" style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
          {questions.map((q) => (
            <li key={q.id}><button type="button" className="vq" onClick={() => onAsk(q)}>{q.text}</button></li>
          ))}
        </ul>
      )}
      <button type="button" className="btn btn-ghost btn-sm" style={{ alignSelf: "flex-start" }} onClick={() => onAsk(null)}>Ask your own question</button>
    </div>
  );
}

