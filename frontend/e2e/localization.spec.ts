import { expect, test, type Page } from "@playwright/test";

/** Every request that is not to loopback is recorded and aborted: the app must never need the network. */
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

test("generate -> analyse -> estimate shown, equals API result, no external requests", async ({ page }) => {
  const external = await blockExternal(page);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.goto("/");
  await page.getByTestId("scenario").selectOption("legacy");
  await expect(page.getByTestId("notice")).toContainText("Not a certified safety assessment");

  const [resp] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith("/api/localize")),
    page.getByTestId("run").click(),
  ]);
  const api = await resp.json();
  expect(api.status).toBe("DETECTED");
  await expect(page.getByTestId("result-status")).toHaveText(/DETECTED/);

  // numbers on screen are exactly the API numbers (2 decimals)
  const shown = (await page.getByTestId("result-estimate").innerText()).split(",").map((s) => Number(s.trim()));
  api.estimate_m.forEach((v: number, i: number) => expect(shown[i]).toBeCloseTo(v, 2));
  // and they are near the known ground truth (3, -2, -5)
  const truth = [3, -2, -5];
  const err = Math.hypot(...shown.map((v, i) => v - truth[i]));
  expect(err).toBeLessThan(2.0);
  await expect(page.getByTestId("result-error")).toContainText("m");

  // the 3D scene received the same estimate
  const sceneEst = JSON.parse((await page.getByTestId("view").getAttribute("data-estimate")) || "null");
  api.estimate_m.forEach((v: number, i: number) => expect(sceneEst[i]).toBeCloseTo(v, 6));
  // every scene element the spec promises is present: 8 sensors, a probability cloud, the credible ellipsoid
  const view = page.getByTestId("view");
  expect(Number(await view.getAttribute("data-sensors"))).toBe(8);
  expect(api.cloud.points_m.length).toBeGreaterThan(0);
  expect(Number(await view.getAttribute("data-cloud"))).toBe(api.cloud.points_m.length);
  expect(await view.getAttribute("data-ellipsoid")).toBe("1");
  // QC table has one row per channel; waveform and spectrum plots are drawn (not blank)
  await expect(page.getByTestId("qc-table").locator("tr")).toHaveCount(9); // header + 8
  for (const id of ["wave", "spec"]) {
    const ink = await page.getByTestId(id).evaluate((c: HTMLCanvasElement) => {
      const d = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data; const s = new Set<string>();
      for (let i = 0; i < d.length; i += 4 * 7) s.add(`${d[i]},${d[i + 1]},${d[i + 2]}`);
      return s.size;
    });
    expect(ink, `${id} plot must contain drawn pixels`).toBeGreaterThan(2);
  }
  // canvas actually rendered something other than a flat background
  const distinct = await page.getByTestId("view").evaluate((c: HTMLCanvasElement) => {
    const g = document.createElement("canvas"); g.width = 64; g.height = 64;
    const ctx = g.getContext("2d")!; ctx.drawImage(c, 0, 0, 64, 64);
    const d = ctx.getImageData(0, 0, 64, 64).data; const s = new Set<string>();
    for (let i = 0; i < d.length; i += 4) s.add(`${d[i]},${d[i + 1]},${d[i + 2]}`);
    return s.size;
  });
  expect(distinct).toBeGreaterThan(3);

  expect(external, "no request may leave loopback").toEqual([]);
  expect(errors).toEqual([]);
});

test("empty rubble (noise only) is not reported as a detection", async ({ page }) => {
  const external = await blockExternal(page);
  await page.goto("/");
  await page.getByTestId("scenario").selectOption("legacy");
  await page.locator("#noiseonly").check();
  await page.getByTestId("run").click();
  await expect(page.getByTestId("result-status")).not.toHaveText(/DETECTED/);
  await expect(page.getByTestId("result-estimate")).toHaveCount(0);
  expect(external).toEqual([]);
});

test("malformed upload shows a typed error", async ({ page }) => {
  await blockExternal(page);
  await page.goto("/");
  await page.getByTestId("scenario").selectOption("legacy");
  await page.setInputFiles("#file", { name: "bad.npz", mimeType: "application/octet-stream", buffer: Buffer.from("not a recording") });
  await page.locator("#runfile").click();
  await expect(page.getByTestId("error")).toContainText("BAD_FILE_FORMAT");
});

test("response headers forbid third-party content", async ({ request }) => {
  const r = await request.get("/");
  expect(r.headers()["content-security-policy"]).toContain("default-src 'self'");
});

test("flat sensor array shows the depth-ambiguity warning and keeps the estimate below the surface", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("scenario").selectOption("legacy");
  await page.getByTestId("coplanar").check();
  const [resp] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith("/api/localize")),
    page.getByTestId("run").click(),
  ]);
  const api = await resp.json();
  expect(api.warnings.join(" ")).toContain("COPLANAR_ARRAY");
  await expect(page.getByTestId("warnings")).toContainText("COPLANAR_ARRAY");
  if (api.estimate_m) expect(api.estimate_m[2]).toBeLessThan(0);
});

async function runScenario(page: Page, scenario: string, seed: number, snr: number, mode: string) {
  await page.getByTestId("scenario").selectOption(scenario);
  await page.getByTestId("mode").selectOption(mode);
  await page.locator("#seed").fill(String(seed));
  await page.locator("#snr").fill(String(snr));
  const [resp] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith("/api/analyze")),
    page.getByTestId("run").click(),
  ]);
  return resp.json();
}

test("ITERATION_002: buried knock -> CANDIDATE; generator decoy and clutter -> NO_CANDIDATE; UI equals API; offline", async ({ page }) => {
  const external = await blockExternal(page);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");

  let api = await runScenario(page, "knock_synth", 3, -5, "recall");
  await expect(page.locator("#x")).toBeDisabled(); // scenario mode ignores the classic source fields
  await expect(page.getByTestId("scn-note")).toContainText("only SNR and seed apply");
  expect(api.verdict).toBe("CANDIDATE");
  await expect(page.getByTestId("verdict-badge")).toHaveText(/CANDIDATE/);
  await expect(page.getByTestId("tests").locator("li")).toHaveCount(api.tests.length);
  await expect(page.getByTestId("detector-score")).toContainText(api.detector.score.toFixed(2));
  expect(Number(await page.getByTestId("view").getAttribute("data-cloud"))).toBeGreaterThan(0);
  const shown = (await page.getByTestId("result-estimate").innerText()).split(",").map((s) => Number(s.trim()));
  api.localization.estimate_m.forEach((v: number, i: number) => expect(shown[i]).toBeCloseTo(v, 2));
  expect(api.localization.error_m).toBeLessThan(1.5);
  const ink = await page.getByTestId("timeline").evaluate((c: HTMLCanvasElement) => {
    const d = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data; let n = 0;
    for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++;
    return n;
  });
  expect(ink, "knock timeline must be drawn").toBeGreaterThan(20);

  api = await runScenario(page, "decoy_generator", 0, 5, "recall");
  expect(api.verdict).toBe("NO_CANDIDATE");
  await expect(page.getByTestId("verdict-badge")).toHaveText(/NO_CANDIDATE/);
  await expect(page.getByTestId("verdict-headline")).toContainText("not evidence that nobody is there");
  expect(await page.getByTestId("view").getAttribute("data-estimate")).toMatch(/^(null)?$/);
  expect(await page.getByTestId("view").getAttribute("data-truth")).toBe(""); // decoys have no "true source" marker (SEC-020)

  api = await runScenario(page, "decoy_clutter", 0, 5, "recall");
  expect(api.verdict).toBe("NO_CANDIDATE");
  await expect(page.getByTestId("rejected-source")).toContainText("not knock-like");
  expect(await page.getByTestId("view").getAttribute("data-estimate")).toMatch(/^(null)?$/);

  expect(external, `external requests: ${external.join(", ")}`).toEqual([]);
  expect(errors).toEqual([]);
});
