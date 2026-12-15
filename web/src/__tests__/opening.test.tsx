// SPDX-License-Identifier: AGPL-3.0-only
// The opening screen (owner, 15 Dec 2026): constellations drawn star to star; no images.
import { act, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Opening from "../components/Opening";

afterEach(() => vi.useRealTimers());

describe("Opening", () => {
  it("tells screen readers what is happening, and draws Saptarishi first", () => {
    const { container } = render(<Opening />);
    expect(screen.getByRole("status").textContent).toBe("Opening your map");
    expect(container.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
    expect(container.textContent).toContain("SAPTARISHI · URSA MAJOR");
    expect(container.querySelectorAll("line.cline")).toHaveLength(7);
    expect(container.querySelectorAll("img, image")).toHaveLength(0);
  });
  it("moves on to Krittika and Mriga, and changes its line", () => {
    vi.useFakeTimers();
    const { container } = render(<Opening />);
    expect(container.textContent).toContain("Gathering your stars");
    act(() => { vi.advanceTimersByTime(7000); });
    expect(container.textContent).toContain("KRITTIKA · THE PLEIADES");
    act(() => { vi.advanceTimersByTime(7000); });
    expect(container.textContent).toContain("MRIGA · ORION");
    expect(container.textContent).not.toContain("Gathering your stars");
  });
});
