// SPDX-License-Identifier: AGPL-3.0-only
// Grouping, labels, accents and order are frontend configuration keyed by module_id (§9.1).

export interface Group { id: string; numeral: string; title: string; accent: string; blurb: string; cards: { id: string; label: string }[] }

export const GROUPS: Group[] = [
  { id: "g1", numeral: "I", title: "Who you are", accent: "#F4C566", blurb: "Your rising sign, Moon and Sun, the star you were born under, its naming syllable, and a card for today.",
    cards: [{ id: "identity", label: "Who you are" }, { id: "birthstar", label: "Birth star" }, { id: "nameletter", label: "Naming syllable" }, { id: "today", label: "Today" }] },
  { id: "g2", numeral: "II", title: "Your nature", accent: "#6FD6C9", blurb: "The elements, body-mind tendencies and energy centres your chart leans towards, and how you bond.",
    cards: [{ id: "elements", label: "Elemental nature" }, { id: "doshas", label: "Body-mind tendencies" }, { id: "chakras", label: "Energy centres" }, { id: "partnership", label: "Love and partnership" }, { id: "desire", label: "Desire and creativity" }] },
  { id: "g3", numeral: "III", title: "Your path", accent: "#A99CFF", blurb: "What drives you, the season of life you are in, where you can grow and the aims of life your chart favours.",
    cards: [{ id: "motive", label: "Core motive" }, { id: "season", label: "Life season now" }, { id: "growth", label: "Growth edges" }, { id: "aims", label: "Four aims of life" }] },
  { id: "g4", numeral: "IV", title: "Your allies", accent: "#F2A6C0", blurb: "Your deity, colours, days and tree: traditional companions for reflection.",
    cards: [{ id: "deity", label: "Your deity" }, { id: "colors", label: "Power colours" }, { id: "days", label: "Power days" }, { id: "tree", label: "Your sacred tree" }] },
];

export const ORDER = GROUPS.flatMap((g) => g.cards.map((c) => ({ ...c, group: g })));

/** New cards (D93) are shown only when the server's plan includes them: a card whose library text
 *  is still in review is not served on the live site, so it must not sit there as a skeleton. */
export const NEW_CARDS = new Set(["aims", "desire", "tree", "today", "partnership"]);
/** Opt-in cards (D93): loaded only after the person taps Show; never a share image. */
export const OPT_IN = new Set(["desire"]);
const OPT_KEY = "pranix.optin.desire";
/** The opt-in choice stays in this browser only (like the name); storage can be unavailable. */
export function readOptIn(): boolean { try { return localStorage.getItem(OPT_KEY) === "1"; } catch { return false; } }
export function writeOptIn(on: boolean): void { try { if (on) localStorage.setItem(OPT_KEY, "1"); else localStorage.removeItem(OPT_KEY); } catch { /* private mode */ } }
export const shownCard = (id: string, plan: string[]) => (plan.length ? plan.includes(id) : !NEW_CARDS.has(id));

export const SECTION_TITLES: Record<string, string> = {
  strengths: "Strengths", watch_points: "Watch points", try_this: "Try this", about_star: "About the star",
  tradition: "The tradition", variant: "Also possible", other_forms: "Other forms", qualities_to_grow: "Qualities to grow",
  practice: "A practice", this_season: "This season", how_to_use: "Ways to use them", ideas_for_the_day: "Ideas for the day",
  how_we_choose: "How we choose", today: "For today", reflect: "To reflect on",
  growth_edges: "Growth edges", in_daily_life: "In daily life", // D80 structured readings
};
export const SECTION_DOTS = ["#F4C566", "#6FD6C9", "#A99CFF", "#F2A6C0"];

export const HOW: Record<string, string> = {
  identity: "From your rising sign, Moon sign and Sun sign in the sidereal (Lahiri) zodiac.",
  birthstar: "From the nakshatra the Moon occupied at your birth.",
  nameletter: "From the traditional syllable table for your birth star and its quarter.",
  elements: "Our own weighting of planets and signs by element; a heuristic, not a classical measure.",
  doshas: "Our own weighting of planets and signs by dosha; tendencies only, never a diagnosis.",
  chakras: "Each chakra is paired with a planet; its strength comes from that planet's dignity.",
  motive: "From your soul planet (Atmakaraka) and the Rahu-Ketu axis.",
  season: "From the Vimshottari Dasha periods running today.",
  growth: "From quieter energy centres, the Rahu axis and your soul planet's challenge.",
  // D94 E5: the only place the Jaimini terms appear (never card text or the AI's facts).
  partnership: "Built from classical techniques: the planet at the lowest degree within its sign (the Darakaraka) and its place in the Navamsa for the partner you resonate with; the arudha of the twelfth house (the Upapada) for the bond; the house of the seventh lord for where connection grows; the Navamsa rising sign and the lord of its seventh sign for how a lasting bond shapes you; and the sub-periods (Antardashas) of the partnership planets, with Jupiter's transit, for the seasons. A tradition to reflect with, not a forecast.",
  desire: "Venus (what draws you), Mars (how you pursue) and the Moon (how you feel it), each read by its sign's element, and the houses of desire. Style, never a score.",
  aims: "Each aim of life owns three houses (dharma, artha, kama, moksha). We count the planets in each group: our own heuristic, not a classical measure.",
  deity: "Jaimini method: soul planet, its navamsa sign, the twelfth sign from it, and the planet that decides it.",
  colors: "Traditional colours of the planets that guide your chart: rising-sign lord, Moon-sign lord and soul planet.",
  days: "The weekdays of the same guiding planets.",
  today: "The Dasha periods certain for your birth time (down to the third level at most), today's Moon star counted from your birth star (tara bala), and the weekday's colour. A tradition to reflect with, not a forecast.",
  tree: "The tree tradition links with your birth star (nakshatra vriksha). Regional lists differ a little; ours follows a common North Indian list.",
};

/** Royal jewel tones (owner, 15 Dec 2026): kesar, pearl, ruby, emerald, topaz gold, rose quartz,
 *  sapphire, amethyst; the same shades as the colour table (colors-core@1 hex). Draw with gem.ts. */
export const PLANET_COLOR: Record<string, string> = {
  Sun: "#D9902E", Moon: "#EDE6D6", Mars: "#B92540", Mercury: "#1F7A5A", Jupiter: "#D4AF45", Venus: "#D48FA8",
  Saturn: "#325AC0", Rahu: "#7448B8", Ketu: "#8C7BC4",
};
export const ELEMENT_COLOR: Record<string, string> = { Fire: "#F4A300", Earth: "#B7905B", Air: "#9CCBF0", Water: "#6FD6C9", Ether: "#C9C0FF" };
export const DOSHA_COLOR: Record<string, string> = { Vata: "#9CCBF0", Pitta: "#F4A300", Kapha: "#6FD6C9" };

/** Browser-only {{name}} substitution (FR-INS-10); without a name the vocative is removed cleanly. */
/** Browser-only name substitution (rule 10): at most once per card, as a sentence-opening vocative. */
export function withName(text: string, name: string, used = { done: false }): string {
  return text.replace(/\{\{name\}\}, (\w)/g, (_, c: string) => {
    if (name && !used.done) { used.done = true; return `${name}, ${c}`; }
    return c.toUpperCase();
  });
}
