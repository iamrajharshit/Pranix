// SPDX-License-Identifier: AGPL-3.0-only
// D93: a new card is shown only when the server serves it (its text approved on the live site).
import { describe, expect, it } from "vitest";
import { NEW_CARDS, OPT_IN, ORDER, readOptIn, shownCard, writeOptIn } from "../dashboard/config";

describe("which cards the dashboard shows", () => {
  it("before the plan arrives: the twelve established cards, never a new one as a skeleton", () => {
    expect(ORDER.filter((o) => shownCard(o.id, [])).map((o) => o.id)).toHaveLength(12);
    expect(shownCard("aims", [])).toBe(false);
    expect(shownCard("desire", [])).toBe(false);
    expect(shownCard("tree", [])).toBe(false);
    expect(shownCard("today", [])).toBe(false);
    expect(shownCard("partnership", [])).toBe(false);
  });
  it("the desire card is opt-in and remembered only in this browser", () => {
    expect(OPT_IN.has("desire")).toBe(true);
    localStorage.clear();
    expect(readOptIn()).toBe(false);
    writeOptIn(true); expect(readOptIn()).toBe(true);
    writeOptIn(false); expect(readOptIn()).toBe(false);
  });
  it("after the plan: exactly what the server serves", () => {
    const live = ORDER.map((o) => o.id).filter((id) => !NEW_CARDS.has(id));
    expect(shownCard("aims", live)).toBe(false);                 // production while the text is in review
    expect(shownCard("aims", [...live, "aims"])).toBe(true);     // after the owner approves it
  });
});
