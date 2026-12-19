// ITERATION_015. Tests marked (mocked) replace the /routes ANSWER with the saved two-passage answer (or a hand-edited copy):
// they test the UI contract, not the model. The unmocked test runs the real server on the staged cavity.
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";

const FIX = JSON.parse(readFileSync(new URL("../../tests/fixtures/routes_two_passages.json", import.meta.url), "utf8"));

async function blockExternal(page: Page): Promise<string[]> {
  const external: string[] = [];
  await page.route("**/*", (route) => {
    const u = new URL(route.request().url());
    if (u.hostname === "127.0.0.1" || u.hostname === "localhost") return route.continue();
    external.push(route.request().url());
    return route.abort();
  });
  return external;
}

async function mockRoutes(page: Page, body: unknown) {
  await page.route("**/api/structure/*/routes", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) }));
}

async function runCommander(page: Page, refined = true) {
  await page.goto("/");
  await page.getByTestId("tab-cmd").click();
  await page.getByTestId("cmd-run").click();
  await expect(page.getByTestId("cmd-stage")).toContainText(refined ? "REFINED (200 runs)" : "PRELIMINARY", { timeout: 120000 });
}

test("real server, staged cavity: both numbers, assumptions, chart = rows = table, wording, offline", async ({ page }) => {
  const external = await blockExternal(page);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await runCommander(page);
  const rows = page.getByTestId("cmd-route-row");
  const n = await rows.count();
  expect(n).toBeGreaterThan(0);
  for (let i = 0; i < n; i++) {
    await expect(rows.nth(i).getByTestId("cmd-route-risk")).toContainText("on a 0 to 1 scale");
    await expect(rows.nth(i).getByTestId("cmd-route-time")).toContainText("assumed speeds");
  }
  await expect(page.getByTestId("cmd-tradeoff-chart")).toHaveAttribute("data-points", String(n));
  await expect(page.getByTestId("cmd-tradeoff-table").locator("tbody tr")).toHaveCount(n);
  await expect(page.getByTestId("cmd-tradeoff-text")).toContainText("Compared among the");
  await expect(page.getByTestId("cmd-time-assumptions")).toContainText("assumption, not from a protocol or measurement");
  await expect(page.getByTestId("cmd-route-note")).toContainText("does not mean safe");
  const all = (await page.getByTestId("commander").innerText()).toLowerCase();
  expect(all).not.toMatch(/\b(is|are|be|deemed|certified|confirmed)\s+safe\b/);
  expect(errors).toEqual([]);
  expect(external).toEqual([]);
});

test("(mocked) safest and fastest are different routes, badges are words, the sentence quotes the answer's numbers", async ({ page }) => {
  await blockExternal(page);
  await mockRoutes(page, FIX);
  await runCommander(page);
  const rows = page.getByTestId("cmd-route-row");
  await expect(rows).toHaveCount(FIX.routes.length);
  const s = FIX.tradeoff.safest_rank, f = FIX.tradeoff.fastest_rank;
  expect(s).not.toBe(f);
  await expect(rows.nth(s - 1).getByTestId("cmd-badge").first()).toContainText("SAFEST (lowest estimated risk)");
  await expect(rows.nth(f - 1)).toContainText("FASTEST (lowest estimated time)");
  await expect(rows.nth(s - 1)).not.toContainText("FASTEST");
  await expect(page.getByTestId("cmd-tradeoff-text")).toHaveText(FIX.tradeoff.text);
  await expect(page.getByTestId("cmd-tradeoff-chart")).toHaveAttribute("data-front", FIX.tradeoff.not_beaten_ranks.join(","));
  const plan = await page.getByTestId("cmd-plan").getAttribute("data-routes");
  expect(Number(plan)).toBe(FIX.routes.length);
  const all = (await page.getByTestId("commander").innerText());
  expect(all).not.toMatch(/\b(is|are|be|deemed|certified|confirmed)\s+safe\b/i);
});

test("(mocked) a route the server calls beaten shows BEATEN by that route, and an unsafe-looking safest route carries the caveat", async ({ page }) => {
  await blockExternal(page);
  const body = JSON.parse(JSON.stringify(FIX));
  const r2 = body.routes[1]; r2.dominated = true; r2.dominated_by = [1];
  const s = body.routes.find((r: any) => r.rank === body.tradeoff.safest_rank);
  s.lower_risk = false; s.max_exposure = 0.3; s.retreat_ok = false; s.worst_point.nearest_element = "wall_a";
  await mockRoutes(page, body);
  await runCommander(page);
  await expect(page.getByTestId("cmd-route-row").nth(1)).toContainText("BEATEN by Route 1");
  const row = page.getByTestId("cmd-route-row").nth(s.rank - 1);
  await expect(row.getByTestId("cmd-route-caveat")).toContainText("still passes within 0.4 m of a possible keystone (wall_a) and cannot be backed out with a casualty; not a lower-risk route");
  const text = await row.innerText();
  expect((text.match(/lower[- ]risk/gi) ?? []).length).toBe(1);   // only inside the negated caveat
});

test("(mocked) hostile strings from the server are shown as text, nothing runs or is injected", async ({ page }) => {
  await blockExternal(page);
  const evil = `<img src=x onerror="window.__pwned=1"><script>window.__pwned=1</script>`;
  const body = JSON.parse(JSON.stringify(FIX));
  body.tradeoff.text = evil; body.tradeoff.ranking_note = evil; body.tradeoff.time_note = evil;
  body.routes[0].reason = evil; body.routes[0].labels = [evil, "__proto__", "safest"];
  body.routes[0].worst_point.nearest_element = evil;
  body.settings.time_model.includes = evil; body.settings.time_model.status = evil;
  await mockRoutes(page, body);
  let dialog = false;
  page.on("dialog", async (d) => { dialog = true; await d.dismiss(); });
  await runCommander(page);
  await expect(page.getByTestId("cmd-tradeoff-text")).toContainText("<img src=x");
  expect(await page.evaluate(() => (window as any).__pwned)).toBeUndefined();
  expect(await page.locator("#commander img, #commander script").count()).toBe(0);
  expect(dialog).toBe(false);
});

test("(mocked) an answer without the new fields does not crash the screen", async ({ page }) => {
  await blockExternal(page);
  const body = JSON.parse(JSON.stringify(FIX));
  delete body.tradeoff; delete body.settings.time_model;
  for (const r of body.routes) for (const k of ["risk", "time_min", "travel_s", "regime_m", "safety_rank", "time_rank", "labels", "dominated", "dominated_by", "lower_risk"]) delete r[k];
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await mockRoutes(page, body);
  await runCommander(page);
  await expect(page.getByTestId("cmd-route-row").first()).toContainText("estimate not available");
  await expect(page.getByTestId("cmd-route-row").first()).toContainText("Route 1");
  expect(errors).toEqual([]);
});

test("(mocked) the chart is an image with a text description and a real table", async ({ page }) => {
  await blockExternal(page);
  await mockRoutes(page, FIX);
  await runCommander(page);
  const cv = page.getByTestId("cmd-tradeoff-chart");
  await expect(cv).toHaveAttribute("role", "img");
  await expect(cv).toHaveAttribute("aria-label", /Risk against estimated time for 3 routes/);
  const tbl = page.getByTestId("cmd-tradeoff-table");
  await expect(tbl.locator("caption")).toContainText("same numbers as the chart");
  await expect(tbl.locator("th[scope=col]").first()).toBeVisible();
  const cells = await tbl.locator("tbody tr").first().locator("td").allInnerTexts();
  expect(cells[0]).toBe("Route 1"); expect(cells[1]).toBe(FIX.routes[0].risk.toFixed(2));
});
