// SPDX-License-Identifier: AGPL-3.0-only
// POST /v1/chat as server-sent events (V1). EventSource can only GET, so this reads the response body
// and splits it into events itself. Problems before the stream starts (404, 410, 422, 429, 403) come
// back as an ApiError; a dropped connection mid-answer rejects with status 0.
import { ApiError } from "../../api/client";
import type { InspectTarget } from "../inspector/urlState";

export type ChatTurn = { role: "user" | "assistant"; text: string };
export type SupportCard = {
  title: string; text: string; outside: string; close: string;
  contacts: { name: string; detail: string; tel: string; also: string | null }[];
};
export type ChatEvent =
  | { event: "meta"; data: { mode: "ai" | "prepared" | "redirect" | "support"; provider?: string; focus?: string | null; added?: string[]; question?: string } }
  | { event: "token"; data: { text: string } }
  | { event: "support"; data: SupportCard }
  | { event: "cites"; data: { fact_ids: string[] } }
  | { event: "error"; data: { code: string; message: string } }
  | { event: "debug"; data: DebugInfo }
  | { event: "done"; data: { replaced: number; stopped?: boolean } };

/** D88, development only: what one turn sent and received. Never logged or stored by the server. */
export type DebugInfo = {
  screen: string | null; masked: string; note?: string; added?: string[]; prompt_id?: string; prompt?: string;
  provider?: string; raw?: string; dropped?: { rule: string; sentence: string }[];
  first_token_ms?: number | null; ms?: number;
};

export type ChatBody = {
  chart_ref: string;
  focus: { target: { chart: string; kind: string; ref: string } } | null;
  message: string;
  history: ChatTurn[];
  debug?: boolean;
  question_id?: string;   // V2: a suggested question; the server writes its text from the chart
};

export const MAX_MESSAGE = 500;
const MAX_HISTORY = 12;            // six turns (FR-LLM-13)
const MAX_ANSWER = 1200;           // the server's limit for VEDA's past answers

export function chatBody(profileId: string, focus: InspectTarget | null, message: string, past: ChatTurn[], debug = false, questionId?: string): ChatBody {
  return {
    ...(debug ? { debug: true } : {}),
    ...(questionId ? { question_id: questionId } : {}),
    chart_ref: profileId,
    focus: focus ? { target: { chart: focus.chart, kind: focus.kind, ref: String(focus.ref) } } : null,
    message,
    history: past.filter((t) => t.text.trim()).slice(-MAX_HISTORY)
      .map((t) => ({ role: t.role, text: t.text.slice(0, t.role === "user" ? MAX_MESSAGE : MAX_ANSWER) })),
  };
}

/** Parses complete events out of `buffer`; returns the events and what is left over. */
export function parseEvents(buffer: string): { events: ChatEvent[]; rest: string } {
  const events: ChatEvent[] = [];
  const blocks = buffer.split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    let name = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) name = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
    }
    if (!data.length) continue;
    try { events.push({ event: name, data: JSON.parse(data.join("\n")) } as ChatEvent); } catch { /* skip a broken event */ }
  }
  return { events, rest };
}

export async function streamChat(body: ChatBody, onEvent: (e: ChatEvent) => void, signal: AbortSignal): Promise<void> {
  let res: Response;
  try {
    res = await fetch("/v1/chat", {
      method: "POST",
      headers: { "content-type": "application/json", "x-requested-with": "pranix-spa" },
      body: JSON.stringify(body),
      signal,
    });
  } catch (e) {
    if (signal.aborted) return;
    throw new ApiError(0, null);
  }
  if (!res.ok) {
    let problem = null;
    try { problem = await res.json(); } catch { /* not JSON */ }
    throw new ApiError(res.status, problem);
  }
  const reader = res.body?.getReader();
  if (!reader) throw new ApiError(0, null);
  const decoder = new TextDecoder();
  let buffer = "";
  let finished = false;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const { events, rest } = parseEvents(buffer);
      buffer = rest;
      for (const e of events) {
        if (e.event === "done" || e.event === "error") finished = true;
        onEvent(e);
      }
    }
  } catch {
    if (signal.aborted) return;
    throw new ApiError(0, null);
  }
  if (!finished && !signal.aborted) throw new ApiError(0, null); // the server went away mid-answer
}
