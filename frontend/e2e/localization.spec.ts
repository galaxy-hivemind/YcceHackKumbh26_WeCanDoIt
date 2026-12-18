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

// ---- ITERATION_004: judge-readable position view -------------------------------------------------------------
async function runBoth(page: Page, scenario: string, seed: number, snr: number, mode = "recall") {
  await page.getByTestId("scenario").selectOption(scenario);
  await page.getByTestId("mode").selectOption(mode);
  await page.locator("#seed").fill(String(seed));
  await page.locator("#snr").fill(String(snr));
  const [syn, ana] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith("/api/synth")),
    page.waitForResponse((r) => r.url().endsWith("/api/analyze")),
    page.getByTestId("run").click(),
  ]);
  return { synth: await syn.json(), analyze: await ana.json() };
}
/** colour of the canvas pixel at the recorded target position (device pixels) */
const targetPixel = (page: Page, id: string) => page.getByTestId(id).evaluate((c: HTMLCanvasElement) => {
  const [x, y] = (c.dataset.targetPx ?? "").split(",").map(Number);
  if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
  const d = c.getContext("2d")!.getImageData(Math.max(0, x - 1), Math.max(0, y - 1), 3, 3).data;
  return [d[0], d[1], d[2], d[3]];
});

test("ITERATION_004: answer banner, top-down map and side view agree with the API and read at a glance", async ({ page }) => {
  const external = await blockExternal(page);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(page.getByTestId("answer-banner")).toContainText("Choose a scenario");

  const { synth, analyze } = await runBoth(page, "knock_synth", 3, -5);
  expect(analyze.verdict).toBe("CANDIDATE");
  const est: number[] = analyze.localization.estimate_m, ref: number[] = synth.sensors[0].position_m;
  const banner = page.getByTestId("answer-text");
  await expect(banner).toContainText("for rescuer verification");
  await expect(banner).toContainText(`about ${(-est[2]).toFixed(1)} m below ground`);
  const east = est[0] - ref[0], north = est[1] - ref[1];
  await expect(banner).toContainText(`${Math.abs(east).toFixed(1)} m ${east >= 0 ? "east" : "west"}`);
  await expect(banner).toContainText(`${Math.abs(north).toFixed(1)} m ${north >= 0 ? "north" : "south"}`);
  await expect(banner).toContainText(`sensor ${synth.sensors[0].id}`);
  expect(await page.getByTestId("plan").getAttribute("data-target-m")).toBe(`${est[0].toFixed(2)},${est[1].toFixed(2)}`);
  expect(await page.getByTestId("side").getAttribute("data-depth-m")).toBe((-est[2]).toFixed(2));

  // the drawn target marker is really on the canvas (a red-ish pixel at the recorded position) in both views
  for (const id of ["plan", "side"]) {
    const px = await targetPixel(page, id);
    expect(px, `${id} target pixel`).not.toBeNull();
    expect(px![0], `${id} red`).toBeGreaterThan(200); expect(px![1], `${id} green`).toBeLessThan(140); expect(px![3]).toBe(255);
  }
  // the test overlay (true location) is shown for synthetic knocks and the summary lists every sensor
  const summary = await page.getByTestId("map-summary").textContent();
  expect(summary).toContain(`${synth.sensors.length > 0 ? synth.sensors[synth.sensors.length - 1].id : ""} at east`);
  expect(`${await banner.textContent()}`).not.toMatch(/confirm|victim detected/i);

  // decoy: no target, banner says absence is not proof, nothing drawn at a target position
  const dec = await runBoth(page, "decoy_generator", 0, 5);
  expect(dec.analyze.verdict).toBe("NO_CANDIDATE");
  await expect(banner).toContainText("does not prove nobody is there");
  expect(await page.getByTestId("plan").getAttribute("data-target-m")).toBe("");
  expect(await targetPixel(page, "plan")).toBeNull();

  // clutter that the localizer found but the detector rejected: shown as a rejected source, not as a target
  const clu = await runBoth(page, "decoy_clutter", 0, 5);
  expect(clu.analyze.verdict).toBe("NO_CANDIDATE");
  await expect(banner).toContainText("rejected as not knock-like");
  expect(await page.getByTestId("plan").getAttribute("data-target-m")).toBe("");

  // the 3D view is still available as a tab and the map hides while it is open
  await page.getByTestId("tab-3d").click();
  await expect(page.locator("#view3d")).toBeVisible(); await expect(page.locator("#maps")).toBeHidden();
  await page.getByTestId("tab-map").click();
  await expect(page.locator("#maps")).toBeVisible();

  expect(external, `external requests: ${external.join(", ")}`).toEqual([]);
  expect(errors).toEqual([]);
});

test("ITERATION_004: the depth-uncertainty warning shows exactly when the depth half-extent is large, and not for a well-constrained depth", async ({ page }) => {
  const depthHalf = (r: { semi_axes_m: number[]; axes_directions: number[][] }) =>
    Math.sqrt(r.semi_axes_m.reduce((acc, a, k) => acc + a * a * r.axes_directions[k][2] ** 2, 0));
  await page.goto("/");
  // flat array: depth is genuinely ambiguous -> warning
  await page.getByTestId("scenario").selectOption("legacy");
  await page.getByTestId("coplanar").check();
  const [flat] = await Promise.all([page.waitForResponse((r) => r.url().endsWith("/api/localize")), page.getByTestId("run").click()]);
  const f = await flat.json();
  const dh = depthHalf(f.credible_region);
  expect(dh, "flat array must have a large depth half-extent").toBeGreaterThan(1);
  await expect(page.getByTestId("depth-warning")).toContainText("much less certain than horizontal position");
  await expect(page.getByTestId("depth-warning")).toContainText(`±${dh.toFixed(1)} m in depth`);
  // full 3-D array, knock seed 3: depth well constrained (about +/-0.5 m) -> no warning
  await page.getByTestId("coplanar").uncheck();
  const { analyze } = await runBoth(page, "knock_synth", 3, -5);
  expect(depthHalf(analyze.localization.credible_region)).toBeLessThan(1);
  await expect(page.getByTestId("depth-warning")).toHaveCount(0);
});

test("ITERATION_004: after an API error the old map, side view and summary are cleared", async ({ page }) => {
  await page.goto("/");
  await runBoth(page, "knock_synth", 3, -5);
  await expect(page.getByTestId("plan")).not.toHaveAttribute("data-target-m", "");
  await page.locator("#file").setInputFiles({ name: "bad.npz", mimeType: "application/octet-stream", buffer: Buffer.from("not an npz") });
  await page.locator("#runfile").click();
  await expect(page.getByTestId("answer-banner")).toContainText("Cannot analyse");
  await expect(page.getByTestId("plan")).toHaveAttribute("data-target-m", "");
  await expect(page.getByTestId("plan")).toHaveAttribute("data-target-px", "");
  await expect(page.getByTestId("side")).toHaveAttribute("data-depth-m", "");
  await expect(page.getByTestId("map-summary")).toHaveText("");
});

test("ITERATION_004: the test overlay (true location) is drawn for a synthetic knock and not for decoys; wording is honest", async ({ page }) => {
  await page.goto("/");
  await runBoth(page, "knock_synth", 3, -5);
  for (const id of ["plan", "side"]) await expect(page.getByTestId(id)).not.toHaveAttribute("data-truth-px", "");
  const px = (await page.getByTestId("plan").getAttribute("data-truth-px"))!.split(",").map(Number);
  expect(px).toHaveLength(2); expect(px.every(Number.isFinite)).toBe(true);
  await expect(page.locator("figcaption").first()).toContainText("modelled arrival time computed from the estimate, not measured");
  await expect(page.getByTestId("map-summary")).toContainText("not measured");
  expect((await page.locator("body").innerText()).toLowerCase()).not.toContain("dig here");
  await runBoth(page, "decoy_generator", 0, -5);
  for (const id of ["plan", "side"]) await expect(page.getByTestId(id)).toHaveAttribute("data-truth-px", "");
});
