// SPDX-License-Identifier: AGPL-3.0-only
// Talk to VEDA (V1): a side panel on wide screens, a bottom sheet on phones. Renders what the server
// streams; no prompts, facts or provider choice live here (AI routing design §8). The conversation is
// kept in memory only and is gone when the panel closes (guests, D18).
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { useInspectSet } from "../inspector/api";
import type { ApiError } from "../../api/client";
import { Sheet, type SheetSize } from "../../ui";
import { HOUSE_WORDS } from "../inspector/model";
import type { InspectTarget } from "../inspector/urlState";
import { chatBody, MAX_MESSAGE, streamChat, type ChatTurn, type DebugInfo, type SupportCard } from "./stream";
import { GREETING } from "./copy";

type Mode = "ai" | "prepared" | "redirect" | "support";
type Msg = {
  id: number; role: "user" | "assistant"; text: string;
  system?: boolean;                     // a one-line note from the panel itself ("Now looking at…"); never sent
  questionId?: string;                  // V2: this message was a suggested question
  state: "streaming" | "done" | "stopped" | "error";
  mode?: Mode; support?: SupportCard; note?: string; retry?: boolean; debug?: DebugInfo;
};

export function focusLabel(t: InspectTarget): string {
  return `${t.chart.toUpperCase()} ${t.kind === "house" ? `house ${HOUSE_WORDS[t.ref as number]}` : t.ref}`;
}

function problemText(e: ApiError): { note: string; retry: boolean } {
  switch (e.status) {
    case 0: return { note: "Connection lost.", retry: true };
    case 429: return { note: "You've reached this hour's limit. Please come back a little later.", retry: false };
    case 410: return { note: "Your map was refreshed. Please send your message again.", retry: true };
    case 422: return e.problem?.code === "BIRTH_TIME_REQUIRED"
      ? { note: "That part of the chart needs your birth time.", retry: false }
      : { note: "That message couldn't be sent. Keep it under five hundred characters.", retry: false };
    case 403: return { note: "Please reload the page, then try again.", retry: false };
    case 404: return { note: "VEDA isn't available right now.", retry: false };
    default: return { note: "Something went wrong on our side.", retry: true };
  }
}

export type Ask = { id: string; text: string; n: number } | { id: null; n: number };

export function VedaPanel({ profileId, focus: target, onClose, onExpired, forceLayout, debug = false, ask: ask_ = null }: {
  profileId: string;
  ask?: Ask | null;                     // V2: a question chosen in the Inspector's Ask VEDA tab (n changes each time)
  debug?: boolean;                      // D88: the server allows the developer view (never in prod)
  focus: InspectTarget | null;          // the Inspector's target, if one is open
  onClose(): void;
  onExpired(): void;
  forceLayout?: "side" | "bottom";
}) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [draft, setDraft] = useState("");
  const [size, setSize] = useState<SheetSize>("full");
  const nextId = useRef(1);
  const ctl = useRef<AbortController | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const pinned = useRef(true);                                // follow new text only while at the bottom
  const streaming = msgs.some((m) => m.state === "streaming");
  const box = useRef<HTMLTextAreaElement>(null);

  // V2: the focus follows clicks on the chart; × clears it until the next click (whole-chart questions)
  const targetKey = target ? `${target.chart}.${target.kind}.${target.ref}` : "";
  const [cleared, setCleared] = useState(false);
  const focus = cleared ? null : target;
  const seenKey = useRef(targetKey);
  useEffect(() => {
    if (targetKey === seenKey.current) return;
    seenKey.current = targetKey;
    setCleared(false);
    if (target) setMsgs((all) => (all.length ? [...all, { id: nextId.current++, role: "assistant", text: `Now looking at your ${focusLabel(target)}.`, state: "done", system: true }] : all));
  }, [targetKey]); // eslint-disable-line react-hooks/exhaustive-deps

  // suggested questions for the focus come with the Inspector set (memory-cached, usually already loaded)
  const set = useInspectSet(focus ? profileId : null, focus?.chart ?? null);
  const suggestions = focus && set.state === "ready" ? set.data.bundles[`${focus.kind}:${focus.ref}`]?.questions ?? [] : [];

  useEffect(() => () => ctl.current?.abort(), []);            // closing the panel stops an answer in flight
  useEffect(() => {
    const el = scroller.current;
    if (el && pinned.current) el.scrollTop = el.scrollHeight;
  }, [msgs]);
  const onScroll = () => {
    const el = scroller.current;
    if (el) pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 48;
  };

  const patch = (id: number, f: (m: Msg) => Msg) => setMsgs((all) => all.map((m) => (m.id === id ? f(m) : m)));

  function ask(text: string, past: Msg[], questionId?: string) {
    const history: ChatTurn[] = past
      .filter((m) => m.state !== "streaming" && m.text.trim() && m.mode !== "support" && !m.system)
      .map((m) => ({ role: m.role, text: m.text }));
    const id = nextId.current++;
    setMsgs((all) => [...all, { id, role: "assistant", text: "", state: "streaming" }]);
    const c = new AbortController();
    ctl.current = c;
    streamChat(chatBody(profileId, focus, questionId ? "" : text, history, debug, questionId), (e) => {
      if (e.event === "meta") patch(id, (m) => ({ ...m, mode: e.data.mode }));
      else if (e.event === "token") patch(id, (m) => ({ ...m, text: m.text + e.data.text }));
      else if (e.event === "support") patch(id, (m) => ({ ...m, support: e.data }));
      else if (e.event === "debug") patch(id, (m) => ({ ...m, debug: e.data }));
      else if (e.event === "error") patch(id, (m) => ({ ...m, state: "error", note: e.data.message, retry: true }));
      else if (e.event === "done") patch(id, (m) => ({ ...m, text: m.text.trim(), state: e.data.stopped ? "stopped" : "done" }));
    }, c.signal).catch((err: ApiError) => {
      if (err.status === 410) onExpired();
      patch(id, (m) => ({ ...m, state: "error", ...problemText(err) }));
    });
  }

  function send() {
    const text = draft.trim();
    if (!text || streaming) return;
    pinned.current = true;                                    // your own message always scrolls into view
    const user: Msg = { id: nextId.current++, role: "user", text, state: "done" };
    const past = msgs;
    setMsgs((all) => [...all, user]);
    setDraft("");
    ask(text, past);
  }

  function askQuestion(q: { id: string; text: string }) {
    if (streaming) return;
    pinned.current = true;
    const user: Msg = { id: nextId.current++, role: "user", text: q.text, state: "done", questionId: q.id };
    const past = msgs;
    setMsgs((all) => [...all, user]);
    ask(q.text, past, q.id);
  }

  // a question chosen in the Inspector's Ask VEDA tab, or "Ask your own question" (focus the box)
  useEffect(() => {
    if (!ask_) return;
    if (ask_.id) askQuestion({ id: ask_.id, text: ask_.text });
    else box.current?.focus();
  }, [ask_?.n]); // eslint-disable-line react-hooks/exhaustive-deps

  function stop() {
    ctl.current?.abort();
    setMsgs((all) => all.map((m) => (m.state === "streaming" ? { ...m, text: m.text.trim(), state: "stopped" } : m)));
  }

  function retry(failed: Msg) {
    const i = msgs.findIndex((m) => m.id === failed.id);
    const question = [...msgs.slice(0, i)].reverse().find((m) => m.role === "user");
    if (!question) return;
    const past = msgs.slice(0, msgs.indexOf(question));
    setMsgs((all) => all.filter((m) => m.id !== failed.id));
    ask(question.text, past, question.questionId);
  }

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); }
  };

  return (
    <div className="veda-dock">
      <Sheet open title="Talk to VEDA" eyebrow="AI guide" label="VEDA" size={size} onSize={setSize}
        onClose={() => { ctl.current?.abort(); onClose(); }} forceLayout={forceLayout}>
        <div className="veda-scroll" ref={scroller} onScroll={onScroll}>
        <p className="veda-note">
          An AI guide for reflection, not prediction or advice. What you type is sent to an AI service to answer you,
          with personal details like dates and places hidden first. Nothing is saved: closing this panel ends the chat.
        </p>
        {focus && (
          <p className="veda-focus">
            <span>Focus: <strong>{focusLabel(focus)}</strong></span>
            <button type="button" className="veda-clear" aria-label="Clear the focus and ask about the whole chart" onClick={() => setCleared(true)}>×</button>
          </p>
        )}
        <div className="veda-log" role="log" aria-label="Conversation with VEDA" aria-busy={streaming}>
          <div className="veda-msg veda-bot"><p>{GREETING}</p></div>
          {suggestions.length > 0 && !streaming && msgs.filter((m) => !m.system).length === 0 && (
            <ul className="veda-suggest" aria-label="Suggested questions">
              {suggestions.map((q) => <li key={q.id}><button type="button" className="vq" onClick={() => askQuestion(q)}>{q.text}</button></li>)}
            </ul>
          )}
          {msgs.map((m) => m.system ? <p key={m.id} className="veda-system">{m.text}</p> : (
            <div key={m.id} className={`veda-msg ${m.role === "user" ? "veda-me" : "veda-bot"}`}>
              <span className="sr">{m.role === "user" ? "You said:" : "VEDA said:"}</span>
              {m.support ? <Support card={m.support} /> : m.text
                ? m.text.split(/\n{2,}/).map((p, i) => <p key={i}>{p}</p>)
                : m.state === "streaming" ? <p className="veda-typing" aria-label="VEDA is writing">…</p> : null}
              {m.mode === "prepared" && m.state !== "streaming" && <p className="veda-tag">From your chart's facts, without AI</p>}
              {m.state === "stopped" && <p className="veda-tag">Stopped</p>}
              {m.debug && <HowAnswered d={m.debug} />}
              {m.state === "error" && (
                <div role="alert" className="veda-err">
                  <span>{m.note}</span>
                  {m.retry && <button type="button" className="btn btn-ghost btn-sm" onClick={() => retry(m)} disabled={streaming}>Retry</button>}
                </div>
              )}
            </div>
          ))}
        </div>
        </div>
        <form className="veda-form" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <label htmlFor="veda-input" className="sr">Your message to VEDA</label>
          <textarea id="veda-input" ref={box} value={draft} maxLength={MAX_MESSAGE} rows={2} placeholder="Ask about your chart…"
            onChange={(e) => setDraft(e.target.value)} onKeyDown={onKey} aria-describedby="veda-count" />
          <div className="veda-row">
            <span id="veda-count" className="veda-count">{draft.length} / {MAX_MESSAGE}</span>
            {streaming
              ? <button type="button" className="btn btn-ghost btn-sm" onClick={stop}>Stop</button>
              : <button type="submit" className="btn btn-gold btn-sm" disabled={!draft.trim()}>Send</button>}
          </div>
        </form>
      </Sheet>
    </div>
  );
}

function Support({ card }: { card: SupportCard }) {
  return (
    <section className="veda-support" aria-label={card.title}>
      <h3>{card.title}</h3>
      <p>{card.text}</p>
      <ul>
        {card.contacts.map((c) => (
          <li key={c.tel}>
            <strong>{c.name}</strong>: <a href={`tel:${c.tel}`}>{c.tel}</a>
            {c.also && <> or <a href={`tel:${c.also.replace(/-/g, "")}`}>{c.also}</a></>}. {c.detail}
          </li>
        ))}
      </ul>
      <p>{card.outside}</p>
      <p>{card.close}</p>
    </section>
  );
}

/** D88: the developer view under one answer. Only ever rendered when the server sends it. */
function HowAnswered({ d }: { d: DebugInfo }) {
  return (
    <details className="veda-debug">
      <summary>How VEDA answered (developer view)</summary>
      <dl>
        {d.screen && <><dt>Screen</dt><dd>{d.screen}</dd></>}
        <dt>Your message, as sent</dt><dd>{d.masked}</dd>
        {d.note && <><dt>Note</dt><dd>{d.note}</dd></>}
        {d.provider && <><dt>Answered by</dt><dd>{d.provider}{d.first_token_ms != null && ` · first words after ${d.first_token_ms} ms`}{d.ms != null && ` · ${d.ms} ms in all`}</dd></>}
        {d.added && d.added.length > 0 && <><dt>Also looked at</dt><dd>{d.added.join(", ")}</dd></>}
        {d.dropped && d.dropped.length > 0 && (
          <><dt>Sentences replaced</dt><dd><ul>{d.dropped.map((x, i) => <li key={i}><code>{x.rule}</code> {x.sentence}</li>)}</ul></dd></>
        )}
        {d.raw != null && <><dt>Raw answer, before the checks</dt><dd><pre>{d.raw}</pre></dd></>}
        {d.prompt && <><dt>Prompt sent{d.prompt_id ? ` (system prompt ${d.prompt_id})` : ""}</dt><dd><pre>{d.prompt}</pre></dd></>}
      </dl>
    </details>
  );
}
