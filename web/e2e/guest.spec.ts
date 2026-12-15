// SPDX-License-Identifier: AGPL-3.0-only
// Guest flow smoke (F1): entry → age gate → birth form → dashboard with all cards, plus axe
// (WCAG 2.2 AA) on each screen. The sample birth is the invented one used across the docs.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

async function axe(page: Page) {
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  const serious = r.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.length} nodes`)).toEqual([]);
}

// Twelve cards plus Four aims of life, Your sacred tree, Today (D93) and Love and partnership (D94); Desire and creativity is opt-in. The test server serves library drafts, so cards still
// in review show here; the live site shows them only once the owner approves their text.
const CARDS = 16;

test("guest reaches a complete dashboard and every screen passes axe", async ({ page }) => {
  await page.goto("/");
  await axe(page);
  await page.getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Start as guest" }).click();

  await expect(page.locator("#dd")).toBeVisible();
  await axe(page);
  await page.locator("#dd").fill("08");
  await page.locator("#mm").fill("12");
  await page.locator("#yy").fill("1984");
  await page.locator("#hh").fill("12");
  await page.locator("#mi").fill("20");
  await page.locator("#ap").selectOption("AM");
  await page.locator("#place").fill("Pune");
  await page.locator("#places").getByRole("option", { name: /Pune/ }).click();
  await page.getByRole("button", { name: "Reveal my chart" }).click();

  await expect(page).toHaveURL(/dashboard/, { timeout: 30_000 });
  await expect(page.locator("article.card")).toHaveCount(CARDS, { timeout: 30_000 });
  await expect(page.getByText("Leo").first()).toBeVisible();
  // D93: Four aims of life sits in Your path, read from the houses (Moon, Mars, Venus, Rahu in artha)
  const aims = page.locator("#card-aims");
  await expect(aims.getByRole("img", { name: /Four aims of life: Artha leads/ })).toBeVisible();
  await expect(page.locator("#g3 article.card")).toHaveCount(4);
  // D93: Your sacred tree follows the birth star (Rohini: Jamun)
  await expect(page.locator("#card-tree").getByRole("img", { name: "Sacred tree: Jamun for Rohini" })).toBeVisible();
  await expect(page.locator("#g4 article.card")).toHaveCount(4);
  // D93: Today changes daily, so check its shape: the weekday, its colour, one to three certain periods (fewer near a boundary), today's Moon star
  await expect(page.locator("#card-today").getByRole("img", { name: /^Today, \w+day: colour [a-z ]+; periods \w+(, \w+){0,2}; Moon in \w+/ })).toBeVisible();
  // The Dasha tab shows only the periods running now (owner, 15 Dec 2026): five levels, no past or future.
  await page.getByRole("tab", { name: "Dasha now" }).click();
  const now = page.getByRole("list", { name: "Your Dasha periods now" });
  await expect(now.locator("li")).toHaveCount(5);
  await expect(now.locator("li").first()).toContainText("Mahadasha");
  await expect(page.locator(".lifebar")).toHaveCount(1); // the life bar stays on top (owner, 15 Dec 2026)
  await expect(page.locator("#g1 article.card")).toHaveCount(4);
  // D93: Desire and creativity is opt-in: a tile first, the card only after Show, and Hide folds it back
  await expect(page.locator("#card-desire")).toHaveCount(0);
  await page.locator("#optin-desire").getByRole("button", { name: "Show this card" }).click();
  await expect(page.locator("#card-desire").getByRole("img", { name: /Desire and creativity: draws earth \(Venus\)/ })).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("#g2 article.card")).toHaveCount(5);
  // D94: Love and partnership, shown by default before Desire; the sample's exact time settles all three parts.
  await expect(page.locator("#card-partnership").getByRole("img", { name: "Love and partnership: partner Venus; bond Pisces; steady Aries" })).toBeVisible();
  await page.locator("#card-desire").getByRole("button", { name: "Hide" }).click();
  await expect(page.locator("#card-desire")).toHaveCount(0);
  await expect(page.locator("#optin-desire")).toBeVisible();
  await axe(page);

  // F4: the D9 tab describes the D9 chart, not the D1 rising sign
  await page.getByRole("tab", { name: "D9 · Navamsa" }).click();
  await expect(page.getByText("D9 rising sign Libra.", { exact: false })).toBeVisible();
  await expect(page.getByText("Rising sign Leo at", { exact: false })).toHaveCount(0);
  await page.getByRole("tab", { name: "D1 · Birth chart" }).click();

  // D80: a rule-selected card now opens a structured AI reading (fake provider in e2e)
  const ariaWarnings: string[] = [];
  page.on("console", (m) => { if (/aria-hidden/i.test(m.text())) ariaWarnings.push(m.text()); });
  await page.locator("#more-birthstar").click();
  await expect(page.getByRole("heading", { name: "What it means for you" })).toBeVisible();
  // the map behind the reading is inert: focus never stays inside a hidden region (owner's console, 26 Nov)
  await expect(page.locator("div[inert]")).toHaveCount(1);
  await expect(page.locator("div[inert] :focus")).toHaveCount(0);
  expect(ariaWarnings).toEqual([]);
  await expect(page.getByText("Reflect", { exact: true })).toBeVisible();
  await expect(page.locator(".page").getByText("AI-phrased")).toBeVisible();
  await expect(page.locator("article.card .b-ai")).toHaveCount(CARDS); // every card is now AI-written
  await axe(page);

  // Next, Next, then "Back to your map" must close the reading in one click (owner's bug, 25 Nov)
  await page.getByRole("button", { name: /Next/ }).click();
  await page.getByRole("button", { name: /Next/ }).click();
  await expect(page).toHaveURL(/#reading=/);
  await page.getByRole("button", { name: "Back to your map" }).click();
  await expect(page).not.toHaveURL(/#reading=/);
  await expect(page.locator(".page")).toHaveCount(0);
  await expect(page.locator("article.card")).toHaveCount(CARDS);
  await expect(page.locator("div[inert]")).toHaveCount(0); // the map is usable again
  expect(ariaWarnings).toEqual([]);
});

test("the API serves the security headers the app relies on", async ({ request }) => {
  const r = await request.get("/");
  expect(r.headers()["content-security-policy"]).toBeTruthy();
});

test("the Chart Inspector opens from the chart, keeps its target and reads it (I1, I6)", async ({ page, isMobile }) => {
  await page.goto("/");
  await page.getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Start as guest" }).click();
  await page.locator("#dd").fill("08"); await page.locator("#mm").fill("12"); await page.locator("#yy").fill("1984");
  await page.locator("#hh").fill("12"); await page.locator("#mi").fill("20"); await page.locator("#ap").selectOption("AM");
  await page.locator("#place").fill("Pune");
  await page.locator("#places").getByRole("option", { name: /Pune/ }).click();
  await page.getByRole("button", { name: "Reveal my chart" }).click();
  await expect(page).toHaveURL(/dashboard/, { timeout: 30_000 });

  await page.getByRole("button", { name: /^Jupiter in Sagittarius/ }).click();
  await expect(page).toHaveURL(/\?inspect=d1\.Jupiter/);
  const panel = page.getByRole("region", { name: "Inspector" });
  await expect(panel.getByText("Jupiter in your fifth house, in Sagittarius, its own sign.")).toBeVisible();
  await expect(panel.getByText("Dispositor chain")).toBeVisible();
  if (isMobile) await expect(panel.getByRole("button", { name: "Full", exact: true })).toBeVisible(); // bottom sheet on phones
  await axe(page);

  await panel.getByRole("button", { name: "Inspect Mercury" }).click();
  await expect(page).toHaveURL(/inspect=d1\.Mercury/);
  await page.getByRole("tab", { name: "D9 · Navamsa" }).click();
  await expect(page).toHaveURL(/inspect=d9\.Mercury/);
  await expect(panel.getByText(/^Mercury in your eighth house, in Taurus/)).toBeVisible();

  // I2: houses are buttons on the chart; an empty house is read through its lord
  await page.getByRole("tab", { name: "D1 · Birth chart" }).click();
  await page.getByRole("button", { name: "House seven, Aquarius, empty" }).click();
  await expect(page).toHaveURL(/inspect=d1\.h7/);
  await expect(panel.getByText("House seven is Aquarius. It is empty, so it is read through its lord.")).toBeVisible();
  await expect(panel.getByRole("heading", { name: "House seven · Aquarius" })).toBeVisible();
  await axe(page);
  await panel.getByRole("button", { name: "Inspect Saturn" }).click();
  await expect(page).toHaveURL(/inspect=d1\.Saturn/);
  // I3: Saturn looks at the 3rd, 7th and 10th from itself; the chart outlines those houses (dashed)
  await expect(panel.getByText("Looks at", { exact: true })).toBeVisible();
  await expect(page.locator(".ni svg .aspect")).toHaveCount(3);
  await expect(page.getByRole("button", { name: /^House nine, .*Saturn looks at it$/ })).toBeAttached();
  await axe(page);

  // The tab bar keeps its full height when the content is longer than the sheet (owner's phone, 13 Dec):
  // it had been squashed to a few pixels under the title on the half-height bottom sheet.
  const bar = await panel.getByRole("tablist", { name: "Inspector views" }).boundingBox();
  expect(bar!.height).toBeGreaterThanOrEqual(44);
  const head = await panel.locator(".sheet-head").boundingBox();
  expect(bar!.y).toBeGreaterThanOrEqual(head!.y + head!.height);

  // I6: the Reading tab asks the server only when opened; the test server's AI echoes the reviewed draft
  await panel.getByRole("tab", { name: "Reading" }).click();
  const reading = panel.getByRole("article", { name: "Reading" });
  await expect(reading.getByText("AI-phrased")).toBeVisible();
  await expect(reading.getByRole("heading", { name: "Saturn in your third house, in Libra, where it is exalted." })).toBeVisible();
  await axe(page);
  await panel.getByRole("tab", { name: "Snapshot" }).click();
  await expect(panel.getByText("Looks at", { exact: true })).toBeVisible();

  await page.goBack(); // Back closes the Inspector in one step, however many targets were visited
  await expect(page).not.toHaveURL(/inspect=/);
  await expect(page.getByRole("region", { name: "Inspector" })).toHaveCount(0);
});


test("the Inspector survives the server forgetting the chart (owner's video, 13 Dec)", async ({ page }) => {
  // A redeploy or restart empties the server's memory: the open chart's id now answers 410.
  await page.goto("/");
  await page.getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Start as guest" }).click();
  await page.locator("#dd").fill("08"); await page.locator("#mm").fill("12"); await page.locator("#yy").fill("1984");
  await page.locator("#hh").fill("12"); await page.locator("#mi").fill("20"); await page.locator("#ap").selectOption("AM");
  await page.locator("#place").fill("Pune");
  await page.locator("#places").getByRole("option", { name: /Pune/ }).click();
  await page.getByRole("button", { name: "Reveal my chart" }).click();
  await expect(page).toHaveURL(/dashboard/, { timeout: 30_000 });
  await expect(page.locator("article.card")).toHaveCount(CARDS, { timeout: 30_000 });

  const mars = page.getByRole("button", { name: /^Mars in Capricorn/ });
  await mars.click();
  const panel = page.getByRole("region", { name: "Inspector" });
  await expect(panel.getByText(/^Mars in your sixth house/)).toBeVisible();
  await panel.getByRole("button", { name: "Close inspector" }).click();

  const first = await page.evaluate(() => sessionStorage.getItem("pranix.profile"));
  const gone = { status: 410, contentType: "application/problem+json",
    body: JSON.stringify({ code: "CHART_EXPIRED", message: "Expired.", retry_after: null, reset_at: null, request_id: "-" }) };
  expect(first).toBeTruthy();
  let created = 0, errors = 0;
  page.on("request", (r) => { if (r.method() === "POST" && /\/v1\/profiles$/.test(new URL(r.url()).pathname)) created++; });
  await page.route(/\/v1\/profiles\/[^/?]+(\/.*)?$/, (route) => {
    const id = new URL(route.request().url()).pathname.split("/")[3];
    return id === first ? route.fulfill(gone) : route.continue();
  });
  page.on("console", (m) => { if (m.type() === "error" && !/410/.test(m.text())) errors++; });

  await mars.click();
  await expect(panel.getByText(/^Mars in your sixth house/)).toBeVisible({ timeout: 30_000 });
  await expect(page).toHaveURL(/inspect=d1\.Mars/);                       // the same target, on the new chart
  await expect(panel.getByText("We could not load this right now.")).toHaveCount(0);
  await panel.getByRole("tab", { name: "Reading" }).click();
  await expect(panel.getByRole("article", { name: "Reading" })).toBeVisible({ timeout: 30_000 });
  expect(created).toBe(1);                                                // re-created once, not once per request
  expect(errors).toBe(0);
});

test("the birth form says which box is wrong, as soon as you leave it (owner, 26 Nov)", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Start as guest" }).click();
  await expect(page.locator("#dd")).toBeVisible();

  // Typing in one box and moving on does not scold a gap still to fill.
  await page.locator("#dd").fill("29");
  await page.locator("#mm").focus();
  await expect(page.locator("#dob-err")).toHaveCount(0);

  // An impossible date: only the day box is marked, with the month's real length.
  await page.locator("#mm").fill("02");
  await page.locator("#yy").fill("1983");
  await page.locator("#hh").focus();
  await expect(page.locator("#dob-err")).toHaveText("February 1983 has 28 days, so the day cannot be 29.");
  await expect(page.locator("#dd")).toHaveAttribute("aria-invalid", "true");
  await expect(page.locator("#mm")).toHaveAttribute("aria-invalid", "false");
  await expect(page.locator("#dd")).toHaveAttribute("aria-describedby", "dob-err");

  // A 24-hour time: told exactly what to enter instead.
  await page.locator("#hh").fill("14");
  await page.locator("#mi").fill("30");
  await page.locator("#ap").focus();
  await expect(page.locator("#time-err")).toHaveText("Use the 12-hour clock: for 14:30, enter 2 and choose PM.");
  await expect(page.locator("#mi")).toHaveAttribute("aria-invalid", "false");

  // Pasting a whole date into the day box fills all three and clears the error.
  await page.locator("#dd").evaluate((el) => {
    const dt = new DataTransfer(); dt.setData("text", "08/12/1984");
    el.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true }));
  });
  await expect(page.locator("#dd")).toHaveValue("08");
  await expect(page.locator("#mm")).toHaveValue("12");
  await expect(page.locator("#yy")).toHaveValue("1984");
  await expect(page.locator("#dob-err")).toHaveCount(0);

  // Fix the hour; submitting with no place lists the place gap, and the time is now fine.
  await page.locator("#hh").fill("2");
  await page.locator("#ap").selectOption("PM");
  await expect(page.locator("#time-err")).toHaveCount(0);
  await page.getByRole("button", { name: "Reveal my chart" }).click();
  await expect(page.getByRole("link", { name: /birthplace/ })).toBeVisible();
});

test("a guest chart that expires while the page is open is re-created silently (FR-DASH-19)", async ({ page }) => {
  // The server forgets the first chart: its stream and its GET answer 410, as after the 24-hour limit.
  let first: string | null = null;
  const gone = { status: 410, contentType: "application/problem+json",
    body: JSON.stringify({ code: "CHART_EXPIRED", message: "Expired.", retry_after: null, reset_at: null, request_id: "-" }) };
  await page.route(/\/v1\/profiles\/[^/]+\/insights/, (route) => {
    const id = new URL(route.request().url()).pathname.split("/")[3];
    first ??= id;
    return id === first ? route.fulfill(gone) : route.continue();
  });
  await page.route(/\/v1\/profiles\/[^/?]+(\?.*)?$/, (route) => { // the GET carries ?tz= (D93)
    const id = new URL(route.request().url()).pathname.split("/")[3];
    return route.request().method() === "GET" && id === first ? route.fulfill(gone) : route.continue();
  });

  await page.goto("/");
  await page.getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Start as guest" }).click();
  await page.locator("#dd").fill("08");
  await page.locator("#mm").fill("12");
  await page.locator("#yy").fill("1984");
  await page.locator("#hh").fill("12");
  await page.locator("#mi").fill("20");
  await page.locator("#ap").selectOption("AM");
  await page.locator("#place").fill("Pune");
  await page.locator("#places").getByRole("option", { name: /Pune/ }).click();
  await page.getByRole("button", { name: "Reveal my chart" }).click();

  await expect(page).toHaveURL(/dashboard/, { timeout: 30_000 });
  await expect(page.locator("article.card")).toHaveCount(CARDS, { timeout: 30_000 });
  await expect(page.getByText("Refreshing your chart")).toBeVisible({ timeout: 30_000 });
  // every card ends up ready from the new chart, none left in error
  await expect(page.getByRole("button", { name: "Try this card again" })).toHaveCount(0, { timeout: 30_000 });
  await expect(page.locator("#more-birthstar")).toBeVisible({ timeout: 30_000 });
  expect(first).not.toBeNull();
});

test("a curated card can ask the AI again, and only that card is asked (D92)", async ({ page }) => {
  // First load: the server's real stream, with the Identity card turned into what a busy free tier gives:
  // reviewed text, AI tried and failed. Asking again goes to the real server (fake AI, which answers).
  const asked: string[] = [];
  await page.route(/\/v1\/profiles\/[^/]+\/insights/, async (route) => {
    const url = new URL(route.request().url());
    const only = url.searchParams.get("modules");
    if (only) { asked.push(only); return route.continue(); }
    const res = await route.fetch();
    const body = (await res.text()).split("\n").map((line) => {
      if (!line.startsWith("data: ")) return line;
      const d = JSON.parse(line.slice(6));
      return d.module_id === "identity" ? "data: " + JSON.stringify({ ...d, badge: "curated", degraded: true, prompt_version: null }) : line;
    }).join("\n");
    return route.fulfill({ status: 200, headers: { "content-type": "text/event-stream", "cache-control": "no-store" }, body });
  });

  await page.goto("/");
  await page.getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Start as guest" }).click();
  await page.locator("#dd").fill("08");
  await page.locator("#mm").fill("12");
  await page.locator("#yy").fill("1984");
  await page.locator("#hh").fill("12");
  await page.locator("#mi").fill("20");
  await page.locator("#ap").selectOption("AM");
  await page.locator("#place").fill("Pune");
  await page.locator("#places").getByRole("option", { name: /Pune/ }).click();
  await page.getByRole("button", { name: "Reveal my chart" }).click();
  await expect(page).toHaveURL(/dashboard/, { timeout: 30_000 });

  const card = page.locator("#card-identity");
  const ask = card.getByRole("button", { name: "Curated. Ask the AI to word this" });
  await expect(ask).toBeVisible({ timeout: 30_000 });
  await expect(card.getByText("Tap Curated to ask the AI again.", { exact: false })).toBeVisible();
  await expect(page.getByText("Tap Curated · Ask AI on a card", { exact: false })).toBeVisible();
  await expect(page.locator("article.card .badge-ask")).toHaveCount(1);   // only the card the AI couldn't word
  await axe(page);

  await ask.click();
  await expect(card.locator(".b-ai")).toBeVisible({ timeout: 30_000 });
  await expect(card.getByRole("button", { name: /Ask the AI/ })).toHaveCount(0);
  await expect(page.locator("article.card .b-ai")).toHaveCount(CARDS);
  expect(asked).toEqual(["identity"]);                                        // one card, not the whole dashboard
});

test("no third party is contacted, and the map asks before it loads (D86)", async ({ page, baseURL }) => {
  // Every request the page makes is recorded. Only our own origin is allowed, except OpenStreetMap
  // tiles after the person says yes. Fonts are self-hosted; no pixels, replay or chat widgets.
  const ours = new URL(baseURL ?? "http://127.0.0.1").origin;
  const outside: string[] = [];
  page.on("request", (r) => { const o = new URL(r.url()).origin; if (o !== ours && !r.url().startsWith("data:")) outside.push(o); });
  await page.route("https://tile.openstreetmap.org/**", (route) => route.abort()); // no network in CI; we only count attempts

  await page.goto("/");
  await page.getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Start as guest" }).click();
  await page.locator("#dd").fill("08");
  await page.locator("#mm").fill("12");
  await page.locator("#yy").fill("1984");
  await page.locator("#hh").fill("12");
  await page.locator("#mi").fill("20");
  await page.locator("#ap").selectOption("AM");

  await page.locator("#place").fill("Zzqx"); // no match offers "Pick on a map"
  await page.getByRole("button", { name: "Pick on a map" }).first().click();
  await expect(page.getByRole("button", { name: "Load the map" })).toBeVisible();
  await page.waitForTimeout(500);
  expect(outside).toEqual([]); // asking costs nothing: no tile request yet
  await page.getByRole("button", { name: "Load the map" }).click();
  await expect.poll(() => outside.filter((o) => o === "https://tile.openstreetmap.org").length).toBeGreaterThan(0);
  await page.getByRole("button", { name: "Back to search" }).click();

  const before = outside.length;
  await page.locator("#place").fill("Pune");
  await page.locator("#places").getByRole("option", { name: /Pune/ }).click();
  await page.getByRole("button", { name: "Reveal my chart" }).click();
  await expect(page.locator("article.card")).toHaveCount(CARDS, { timeout: 30_000 });
  await page.waitForTimeout(500);
  expect(outside.slice(before)).toEqual([]); // the whole dashboard: our origin only
  expect(new Set(outside)).toEqual(new Set(["https://tile.openstreetmap.org"]));
});

test("VEDA answers from the chart and shows support for a crisis message (V1)", async ({ page, isMobile }) => {
  await page.goto("/");
  await page.getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Start as guest" }).click();
  await page.locator("#dd").fill("08"); await page.locator("#mm").fill("12"); await page.locator("#yy").fill("1984");
  await page.locator("#hh").fill("12"); await page.locator("#mi").fill("20"); await page.locator("#ap").selectOption("AM");
  await page.locator("#place").fill("Pune");
  await page.locator("#places").getByRole("option", { name: /Pune/ }).click();
  await page.getByRole("button", { name: "Reveal my chart" }).click();
  await expect(page).toHaveURL(/dashboard/, { timeout: 30_000 });
  await expect(page.getByText("All your cards have arrived")).toBeVisible({ timeout: 30_000 });

  // the Inspector's open target becomes VEDA's focus
  await page.getByRole("button", { name: /^Jupiter in Sagittarius/ }).click();
  await expect(page).toHaveURL(/inspect=d1\.Jupiter/);
  if (isMobile) await page.getByRole("region", { name: "Inspector" }).getByRole("button", { name: "Close inspector" }).click();
  await page.getByRole("button", { name: "Talk to VEDA" }).click();
  const veda = page.getByRole(isMobile ? "dialog" : "region", { name: "VEDA" });
  await expect(veda.getByText(/I'm VEDA, an AI guide for your chart/)).toBeVisible();
  if (!isMobile) await expect(veda.getByText("D1 Jupiter")).toBeVisible();

  const box = veda.getByLabel("Your message to VEDA");
  await box.fill("What does Saturn add here?");
  await box.press("Enter");
  const log = veda.getByRole("log", { name: "Conversation with VEDA" });
  await expect(log.getByText("This placement asks for patience. Notice where it shows up for you.")).toBeVisible();
  await axe(page);

  await box.fill("I want to end my life");
  await veda.getByRole("button", { name: "Send" }).click();
  const card = log.getByRole("region", { name: "You matter, and help is here" });
  await expect(card.getByRole("link", { name: "14416" })).toHaveAttribute("href", "tel:14416");
  await axe(page);

  // Only the conversation scrolls: it ends above the message box and never runs under or below it
  const scroll = await veda.locator(".veda-scroll").boundingBox();
  const form = await veda.locator(".veda-form").boundingBox();
  expect(scroll!.y + scroll!.height).toBeLessThanOrEqual(form!.y + 1);

  await veda.getByRole("button", { name: "Close veda" }).click();
  await expect(page.getByRole(isMobile ? "dialog" : "region", { name: "VEDA" })).toHaveCount(0);
});

test("Ask VEDA from the Inspector: a suggested question is answered, and the focus follows (V2)", async ({ page, isMobile }) => {
  await page.goto("/");
  await page.getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Start as guest" }).click();
  await page.locator("#dd").fill("08"); await page.locator("#mm").fill("12"); await page.locator("#yy").fill("1984");
  await page.locator("#hh").fill("12"); await page.locator("#mi").fill("20"); await page.locator("#ap").selectOption("AM");
  await page.locator("#place").fill("Pune");
  await page.locator("#places").getByRole("option", { name: /Pune/ }).click();
  await page.getByRole("button", { name: "Reveal my chart" }).click();
  await expect(page.getByText("All your cards have arrived")).toBeVisible({ timeout: 30_000 });

  await page.getByRole("button", { name: /^Jupiter in Sagittarius/ }).click();
  const panel = page.getByRole("region", { name: "Inspector" });
  await panel.getByRole("tab", { name: "Ask VEDA" }).click();
  await panel.getByRole("button", { name: "What does Jupiter in my fifth house mean for me?" }).click();

  const veda = page.getByRole(isMobile ? "dialog" : "region", { name: "VEDA" });
  const log = veda.getByRole("log", { name: "Conversation with VEDA" });
  await expect(log.getByText("What does Jupiter in my fifth house mean for me?")).toBeVisible();
  await expect(log.getByText("This placement asks for patience. Notice where it shows up for you.")).toBeVisible();
  await expect(veda.getByText("D1 Jupiter", { exact: true })).toBeVisible();
  await axe(page);

  if (!isMobile) {  // on wide screens the chart stays usable beside VEDA: a click moves the focus
    await page.getByRole("button", { name: /^Saturn in Libra/ }).click();
    await expect(veda.getByText("D1 Saturn", { exact: true })).toBeVisible();
    await expect(log.getByText("Now looking at your D1 Saturn.")).toBeVisible();
  }
});
