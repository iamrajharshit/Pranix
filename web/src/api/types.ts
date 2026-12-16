// SPDX-License-Identifier: AGPL-3.0-only
// Types mirroring the backend JSON (contracts in backend/src/pranix). Only fields the UI reads.

export type Dignity = "exalted" | "own" | "friend" | "neutral" | "enemy" | "debilitated" | null;
export interface Planet {
  id: string; sign: string | null; deg_in_sign: number | null; house: number | null;
  retrograde: boolean | null; dignity: Dignity; nakshatra: string | null; pada: number | null; vargottama: boolean | null;
}
export interface Lagna { sign: string; deg_in_sign: number; nakshatra: string; pada: number; vargottama: boolean }
export interface House { house: number; sign: string }
export interface D9Planet { id: string; sign: string; house: number; retrograde: boolean; dignity: Dignity }
// start is null on the period running at birth (D86 C1: the birth instant never leaves the server);
// period_start (when that period itself began) is only for drawing bars, never printed.
export interface DashaPeriod { lord: string; level: number; start: string | null; end: string; path: string; from_birth?: boolean; period_start?: string; contains_now?: boolean; cycle?: number /* D84: absent means the first run */ }

/** For drawing only: where a bar segment begins. */
export const begins = (p: DashaPeriod): string => p.start ?? p.period_start ?? p.end;
/** The Dasha tab (owner, 15 Dec 2026): the period running now at one level. Named only when it is
 *  the same across the birth time's margin; otherwise `lord` is null and `possible` may hold the
 *  two planets it lies between. `shift_days`: how far its dates can move with the birth minute. */
export type DashaNowLevel = { level: number; name: string; certain: boolean; lord: string | null; possible?: string[] }
  & Partial<Omit<DashaPeriod, "lord" | "level">> & { shift_days?: number };
export interface DashaNow { as_of: string; levels: DashaNowLevel[] }
// D95: seasons for connection, as months ("YYYY-MM") in the viewer's zone; never sent to the AI.
export type SeasonStatus = "shown" | "under_18" | "parts_uncertain" | "none_ahead" | "needs_closer_time";
export interface Season { kind: "meeting" | "commitment"; start: string; end: string; active: boolean; jupiter: { start: string; end: string }[] }
export interface PartnershipSeasons {
  status: SeasonStatus; seasons: Season[]; horizon_end: string;
  text: { title: string; meeting: string; commitment: string; jupiter: string; jupiter_explain: string; needs_closer_time: string; line: string };
}
export interface Swatch { name: string; hex: string; planets: string[]; roles: string[]; kind: string; dark: boolean }
export interface Syllable { pada: number; latin: string; deva: string }
export interface Fact { label: string; target: { kind: string; ref: string; chart: "d1" | "d9" | "none" } }

export type Aim = "dharma" | "artha" | "kama" | "moksha";
export interface DesireFacet { planet: string; sign: string; element: string }

export interface Master {
  meta: { schema_version: string; birth_time_known: boolean; ayanamsa_value: number; ephemeris_mode: string; ruleset: { id: string; version: number }; dasha_year_days: number };
  identity: { lagna: { sign: string; lord: string; deg_in_sign: number } | null; moon: { sign: string } | null; sun: { sign: string } | null };
  nakshatra: { number: number; name: string; pada: number | null; lord: string; deity: string; symbol: string } | null;
  naming: { nakshatra: string; pada: number | null; syllables: Syllable[]; alternatives: { nakshatra: string; syllables: Syllable[] }[] };
  d1: { lagna: Lagna | null; houses: House[] | null; planets: Planet[] };
  d9: { lagna: { sign: string }; houses: House[]; planets: D9Planet[] } | null;
  purpose: { atmakaraka: string | null; rahu_ketu_axis: { rahu_house: number; ketu_house: number } | null };
  ishta_devta: { main: string; others: string[]; deciding_planet: string; time_sensitive: boolean } | null;
  colors: { swatches: Swatch[] } | null;
  days: { items: { weekday: string; planets: string[]; roles: string[] }[] } | null;
  elements: { percent: Record<string, number> } | null;
  doshas: { percent: Record<string, number>; label: string; dominant: string[] } | null;
  chakras: { id: string; planet: string; dignity: Dignity; class: "dominant" | "balanced" | "low_activity" }[] | null;
  dasha: { as_of: string; active_chain: DashaPeriod[] | null };
  // D93: the four aims of life; null without a birth time (needs houses). Optional: older charts lack it.
  // D93: Desire and creativity (opt-in): planets read by element; a facet that is not certain is null.
  // D94: each part only when certain across the birth time's margin.
  // D95: the partner's Navamsa sign, where connection often grows, and the Navamsa layer; each only when certain.
  partnership?: { partner: { planet: string } | null; bond: { sign: string; second_sign: string } | null;
    partner_navamsa?: { sign: string } | null; setting?: { house: number; planet: string } | null;
    navamsa_bond?: { lagna_sign: string; seventh_lord: string } | null } | null;
  desire?: {
    draws: DesireFacet | null; pursues: DesireFacet | null; feels: DesireFacet | null;
    where: { houses: Record<string, string[]>; lead: number[] } | null;
    sacral: { planet: string; class: "dominant" | "balanced" | "low_activity" } | null;
  } | null;
  // D93: the tree tradition links with the birth star; both trees when the star changed that day.
  // D93: Today: only the Dasha levels certain across the birth-time margin, the tara, the day's colour.
  today?: { date: string; weekday: string; periods: { level: number; lord: string }[];
    tara: { number: number; name: string; today_star: string } | null;
    colour: { name: string; hex: string; planet: string } } | null;
  tree?: { nakshatra: string; name: string; regional: string; botanical: string; alternatives: { nakshatra: string; name: string; regional: string; botanical: string }[] } | null;
  aims?: { groups: { aim: Aim; houses: number[]; planets: string[] }[]; lead: Aim[]; label: "one" | "shared" | "spread"; minute_sensitive: boolean } | null;
  facts: Record<string, Fact>;
  flags: {
    near_boundary: string[];
    time_sensitive: { fact_id: string; values: string[] }[];
    minute_window?: number | null;                                 // D83: the birth time's margin in minutes
    minute_sensitive?: { fact_id: string; values: string[] }[];    // D83: signs that could differ within it
  };
}

export interface Profile { profile_id: string; expires_at: string; master: Master }

export type CardState = "ready" | "fallback" | "error" | "unavailable";
export interface Section { kind: string; items: string[] }
export interface Entry { ref: string; title: string; text: string; tags?: string[]; source?: string }
export interface InsightCard {
  module_id: string; headline: string; summary: string; detail: string; sections: Section[]; entries?: Entry[];
  badge: "curated" | "ai"; fact_ids: string[]; state: CardState; reason: string | null; degraded: boolean; chart_ref?: string;
  /** D80: one open question to sit with (AI readings only). */
  reflect?: string | null;
}

export interface Place { place_id: string; name: string; admin1: string | null; country: string; lat: number; lon: number; tz: string }
export interface Nearest { place: Place | null; tz: string; distance_km: number | null }
export interface Problem { code: string; message: string; retry_after: number | null; reset_at: string | null; request_id: string;
  options?: { disambiguation: "earlier" | "later"; utc: string }[] }
