// SPDX-License-Identifier: AGPL-3.0-only
// D93, review sheet A2: the Today card is the viewer's day, so every chart call names their zone.
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, tzQuery, viewerTz } from "../api/client";

afterEach(() => vi.restoreAllMocks());

describe("the viewer's time zone", () => {
  it("comes from the browser and is URL-encoded", () => {
    vi.spyOn(Intl, "DateTimeFormat").mockReturnValue({ resolvedOptions: () => ({ timeZone: "America/Argentina/Buenos_Aires" }) } as Intl.DateTimeFormat);
    expect(viewerTz()).toBe("America/Argentina/Buenos_Aires");
    expect(tzQuery()).toBe("?tz=America%2FArgentina%2FBuenos_Aires");
    expect(tzQuery("&")).toBe("&tz=America%2FArgentina%2FBuenos_Aires");
    expect(api.cardImageUrl("p1", "today")).toBe("/v1/profiles/p1/cards/today.png?tz=America%2FArgentina%2FBuenos_Aires");
  });
  it("is left out when the browser can't say: the server uses the birth place", () => {
    vi.spyOn(Intl, "DateTimeFormat").mockImplementation(() => { throw new Error("no Intl"); });
    expect(viewerTz()).toBe("");
    expect(tzQuery()).toBe("");
  });
});
