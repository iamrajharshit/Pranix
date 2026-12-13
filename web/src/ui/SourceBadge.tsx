// SPDX-License-Identifier: AGPL-3.0-only
// The badge that says where a reading's words came from (D92). "AI-phrased" is a label. "Curated" is a
// label too, unless the AI was tried and couldn't answer (free limits, a busy model): then it's a button
// that asks the AI again for this one reading. The reviewed text stays on screen while it asks.
export function SourceBadge({ ai, canAsk = false, asking = false, onAsk }: {
  ai: boolean;
  canAsk?: boolean;
  asking?: boolean;
  onAsk?(): void;
}) {
  if (ai) return <span className="badge b-ai">AI-phrased</span>;
  if (!canAsk || !onAsk) return <span className="badge b-cur">Curated</span>;
  return (
    <button type="button" className="badge b-cur badge-ask" onClick={onAsk} disabled={asking} aria-busy={asking}
      aria-label={asking ? "Asking the AI to word this" : "Curated. Ask the AI to word this"}
      title={asking ? undefined : "Ask the AI to word this from your chart facts"}>
      {asking ? <>Asking AI<span className="dots" aria-hidden="true" /></> : <>Curated <span aria-hidden="true">· Ask AI ✦</span></>}
    </button>
  );
}
