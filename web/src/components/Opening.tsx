// SPDX-License-Identifier: AGPL-3.0-only
// The "Opening your map" screen (owner, 15 Dec 2026): a light astrolabe instead of plain text.
// Pure SVG with the app's own animations (spin, twinkle, pulse), so it weighs a few kilobytes,
// loads no images, and stands still when the phone asks for reduced motion.
import { PLANET_COLOR } from "../dashboard/config";

const C = 120; // centre of a 240 x 240 view
// Three orbits, each turning at its own pace; the nine planets as small jewel-tone dots on them.
const ORBITS: { r: number; secs: number; reverse?: boolean; planets: [string, number][] }[] = [
  { r: 40, secs: 14, planets: [["Sun", 0], ["Moon", 180]] },
  { r: 62, secs: 22, reverse: true, planets: [["Mercury", 40], ["Venus", 160], ["Mars", 280]] },
  { r: 84, secs: 34, planets: [["Jupiter", 20], ["Saturn", 140], ["Rahu", 230], ["Ketu", 320]] },
];
const STARS: [number, number, number][] = [[18, 30, 1.2], [214, 22, 1], [226, 150, 1.3], [12, 190, 1], [200, 222, 1.1], [60, 8, .9], [150, 232, .9]];

const at = (r: number, deg: number): [number, number] => [C + r * Math.sin((deg * Math.PI) / 180), C - r * Math.cos((deg * Math.PI) / 180)];

export default function Opening({ label = "Opening your map" }: { label?: string }) {
  return (
    <div role="status" className="opening" style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 20, minHeight: "70vh", paddingBottom: 48 }}>
      <svg width="240" height="240" viewBox="0 0 240 240" aria-hidden="true" style={{ maxWidth: "70vw", height: "auto" }}>
        {STARS.map(([x, y, r], i) => <circle key={i} className="tw" cx={x} cy={y} r={r} fill="#FFF" style={{ animationDelay: `${i * 0.4}s` }} />)}
        {/* the zodiac ring: twelve ticks, turning slowly */}
        <g className="wheel" style={{ animationDuration: "60s" }}>
          <circle cx={C} cy={C} r="108" fill="none" stroke="#F4C566" strokeOpacity=".35" />
          {Array.from({ length: 12 }, (_, i) => {
            const [x1, y1] = at(102, i * 30), [x2, y2] = at(114, i * 30);
            return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#F4C566" strokeOpacity=".5" strokeWidth="1.2" />;
          })}
          {Array.from({ length: 12 }, (_, i) => {
            const [x, y] = at(108, i * 30 + 15);
            return <circle key={i} cx={x} cy={y} r="1.3" fill="#F4C566" fillOpacity=".55" />;
          })}
        </g>
        {ORBITS.map((o) => (
          <g key={o.r}>
            <circle cx={C} cy={C} r={o.r} fill="none" stroke="#C9C0FF" strokeOpacity=".16" strokeDasharray="2 5" />
            <g className="wheel" style={{ animationDuration: `${o.secs}s`, animationDirection: o.reverse ? "reverse" : "normal" }}>
              {o.planets.map(([p, deg]) => {
                const [x, y] = at(o.r, deg);
                return <circle key={p} cx={x} cy={y} r={p === "Sun" || p === "Moon" ? 4.2 : 3.4} fill={PLANET_COLOR[p]} stroke="rgba(214,182,110,.6)" strokeWidth=".8" />;
              })}
            </g>
          </g>
        ))}
        {/* the centre: a soft glow and a golden crescent */}
        <circle className="pulse" cx={C} cy={C} r="20" fill="#14143A" stroke="#F4C566" strokeOpacity=".45" />
        <circle cx={C} cy={C} r="9" fill="#F4C566" />
        <circle cx={C + 4.5} cy={C - 3} r="8" fill="#14143A" />
      </svg>
      <p className="lead" style={{ margin: 0, color: "var(--text2)" }}>{label}<span className="dots" aria-hidden="true" /></p>
    </div>
  );
}
