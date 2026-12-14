// SPDX-License-Identifier: AGPL-3.0-only
// D93: a new card is shown only when the server serves it (its text approved on the live site).
import { describe, expect, it } from "vitest";
import { NEW_CARDS, ORDER, shownCard } from "../dashboard/config";

describe("which cards the dashboard shows", () => {
  it("before the plan arrives: the twelve established cards, never a new one as a skeleton", () => {
    expect(ORDER.filter((o) => shownCard(o.id, [])).map((o) => o.id)).toHaveLength(12);
    expect(shownCard("aims", [])).toBe(false);
    expect(shownCard("seed", [])).toBe(false);
  });
  it("after the plan: exactly what the server serves", () => {
    const live = ORDER.map((o) => o.id).filter((id) => !NEW_CARDS.has(id));
    expect(shownCard("aims", live)).toBe(false);                 // production while the text is in review
    expect(shownCard("aims", [...live, "aims"])).toBe(true);     // after the owner approves it
  });
});
