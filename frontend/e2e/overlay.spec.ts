// ITERATION_014. Tests marked (mocked) replace the /perceive ANSWER with a hand-built one so that the drawing, legend, hover,
// keyboard and escaping can be checked at known tiles: they test the UI contract, not the model. The unmocked tests run the
// real server and model.
import { expect, test, type Page } from "@playwright/test";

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

async function attach(page: Page, kind: "textured" | "dark") {
  await page.evaluate(async (k) => {
    const cv = document.createElement("canvas"); cv.width = 480; cv.height = 320;
    const g = cv.getContext("2d")!, im = g.createImageData(480, 320);
    let seed = 777;
    const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
    const cell = new Float32Array(120 * 80).map(() => rnd());
    for (let y = 0; y < 320; y++) for (let x = 0; x < 480; x++) {
      const i = (y * 480 + x) * 4, c = cell[(y >> 2) * 120 + (x >> 2)];
      const v = k === "dark" ? 8 + c * 6 : 100 + c * 90;
      im.data[i] = v; im.data[i + 1] = v * 0.95; im.data[i + 2] = v * 0.9; im.data[i + 3] = 255;
    }
    g.putImageData(im, 0, 0);
    const blob: Blob = await new Promise((r) => cv.toBlob((b) => r(b!), "image/png"));
    const dt = new DataTransfer(); dt.items.add(new File([blob], "wall.png", { type: "image/png" }));
    (document.getElementById("st-photo-file") as HTMLInputElement).files = dt.files;
  }, kind);
}

async function ready(page: Page) {
  await page.goto("/");
  await page.getByTestId("tab-struct").click();
  await page.getByTestId("st-make").click();
  await expect(page.getByTestId("st-summary")).toContainText("elements");
}

const cls = (c: string, field: string, p: number, ci: number[], tiles: { id: number; row: number; col: number; p: number }[], shown = true, reason = "shown") => ({
  class: c, field, shown, reason, n_hits: tiles.length, photo_precision: p, photo_precision_ci95: ci,
  overlay_precision: { value: 0.74, ci95: [0.62, 0.83], n_tiles: 2023, n_photos: 73 }, tiles: shown ? tiles : [],
});
const caveat = "Unshaded does not mean undamaged. On held-out bridge photos the shaded tiles covered only about 21% to 34% of the tiles annotated as defects, so most defects were missed, and the model is not validated on collapsed buildings. Cracks are not detected from photos.";
function answer(body: { grid_cols: number; grid_rows: number; tile_ids: number[] }, extra: Record<string, unknown> = {}, classes?: unknown[]) {
  return {
    structure_id: "x", quality: { usable: true, reasons: [], metrics: { mean_luma: 140, contrast_std: 30, sharpness: 80 } }, threshold: 0.7, observations: [],
    notice: "Suggestions only", message: "Suggestions are below.", n_patches: body.tile_ids.length, domain_gap: "not validated on collapsed buildings",
    suggestions: [
      { field: "spalling", value: "minor", confidence: 0.757, band: "medium", status: "suggested", note: "n" },
      { field: "exposed_rebar", value: true, confidence: 0.804, band: "medium", status: "suggested", note: "n" },
      { field: "corrosion", value: null, confidence: 0, band: "low", status: "ask_the_soldier", note: "n" },
    ],
    overlay: { tile_px: 32, grid_cols: body.grid_cols, grid_rows: body.grid_rows, n_examined: body.tile_ids.length, n_grid_cells: body.grid_cols * body.grid_rows, tile_threshold: 0.7, caveat,
      classes: classes ?? [
        cls("spalling", "spalling", 0.7568, [0.65, 0.84], [{ id: 0, row: 0, col: 0, p: 0.82 }, { id: 16, row: 1, col: 1, p: 0.91 }]),
        cls("exposed_rebar", "exposed_rebar", 0.8043, [0.67, 0.89], [{ id: 16, row: 1, col: 1, p: 0.88 }, { id: 149, row: 9, col: 14, p: 0.75 }]),
        cls("corrosion_stain", "corrosion", 0.7789, [0.69, 0.85], [], false, "2 tiles reached 0.70 but at least 1 are needed; not shown"),
      ] },
    ...extra,
  };
}
async function mock(page: Page, make: (b: { grid_cols: number; grid_rows: number; tile_ids: number[] }) => unknown) {
  await page.route("**/api/structure/*/perceive", async (route) => {
    const b = route.request().postDataJSON();
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(make(b)) });
  });
}
const px = (page: Page, x: number, y: number) => page.getByTestId("st-ov-layer").evaluate((c: HTMLCanvasElement, [x, y]) => Array.from(c.getContext("2d")!.getImageData(x, y, 1, 1).data), [x, y]);
async function boxOf(page: Page) { const b = await page.getByTestId("st-ov-layer").boundingBox(); expect(b).not.toBeNull(); return b!; }

test("(mocked) highlights appear on the right tiles, with legend, caveat and an equal text list", async ({ page }) => {
  const external = await blockExternal(page);
  await mock(page, (b) => answer(b));
  await ready(page);
  await attach(page, "textured");
  await page.getByTestId("st-photo-run").click();
  await expect(page.getByTestId("st-ov")).toBeVisible();
  // tile id 0 (spalling) is shaded, tile 20 (row 1, col 5) is not
  expect((await px(page, 16, 16))[3]).toBeGreaterThan(0);
  expect(await px(page, 5 * 32 + 16, 1 * 32 + 16)).toEqual([0, 0, 0, 0]);
  const leg = page.getByTestId("st-ov-legend");
  await expect(leg).toContainText("spalling (photo-level precision 0.76, 95% 0.65 to 0.84)");
  await expect(leg).toContainText("exposed rebar (photo-level precision 0.80");
  await expect(leg).toContainText("not shown: 2 tiles reached 0.70 but at least 1 are needed");
  await expect(page.getByTestId("st-ov-caveat")).toHaveText(caveat);
  await expect(page.getByTestId("st-ov-rel")).toContainText("2023 tiles from 73 photos");
  const items = page.getByTestId("ov-tile");
  await expect(items).toHaveCount(4); // spalling x2 + rebar x2, one per shaded tile and class
  await expect(items.first()).toContainText("spalling: row 1, column 1, tile probability 0.82");
  await expect(page.getByTestId("st-ov-layer")).toHaveAttribute("aria-label", /spalling 2, exposed rebar 2/);
  expect(external).toEqual([]);
});

test("(mocked) hover shows the tile probability, never 'precision'; row click isolates a class; Escape clears", async ({ page }) => {
  await mock(page, (b) => answer(b));
  await ready(page);
  await attach(page, "textured");
  await page.getByTestId("st-photo-run").click();
  await expect(page.getByTestId("st-ov")).toBeVisible();
  const before = await px(page, 16, 16);
  const b = await boxOf(page), s = b.width / 480;
  await page.mouse.move(b.x + (1 * 32 + 16) * s, b.y + (1 * 32 + 16) * s); // tile id 16 holds spalling and rebar
  const tip = page.getByTestId("st-ov-tip");
  await expect(tip).toContainText("tile probability 0.91");
  await expect(tip).toContainText("tile probability 0.88");
  await expect(tip).toContainText("not the photo-level precision");
  expect((await tip.innerText()).replace("not the photo-level precision", "")).not.toMatch(/precision/);
  const row = page.locator('li[data-field="exposed_rebar"]');
  await row.click({ position: { x: 6, y: 4 } }); // the text, not the accept button
  await expect(row).toHaveAttribute("aria-pressed", "true");
  const dim = await px(page, 16, 16); // spalling tile 0 is now dimmed
  expect(dim[3]).toBeLessThan(before[3] / 2);
  await page.keyboard.press("Escape");
  await expect(row).toHaveAttribute("aria-pressed", "false");
  expect(Math.abs((await px(page, 16, 16))[3] - before[3])).toBeLessThanOrEqual(6); // restored (anti-aliasing may differ by a few levels)
  // keyboard: Enter on a focused row toggles it as well
  await row.focus(); await page.keyboard.press("Enter");
  await expect(row).toHaveAttribute("aria-pressed", "true");
});

test("(mocked) the tile list is keyboard reachable and focusing a tile button highlights it", async ({ page }) => {
  await mock(page, (b) => answer(b));
  await ready(page);
  await attach(page, "textured");
  await page.getByTestId("st-photo-run").click();
  const first = page.getByTestId("ov-tile").first();
  await first.focus();
  await expect(page.getByTestId("st-ov-tip")).toContainText("Tile row 1, column 1");
  await expect(first).toHaveClass(/on/);
  await page.keyboard.press("Tab");
  await expect(page.getByTestId("st-ov-tip")).toContainText("Tile row 2, column 2");
});

test("(mocked) rule not fired, out of range or unusable: photo shown, no pixels shaded, reason visible", async ({ page }) => {
  const none = (reason: string) => [
    cls("spalling", "spalling", 0.7568, [0.65, 0.84], [], false, reason), cls("exposed_rebar", "exposed_rebar", 0.8043, [0.67, 0.89], [], false, reason), cls("corrosion_stain", "corrosion", 0.7789, [0.69, 0.85], [], false, reason),
  ];
  for (const [reason, msg] of [["3 tiles reached 0.70 but at least 5 are needed; not shown", "No defect passed"], ["the photo gave 20 tiles; the rule was only measured for 75 to 192", "only measured"]]) {
    await page.unrouteAll();
    await mock(page, (b) => answer(b, { message: msg }, none(reason)));
    await ready(page);
    await attach(page, "textured");
    await page.getByTestId("st-photo-run").click();
    await expect(page.getByTestId("st-ov")).toBeVisible();
    await expect(page.getByTestId("st-ov-photo")).toBeVisible();
    const any = await page.getByTestId("st-ov-layer").evaluate((c: HTMLCanvasElement) => c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data.some((v) => v !== 0));
    expect(any).toBe(false);
    await expect(page.getByTestId("st-ov-legend")).toContainText(reason);
    await expect(page.getByTestId("st-ov-status")).toContainText(msg);
    await expect(page.getByTestId("st-ov-caveat")).toHaveText(caveat);
    await expect(page.getByTestId("ov-tile")).toHaveCount(0);
  }
});

test("(mocked) markup in a reason, label or note is shown as text and never runs", async ({ page }) => {
  const evil = "<img src=x onerror=\"window.__pwned=1\"><script>window.__pwned=2</script>";
  await mock(page, (b) => answer(b, { message: evil }, [cls("spalling", "spalling", 0.75, [0.6, 0.8], [{ id: 0, row: 0, col: 0, p: 0.8 }], false, evil), cls("exposed_rebar", "exposed_rebar", 0.8, [0.6, 0.9], [], false, evil), cls("corrosion_stain", "corrosion", 0.78, [0.6, 0.9], [], false, evil)]));
  await ready(page);
  await attach(page, "textured");
  await page.getByTestId("st-photo-run").click();
  await expect(page.getByTestId("st-ov-legend")).toContainText("<img src=x");
  expect(await page.evaluate(() => (window as unknown as { __pwned?: number }).__pwned)).toBeUndefined();
  expect(await page.getByTestId("st-ov").locator("img, script").count()).toBe(0);
});

test("(mocked) a malformed answer without overlay classes does not break the page", async ({ page }) => {
  await mock(page, (b) => ({ ...answer(b), overlay: { grid_cols: 1 } }));
  await ready(page);
  await attach(page, "textured");
  await page.getByTestId("st-photo-run").click();
  await expect(page.getByTestId("st-ov-status")).toContainText("Overlay not available");
  await expect(page.getByTestId("photo-suggestion").first()).toBeVisible();
});

test("real server: the photo is shown with the caveat and the same-origin only; a dark photo shows no highlights", async ({ page }) => {
  const external = await blockExternal(page);
  await ready(page);
  await attach(page, "textured");
  const req = page.waitForRequest((r) => r.url().includes("/perceive"));
  await page.getByTestId("st-photo-run").click();
  const body = (await req).postDataJSON();
  expect(body.grid_cols).toBe(15); expect(body.grid_rows).toBe(10); expect(body.tile_ids.length).toBe(150); expect(body.tile_ids[149]).toBe(149);
  const msg = page.getByTestId("st-photo-msg");
  await expect(msg).not.toHaveText("", { timeout: 30000 });
  if ((await msg.innerText()).includes("model file is missing")) test.skip(true, "perception model not trained on this machine");
  await expect(page.getByTestId("st-ov")).toBeVisible();
  await expect(page.getByTestId("st-ov-caveat")).toContainText("Unshaded does not mean undamaged");
  await attach(page, "dark");
  await page.getByTestId("st-photo-run").click();
  await expect(page.getByTestId("st-ov-legend")).toContainText("not usable");
  const any = await page.getByTestId("st-ov-layer").evaluate((c: HTMLCanvasElement) => c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data.some((v) => v !== 0));
  expect(any).toBe(false);
  expect(external).toEqual([]);
});

test("a new structure drops the photo and the overlay", async ({ page }) => {
  await mock(page, (b) => answer(b));
  await ready(page);
  await attach(page, "textured");
  await page.getByTestId("st-photo-run").click();
  await expect(page.getByTestId("st-ov")).toBeVisible();
  await page.getByTestId("st-make").click();
  await expect(page.getByTestId("st-ov")).toBeHidden();
});

test("(mocked) a failed second read removes the previous photo, overlay and suggestions", async ({ page }) => {
  let calls = 0;
  await page.route("**/api/structure/*/perceive", async (route) => {
    calls++;
    if (calls === 1) return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(answer(route.request().postDataJSON())) });
    return route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: { code: "BUSY", message: "server busy, try again" } }) });
  });
  await ready(page);
  await attach(page, "textured");
  await page.getByTestId("st-photo-run").click();
  await expect(page.getByTestId("st-ov")).toBeVisible();
  await page.getByTestId("st-photo-run").click();
  await expect(page.getByTestId("st-ov")).toBeHidden();
  await expect(page.getByTestId("photo-suggestion")).toHaveCount(0);
});
