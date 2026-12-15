// SPDX-License-Identifier: AGPL-3.0-only
// D94: Love and partnership sits before Desire in Your nature; the Jaimini terms appear only in its
// how-it-works note (E5), never in card text, which the server's guardrails check.
import { describe, expect, it } from "vitest";
import { GROUPS, HOW, OPT_IN } from "../dashboard/config";

describe("Love and partnership", () => {
  it("is shown by default, before Desire, so the four default cards sit together", () => {
    const nature = GROUPS.find((g) => g.id === "g2")!.cards.map((c) => c.id);
    expect(nature).toEqual(["elements", "doshas", "chakras", "partnership", "desire"]);
    expect(OPT_IN.has("partnership")).toBe(false);
    expect(nature.filter((id) => !OPT_IN.has(id))).toHaveLength(4);
  });
  it("names the classical techniques only in the how-it-works note (E5)", () => {
    expect(HOW.partnership).toContain("(the Darakaraka)");
    expect(HOW.partnership).toContain("(the Upapada)");
    expect(HOW.partnership).toContain("not a forecast");
  });
});
