// SPDX-License-Identifier: AGPL-3.0-only
// Royal jewel tones with a gem finish (owner, 15 Dec 2026, option C): a soft highlight at the top
// left, the stone's own colour, a deeper edge, and a thin antique-gold rim, so even onyx and
// sapphire stand out on the dark navy cards. Shades only: the colour names stay the tradition's.
import type { CSSProperties } from "react";

const RIM = "rgba(214,182,110,.75)";

function mix(hex: string, to: string, p: number): string {
  const a = parseInt(hex.slice(1), 16), b = parseInt(to.slice(1), 16);
  const ch = [16, 8, 0].map((s) => Math.round(((a >> s) & 255) * (1 - p) + ((b >> s) & 255) * p));
  return "#" + ch.map((x) => x.toString(16).padStart(2, "0")).join("");
}

/** Relative luminance (WCAG), 0 to 1. */
export function luminance(hex: string): number {
  const n = parseInt(hex.slice(1), 16);
  const [r, g, b] = [16, 8, 0].map((s) => {
    const c = ((n >> s) & 255) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export const INK_DARK = "#14112A";
export const INK_LIGHT = "#FFF7E8";

/** WCAG contrast ratio between two colours. */
export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

/** Text that reads on a jewel: whichever of dark ink or warm white contrasts more. */
export function inkOn(hex: string): string {
  return contrast(hex, INK_DARK) >= contrast(hex, INK_LIGHT) ? INK_DARK : INK_LIGHT;
}

/** The gem finish for a round swatch or dot. `size` in px; small dots get a thinner rim. */
export function gem(hex: string, size: number, glow = true): CSSProperties {
  return {
    width: size, height: size, borderRadius: "50%", flex: "none",
    background: `radial-gradient(circle at 32% 28%, ${mix(hex, "#ffffff", 0.45)} 0%, ${hex} 52%, ${mix(hex, "#000000", 0.35)} 100%)`,
    border: `${size >= 24 ? 1.5 : 1}px solid ${RIM}`,
    boxShadow: glow ? `0 0 ${Math.round(size / 3)}px ${hex}66` : "none",
  };
}

/** The same finish for a bar or chip: lit from the top, deeper at the bottom. */
export function gemBar(hex: string): CSSProperties {
  return { background: `linear-gradient(180deg, ${mix(hex, "#ffffff", 0.22)} 0%, ${hex} 55%, ${mix(hex, "#000000", 0.25)} 100%)`, color: inkOn(hex) };
}
