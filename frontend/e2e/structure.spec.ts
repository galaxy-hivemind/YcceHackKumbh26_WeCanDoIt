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
