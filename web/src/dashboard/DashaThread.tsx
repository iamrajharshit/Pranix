// SPDX-License-Identifier: AGPL-3.0-only
// The Dasha tab while its periods load, and when they could not be loaded (owner, 16 Dec 2026,
// option C "Thread of time"): the nine lords in their Vimshottari order as glossy gems on the life
// bar's gold thread, a light travelling along it so each gem glints as it passes, and a few stars
// twinkling on the panel's own night sky. Gem size follows the length of each lord's period.
// Still and without the light when the viewer asks for reduced motion.
import { PLANET_COLOR } from "./config";
import { gem } from "./gem";

const ORDER: [string, number][] = [
  ["Ketu", 7], ["Venus", 20], ["Sun", 6], ["Moon", 10], ["Mars", 7], ["Rahu", 18], ["Jupiter", 16], ["Saturn", 19], ["Mercury", 17],
];
export const WALK_S = 4.5; // one pass of the light, left to right; each glint peaks as it arrives
// Fixed, hand-placed stars (left %, top %, size px, twinkle s, delay s), so the sky never jumps.
const STARS: [number, number, number, number, number][] = [
  [4, 18, 2, 3.1, 0], [11, 72, 1.5, 2.6, 1.2], [18, 34, 1, 3.8, .4], [24, 82, 2, 2.9, 2.1], [31, 12, 1.5, 3.3, 1.7],
  [38, 64, 1, 2.4, .9], [44, 22, 2.5, 4.1, 2.6], [52, 86, 1.5, 3, .2], [57, 8, 1, 2.7, 1.4], [63, 70, 2, 3.6, 2.9],
  [69, 26, 1.5, 2.5, .6], [76, 80, 1, 3.2, 1.9], [82, 14, 2, 3.9, .3], [88, 60, 1.5, 2.8, 2.4], [94, 30, 1, 3.4, 1.1],
  [97, 84, 2, 3, 2.2], [8, 48, 1, 2.9, 3.1], [91, 46, 1, 3.5, .8],
];

export default function DashaThread({ failed = false, onRetry }: { failed?: boolean; onRetry?(): void }) {
  return (
    <div className="dthread" data-failed={failed || undefined}>
      <div className="dthread-sky" aria-hidden="true">
        {STARS.map(([x, y, s, d, delay], i) => (
          <i key={i} style={{ left: `${x}%`, top: `${y}%`, width: s, height: s, animationDuration: `${d}s`, animationDelay: `${delay}s` }} />
        ))}
      </div>
      <div className="dthread-line" aria-hidden="true">
        <span className="dthread-gold" />
        {ORDER.map(([lord, years], i) => {
          const size = Math.round(12 + (years - 6) * (10 / 14)); // 12 px for the Sun's six years, 22 px for Venus's twenty
          return (
            <span key={lord} className="dthread-gem" style={{ left: `${(i / (ORDER.length - 1)) * 100}%`, animationDelay: `${((i / (ORDER.length - 1)) * WALK_S - 0.18).toFixed(2)}s` }}>
              <span style={gem(PLANET_COLOR[lord], size)} />
            </span>
          );
        })}
        <span className="dthread-light" />
      </div>
      <p className="dthread-text" role="status">{failed ? "Your periods are still aligning." : "Reading your periods…"}</p>
      {failed && onRetry && <button type="button" className="btn btn-ghost btn-sm" onClick={onRetry}>Try again</button>}
    </div>
  );
}
