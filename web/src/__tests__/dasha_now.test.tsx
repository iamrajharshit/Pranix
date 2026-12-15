// SPDX-License-Identifier: AGPL-3.0-only
// The Dasha tab shows only the periods running now (owner, 15 Dec 2026), each named only when certain.
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import DashaTimeline from "../dashboard/DashaTimeline";

const LEVELS = {
  as_of: "2026-12-15T09:00:00Z",
  levels: [
    { level: 1, name: "Mahadasha", certain: true, lord: "Jupiter", start: "2016-08-16T00:00:00Z", end: "2032-08-16T00:00:00Z", path: "Ju", shift_days: 5 },
    { level: 2, name: "Antardasha", certain: true, lord: "Venus", start: "2024-06-28T00:00:00Z", end: "2027-02-27T00:00:00Z", path: "Ju>Ve", shift_days: 5 },
    { level: 3, name: "Pratyantar", certain: true, lord: "Mercury", start: "2026-08-16T00:00:00Z", end: "2027-01-01T00:00:00Z", path: "Ju>Ve>Me", shift_days: 5 },
    { level: 4, name: "Sookshma", certain: false, lord: null, possible: ["Jupiter", "Saturn"] },
    { level: 5, name: "Prana", certain: false, lord: null, possible: [] },
  ],
};

const LORDS = ["Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury", "Ketu", "Venus", "Sun"];
const YEARS = [5, 7, 18, 16, 19, 17, 7, 20, 6];
let y = 1984;
const TOP = LORDS.map((lord, i) => {
  const p = { lord, level: 1, start: i ? `${y}-12-08T00:00:00Z` : null, period_start: i ? undefined : "1979-12-08T00:00:00Z", end: `${y + YEARS[i]}-12-08T00:00:00Z`, path: lord.slice(0, 2), from_birth: i === 0, contains_now: lord === "Jupiter" };
  y += YEARS[i];
  return p;
});

afterEach(() => vi.restoreAllMocks());

describe("Dasha now", () => {
  it("shows the five levels running now, naming only the certain ones", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (u) => String(u).includes("/dasha/now")
      ? new Response(JSON.stringify(LEVELS), { status: 200, headers: { "content-type": "application/json" } })
      : new Response(JSON.stringify(TOP), { status: 200, headers: { "content-type": "application/json" } }));
    render(<DashaTimeline profileId="p1" onExpired={() => {}} />);
    await waitFor(() => expect(screen.getAllByRole("listitem").length).toBeGreaterThan(5));
    const rows = screen.getByRole("list", { name: "Your Dasha periods now" }).querySelectorAll("li");
    expect(rows).toHaveLength(5);
    expect(rows[0].textContent).toContain("Jupiter");
    expect(rows[2].textContent).toContain("16 Aug 2026 to 1 Jan 2027");
    expect(rows[3].textContent).toContain("Not certain");
    expect(rows[3].textContent).toContain("Jupiter or Saturn, depending on your exact birth minute.");
    expect(rows[4].textContent).toContain("changes within minutes of birth time");
    expect(screen.getAllByRole("progressbar")).toHaveLength(3);
    // The life bar sits on top again (owner, 15 Dec 2026), marking the current Mahadasha.
    expect(screen.getByRole("img", { name: "Life periods from Moon to Sun; now in Jupiter" })).toBeTruthy();
    expect(screen.getByText("Your current chain: Jupiter → Venus → Mercury.")).toBeTruthy();
    expect(screen.getByText(/can move by about 5 days either way/)).toBeTruthy();
    // No past or future periods: only one Mahadasha, Saturn's (next) never appears as a row.
    expect(screen.queryByText(/Saturn Mahadasha/)).toBeNull();
  });
  it("says clearly when no period is certain, instead of five empty rows", async () => {
    const none = { as_of: LEVELS.as_of, levels: [
      { level: 1, name: "Mahadasha", certain: false, lord: null, possible: ["Jupiter", "Saturn"] },
      ...[2, 3, 4, 5].map((n) => ({ level: n, name: "x", certain: false, lord: null, possible: [] })),
    ] };
    // Unknown time on a boundary: the bar is declined, and nothing below is certain.
    vi.spyOn(globalThis, "fetch").mockImplementation(async (u) => String(u).includes("/dasha/now")
      ? new Response(JSON.stringify(none), { status: 200, headers: { "content-type": "application/json" } })
      : new Response(JSON.stringify({ code: "BIRTH_TIME_REQUIRED", title: "x" }), { status: 422, headers: { "content-type": "application/problem+json" } }));
    const add = vi.fn();
    render(<DashaTimeline profileId="p1" onExpired={() => {}} onAddTime={add} unknownTime />);
    await waitFor(() => expect(screen.getByRole("note")).toBeTruthy());
    expect(screen.getByText("Your periods are not certain from the birth details given, so they are left out.")).toBeTruthy();
    expect(screen.getByText("Your main period is Jupiter or Saturn, depending on your birth time.")).toBeTruthy();
    expect(screen.queryByRole("list", { name: "Your Dasha periods now" })).toBeNull();
    expect(screen.queryByText(/current chain/)).toBeNull();
    expect(screen.queryByRole("img", { name: /Life periods/ })).toBeNull();
    screen.getByRole("button", { name: "Add a birth time" }).click();
    expect(add).toHaveBeenCalled();
  });
  it("asks for the chart again when it has expired", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response(JSON.stringify({ code: "CHART_EXPIRED", title: "x" }), { status: 410, headers: { "content-type": "application/problem+json" } }));
    const onExpired = vi.fn();
    render(<DashaTimeline profileId="p1" onExpired={onExpired} />);
    await waitFor(() => expect(onExpired).toHaveBeenCalled());
  });
});
