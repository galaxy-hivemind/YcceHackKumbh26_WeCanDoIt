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
  await page.locator("#noiseonly").check();
  await page.getByTestId("run").click();
  await expect(page.getByTestId("result-status")).not.toHaveText(/DETECTED/);
  await expect(page.getByTestId("result-estimate")).toHaveCount(0);
  expect(external).toEqual([]);
});

test("malformed upload shows a typed error", async ({ page }) => {
  await blockExternal(page);
  await page.goto("/");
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
