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

async function openStructure(page: Page) {
  await page.goto("/");
  await page.getByTestId("tab-struct").click();
  await expect(page.getByTestId("structure")).toBeVisible();
}

test("create a scene, draw it, edit the sheet, see provenance and a consistency warning, undo", async ({ page }) => {
  const external = await blockExternal(page);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await openStructure(page);

  await page.getByTestId("st-case").selectOption("staged_cavity");
  await page.getByTestId("st-seed").fill("1");
  await page.getByTestId("st-make").click();
  await expect(page.getByTestId("st-summary")).toContainText("8 elements");
  await expect(page.getByTestId("st-canvas")).toHaveAttribute("data-drawn", "8");
  await expect(page.getByTestId("st-notice")).toContainText("hidden damage cannot be seen");

  // diagonal shear crack, 12 mm, with 0 mm wall displacement => rule R1 warns, values are kept as typed
  await page.getByTestId("f-crack_pattern").selectOption("diagonal_shear");
  await page.getByTestId("f-crack_width_mm").fill("12");
  await page.getByTestId("f-crack_width_mm").blur();
  await page.getByTestId("f-wall_displacement_mm").fill("0");
  await page.getByTestId("f-wall_displacement_mm").blur();
  await expect(page.getByTestId("st-warning")).toHaveCount(1);
  await expect(page.getByTestId("st-warning")).toHaveAttribute("data-rule", "R1");
  await expect(page.getByTestId("f-crack_width_mm")).toHaveValue("12");
  await expect(page.getByTestId("s-crack_width_mm")).toHaveText("manual");

  // fixing the displacement clears the warning
  await page.getByTestId("f-wall_displacement_mm").fill("8");
  await page.getByTestId("f-wall_displacement_mm").blur();
  await expect(page.getByTestId("st-warning")).toHaveCount(0);

  // undo restores the previous value (0 mm) and the warning returns
  await page.getByTestId("st-undo").click();
  await expect(page.getByTestId("f-wall_displacement_mm")).toHaveValue("0");
  await expect(page.getByTestId("st-warning")).toHaveCount(1);

  // a non-number is refused in the browser and nothing is sent
  const before = await page.getByTestId("f-tilt_deg").inputValue();
  await page.getByTestId("f-tilt_deg").fill("abc");
  await page.getByTestId("f-tilt_deg").blur();
  await expect(page.getByTestId("st-error")).toContainText("must be a number");
  expect(await page.getByTestId("f-tilt_deg").inputValue()).toBe(before);

  // out-of-range number is refused by the server with a readable message, value is not stored
  await page.getByTestId("f-tilt_deg").fill("120");
  await page.getByTestId("f-tilt_deg").blur();
  await expect(page.getByTestId("st-error")).toContainText("between 0 and 90");
  expect(await page.getByTestId("f-tilt_deg").inputValue()).toBe("");

  expect(external, "no external requests").toEqual([]);
  expect(errors, "no console errors (the 422 above is an expected network error)").toEqual(
    errors.filter((e) => e.includes("422")),
  );
});

test("an AI suggestion shows AI, a person's edit turns it into 'edited', and AI cannot overwrite the person", async ({ page, request }) => {
  await openStructure(page);
  await page.getByTestId("st-case").selectOption("random_pile");
  await page.getByTestId("st-make").click();
  await expect(page.getByTestId("st-summary")).toContainText("random pile");

  // find the structure id the page is using by creating the same via API is not possible; use the page's own response
  const sid = await page.evaluate(async () => {
    const r = await fetch("/api/structure/scene", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ case: "random_pile", seed: 9 }) });
    return (await r.json()).structure_id as string;
  });
  const ai = await request.patch(`/api/structure/${sid}/sheet`, { data: { field: "material", value: "concrete", source: "ai", confidence: 0.7 } });
  expect(ai.ok()).toBeTruthy();
  const edited = await request.patch(`/api/structure/${sid}/sheet`, { data: { field: "material", value: "masonry" } });
  expect((await edited.json()).fields.material.source).toBe("edited");
  const blocked = await request.patch(`/api/structure/${sid}/sheet`, { data: { field: "material", value: "steel", source: "ai", confidence: 0.9 } });
  expect(blocked.status()).toBe(422);
  expect((await blocked.json()).code).toBe("PROTECTED_VALUE");
});

test("the same screen: an AI value set from the API is badged AI and a UI edit relabels it", async ({ page }) => {
  await openStructure(page);
  await page.getByTestId("st-case").selectOption("lintel_on_two_columns");
  const resp = page.waitForResponse((r) => r.url().endsWith("/api/structure/scene"));
  await page.getByTestId("st-make").click();
  const sid = (await (await resp).json()).structure_id as string;
  await page.evaluate(async (id) => {
    await fetch(`/api/structure/${id}/sheet`, { method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ field: "material", value: "concrete", source: "ai", confidence: 0.55 }) });
  }, sid);
  // reload the sheet through the import/export path: export (API), then import so the page re-renders it
  const exp = await page.evaluate(async (id) => (await fetch(`/api/structure/${id}/sheet/export`)).json(), sid);
  await page.getByTestId("st-import").setInputFiles({ name: "sheet.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(exp)) });
  await expect(page.getByTestId("s-material")).toHaveText("AI");
  await expect(page.getByTestId("c-material")).toHaveValue("0.55");
  await page.getByTestId("f-material").selectOption("masonry");
  await expect(page.getByTestId("s-material")).toHaveText("edited");
});

test("a bad scene file shows a readable error; a good one loads; the truth overlay toggles", async ({ page }) => {
  await openStructure(page);
  await page.getByTestId("st-file").setInputFiles({ name: "bad.json", mimeType: "application/json", buffer: Buffer.from("{not json") });
  await page.getByTestId("st-load").click();
  await expect(page.getByTestId("st-error")).toContainText("not valid JSON");

  const box = [0, 1].flatMap((x) => [0, 1].flatMap((y) => [0, 1].map((z) => [x, y, z])));
  const scene = { name: "mine", ground_z: 0, elements: [{ id: "a", kind: "block", material: "concrete", vertices: box }] };
  await page.getByTestId("st-file").setInputFiles({ name: "ok.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(scene)) });
  await page.getByTestId("st-load").click();
  await expect(page.getByTestId("st-summary")).toContainText("1 elements");

  const overlap = { ...scene, elements: [scene.elements[0], { ...scene.elements[0], id: "b" }] };
  await page.getByTestId("st-file").setInputFiles({ name: "overlap.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(overlap)) });
  await page.getByTestId("st-load").click();
  await expect(page.getByTestId("st-error")).toContainText("interpenetrate");

  await page.getByTestId("st-case").selectOption("arch_with_keystone");
  await page.getByTestId("st-make").click();
  await expect(page.getByTestId("st-error")).toHaveText("");
  await page.getByTestId("st-truth").check();
  await expect(page.getByTestId("st-canvas")).toHaveAttribute("data-drawn", "12");
});

test("hostile strings in a scene name and an imported sheet are shown as text and never run", async ({ page }) => {
  await openStructure(page);
  const evil = '"><img src=x onerror="window.__xss=1">';
  const box = [0, 1].flatMap((x) => [0, 1].flatMap((y) => [0, 1].map((z) => [x, y, z])));
  const scene = { name: `<img src=x onerror="window.__xss=1">`, elements: [{ id: "a", vertices: box }] };
  await page.getByTestId("st-file").setInputFiles({ name: "evil.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(scene)) });
  await page.getByTestId("st-load").click();
  await expect(page.getByTestId("st-summary")).toContainText("<img src=x");

  const rec = { value: "steel", unit: null, source: "manual", confidence: 1, updated_by: evil, updated_at: evil.slice(0, 30) };
  await page.getByTestId("st-import").setInputFiles({ name: "evil_sheet.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify({ format: "sheet.v1", fields: { material: rec }, edit_log: [] })) });
  await expect(page.getByTestId("s-material")).toHaveText("manual");
  expect(await page.evaluate(() => (window as unknown as { __xss?: number }).__xss)).toBeUndefined();
  expect(await page.locator("#structure img").count()).toBe(0);
});

test("a scene file that carries its own 'truth' is refused", async ({ page }) => {
  await openStructure(page);
  const box = [0, 1].flatMap((x) => [0, 1].flatMap((y) => [0, 1].map((z) => [x, y, z])));
  const scene = { name: "x", elements: [{ id: "a", vertices: box }], truth: { critical: ["a"], non_critical: [] } };
  await page.getByTestId("st-file").setInputFiles({ name: "t.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(scene)) });
  await page.getByTestId("st-load").click();
  await expect(page.getByTestId("st-error")).toContainText("truth");
});

test("analyse the arch: crown is red, loose block is green and first to remove, what-if shows the collapse, no external requests", async ({ page }) => {
  const external = await blockExternal(page);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await openStructure(page);
  await page.getByTestId("st-case").selectOption("arch_with_keystone");
  await page.getByTestId("st-seed").fill("3");
  await expect(page.getByTestId("st-analyze")).toBeDisabled();
  await page.getByTestId("st-make").click();
  await expect(page.getByTestId("st-summary")).toContainText("12 elements");
  await expect(page.getByTestId("st-analyze")).toBeEnabled();

  await page.getByTestId("st-runs").fill("30");
  const [resp] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith("/analyze")),
    page.getByTestId("st-analyze").click(),
  ]);
  const api = await resp.json();
  const crown = "v4";
  await expect(page.getByTestId("rank-row")).toHaveCount(12);
  await expect(page.locator(`[data-testid="rank-row"][data-id="${crown}"]`)).toHaveAttribute("data-status", "red");
  await expect(page.locator('[data-testid="rank-row"][data-id="loose_block"]')).toHaveAttribute("data-status", "green");
  await expect(page.getByTestId("rank-row").first()).toHaveAttribute("data-id", "loose_block");
  await expect(page.locator('[data-testid="rank-row"][data-id="v4"]')).toContainText("KEYSTONE: avoid");
  await expect(page.getByTestId("st-canvas")).toHaveAttribute("data-analysed", "12");
  await expect(page.getByTestId("st-banner")).toContainText("not a safety statement");
  await expect(page.getByTestId("st-damage")).toContainText("No damage factors applied");
  await expect(page.getByTestId("st-assumptions")).toContainText("not reviewed by a civil engineer");
  await expect(page.getByTestId("st-damage")).toContainText("Damage table status: unreviewed");
  // numbers on screen equal the API numbers
  const apiCrown = api.elements.find((e: { id: string }) => e.id === crown);
  await expect(page.locator(`[data-testid="rank-row"][data-id="${crown}"]`)).toContainText(`${Math.round(apiCrown.p_keystone * 100)}%`);
  expect((await page.locator("#structure").innerText()).toLowerCase()).not.toContain(" safe ");

  await page.getByTestId("st-wi-el").selectOption(crown);
  await page.getByTestId("st-wi").click();
  await expect(page.getByTestId("st-whatif-out")).toContainText("lose support");
  await expect(page.getByTestId("st-whatif-out")).toContainText("keystone");
  await page.getByTestId("st-wi-el").selectOption("loose_block");
  await page.getByTestId("st-wi").click();
  await expect(page.getByTestId("st-whatif-out")).toContainText("nothing loses support");

  // a sheet entry changes the analysis inputs: flooded + failed connections + burned makes the intact arch fail in some runs
  await page.getByTestId("f-wetness").selectOption("flooded");
  await page.getByTestId("f-connection_state").selectOption("failed");
  await page.getByTestId("f-heat_fire").selectOption("burned");
  await page.getByTestId("st-analyze").click();
  await expect(page.getByTestId("st-status")).toContainText("WARNING", { timeout: 60_000 });
  await expect(page.getByTestId("st-damage")).toContainText("UNREVIEWED");
  expect(external).toEqual([]);
  expect(errors).toEqual([]);
});

test("a new scene clears the previous analysis", async ({ page }) => {
  await openStructure(page);
  await page.getByTestId("st-case").selectOption("lintel_on_two_columns");
  await page.getByTestId("st-make").click();
  await page.getByTestId("st-analyze").click();
  await expect(page.getByTestId("rank-row")).toHaveCount(4, { timeout: 60_000 });
  await page.getByTestId("st-case").selectOption("lean_to_slab");
  await page.getByTestId("st-make").click();
  await expect(page.getByTestId("rank-row")).toHaveCount(0);
  await expect(page.getByTestId("st-canvas")).toHaveAttribute("data-analysed", "0");
});

test("screenshot: arch analysis (SCREENSHOTS=1)", async ({ page }) => {
  test.skip(!process.env.SCREENSHOTS, "set SCREENSHOTS=1 to regenerate");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await openStructure(page);
  await page.getByTestId("st-case").selectOption("arch_with_keystone");
  await page.getByTestId("st-seed").fill("3");
  await page.getByTestId("st-make").click();
  await page.getByTestId("st-runs").fill("60");
  await page.getByTestId("st-analyze").click();
  await expect(page.getByTestId("rank-row")).toHaveCount(12, { timeout: 60_000 });
  await page.getByTestId("st-wi-el").selectOption("v4");
  await page.getByTestId("st-wi").click();
  await expect(page.getByTestId("st-whatif-out")).toContainText("lose support");
  await page.screenshot({ path: "../docs/quality/screens/structure_arch_analysis.png", fullPage: true });
});

test("find routes on the staged cavity: ranked routes drawn on the plan view, wording is lower-risk", async ({ page }) => {
  const external: string[] = [];
  page.on("request", (r) => { if (!r.url().startsWith("http://127.0.0.1")) external.push(r.url()); });
  await page.goto("/");
  await page.getByTestId("tab-struct").click();
  await page.getByTestId("st-case").selectOption("staged_cavity");
  await page.getByTestId("st-make").click();
  await expect(page.getByTestId("st-canvas")).toHaveAttribute("data-drawn", /[1-9]/);
  await page.getByTestId("st-runs").fill("20");
  await page.getByTestId("st-routes").click();
  await expect(page.getByTestId("st-plan")).toBeVisible();
  await expect(page.getByTestId("route-row").first()).toBeVisible();
  await expect(page.getByTestId("st-plan")).toHaveAttribute("data-routes", /[1-9]/);
  const first = await page.getByTestId("route-row").first().innerText();
  expect(first).toContain("can back out");
  const out = await page.getByTestId("st-routes-out").innerText();
  expect(out).toContain("lower risk");
  expect(out.toLowerCase()).not.toMatch(/\bsafe route\b/);
  expect(external).toEqual([]);
});


test("suggest props and show the Factor of Safety for the staged cavity roof", async ({ page }) => {
  const external: string[] = [];
  page.on("request", (r) => { if (!r.url().startsWith("http://127.0.0.1")) external.push(r.url()); });
  await page.goto("/");
  await page.getByTestId("tab-struct").click();
  await page.getByTestId("st-case").selectOption("staged_cavity");
  await page.getByTestId("st-make").click();
  await expect(page.getByTestId("st-canvas")).toHaveAttribute("data-drawn", /[1-9]/);
  await page.getByTestId("st-sh-el").selectOption("roof_slab");
  await page.getByTestId("st-shore").click();
  await expect(page.getByTestId("st-shore-out")).toContainText("FoS");
  await expect(page.getByTestId("st-shore-out")).toContainText("governing");
  await expect(page.getByTestId("st-shore-note")).toContainText("not reviewed by a civil engineer");
  const text = await page.getByTestId("st-shore-out").innerText();
  expect(text.toLowerCase()).not.toMatch(/\bsafe\b/);
  expect(external).toEqual([]);
});

test("commander screen: preliminary then refined result, victim, routes, FoS and limitations, all offline", async ({ page }) => {
  const external: string[] = [];
  page.on("request", (r) => { if (!r.url().startsWith("http://127.0.0.1")) external.push(r.url()); });
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await page.getByTestId("tab-cmd").click();
  await expect(page.getByTestId("commander")).toBeVisible();
  await expect(page.getByTestId("cmd-banner")).toContainText("Not a certified safety assessment");
  await expect(page.getByTestId("cmd-limit").first()).toBeVisible();
  await page.getByTestId("cmd-run").click();
  await expect(page.getByTestId("cmd-stage")).toContainText("PRELIMINARY", { timeout: 60000 });
  await expect(page.getByTestId("cmd-stage")).toContainText("REFINED (200 runs)", { timeout: 120000 });
  await expect(page.getByTestId("cmd-removal-row").first()).toContainText("keystone in");
  await expect(page.getByTestId("cmd-route-row").first()).toContainText("Route 1");
  await expect(page.getByTestId("cmd-victim")).toContainText("given by the scene, not measured");
  await expect(page.getByTestId("cmd-fos")).toContainText("FoS");
  await expect(page.getByTestId("cmd-fos-note")).toContainText("Beam only");
  await expect(page.getByTestId("cmd-plan")).toBeVisible();
  await expect(page.getByTestId("cmd-legend")).toContainText("red = keystone: avoid");
  const all = (await page.getByTestId("commander").innerText()).toLowerCase();
  expect(all).not.toMatch(/\b(is|are|be|deemed|certified|confirmed)\s+safe\b/);
  expect(all).not.toMatch(/\bconfirmed (survivor|victim|finding)\b/);
  expect(errors).toEqual([]);
  expect(external).toEqual([]);
});

test("commander: a failure mid-run is labelled partial, and a double click does not start two runs", async ({ page }) => {
  let analyzeCalls = 0;
  await page.route("**/api/structure/*/analyze", (route) => {
    analyzeCalls += 1;
    return analyzeCalls >= 2 ? route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ error: { code: "INTERNAL", message: "forced failure" } }) }) : route.continue();
  });
  await page.goto("/");
  await page.getByTestId("tab-cmd").click();
  await page.getByTestId("cmd-run").dblclick();
  await expect(page.getByTestId("cmd-stage")).toContainText("FAILED - what is shown below is partial", { timeout: 60000 });
  await expect(page.getByTestId("cmd-removal-row").first()).toBeVisible();
  expect(analyzeCalls).toBe(2); // one run: preliminary ok, refine failed
});

async function attachCanvasPhoto(page: Page, kind: "textured" | "dark") {
  await page.evaluate(async (k) => {
    const cv = document.createElement("canvas"); cv.width = 480; cv.height = 320;
    const g = cv.getContext("2d")!, im = g.createImageData(480, 320);
    let seed = 12345;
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

test("photo: a usable photo gives suggestions that need a click to accept; a dark photo fills nothing", async ({ page }) => {
  const external: string[] = [];
  page.on("request", (r) => { if (!r.url().startsWith("http://127.0.0.1")) external.push(r.url()); });
  await page.goto("/");
  await page.getByTestId("tab-struct").click();
  await page.getByTestId("st-make").click();
  await expect(page.getByTestId("st-summary")).toContainText("elements");
  await attachCanvasPhoto(page, "textured");
  await page.getByTestId("st-photo-run").click();
  const out = page.getByTestId("st-photo-msg");
  await expect(out).not.toHaveText("", { timeout: 30000 });
  if ((await out.innerText()).includes("model file is missing")) test.skip(true, "perception model not trained on this machine");
  await expect(page.getByTestId("photo-suggestion").first()).toBeVisible();
  await expect(page.getByTestId("st-photo-note")).toContainText("not validated on collapsed buildings");
  // nothing is written to the sheet until a person accepts
  await expect(page.getByTestId("f-exposed_rebar")).toHaveValue("");
  const accept = page.getByTestId("photo-accept");
  if (await accept.count()) {
    await accept.first().click();
    await expect(page.getByTestId("st-sheet").locator(".src.ai").first()).toBeVisible();
  }
  await attachCanvasPhoto(page, "dark");
  await page.getByTestId("st-photo-run").click();
  await expect(page.getByTestId("st-photo-msg")).toContainText("not usable");
  await expect(page.getByTestId("photo-suggestion")).toHaveCount(0);
  expect(external).toEqual([]);
});

test("photo: a file that is not an image is refused with a message", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("tab-struct").click();
  await page.getByTestId("st-make").click();
  await expect(page.getByTestId("st-summary")).toContainText("elements");
  await page.getByTestId("st-photo-file").setInputFiles({ name: "x.png", mimeType: "image/png", buffer: Buffer.from("not an image at all") });
  await page.getByTestId("st-photo-run").click();
  await expect(page.getByTestId("st-error")).toContainText("could not be read as an image");
});
