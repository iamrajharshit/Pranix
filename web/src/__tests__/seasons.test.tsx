// SPDX-License-Identifier: AGPL-3.0-only
// D95: seasons for connection are drawn from the engine's months; the chip and the panel hide unless
// the server says "shown", and only "needs_closer_time" shows a note (review sheet v4, J5 and J7).
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { PartnershipSeasons } from "../api/types";
import { SeasonChip, SeasonsPanel, clearSeasons, monthLabel } from "../dashboard/Seasons";

const TEXT = {
  title: "Seasons for connection",
  meeting: "A season for meeting people",
  commitment: "A season for commitment",
  jupiter: "With Jupiter's support",
  jupiter_explain: "The brighter stretch is when Jupiter, the planet of growth, passes the part of your chart linked with partnership.",
  needs_closer_time: "The seasons need a closer birth time to settle, so they are left out.",
  line: "Traditional timing, not a forecast. If you are already with a partner, read these as seasons to deepen the bond.",
};
const SHOWN: PartnershipSeasons = {
  status: "shown",
  horizon_end: "2036-12",
  text: TEXT,
  seasons: [
    { kind: "meeting", start: "2026-06", end: "2027-10", active: true, jupiter: [] },
    { kind: "commitment", start: "2032-08", end: "2035-08", active: false, jupiter: [{ start: "2033-03", end: "2035-04" }] },
  ],
};

function serve(body: PartnershipSeasons) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
    new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } }));
}

beforeEach(() => clearSeasons());
afterEach(() => vi.restoreAllMocks());

describe("seasons for connection", () => {
  it("writes every month with its year", () => {
    expect(monthLabel("2027-03")).toBe("Mar 2027");
    expect(monthLabel("2035-12")).toBe("Dec 2035");
  });

  it("chip shows the season running now, else the next one", async () => {
    serve(SHOWN);
    render(<SeasonChip profileId="p1" />);
    expect(await screen.findByText("Season now · until Oct 2027")).toBeTruthy();
    clearSeasons();
    vi.restoreAllMocks();
    serve({ ...SHOWN, seasons: [SHOWN.seasons[1]] });
    render(<SeasonChip profileId="p2" />);
    expect(await screen.findByText("Next season · Aug 2032 – Aug 2035")).toBeTruthy();
  });

  it("the chip and the panel share one request", async () => {
    const f = serve(SHOWN);
    render(<><SeasonChip profileId="p1" /><SeasonsPanel profileId="p1" accent="#fff" /></>);
    await screen.findByText("Season now · until Oct 2027");
    expect(f).toHaveBeenCalledTimes(1);
    expect(String(f.mock.calls[0][0])).toContain("/v1/profiles/p1/partnership/seasons");
  });

  it("panel lists each season with Jupiter's stretch, its explanation and the fixed line", async () => {
    serve(SHOWN);
    render(<SeasonsPanel profileId="p1" accent="#fff" />);
    const list = await screen.findByRole("list", { name: "Your seasons for connection" });
    const rows = list.querySelectorAll("li");
    expect(rows).toHaveLength(2);
    expect(rows[0].textContent).toContain("A season for meeting people");
    expect(rows[0].textContent).toContain("Now");
    expect(rows[0].textContent).toContain("Jun 2026 – Oct 2027");
    expect(rows[1].textContent).toContain("With Jupiter's support: Mar 2033 – Apr 2035");
    expect(screen.getByText(TEXT.jupiter_explain)).toBeTruthy();
    expect(screen.getByText(TEXT.line)).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Seasons for connection" })).toBeTruthy();
  });

  it("no Jupiter stretch: no explanation", async () => {
    serve({ ...SHOWN, seasons: [SHOWN.seasons[0]] });
    render(<SeasonsPanel profileId="p1" accent="#fff" />);
    await screen.findByText(TEXT.line);
    expect(screen.queryByText(TEXT.jupiter_explain)).toBeNull();
  });

  it("needs a closer time: the note in the reading, never on the face", async () => {
    serve({ ...SHOWN, status: "needs_closer_time", seasons: [] });
    const { container } = render(<><SeasonChip profileId="p1" /><SeasonsPanel profileId="p1" accent="#fff" /></>);
    expect(await screen.findByText(TEXT.needs_closer_time)).toBeTruthy();
    expect(container.querySelector(".season-chip")).toBeNull();
    expect(screen.queryByText(TEXT.line)).toBeNull();
  });

  it.each(["under_18", "parts_uncertain", "none_ahead"] as const)("%s: nothing at all, chip included", async (status) => {
    const f = serve({ ...SHOWN, status, seasons: [] });
    const { container } = render(<><SeasonChip profileId="p1" /><SeasonsPanel profileId="p1" accent="#fff" /></>);
    await waitFor(() => expect(f).toHaveBeenCalled());
    await new Promise((r) => setTimeout(r, 0));
    expect(container.textContent).toBe("");
  });

  it("a failed request draws nothing and is tried again next time", async () => {
    const f = vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      new Response(JSON.stringify({ code: "CHART_EXPIRED", title: "x" }), { status: 410, headers: { "content-type": "application/problem+json" } }));
    const { container, unmount } = render(<SeasonChip profileId="p9" />);
    await waitFor(() => expect(f).toHaveBeenCalledTimes(1));
    await new Promise((r) => setTimeout(r, 0));
    expect(container.textContent).toBe("");
    unmount();
    render(<SeasonChip profileId="p9" />);
    await waitFor(() => expect(f).toHaveBeenCalledTimes(2));
  });
});
