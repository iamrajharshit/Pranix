// SPDX-License-Identifier: AGPL-3.0-only
// Card visuals come from the Master JSON, never from text (QA-13): numbers on screen are engine output.
import { begins, type Master } from "../api/types";
import { DeitySymbol, StarGlyph } from "../components/Art";
import { DOSHA_COLOR, ELEMENT_COLOR, PLANET_COLOR } from "./config";
import { gem, gemBar } from "./gem";

const WEEK = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const AIM_NAME: Record<string, string> = { dharma: "Dharma", artha: "Artha", kama: "Kama", moksha: "Moksha" };
const ABBR: Record<string, string> = { Sun: "Su", Moon: "Mo", Mars: "Ma", Mercury: "Me", Jupiter: "Ju", Venus: "Ve", Saturn: "Sa", Rahu: "Ra", Ketu: "Ke" };
const CHAKRA_NAME: Record<string, string> = { muladhara: "Root", svadhisthana: "Sacral", manipura: "Navel", anahata: "Heart", vishuddha: "Throat", ajna: "Brow", sahasrara: "Crown" };

function Bars({ pct, colors }: { pct: Record<string, number>; colors: Record<string, string> }) {
  const order = Object.keys(pct).sort((a, b) => pct[b] - pct[a]);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 7, width: "100%" }}>
      {order.map((k) => (
        <div key={k} style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 13 }}>
          <span style={{ width: 62, color: "#E2DEF7" }}>{k}</span>
          <div className="bar"><span style={{ width: `${pct[k]}%`, background: colors[k] }} /></div>
          <span style={{ width: 36, textAlign: "right", color: "#fff", fontWeight: 600 }}>{pct[k]}%</span>
        </div>
      ))}
    </div>
  );
}

export default function CardVisual({ id, m, name }: { id: string; m: Master; name: string }) {
  switch (id) {
    case "identity": {
      const trio = [["Rising", m.identity.lagna?.sign, 30], ["Moon", m.identity.moon?.sign, 38], ["Sun", m.identity.sun?.sign, 46]] as const;
      return (
        <div style={{ display: "flex", gap: 14, alignItems: "flex-end", justifyContent: "center", width: "100%" }}>
          {trio.map(([k, v, s]) => (
            <div key={k} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6, minWidth: 78 }}>
              <span className="pulse" style={v ? gem(k === "Sun" ? PLANET_COLOR.Sun : k === "Moon" ? PLANET_COLOR.Moon : "#C9A24A", s)
                : { width: s, height: s, borderRadius: "50%", background: "transparent", border: "1px dashed #B8B3D6" }} />
              <span style={{ fontSize: 12, color: "var(--muted)" }}>{k}</span>
              <span style={{ fontSize: 13, color: "#fff", fontWeight: 600 }}>{v ?? "needs time"}</span>
            </div>
          ))}
        </div>
      );
    }
    case "birthstar": {
      const n = m.nakshatra;
      const alt = m.flags.time_sensitive.find((t) => t.fact_id === "moon.nakshatra")?.values;
      return (
        <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
          {n && <StarGlyph name={n.name} />}
          <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <span style={{ font: "600 24px var(--serif)", color: "#fff" }}>{n ? n.name : alt?.join(" or ")}</span>
            <span style={{ fontSize: 13, color: "var(--text2)" }}>{n ? `${n.symbol} · ruled by ${n.lord}` : "The Moon changed star that day"}</span>
            {n && <span style={{ fontSize: 12, color: "var(--muted)" }}>Symbolic pattern</span>}
          </div>
        </div>
      );
    }
    case "nameletter": {
      const nm = m.naming;
      const norm = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/aa/g, "a").replace(/ee/g, "i").replace(/oo/g, "u");
      const match = name ? nm.syllables.find((s) => norm(name).startsWith(norm(s.latin))) : undefined; // browser only (NFR-PRIV-07)
      return (
        <div style={{ display: "flex", flexDirection: "column", gap: 8, alignItems: "center" }}>
          <div style={{ display: "flex", gap: 10, alignItems: "center" }} role="img" aria-label={`Syllables of ${nm.nakshatra}: ${nm.syllables.map((s) => s.latin).join(", ")}${nm.pada ? `; yours is ${nm.syllables[nm.pada - 1].latin}` : ""}`}>
            {nm.syllables.map((s) => {
              const mine = nm.pada === s.pada;
              return (
                <div key={s.pada} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
                  <span style={{ width: 52, height: 52, borderRadius: "50%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", font: "600 18px/1 var(--serif)",
                    color: mine ? "#1A1226" : "#fff", background: mine ? "#F4C566" : "rgba(255,255,255,.06)", border: mine ? "none" : "1px solid rgba(255,255,255,.25)", boxShadow: mine ? "0 0 16px rgba(244,197,102,.7)" : "none" }}>
                    <span>{s.deva}</span><span style={{ fontSize: 11, fontFamily: "var(--sans)" }}>{s.latin}</span>
                  </span>
                </div>
              );
            })}
          </div>
          {match && <span style={{ fontSize: 12, color: "var(--gold-l)" }}>Your name begins with {match.latin}, a nice echo of the tradition.</span>}
        </div>
      );
    }
    case "elements": return m.elements ? <Bars pct={m.elements.percent} colors={ELEMENT_COLOR} /> : null;
    case "doshas": return m.doshas ? <Bars pct={m.doshas.percent} colors={DOSHA_COLOR} /> : null;
    case "chakras":
      return m.chakras ? (
        <div style={{ display: "flex", gap: 8, alignItems: "flex-end", justifyContent: "center", width: "100%" }}>
          {m.chakras.map((c) => {
            const s = c.class === "dominant" ? 30 : c.class === "balanced" ? 22 : 16;
            return (
              <div key={c.id} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6, width: 40 }}>
                <span style={{ width: s, height: s, borderRadius: "50%", background: c.class === "low_activity" ? "transparent" : "#6FD6C9",
                  border: c.class === "low_activity" ? "1px dashed #6FD6C9" : "none", boxShadow: c.class === "dominant" ? "0 0 14px #6FD6C9" : "none" }} />
                <span style={{ fontSize: 10, color: "var(--text2)", textAlign: "center" }}>{CHAKRA_NAME[c.id]}</span>
              </div>
            );
          })}
        </div>
      ) : null;
    case "motive": {
      const ak = m.purpose.atmakaraka, ax = m.purpose.rahu_ketu_axis;
      return (
        <svg width="240" height="88" viewBox="0 0 240 88" role="img" aria-label={`Soul planet ${ak ?? "unknown"}${ax ? `, Rahu in house ${ax.rahu_house}` : ""}`}>
          {ax && <><line x1="20" y1="72" x2="220" y2="16" stroke="#C9C0FF" strokeOpacity=".6" strokeDasharray="4 4" />
            <circle cx="20" cy="72" r="5" fill="#C9C0FF" /><text x="30" y="84" fill="#D5D0EE" fontSize="11" fontFamily="Inter">Ketu</text>
            <circle cx="220" cy="16" r="5" fill="#C9C0FF" /><text x="176" y="12" fill="#D5D0EE" fontSize="11" fontFamily="Inter">Rahu</text></>}
          <circle cx="120" cy="44" r="16" fill="#A99CFF" className="pulse" />
          <text x="120" y="80" textAnchor="middle" fill="#fff" fontSize="12" fontFamily="Inter" fontWeight="600">{ak}</text>
        </svg>
      );
    }
    case "season": {
      const ch = m.dasha.active_chain;
      if (!ch) return null;
      const now = Date.now();
      return (
        <div style={{ display: "flex", flexDirection: "column", gap: 10, width: "100%" }}>
          <span style={{ fontSize: 11, color: "var(--faint)", alignSelf: "flex-end" }}>As of {new Date(m.dasha.as_of).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}</span>
          {ch.slice(0, 2).map((p) => {
            const s = new Date(begins(p)).getTime(), e = new Date(p.end).getTime();
            return (
              <div key={p.path} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}><span style={{ color: "#fff", fontWeight: 600 }}>{p.lord}</span>
                  <span style={{ color: "var(--muted)" }}>{p.from_birth ? "Birth" : new Date(begins(p)).getFullYear()} to {new Date(p.end).getFullYear()}</span></div>
                <div className="bar"><span style={{ width: `${Math.min(100, Math.max(0, ((now - s) / (e - s)) * 100))}%`, background: "#A99CFF" }} /></div>
              </div>
            );
          })}
        </div>
      );
    }
    case "growth":
      return <svg width="220" height="88" viewBox="0 0 220 88" aria-hidden="true"><path d="M10 78 Q 70 70 100 46 T 210 10" fill="none" stroke="#6FD6C9" strokeWidth="2" strokeDasharray="5 5" /><circle cx="10" cy="78" r="4" fill="#6FD6C9" /><circle cx="100" cy="46" r="5" fill="#6FD6C9" className="pulse" /><circle cx="210" cy="10" r="6" fill="#F4C566" className="tw" /></svg>;
    case "partnership": {
      // Three gems on a gold thread, like the Dasha tab: the partner planet, then the bond's sign
      // and the sign that keeps it steady (coloured by element). A dashed ring where not certain.
      const p = m.partnership;
      if (!p) return null;
      const ELEMENT_OF = ["Fire", "Earth", "Air", "Water"];
      const SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"];
      const signColour = (s: string) => ELEMENT_COLOR[ELEMENT_OF[SIGNS.indexOf(s) % 4]];
      const nodes = [
        { label: "Partner", value: p.partner?.planet, colour: p.partner ? PLANET_COLOR[p.partner.planet] : "" },
        { label: "Bond", value: p.bond?.sign, colour: p.bond ? signColour(p.bond.sign) : "" },
        { label: "Steady", value: p.bond?.second_sign, colour: p.bond ? signColour(p.bond.second_sign) : "" },
      ];
      const aria = "Love and partnership: " + nodes.map((n) => `${n.label.toLowerCase()} ${n.value ?? "not certain"}`).join("; ");
      return (
        <div role="img" aria-label={aria} style={{ position: "relative", display: "flex", justifyContent: "space-around", alignItems: "flex-start", width: "100%", maxWidth: 300 }}>
          <span aria-hidden="true" style={{ position: "absolute", left: "16%", right: "16%", top: 15, height: 2, background: "rgba(214,182,110,.35)" }} />
          {nodes.map((n) => (
            <div key={n.label} style={{ position: "relative", display: "flex", flexDirection: "column", alignItems: "center", gap: 6, width: 80 }}>
              {n.value ? <span style={gem(n.colour, 32)} /> : <span style={{ width: 32, height: 32, borderRadius: "50%", border: "1.5px dashed rgba(214,182,110,.6)", background: "#0e0e2b" }} />}
              <span style={{ fontSize: 12, color: "#fff", fontWeight: 600 }}>{n.value ?? "Not certain"}</span>
              <span style={{ fontSize: 11, color: "var(--text2)" }}>{n.label}</span>
            </div>
          ))}
        </div>
      );
    }
    case "desire": {
      const d = m.desire;
      if (!d) return null;
      const rows = [["Draws", d.draws], ["Pursues", d.pursues], ["Feels", d.feels]] as const;
      return (
        <div role="img" aria-label={`Desire and creativity: ${rows.filter(([, f]) => f).map(([k, f]) => `${k.toLowerCase()} ${f!.element.toLowerCase()} (${f!.planet})`).join(", ")}`}
          style={{ display: "flex", gap: 14, justifyContent: "center", alignItems: "flex-end", width: "100%" }}>
          {rows.filter(([, f]) => f).map(([k, f]) => (
            <div key={k} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
              <span style={{ width: 26, height: 26, borderRadius: "50%", background: ELEMENT_COLOR[f!.element], boxShadow: `0 0 14px ${ELEMENT_COLOR[f!.element]}` }} />
              <span style={{ fontSize: 12, color: "#fff", fontWeight: 600 }}>{k}</span>
              <span style={{ fontSize: 11, color: "var(--text2)" }}>{f!.element} · {f!.planet}</span>
            </div>
          ))}
        </div>
      );
    }
    case "today": {
      const t = m.today;
      if (!t) return null;
      const lords = t.periods.map((p) => p.lord);
      const label = `Today, ${t.weekday}: colour ${t.colour.name.toLowerCase()}`
        + (lords.length ? `; periods ${lords.join(", ")}` : "") + (t.tara ? `; Moon in ${t.tara.today_star}` : "");
      return (
        <div role="img" aria-label={label} style={{ display: "flex", gap: 18, alignItems: "center", justifyContent: "center", width: "100%", flexWrap: "wrap" }}>
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
            <span className="pulse" style={gem(t.colour.hex, 34)} />
            <span style={{ fontSize: 12, color: "#fff", fontWeight: 600 }}>{t.weekday}</span>
            <span style={{ fontSize: 11, color: "var(--text2)" }}>{t.colour.name}</span>
          </div>
          {lords.length > 0 && (
            <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
              {lords.map((l, i) => (
                <span key={l + i} style={{ display: "flex", alignItems: "center", gap: 4 }}>
                  {i > 0 && <span style={{ color: "var(--muted)", fontSize: 12 }}>›</span>}
                  <span title={l} style={{ padding: "3px 8px", borderRadius: 999, fontSize: 12, fontWeight: 600, border: "1px solid rgba(214,182,110,.6)", ...gemBar(PLANET_COLOR[l]) }}>{ABBR[l]}</span>
                </span>
              ))}
            </div>
          )}
          {t.tara && (
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
              <span style={{ fontSize: 11, color: "var(--muted)" }}>Moon today</span>
              <span style={{ fontSize: 13, color: "#fff", fontWeight: 600 }}>{t.tara.today_star}</span>
            </div>
          )}
        </div>
      );
    }
    case "tree": {
      const t = m.tree;
      if (!t) return null;
      const all = [t, ...t.alternatives];
      return (
        <div role="img" aria-label={`Sacred tree: ${all.map((x) => `${x.name} for ${x.nakshatra}`).join(" or ")}`} style={{ display: "flex", gap: 22, justifyContent: "center", width: "100%" }}>
          {all.map((x) => (
            <div key={x.nakshatra} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
              <svg width="64" height="64" viewBox="0 0 64 64" aria-hidden="true">
                <rect x="29" y="38" width="6" height="20" rx="2" fill="#B7905B" />
                <circle cx="32" cy="26" r="16" fill="#6FD6C9" fillOpacity=".85" /><circle cx="20" cy="32" r="10" fill="#6FD6C9" fillOpacity=".7" />
                <circle cx="44" cy="32" r="10" fill="#6FD6C9" fillOpacity=".7" /><circle cx="32" cy="22" r="6" fill="#F2A6C0" className="tw" />
              </svg>
              <span style={{ fontSize: 13, color: "#fff", fontWeight: 600 }}>{x.name}</span>
              <span style={{ fontSize: 11, color: "var(--text2)", fontStyle: "italic" }}>{x.botanical}</span>
            </div>
          ))}
        </div>
      );
    }
    case "aims": {
      const a = m.aims;
      if (!a) return null;
      const lead = a.lead.map((x) => AIM_NAME[x]).join(" and ");
      const label = `Four aims of life: ${a.label === "spread" ? "evenly spread" : `${lead} ${a.lead.length > 1 ? "share" : "leads"}`}. `
        + a.groups.map((g) => `${AIM_NAME[g.aim]}: ${g.planets.length ? g.planets.join(", ") : "no planets"}`).join("; ");
      return (
        <div role="img" aria-label={label} style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, width: "100%" }}>
          {a.groups.map((g) => {
            const on = a.lead.includes(g.aim);
            return (
              <div key={g.aim} style={{ border: `1px solid ${on ? "#A99CFF" : "rgba(255,255,255,.14)"}`, borderRadius: 10, padding: "8px 10px", display: "flex", flexDirection: "column", gap: 6,
                background: on ? "rgba(169,156,255,.12)" : "transparent", boxShadow: on ? "0 0 12px rgba(169,156,255,.35)" : "none" }}>
                <span style={{ fontSize: 12, fontWeight: 600, color: on ? "#fff" : "var(--text2)", letterSpacing: ".04em" }}>{AIM_NAME[g.aim]}</span>
                <span style={{ display: "flex", flexWrap: "wrap", gap: 4, minHeight: 18 }}>
                  {g.planets.length ? g.planets.map((p) => (
                    <span key={p} style={{ display: "inline-flex", alignItems: "center", gap: 3, fontSize: 11, color: "#E2DEF7" }}>
                      <span style={gem(PLANET_COLOR[p], 9, false)} />{ABBR[p]}
                    </span>)) : <span style={{ fontSize: 11, color: "var(--faint)" }}>quiet</span>}
                </span>
              </div>
            );
          })}
        </div>
      );
    }
    case "deity": return m.ishta_devta ? <DeitySymbol name={m.ishta_devta.main} /> : null;
    case "colors":
      return m.colors ? (
        <div style={{ display: "flex", gap: 16, alignItems: "center" }}>
          {m.colors.swatches.map((w) => (
            <div key={w.name} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
              <span style={gem(w.hex, 52)} />
              <span style={{ fontSize: 13, color: "#fff", fontWeight: 600 }}>{w.name}</span>
              <span style={{ fontSize: 11, color: "var(--muted)" }}>{w.planets.join(", ")}</span>
            </div>
          ))}
        </div>
      ) : null;
    case "days": {
      const on = new Set((m.days?.items ?? []).map((d) => d.weekday));
      return (
        <div style={{ display: "flex", gap: 6 }} role="img" aria-label={`Supportive days: ${[...on].join(", ")}`}>
          {WEEK.map((d) => (
            <div key={d} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
              <span style={{ width: 34, height: 34, borderRadius: "50%", display: "flex", alignItems: "center", justifyContent: "center", font: "600 12px var(--sans)",
                color: on.has(d) ? "#1A1226" : "var(--muted)", background: on.has(d) ? "#F2A6C0" : "transparent", border: on.has(d) ? "none" : "1px solid rgba(255,255,255,.2)",
                boxShadow: on.has(d) ? "0 0 12px #F2A6C0" : "none" }}>{d.slice(0, 2)}</span>
            </div>
          ))}
        </div>
      );
    }
    default: return null;
  }
}
