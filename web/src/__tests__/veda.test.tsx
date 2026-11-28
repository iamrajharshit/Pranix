// SPDX-License-Identifier: AGPL-3.0-only
// V1: the VEDA panel and its event-stream reader, against a mocked server.
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { chatBody, parseEvents } from "../features/veda/stream";
import { VedaPanel } from "../features/veda/VedaPanel";
import { clearInspectCache } from "../features/inspector/api";
import d1 from "../__fixtures__/inspect_1984_d1.json";

const QS = [{ id: "placement", text: "What does Jupiter in my fifth house mean for me?" }, { id: "dignity", text: "Jupiter is in its own sign. What does that strength look like?" }];
const SET = { ...d1, bundles: { ...d1.bundles, "planet:Jupiter": { ...d1.bundles["planet:Jupiter"], questions: QS } } };

const sse = (events: [string, unknown][]) => events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join("");
const ok = (body: string) => new Response(body, { status: 200, headers: { "content-type": "text/event-stream" } });
const ANSWER: [string, unknown][] = [
  ["meta", { mode: "ai", provider: "groq", focus: "D1 Jupiter", added: [] }],
  ["token", { text: "Jupiter sits at home here. " }],
  ["token", { text: "What do you love to teach?" }],
  ["cites", { fact_ids: ["d1.jupiter.placement"] }],
  ["done", { replaced: 0, stopped: false }],
];
const SUPPORT = { title: "You matter, and help is here", text: "I'm really sorry.", outside: "Outside India…", close: "You don't have to carry this alone.",
  contacts: [{ name: "Tele-MANAS, Government of India", detail: "Free.", tel: "14416", also: "1-800-891-4416" }] };

describe("the event-stream reader", () => {
  it("splits complete events and keeps the unfinished rest", () => {
    const text = sse(ANSWER.slice(0, 2)) + "event: token\ndata: {\"te";
    const { events, rest } = parseEvents(text);
    expect(events.map((e) => e.event)).toEqual(["meta", "token"]);
    expect(rest).toBe("event: token\ndata: {\"te");
  });
  it("sends at most six turns, trimmed to the server's limits", () => {
    const past = Array.from({ length: 16 }, (_, i) => ({ role: (i % 2 ? "assistant" : "user") as "user" | "assistant", text: (i % 2 ? "a" : "u").repeat(2000) }));
    const body = chatBody("p1", { chart: "d1", kind: "house", ref: 7 }, "hi", past);
    expect(body.history).toHaveLength(12);
    expect(body.history.every((t) => t.text.length <= (t.role === "user" ? 500 : 1200))).toBe(true);
    expect(body.focus).toEqual({ target: { chart: "d1", kind: "house", ref: "7" } });
  });
});

describe("VedaPanel", () => {
  let bodies: { message: string; history: unknown[]; focus: unknown }[] = [];
  let reply: () => Promise<Response> | Response;
  beforeEach(() => {
    bodies = [];
    reply = () => ok(sse(ANSWER));
    vi.spyOn(window, "fetch").mockImplementation(async (_url, init) => {
      bodies.push(JSON.parse(String((init as RequestInit).body)));
      return reply();
    });
  });
  afterEach(() => vi.restoreAllMocks());

  const type = (text: string) => {
    fireEvent.change(screen.getByLabelText("Your message to VEDA"), { target: { value: text } });
    fireEvent.keyDown(screen.getByLabelText("Your message to VEDA"), { key: "Enter" });
  };

  it("greets, says what is sent, streams an answer and sends the history next time", async () => {
    render(<VedaPanel profileId="p1" focus={{ chart: "d1", kind: "planet", ref: "Jupiter" }} onClose={() => {}} onExpired={() => {}} forceLayout="side" />);
    expect(screen.getByText(/I'm VEDA, an AI guide for your chart/)).toBeTruthy();
    expect(screen.getByText(/Nothing is saved: closing this panel ends the chat/)).toBeTruthy();
    expect(screen.getByText("D1 Jupiter")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Send" }) as HTMLButtonElement).disabled).toBe(true);
    type("What does Jupiter mean here?");
    const log = screen.getByRole("log", { name: "Conversation with VEDA" });
    expect(await within(log).findByText("Jupiter sits at home here. What do you love to teach?")).toBeTruthy();
    expect(bodies[0]).toMatchObject({ message: "What does Jupiter mean here?", history: [], focus: { target: { chart: "d1", kind: "planet", ref: "Jupiter" } } });
    type("And Saturn?");
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[1].history).toEqual([
      { role: "user", text: "What does Jupiter mean here?" },
      { role: "assistant", text: "Jupiter sits at home here. What do you love to teach?" },
    ]);
  });

  it("Shift+Enter is a new line, and the counter stops at five hundred", () => {
    render(<VedaPanel profileId="p1" focus={null} onClose={() => {}} onExpired={() => {}} forceLayout="side" />);
    const box = screen.getByLabelText("Your message to VEDA") as HTMLTextAreaElement;
    fireEvent.change(box, { target: { value: "hello" } });
    fireEvent.keyDown(box, { key: "Enter", shiftKey: true });
    expect(bodies).toHaveLength(0);
    expect(box.maxLength).toBe(500);
    expect(screen.getByText("5 / 500")).toBeTruthy();
  });

  it("shows the support card with phone links", async () => {
    reply = () => ok(sse([["meta", { mode: "support" }], ["support", SUPPORT], ["done", { replaced: 0 }]]));
    render(<VedaPanel profileId="p1" focus={null} onClose={() => {}} onExpired={() => {}} forceLayout="side" />);
    type("I can't go on");
    const card = await screen.findByRole("region", { name: SUPPORT.title });
    expect(within(card).getByRole("link", { name: "14416" }).getAttribute("href")).toBe("tel:14416");
    expect(within(card).getByRole("link", { name: "1-800-891-4416" }).getAttribute("href")).toBe("tel:18008914416");
  });

  it("Stop keeps the partial answer, marked stopped", async () => {
    let push: (s: string) => void = () => {};
    reply = () => new Response(new ReadableStream<Uint8Array>({
      start(c) { const enc = new TextEncoder(); push = (s) => c.enqueue(enc.encode(s)); },
    }), { status: 200 });
    render(<VedaPanel profileId="p1" focus={null} onClose={() => {}} onExpired={() => {}} forceLayout="side" />);
    type("hi");
    await waitFor(() => expect(bodies).toHaveLength(1));
    await act(async () => { push(sse(ANSWER.slice(0, 2))); await new Promise((r) => setTimeout(r, 10)); });
    expect(await screen.findByText("Jupiter sits at home here.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(await screen.findByText("Stopped")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Send" })).toBeTruthy();
  });

  it("explains the hourly limit, and retries after a dropped connection", async () => {
    reply = () => new Response(JSON.stringify({ code: "RATE_LIMITED" }), { status: 429 });
    render(<VedaPanel profileId="p1" focus={null} onClose={() => {}} onExpired={() => {}} forceLayout="side" />);
    type("hi");
    expect(await screen.findByText("You've reached this hour's limit. Please come back a little later.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
    reply = () => ok(sse(ANSWER.slice(0, 2)));     // ends without done: the connection dropped
    type("again");
    expect(await screen.findByText("Connection lost.")).toBeTruthy();
    reply = () => ok(sse(ANSWER));
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Jupiter sits at home here. What do you love to teach?")).toBeTruthy();
    expect(bodies[2].message).toBe("again");
  });

  it("an expired chart asks the dashboard to refresh it", async () => {
    const onExpired = vi.fn();
    reply = () => new Response(JSON.stringify({ code: "CHART_EXPIRED" }), { status: 410 });
    render(<VedaPanel profileId="p1" focus={null} onClose={() => {}} onExpired={onExpired} forceLayout="side" />);
    type("hi");
    expect(await screen.findByText("Your map was refreshed. Please send your message again.")).toBeTruthy();
    expect(onExpired).toHaveBeenCalledOnce();
  });

  it("the developer view appears only when the server allows it (D88)", async () => {
    const DEBUG = { screen: null, masked: "I was born in [masked]", added: ["D1 Saturn"], prompt_id: "veda-chat@1",
      prompt: "CHART ... QUESTION:", provider: "groq (openai/gpt-oss-120b)", raw: "Saturn is placed in the seventh house.",
      dropped: [{ rule: "WRONG_PLACEMENT", sentence: "Saturn is placed in the seventh house." }], first_token_ms: 420, ms: 900 };
    reply = () => ok(sse([...ANSWER.slice(0, 4), ["debug", DEBUG], ANSWER[4]]));
    const { unmount } = render(<VedaPanel profileId="p1" focus={null} onClose={() => {}} onExpired={() => {}} forceLayout="side" debug />);
    type("hi");
    const view = await screen.findByText("How VEDA answered (developer view)");
    expect(bodies[0]).toMatchObject({ debug: true });
    const box = view.closest("details") as HTMLElement;
    expect(within(box).getByText("WRONG_PLACEMENT")).toBeTruthy();
    expect(within(box).getByText(/first words after 420 ms/)).toBeTruthy();
    unmount();
    bodies = [];
    render(<VedaPanel profileId="p1" focus={null} onClose={() => {}} onExpired={() => {}} forceLayout="side" />);
    type("hi");
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect("debug" in bodies[0]).toBe(false);       // never asked for unless the server allows it
  });
});

describe("V2: suggested questions and the focus", () => {
  let bodies: Record<string, unknown>[] = [];
  beforeEach(() => {
    clearInspectCache();
    bodies = [];
    vi.spyOn(window, "fetch").mockImplementation(async (url, init) => {
      const u = String(url);
      if (u.includes("/inspect/")) return new Response(JSON.stringify(SET), { status: 200, headers: { etag: '"x"', "content-type": "application/json" } });
      bodies.push(JSON.parse(String((init as RequestInit).body)));
      return ok(sse([["meta", { mode: "ai", provider: "cache", focus: "D1 Jupiter", added: [], question: QS[0].text }], ...ANSWER.slice(1)]));
    });
  });
  afterEach(() => vi.restoreAllMocks());
  const JUPITER = { chart: "d1", kind: "planet", ref: "Jupiter" } as const;

  it("shows this placement's questions; a tap sends the id, never text", async () => {
    render(<VedaPanel profileId="p1" focus={JUPITER} onClose={() => {}} onExpired={() => {}} forceLayout="side" />);
    const list = await screen.findByRole("list", { name: "Suggested questions" });
    fireEvent.click(within(list).getByRole("button", { name: QS[0].text }));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toMatchObject({ question_id: "placement", message: "", focus: { target: { chart: "d1", kind: "planet", ref: "Jupiter" } } });
    expect(await screen.findByText("Jupiter sits at home here. What do you love to teach?")).toBeTruthy();
    expect(screen.queryByRole("list", { name: "Suggested questions" })).toBeNull();   // only before the first message
  });

  it("the focus label clears for whole-chart questions, and follows a new click", async () => {
    const { rerender } = render(<VedaPanel profileId="p1" focus={JUPITER} onClose={() => {}} onExpired={() => {}} forceLayout="side" />);
    expect(screen.getByText("D1 Jupiter")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Clear the focus and ask about the whole chart" }));
    expect(screen.queryByText("D1 Jupiter")).toBeNull();
    fireEvent.change(screen.getByLabelText("Your message to VEDA"), { target: { value: "What stands out?" } });
    fireEvent.keyDown(screen.getByLabelText("Your message to VEDA"), { key: "Enter" });
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0].focus).toBeNull();
    await screen.findByText("Jupiter sits at home here. What do you love to teach?");
    rerender(<VedaPanel profileId="p1" focus={{ chart: "d9", kind: "planet", ref: "Venus" }} onClose={() => {}} onExpired={() => {}} forceLayout="side" />);
    expect(screen.getByText("D9 Venus")).toBeTruthy();
    expect(screen.getByText("Now looking at your D9 Venus.")).toBeTruthy();
  });

  it("a question from the Inspector's Ask VEDA tab is sent once", async () => {
    const ask = { id: "dignity", text: QS[1].text, n: 1 };
    const { rerender } = render(<VedaPanel profileId="p1" focus={JUPITER} onClose={() => {}} onExpired={() => {}} forceLayout="side" ask={ask} />);
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0].question_id).toBe("dignity");
    expect(screen.getByText(QS[1].text)).toBeTruthy();
    rerender(<VedaPanel profileId="p1" focus={JUPITER} onClose={() => {}} onExpired={() => {}} forceLayout="side" ask={ask} />);
    await new Promise((r) => setTimeout(r, 20));
    expect(bodies).toHaveLength(1);
  });
});

