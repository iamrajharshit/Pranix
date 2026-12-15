// SPDX-License-Identifier: AGPL-3.0-only
// D95: seasons for connection. The months come from the engine (/partnership/seasons); this file only
// draws them, so no date ever passes through the AI. The chip and the panel share one request per
// profile. Nothing is drawn unless the server says "shown"; "needs_closer_time" shows its note in the
// reading only. Under 18, a part of the card not certain (its own note explains), or no season in the
// next ten years: nothing at all, chip included.
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { PartnershipSeasons, Season } from "../api/types";
import { gem } from "./gem";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const KIND_COLOR: Record<Season["kind"], string> = { meeting: "#D48FA8", commitment: "#D4AF45" }; // Venus rose, Jupiter gold

/** "2027-03" → "Mar 2027": every month carries its year (review sheet v4, J7). */
export function monthLabel(ym: string): string {
  const [y, m] = ym.split("-").map(Number);
  return `${MONTHS[m - 1]} ${y}`;
}

const span = (a: string, b: string) => `${monthLabel(a)} – ${monthLabel(b)}`;
const index = (ym: string) => { const [y, m] = ym.split("-").map(Number); return y * 12 + m - 1; };

const cache = new Map<string, Promise<PartnershipSeasons | null>>();
export function clearSeasons(): void { cache.clear(); }

function load(profileId: string): Promise<PartnershipSeasons | null> {
  let p = cache.get(profileId);
  if (!p) {
    p = api.partnershipSeasons(profileId).catch(() => { cache.delete(profileId); return null; });
    cache.set(profileId, p);
  }
  return p;
}

function useSeasons(profileId: string): PartnershipSeasons | null {
  const [data, setData] = useState<PartnershipSeasons | null>(null);
  useEffect(() => {
    let live = true;
    void load(profileId).then((d) => { if (live) setData(d); });
    return () => { live = false; };
  }, [profileId]);
  return data;
}

/** The face chip: the season running now, else the next one. Hidden whenever the seasons are. */
export function SeasonChip({ profileId }: { profileId: string }) {
  const d = useSeasons(profileId);
  if (!d || d.status !== "shown" || d.seasons.length === 0) return null;
  const s = d.seasons.find((x) => x.active) ?? d.seasons[0];
  const text = s.active ? `Season now · until ${monthLabel(s.end)}` : `Next season · ${span(s.start, s.end)}`;
  return (
    <p className="season-chip" title={d.text[s.kind]}>
      <span aria-hidden="true" style={gem(KIND_COLOR[s.kind], 10)} />
      <span>{text}</span>
    </p>
  );
}

/** The panel in the full reading, in the Dasha tab's style: one row per season on a gold thread. */
export function SeasonsPanel({ profileId, accent }: { profileId: string; accent: string }) {
  const d = useSeasons(profileId);
  if (!d || (d.status !== "shown" && d.status !== "needs_closer_time")) return null;
  const head = <h3 style={{ margin: 0, font: "600 28px var(--serif)", color: "#fff" }}>{d.text.title}</h3>;
  if (d.status === "needs_closer_time" || d.seasons.length === 0) {
    return (
      <section className="rise seasons" style={{ animationDelay: ".26s" }}>
        {head}
        <p className="seasons-note">{d.text.needs_closer_time}</p>
      </section>
    );
  }
  const anyJupiter = d.seasons.some((s) => s.jupiter.length > 0);
  return (
    <section className="rise seasons" style={{ animationDelay: ".26s" }}>
      {head}
      <ul className="season-list" aria-label="Your seasons for connection">
        {d.seasons.map((s) => {
          const from = index(s.start), months = index(s.end) - from + 1;
          return (
            <li key={`${s.kind}-${s.start}`} className={`season ${s.active ? "now" : ""}`}>
              <span className="season-node" aria-hidden="true"><span style={gem(KIND_COLOR[s.kind], s.active ? 18 : 14)} /></span>
              <span className="season-kind">{d.text[s.kind]}{s.active && <span className="season-now" style={{ borderColor: accent }}>Now</span>}</span>
              <span className="season-dates">{span(s.start, s.end)}</span>
              <span className="season-track" aria-hidden="true">
                <span style={{ background: KIND_COLOR[s.kind] }} />
                {s.jupiter.map((j) => (
                  <span key={j.start} className="season-jupiter"
                    style={{ left: `${((index(j.start) - from) / months) * 100}%`, width: `${((index(j.end) - index(j.start) + 1) / months) * 100}%` }} />
                ))}
              </span>
              {s.jupiter.length > 0 && <span className="season-support">{d.text.jupiter}: {s.jupiter.map((j) => span(j.start, j.end)).join("; ")}</span>}
            </li>
          );
        })}
      </ul>
      {anyJupiter && <p className="seasons-note">{d.text.jupiter_explain}</p>}
      <p className="seasons-line">{d.text.line}</p>
    </section>
  );
}
