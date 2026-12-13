// SPDX-License-Identifier: AGPL-3.0-only
// The Inspector's Reading tab (I6): renders what the server sends, curated or AI-phrased (the badge
// says which). No astrology here and no text of our own beyond section titles and status lines.
import { Skeleton, SourceBadge } from "../../ui";
import type { ReadingLoad } from "./api";
import type { InspectTarget } from "./urlState";

export function ReadingView({ target, load, onRetry, canAsk = false, onAsk, note = "" }: {
  target: InspectTarget; load: ReadingLoad; onRetry(): void;
  canAsk?: boolean; onAsk?(): void; note?: string;   // D92: ask the AI again for a curated reading
}) {
  if (load.state === "error") {
    const s = load.error.status;
    const text = s === 503 ? "The reading is unavailable right now. The Snapshot is complete."
      : s === 429 ? "Slow down a moment, then try again."
      : s === 410 ? "Your map has expired. Reopen it from the start to read it again."
      : "We could not load the reading right now.";
    return (
      <div role="alert" style={{ display: "flex", flexDirection: "column", gap: 10, alignItems: "flex-start" }}>
        <p style={{ margin: 0, color: "var(--text2)" }}>{text}</p>
        {s !== 410 && <button type="button" className="btn btn-ghost btn-sm" onClick={onRetry}>Try again</button>}
      </div>
    );
  }
  if (load.state !== "ready") {
    return <Skeleton label="Writing the reading" widths={["70%", "100%", "92%", "96%", "60%", "85%"]} />;
  }
  const r = load.data;
  const ideas = r.try_this ?? [];
  const ai = r.badge === "ai";
  const other = r.chart === "d1" ? "D9" : "D1";
  const sections: [string, string | null | undefined][] = [
    [target.kind === "house" ? "Its lord" : "Its lord and chain", r.lord_and_chain],
    [target.kind === "house" ? "Who is here and who looks at it" : "Who it meets", r.interactions],
    [`In the ${other}`, r.bridge],
  ];
  return (
    <article className="reading" aria-label="Reading" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
        <SourceBadge ai={ai} canAsk={canAsk} onAsk={onAsk} />
        <span style={{ fontSize: 13, color: "var(--muted)" }}>
          {ai ? "Worded by AI from your chart facts, then checked by our rules."
            : canAsk ? "Written from our reviewed library. Tap Curated to ask the AI to word it." : "Written from our reviewed library."}
        </span>
      </div>
      {note && <p role="status" style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: "var(--lav)" }}>{note}</p>}
      <h3 style={{ margin: 0, font: "600 20px/1.35 var(--serif)", color: "#fff" }}>{r.headline}</h3>
      <p style={{ margin: 0, fontSize: 15, lineHeight: 1.65, color: "var(--text)" }}>{r.core}</p>
      {sections.filter(([, text]) => !!text).map(([title, text]) => (
        <section key={title} aria-label={title} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span className="eyebrow" style={{ color: "var(--muted)", fontSize: 11 }}>{title}</span>
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.6, color: "var(--text2)" }}>{text}</p>
        </section>
      ))}
      {ideas.length > 0 && (
        <section aria-label="Try this" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span className="eyebrow" style={{ color: "var(--lav)", fontSize: 11 }}>Try this</span>
          <ul style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 4 }}>
            {ideas.map((t) => <li key={t} style={{ fontSize: 14, lineHeight: 1.55, color: "var(--text2)" }}>{t}</li>)}
          </ul>
        </section>
      )}
    </article>
  );
}
