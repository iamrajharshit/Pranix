// SPDX-License-Identifier: AGPL-3.0-only
// The opening screen (owner, 15 Dec 2026: option B, "some cool astro figure like Ursa Major").
// A twinkling night sky; three figures from the Vedic sky are drawn star to star in gold, one after
// another: Saptarishi (Ursa Major, with Arundhati beside Vasishtha), Krittika (the Pleiades) and
// Mriga (Orion). Star positions come from their real right ascension and declination, east to the
// left as the sky is seen. Pure SVG and CSS: no images, and a still picture with reduced motion.
import { useEffect, useState } from "react";

type Figure = { name: string; stars: [number, number, number][]; edges: [number, number][]; note?: [number, number, number] };

const FIGURES: Figure[] = [
  {
    // Dubhe, Merak, Phecda, Megrez, Alioth, Mizar (Vasishtha), Alkaid; Alcor (Arundhati) as the note
    name: "Saptarishi · Ursa Major",
    stars: [[163, 76, 2.6], [165, 105, 2.3], [124, 120, 2.2], [107, 102, 1.8], [77, 108, 2.6], [53, 114, 2.4], [34, 145, 2.5]],
    edges: [[0, 1], [1, 2], [2, 3], [3, 0], [3, 4], [4, 5], [5, 6]],
    note: [56, 109, 1.1],
  },
  {
    // Atlas, Pleione, Alcyone, Merope, Maia, Taygeta, Electra
    name: "Krittika · the Pleiades",
    stars: [[48, 118, 2.2], [47, 108, 1.4], [92, 113, 2.8], [122, 131, 2.0], [134, 83, 2.0], [149, 72, 1.6], [158, 112, 2.2]],
    edges: [[1, 0], [0, 2], [2, 3], [3, 6], [6, 5], [5, 4], [4, 2]],
  },
  {
    // Meissa, Betelgeuse, Bellatrix, Alnitak, Alnilam, Mintaka, Saiph, Rigel
    name: "Mriga · Orion",
    stars: [[98, 46, 1.6], [58, 68, 2.8], [119, 76, 2.2], [87, 142, 2.1], [97, 136, 2.2], [105, 129, 2.0], [73, 204, 2.0], [140, 192, 2.8]],
    edges: [[0, 1], [0, 2], [1, 3], [2, 5], [3, 4], [4, 5], [3, 6], [5, 7]],
  },
];
const LINES = ["Gathering your stars", "Aligning the planets", "Reading the sky you were born under", "Almost there"];

// A fixed scatter of background stars (a tiny seeded generator, so every visit looks the same).
const SKY = (() => {
  let s = 7;
  const r = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  return Array.from({ length: 70 }, () => [r() * 200, r() * 230, r() * 0.8 + 0.25, r() * 3] as const);
})();

export default function Opening() {
  const [fig, setFig] = useState(0);
  const [line, setLine] = useState(0);
  useEffect(() => {
    const a = setInterval(() => setFig((f) => (f + 1) % FIGURES.length), 7000);
    const b = setInterval(() => setLine((l) => (l + 1) % LINES.length), 2600);
    return () => { clearInterval(a); clearInterval(b); };
  }, []);
  const f = FIGURES[fig];
  return (
    <div className="opening" style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 14, minHeight: "70vh", paddingBottom: 48 }}>
      <p role="status" className="sr">Opening your map</p>
      <svg width="300" height="345" viewBox="0 0 200 230" aria-hidden="true" style={{ maxWidth: "82vw", height: "auto", overflow: "visible" }}>
        {SKY.map(([x, y, r, d], i) => <circle key={i} className="tw" cx={x} cy={y} r={r} fill={i % 11 ? "#FFF" : "#C9C0FF"} style={{ animationDelay: `${d}s` }} />)}
        <line className="shoot" x1="190" y1="20" x2="206" y2="10" stroke="#FFF" strokeWidth="1.2" strokeLinecap="round" />
        <g key={fig}>
          {f.edges.map(([a, b], i) => (
            <line key={i} className="cline" pathLength={1} x1={f.stars[a][0]} y1={f.stars[a][1]} x2={f.stars[b][0]} y2={f.stars[b][1]}
              stroke="#F4C566" strokeOpacity=".7" strokeWidth=".9" style={{ animationDelay: `${0.3 + i * 0.4}s` }} />
          ))}
          {f.stars.map(([x, y, m], i) => (
            <g key={i} className="cstar" style={{ animationDelay: `${i * 0.15}s` }}>
              <circle cx={x} cy={y} r={m * 3} fill="#F4C566" opacity=".14" />
              <circle className="tw" cx={x} cy={y} r={m} fill="#FFE9B8" style={{ animationDelay: `${i * 0.3}s` }} />
            </g>
          ))}
          {f.note && <circle className="tw" cx={f.note[0]} cy={f.note[1]} r={f.note[2]} fill="#FFE9B8" />}
          <text className="cname" x="100" y="228" textAnchor="middle" fill="#F4C566" fontSize="7.5" letterSpacing="1.6" fontFamily="Inter, sans-serif">{f.name.toUpperCase()}</text>
        </g>
      </svg>
      <p key={line} className="lead ocap" aria-hidden="true" style={{ margin: 0, color: "var(--text2)", font: "400 19px/1.4 var(--serif)", textAlign: "center" }}>{LINES[line]}</p>
    </div>
  );
}
