// SPDX-License-Identifier: AGPL-3.0-only
// Royal jewel tones (owner, 15 Dec 2026): every planet's label stays readable on its stone.
import { describe, expect, it } from "vitest";
import { PLANET_COLOR } from "../dashboard/config";
import { contrast, gem, inkOn } from "../dashboard/gem";

describe("jewel tones", () => {
  it("every planet's text reads at 4.5:1 or better on its stone", () => {
    for (const [planet, hex] of Object.entries(PLANET_COLOR)) {
      expect(contrast(hex, inkOn(hex)), planet).toBeGreaterThanOrEqual(4.5);
    }
  });
  it("every stone but onyx stands out 3:1 on the card tile by itself", () => {
    const tile = "#0C0C27"; // .vis over a card panel
    for (const [planet, hex] of Object.entries(PLANET_COLOR)) expect(contrast(hex, tile), planet).toBeGreaterThanOrEqual(3);
  });
  it("deep stones take light text, light stones dark text", () => {
    expect(inkOn(PLANET_COLOR.Mars)).toBe("#FFF7E8"); // ruby
    expect(inkOn(PLANET_COLOR.Jupiter)).toBe("#14112A"); // topaz gold
  });
  it("draws a gem with a gold rim, thinner on small dots", () => {
    const big = gem("#B92540", 52), dot = gem("#B92540", 9, false);
    expect(big.background).toContain("radial-gradient");
    expect(big.border).toBe("1.5px solid rgba(214,182,110,.75)");
    expect(dot.border).toBe("1px solid rgba(214,182,110,.75)");
    expect(dot.boxShadow).toBe("none");
  });
});
