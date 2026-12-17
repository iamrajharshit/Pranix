// SPDX-License-Identifier: AGPL-3.0-only
// Board 6: the dashboard. Charts first, then the cards in four constellations (D93: up to sixteen), streamed over
// SSE. Opening a card flips it into a full-page reading with its own history entry.
import Opening from "../components/Opening";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError } from "../api/client";
import { streamGroup, type StreamGroup } from "../api/sse";
import type { InsightCard, Profile } from "../api/types";
import { Link, Toast, TopBar } from "../components/Shell";
import { navigate } from "../lib/router";
import { store, type Draft } from "../lib/storage";
import { toRequest } from "../lib/validate";
import { Resting } from "../screens/Oracle";
import { formatTarget, PARAM, parseTarget } from "../features/inspector/urlState";
import { VedaPanel, type Ask } from "../features/veda/VedaPanel";
import { SourceBadge } from "../ui";
import { useQueryParam } from "../ui/useUrlState";
import CardVisual from "./CardVisual";
import ChartsSection, { type ChartTab } from "./ChartsSection";
import { GROUPS, OPT_IN, ORDER, readOptIn, shownCard, withName, writeOptIn } from "./config";
import Reading from "./Reading";
import { SeasonChip } from "./Seasons";

const RETRY_COOLDOWN_MS = 10_000;
const RETRY_MAX = 3;
// Asking the AI again for a curated card (D92). Each ask spends free quota (OpenRouter counts failed
// calls too), so a few asks per card per visit, with a pause between them.
const ASK_COOLDOWN_MS = 20_000;
const ASK_MAX = 3;
type Status = "streaming" | "ready" | "error" | "unavailable";

function readingFromHash(): string | null {
  const m = window.location.hash.match(/^#reading=([a-z]+)$/);
  return m ? m[1] : null;
}

export default function Dashboard({ profile, draft, onProfile }: { profile: Profile | null; draft: Draft | null; onProfile(p: Profile | null): void }) {
  const [cards, setCards] = useState<Record<string, InsightCard>>({});
  const [status, setStatus] = useState<Record<string, Status>>({});
  const [plan, setPlan] = useState<string[]>([]);
  const [open, setOpen] = useState<string | null>(readingFromHash());
  const [flipping, setFlipping] = useState<string | null>(null);
  const [tab, setTab] = useState<ChartTab>("d1");
  const [selected, setSelected] = useState<string | null>(null);
  const [inspectOn, setInspectOn] = useState(false); // PRANIX_FEATURE_INSPECT, read from /version
  const [chatOn, setChatOn] = useState(false);       // PRANIX_FEATURE_CHAT (VEDA, V1)
  const [chatDebug, setChatDebug] = useState(false); // D88: developer view, never in prod
  const [served, setServed] = useState<string[] | null>(null); // D93: the cards this server serves
  const [desireOn, setDesireOn] = useState(readOptIn);          // D93: opt-in, remembered in this browser only
  const desireAsked = useRef<string | null>(null);
  const [aiOn, setAiOn] = useState(false);           // any AI provider configured: curated readings may be asked again (D92)
  const [asking, setAsking] = useState<Record<string, boolean>>({});
  const [vedaOpen, setVedaOpen] = useState(false);
  const [vedaAsk, setVedaAsk] = useState<Ask | null>(null);      // V2: from the Inspector's Ask VEDA tab
  const [inspectRaw, setInspect] = useQueryParam(PARAM);
  useEffect(() => {
    api.version()
      .then((v) => { setInspectOn(!!v.feature_flags.inspect); setChatOn(!!v.feature_flags.chat); setChatDebug(!!v.feature_flags.chat_debug); setAiOn(v.ai_providers.length > 0); setServed(v.modules ?? null); })
      .catch(() => { setInspectOn(false); setChatOn(false); setAiOn(false); });
  }, []);
  const [toast, setToast] = useState("");
  const [expired, setExpired] = useState(false);
  const [confirmStart, setConfirmStart] = useState(false);
  const [failed, setFailed] = useState(false);
  const retries = useRef<Record<string, { n: number; at: number }>>({});
  const asks = useRef<Record<string, { n: number; at: number }>>({});
  const askingRef = useRef<Record<string, boolean>>({}); // read inside the stream callback
  // Every stream for the current chart, retries included: all closed together (bug bounty, 26 Nov).
  const streams = useRef<StreamGroup | null>(null);
  const name = draft?.name.trim() ?? "";

  // Load or refresh the chart: memory -> GET by id -> silent re-POST from the draft (FR-DASH-19).
  const refreshing = useRef<Promise<void> | null>(null);
  const refresh = useCallback(() => {
    if (!draft) { setExpired(true); return Promise.resolve(); }
    // The cards, the Inspector and its reading can all hit the same 410: re-create the chart once.
    refreshing.current ??= (async () => {
      try {
        setToast("Refreshing your chart…");
        const p = await api.createProfile(toRequest(draft));
        store.setProfileId(p.profile_id); onProfile(p);
      } catch { setFailed(true); } finally { refreshing.current = null; }
    })();
    return refreshing.current;
  }, [draft, onProfile]);

  const refreshRef = useRef(refresh); // read by the stream's failure handler without restarting the stream
  refreshRef.current = refresh;

  useEffect(() => {
    if (profile) return;
    const id = store.profileId();
    if (!id && !draft) { navigate("/", true); return; }
    if (!id) { refresh(); return; }
    api.getProfile(id).then(onProfile).catch((e: ApiError) => (e.status === 410 ? refresh() : setFailed(true)));
  }, [profile, refresh, onProfile, draft]);

  const startStream = useCallback((only?: string[]) => {
    if (!profile || !streams.current) return;
    streams.current.start({
      // a one-card retry or Ask AI streams a one-card plan: add to the dashboard's plan, never replace it
      plan: (mods) => { setPlan((p) => (only ? [...p, ...mods.filter((x) => !p.includes(x))] : [...mods, ...p.filter((x) => OPT_IN.has(x) && !mods.includes(x))])); setStatus((s) => ({ ...Object.fromEntries(mods.map((m) => [m, "streaming" as Status])), ...s })); },
      card: (c) => {
        if (askingRef.current[c.module_id]) {
          askingRef.current[c.module_id] = false;
          setAsking((a) => ({ ...a, [c.module_id]: false }));
          if (c.badge !== "ai") setToast("The free AI models are busy right now, so this card still shows our reviewed text. Try again in a minute.");
        }
        setCards((x) => ({ ...x, [c.module_id]: c }));
        setStatus((s) => ({ ...s, [c.module_id]: c.state === "error" ? "error" : c.state === "unavailable" ? "unavailable" : "ready" }));
      },
      done: () => undefined,
      failed: (missing) => {
        for (const m of missing) if (askingRef.current[m]) { askingRef.current[m] = false; setAsking((a) => ({ ...a, [m]: false })); }
        setStatus((s) => ({ ...s, ...Object.fromEntries(missing.map((m) => [m, "error" as Status])) }));
        // A stream can't say why it failed. If the guest chart expired while the page was open,
        // re-create it silently, as on load (FR-DASH-19), instead of leaving cards in error.
        api.getProfile(profile.profile_id).catch((e: ApiError) => { if (e.status === 410) void refreshRef.current(); });
      },
    }, only);
  }, [profile]);

  useEffect(() => {
    if (!profile) return;
    setCards({}); setStatus({}); setPlan([]); setAsking({}); retries.current = {}; asks.current = {}; askingRef.current = {};
    const group = streamGroup(profile.profile_id);
    streams.current = group;
    startStream();
    return () => { group.closeAll(); if (streams.current === group) streams.current = null; };
  }, [profile, startStream]);

  // D93: the opt-in card streams only once asked for, once per chart.
  useEffect(() => {
    if (!profile || !desireOn || !served?.includes("desire") || desireAsked.current === profile.profile_id) return;
    desireAsked.current = profile.profile_id;
    startStream(["desire"]);
  }, [profile, desireOn, served, startStream]);
  const showDesire = () => { writeOptIn(true); setDesireOn(true); };
  const hideDesire = () => {
    writeOptIn(false); setDesireOn(false); desireAsked.current = null;
    setPlan((p) => p.filter((x) => !OPT_IN.has(x)));
  };

  // Reading history (FR-DASH-15): Back closes the reading.
  useEffect(() => {
    const on = () => setOpen(readingFromHash());
    window.addEventListener("popstate", on);
    return () => window.removeEventListener("popstate", on);
  }, []);
  const openCard = (id: string) => {
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const show = () => { setFlipping(null); window.history.pushState(null, "", `#reading=${id}`); setOpen(id); };
    // Previous/Next inside an open reading swaps the reading in place: one history entry for the whole
    // visit, so "Back to your map" (and the browser's Back) always returns to the dashboard.
    if (open) { window.history.replaceState(null, "", `#reading=${id}`); setOpen(id); return; }
    if (reduce) { show(); return; }
    setFlipping(id); setTimeout(show, 650);
  };
  const closeCard = () => {
    const id = open;
    if (readingFromHash()) window.history.back(); else setOpen(null);
    setOpen(null);
    setTimeout(() => document.getElementById(`more-${id}`)?.focus(), 50);
  };

  const retry = (id: string) => {
    const r = retries.current[id] ?? { n: 0, at: 0 };
    if (r.n >= RETRY_MAX) { setToast("This card is not loading right now. Please try again later."); return; }
    if (Date.now() - r.at < RETRY_COOLDOWN_MS) { setToast("Give it a few seconds before trying again."); return; }
    retries.current[id] = { n: r.n + 1, at: Date.now() };
    setStatus((s) => ({ ...s, [id]: "streaming" }));
    startStream([id]);
  };

  // D92: "Curated · Ask AI" on a card the AI couldn't word. The curated text stays while it asks.
  const askAi = (id: string) => {
    if (askingRef.current[id]) return;
    const r = asks.current[id] ?? { n: 0, at: 0 };
    if (r.n >= ASK_MAX) { setToast("We've asked the AI a few times for this card. Please try again later."); return; }
    const wait = ASK_COOLDOWN_MS - (Date.now() - r.at);
    if (wait > 0) { setToast(`Give it ${Math.ceil(wait / 1000)} seconds before asking again.`); return; }
    asks.current[id] = { n: r.n + 1, at: Date.now() };
    askingRef.current[id] = true;
    setAsking((a) => ({ ...a, [id]: true }));
    startStream([id]);
  };
  const canAsk = (c: InsightCard | undefined) => aiOn && !!c && c.badge !== "ai" && !!c.degraded;
  const degraded = Object.values(cards).some((c) => c.degraded && c.badge !== "ai");

  const onChip = (factId: string) => {
    const f = profile?.master.facts[factId];
    if (!f) return;
    if (open) closeCard();
    if (f.target.kind === "dasha") setTab("dasha");
    else {
      if (f.target.chart === "d9") setTab("d9"); else if (tab === "dasha") setTab("d1");
      if (f.target.kind === "planet") {
        setSelected(f.target.ref);
        // plan §16.3: with the Inspector on, a card's evidence chip opens it on that planet
        const t = parseTarget(`${f.target.chart === "d9" ? "d9" : "d1"}.${f.target.ref}`);
        if (inspectOn && t) setInspect(formatTarget(t));
      }
    }
    setTimeout(() => document.getElementById("charts")?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
  };

  const sparks = useMemo(() => Array.from({ length: 14 }, (_, i) => ({ x: 20 + (i * 47) % 60, y: 15 + (i * 31) % 70, dx: ((i * 53) % 160) - 80, dy: ((i * 71) % 160) - 80, d: (i % 5) * 0.04 })), []);

  if (expired) {
    return (
      <div><TopBar />
        <Resting>
          <p className="lead" style={{ maxWidth: 560 }}>This guest chart has expired. Guest charts are kept on the server for a day at most, and we have nothing to recalculate it from.</p>
          <button type="button" className="btn btn-gold" onClick={() => navigate("/details")}>Start again</button>
        </Resting>
      </div>
    );
  }
  if (failed) return <div><TopBar /><Resting onRetry={() => { setFailed(false); onProfile(null); }} /></div>;
  if (!profile) return <div><TopBar /><main className="wrap"><Opening /></main></div>;

  const m = profile.master;
  const known = m.meta.birth_time_known;
  const used: Record<string, { done: boolean }> = {}; // per-card name flag (rule 10)
  const readyIds = ORDER.map((o) => o.id).filter((id) => shownCard(id, plan) && status[id] === "ready" && cards[id]);
  const arrived = plan.filter((id) => status[id] && status[id] !== "streaming").length;
  const allIn = plan.length > 0 && arrived >= plan.length; // VEDA-04: chat opens once every card has arrived
  const target = inspectOn ? parseTarget(inspectRaw) : null;
  const vedaFocus = target && (known || (target.kind === "planet" && target.chart === "d1")) ? target : null; // D56
  const reading = open && cards[open] && status[open] === "ready" ? cards[open] : null;
  const dob = draft ? new Date(+draft.yy, +draft.mm - 1, +draft.dd).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" }) : "";
  const where = draft ? (draft.manual ? `${draft.lat}, ${draft.lon}` : draft.place?.name ?? "") : "";

  return (
    <div style={{ position: "relative", background: "radial-gradient(1200px 600px at 80% -10%,rgba(139,124,246,.18),transparent 60%),radial-gradient(900px 500px at -10% 30%,rgba(244,197,102,.07),transparent 60%),#0A0A1E", minHeight: "100vh" }}>
      {/* inert, not aria-hidden: hides the map from screen readers and takes focus out of it, so focus is never
          left inside a hidden region (WAI-ARIA; Chrome warns otherwise) while the reading moves it to its heading */}
      <div inert={reading ? true : undefined}>
      <TopBar right={<div style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center" }}>
        <button type="button" className="lnk" onClick={() => setConfirmStart(true)}>Start over</button>
        <span className="hint" title="Accounts are coming soon">Saving charts needs an account (coming soon)</span>
      </div>} />
      <main className="wrap" style={{ display: "flex", flexDirection: "column", gap: 48, paddingBottom: 96 }}>
        <section style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="eyebrow" style={{ color: "var(--gold)" }}>Your cosmic map</div>
          <h1 className="h1m">{name ? `Namaste, ${name}` : "Your cosmic map"}</h1>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
            <span style={{ fontSize: 15, color: "var(--muted)" }}>{dob && `Born ${dob}`}{where && ` · ${where}`}</span>
            {!known && <span className="badge" style={{ background: "rgba(255,217,160,.14)", border: "1px solid #FFD9A0", color: "#FFD9A0" }}>Birth time unknown</span>}
          </div>
          <p className="lead" style={{ maxWidth: 720 }}>Your cards are grouped into four constellations. Each card is a reflection drawn from your birth chart, with the chart facts it rests on. Tap any card to read more.</p>
          <div role="status" aria-live="polite" style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center" }}>
            <div style={{ display: "flex", gap: 6 }} aria-hidden="true">
              {ORDER.filter((o) => shownCard(o.id, plan)).map((o) => <span key={o.id} style={{ width: 10, height: 10, borderRadius: "50%", background: status[o.id] && status[o.id] !== "streaming" ? o.group.accent : "rgba(255,255,255,.15)", boxShadow: status[o.id] === "ready" ? `0 0 8px ${o.group.accent}` : "none" }} />)}
            </div>
            <span style={{ fontSize: 14, color: "var(--text2)" }}>{plan.length === 0 ? "Gathering your cards…" : arrived < plan.length ? `${arrived} of ${plan.length} cards have arrived` : "All your cards have arrived"}</span>
          </div>
          {!known && <div style={{ background: "rgba(255,217,160,.08)", border: "1px solid rgba(255,217,160,.5)", borderRadius: 16, padding: "16px 20px", maxWidth: 760, fontSize: 15, lineHeight: 1.6, color: "#FFE7C2" }}>Without a birth time we leave out your rising sign, the houses and both charts, and we only show what stayed true for your whole birth day. Cards that need a time say so.</div>}
          {degraded && <div role="status" style={{ background: "rgba(139,124,246,.1)", border: "1px solid rgba(169,156,255,.5)", borderRadius: 16, padding: "16px 20px", maxWidth: 760, fontSize: 15, lineHeight: 1.6, color: "#DCD6FF" }}>Our AI writer is resting right now, so some cards show our reviewed library text instead. Nothing about your chart changes. Tap <strong>Curated · Ask AI</strong> on a card to try the AI again.</div>}
          <nav aria-label="Sections" style={{ display: "flex", flexWrap: "wrap", gap: 10, marginTop: 8 }}>
            <a className="navpill" href="#charts"><span style={{ color: "var(--gold)" }}>✦</span>Your birth charts</a>
            {GROUPS.map((g) => <a key={g.id} className="navpill" href={`#${g.id}`}><span style={{ color: g.accent }}>{g.numeral}</span>{g.title}</a>)}
            {chatOn ? (
              <>
                <button type="button" className="navpill" aria-disabled={!allIn || undefined} aria-describedby={allIn ? undefined : "veda-wait"}
                  onClick={() => (allIn ? setVedaOpen(true) : setToast("VEDA opens once all your cards have arrived."))}>
                  <span aria-hidden="true" style={{ color: "var(--lav)" }}>☾</span>Talk to VEDA
                </button>
                {!allIn && <span id="veda-wait" className="sr">VEDA opens once all your cards have arrived.</span>}
              </>
            ) : (
              <>
                <button type="button" className="navpill soon" aria-disabled="true" aria-describedby="veda-soon"
                  onClick={() => setToast("VEDA, your guide to your own chart, arrives in Phase 2. You will be able to ask about any card.")}>
                  <span aria-hidden="true">☾</span>Talk to VEDA<span className="soonbadge">Coming soon</span>
                </button>
                <span id="veda-soon" className="sr">Chat with VEDA arrives in Phase 2.</span>
              </>
            )}
          </nav>
        </section>

        <ChartsSection m={m} profileId={profile.profile_id} tab={tab} setTab={setTab} selected={selected} setSelected={setSelected} inspect={inspectOn} aiOn={aiOn}
          onExpired={refresh} onAddTime={() => { if (draft) store.setDraft({ ...draft, timeUnknown: false }); navigate("/details"); }}
          onAskVeda={chatOn && allIn ? (q) => { setVedaOpen(true); setVedaAsk(q ? { ...q, n: Date.now() } : { id: null, n: Date.now() }); } : undefined} />

        {GROUPS.map((g) => (
          <section key={g.id} id={g.id} aria-labelledby={`${g.id}-h`} style={{ display: "flex", flexDirection: "column", gap: 20 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
              <svg width="92" height="28" viewBox="0 0 92 28" aria-hidden="true"><polyline points="4,20 26,8 50,18 70,6 88,14" fill="none" stroke={g.accent} strokeOpacity=".6" /><circle cx="4" cy="20" r="2.5" fill={g.accent} /><circle cx="26" cy="8" r="3" fill={g.accent} className="tw" /><circle cx="50" cy="18" r="2.5" fill={g.accent} /><circle cx="70" cy="6" r="2" fill={g.accent} /><circle cx="88" cy="14" r="2.5" fill={g.accent} /></svg>
              <div style={{ display: "flex", flexDirection: "column", gap: 4 }}><div className="eyebrow" style={{ color: g.accent }}>Constellation {g.numeral}</div><h2 className="h2g" id={`${g.id}-h`}>{g.title}</h2></div>
              <p style={{ margin: 0, fontSize: 15, color: "var(--muted)", flexBasis: "100%", maxWidth: 640 }}>{g.blurb}</p>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(300px,1fr))", gap: 20 }}>
              {g.cards.filter(({ id }) => shownCard(id, plan)).map(({ id, label }) => {
                const c = cards[id], st = status[id] ?? "streaming";
                return (
                  <article key={id} className={`card ${flipping === id ? "flip" : ""}`} id={`card-${id}`} aria-labelledby={`t-${id}`} style={{ boxShadow: `inset 0 3px 0 ${g.accent}` }}>
                    {flipping === id && sparks.map((p, i) => <span key={i} className="spark" style={{ left: `${p.x}%`, top: `${p.y}%`, ["--dx" as string]: `${p.dx}px`, ["--dy" as string]: `${p.dy}px`, animationDelay: `${p.d}s` }} />)}
                    {st === "streaming" && (<>
                      <div className="vis" aria-hidden="true"><span className="tw" style={{ width: 8, height: 8, borderRadius: "50%", background: g.accent }} /></div>
                      <div className="eyebrow" style={{ color: g.accent }}>{label}</div>
                      <div style={{ fontSize: 15, color: "var(--text2)" }}>Reading this part of your sky…</div>
                      <div className="skel" style={{ width: "90%" }} /><div className="skel" style={{ width: "70%" }} />
                    </>)}
                    {st === "error" && (<>
                      <div className="eyebrow" style={{ color: g.accent }}>{label}</div>
                      <h3 className="ttl" id={`t-${id}`}>This card did not load</h3>
                      <p className="sum" role="alert">Something went wrong while reading this card. The rest of your map is fine.</p>
                      <div><button type="button" className="btn btn-ghost btn-sm" onClick={() => retry(id)}>Try this card again</button></div>
                    </>)}
                    {st === "unavailable" && c && (<>
                      <div className="eyebrow" style={{ color: g.accent }}>{label}</div>
                      <h3 className="ttl" id={`t-${id}`}>This card needs your birth time</h3>
                      <p className="sum">{c.summary}</p>
                      <div><button type="button" className="btn btn-ghost btn-sm" onClick={() => { if (draft) store.setDraft({ ...draft, timeUnknown: false }); navigate("/details"); }}>Add a birth time</button></div>
                    </>)}
                    {st === "ready" && c && (<>
                      <div className="vis"><CardVisual id={id} m={m} name={name} /></div>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                        <div className="eyebrow" style={{ color: g.accent }}>{label}</div>
                        <SourceBadge ai={c.badge === "ai"} canAsk={canAsk(c)} asking={!!asking[id]} onAsk={() => askAi(id)} />
                      </div>
                      <h3 className="ttl" id={`t-${id}`}>{withName(c.headline, name, (used[id] = { done: false }))}</h3>
                      <p className="sum">{withName(c.summary, name, used[id])}</p>
                      {id === "partnership" && <SeasonChip profileId={profile.profile_id} />}
                      {c.degraded && c.badge !== "ai" && <p aria-live="polite" style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: "var(--lav)" }}>{asking[id] ? "Asking the AI to word this card…" : canAsk(c) ? "Showing our reviewed library text right now. Tap Curated to ask the AI again." : "Showing our reviewed library text right now."}</p>}
                      {c.fact_ids.length > 0 && <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }} aria-label="Chart facts this card uses">
                        {c.fact_ids.filter((f) => m.facts[f]).slice(0, 3).map((f) => <button key={f} type="button" className="chipbtn" onClick={() => onChip(f)}>{m.facts[f].label}</button>)}
                      </div>}
                      <div style={{ marginTop: "auto", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                        <button type="button" className="more" id={`more-${id}`} onClick={() => openCard(id)}>Read the full reading <span aria-hidden="true">✦</span></button>
                        {OPT_IN.has(id) && <button type="button" className="btn btn-ghost btn-sm" onClick={hideDesire}>Hide</button>}
                      </div>
                    </>)}
                  </article>
                );
              })}
              {g.id === "g2" && served?.includes("desire") && !desireOn && (
                <div className="card" id="optin-desire" style={{ boxShadow: `inset 0 3px 0 ${g.accent}`, gap: 10 }}>
                  <div className="eyebrow" style={{ color: g.accent }}>Desire and creativity</div>
                  <p className="sum" style={{ margin: 0 }}>How your desire and creative energy tend to move: a style, never a score. Private to this browser and never made into an image.</p>
                  <div><button type="button" className="btn btn-ghost btn-sm" onClick={showDesire}>Show this card</button></div>
                </div>
              )}
            </div>
          </section>
        ))}

        <footer style={{ borderTop: "1px solid rgba(255,255,255,.12)", paddingTop: 24, display: "flex", flexDirection: "column", gap: 12 }}>
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.65, color: "var(--muted)", maxWidth: 820 }}>Pranix offers reflections from traditional Vedic astrology and Ayurvedic ideas. It does not predict events and is not medical, financial or legal advice. Colours and days are traditional associations, not guarantees.</p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 20 }}><Link to="/how" className="lnk">How we calculate</Link><Link to="/legal" className="lnk">Terms and Privacy</Link><a className="lnk" href="https://www.instagram.com/pranix.ai/" target="_blank" rel="noopener noreferrer" aria-label="Feedback and suggestions: Pranix on Instagram, @Pranix.ai (opens in a new tab)">Feedback: Instagram @Pranix.ai</a></div>
          <p style={{ margin: 0, fontSize: 13, color: "var(--faint)" }}>Lahiri ayanamsa · whole-sign houses · mean node · 365.25-day Dasha year · {m.meta.ruleset.id}@{m.meta.ruleset.version}</p>
        </footer>
      </main>
      </div>

      {reading && <Reading card={reading} m={m} profileId={profile.profile_id} name={name} readyIds={readyIds} onClose={closeCard} onOpen={openCard} onChip={onChip}
        canAsk={canAsk(reading)} asking={!!asking[reading.module_id]} onAsk={() => askAi(reading.module_id)} />}

      {confirmStart && (
        <div className="overlay">
          <div className="dialog" role="dialog" aria-modal="true" aria-labelledby="so-t">
            <h2 id="so-t" style={{ margin: 0, font: "600 28px var(--serif)", color: "#fff" }}>Start over?</h2>
            <p style={{ margin: 0, fontSize: 16, lineHeight: 1.6, color: "var(--text2)" }}>This chart will be cleared from this page. Your details stay filled in on the form, so you can change anything and try again.</p>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <button type="button" className="btn btn-gold" autoFocus onClick={() => { api.deleteProfile(profile.profile_id).catch(() => {}); store.setProfileId(null); onProfile(null); navigate("/details"); }}>Yes, start over</button>
              <button type="button" className="btn btn-ghost" onClick={() => setConfirmStart(false)}>Keep my map</button>
            </div>
          </div>
        </div>
      )}
      {vedaOpen && <VedaPanel profileId={profile.profile_id} focus={vedaFocus} debug={chatDebug} ask={vedaAsk} onClose={() => { setVedaOpen(false); setVedaAsk(null); }} onExpired={refresh} />}
      {toast && <Toast text={toast} onDone={() => setToast("")} />}
    </div>
  );
}
