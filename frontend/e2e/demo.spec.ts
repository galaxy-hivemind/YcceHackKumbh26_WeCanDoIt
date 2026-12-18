import { expect, test } from "@playwright/test";

// ITERATION_013: the whole demo script (docs/development/DEMO_SCRIPT.md) in one run, offline.
test("demo script runs end to end", async ({ page }) => {
  const external: string[] = [];
  page.on("request", (r) => { if (!r.url().startsWith("http://127.0.0.1")) external.push(r.url()); });
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  const t0 = Date.now();

  // 1 header
  await page.goto("/");
  await expect(page.getByText("no network resources")).toBeVisible();

  // 2 buried knock -> candidate
  await page.getByTestId("scenario").selectOption("knock_synth");
  await page.locator("#seed").fill("3");
  await page.locator("#snr").fill("-5");
  await page.getByTestId("run").click();
  await expect(page.getByTestId("verdict-badge")).toHaveText(/^\W*CANDIDATE/, { timeout: 60000 });
  await expect(page.getByTestId("answer-banner")).toContainText("for rescuer verification");

  // 3 generator decoy -> no candidate
  await page.getByTestId("scenario").selectOption("decoy_generator");
  await page.locator("#seed").fill("0");
  await page.locator("#snr").fill("5");
  await page.getByTestId("run").click();
  await expect(page.getByTestId("verdict-badge")).toHaveText(/NO_CANDIDATE/, { timeout: 60000 });

  // 4 scene and feature sheet
  await page.getByTestId("tab-struct").click();
  await page.getByTestId("st-case").selectOption("staged_cavity");
  await page.getByTestId("st-seed").fill("0");
  await page.getByTestId("st-make").click();
  await expect(page.getByTestId("st-summary")).toContainText("elements");
  await expect(page.getByTestId("st-sheet")).toBeVisible();

  // 5 keystone map
  await page.getByTestId("st-runs").fill("30");
  await page.getByTestId("st-analyze").click();
  await expect(page.getByTestId("rank-row").first()).toBeVisible({ timeout: 120000 });
  await expect(page.getByTestId("st-rank")).toContainText("KEYSTONE");

  // 6 what-if
  await page.getByTestId("st-wi-el").selectOption("wall_L_low");
  await page.getByTestId("st-wi").click();
  await expect(page.getByTestId("st-whatif-out")).toContainText("Removing wall_L_low");

  // 7 routes
  await page.getByTestId("st-routes").click();
  await expect(page.getByTestId("route-row").first()).toBeVisible({ timeout: 120000 });
  await expect(page.getByTestId("st-routes-out")).toContainText("not safe");

  // 8 shoring
  await page.getByTestId("st-sh-el").selectOption("roof_slab");
  await page.getByTestId("st-shore").click();
  await expect(page.getByTestId("st-shore-out")).toContainText("Beam only");
  await expect(page.getByTestId("st-shore-note")).toContainText("NOT checked");

  // 9 commander view
  await page.getByTestId("tab-cmd").click();
  await page.getByTestId("cmd-run").click();
  await expect(page.getByTestId("cmd-stage")).toContainText("PRELIMINARY", { timeout: 60000 });
  await expect(page.getByTestId("cmd-stage")).toContainText("REFINED", { timeout: 120000 });
  await expect(page.getByTestId("cmd-limit")).toHaveCount(8);

  // wording over every screen visited
  const all = (await page.locator("body").innerText()).toLowerCase();
  expect(all).not.toMatch(/\b(is|are|be|deemed|certified|confirmed)\s+safe\b/);
  expect(all).not.toMatch(/\bconfirmed (survivor|victim|finding)\b/);
  expect(errors).toEqual([]);
  expect(external).toEqual([]);
  expect(Date.now() - t0).toBeLessThan(180000); // the script stays within its three-minute budget when automated
});
