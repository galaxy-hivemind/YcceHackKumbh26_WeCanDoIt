import { test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

/** Generates the documentation screenshots (synthetic data only). Run: SCREENSHOTS=1 npm run e2e -- screens */
test.skip(!process.env.SCREENSHOTS, "set SCREENSHOTS=1 to regenerate docs/quality/screens");
test.use({ viewport: { width: 1400, height: 860 } });

const OUT = join(fileURLToPath(new URL(".", import.meta.url)), "..", "..", "docs", "quality", "screens");
for (const [name, scenario, seed, snr] of [["candidate_knock", "knock_synth", 3, -5], ["decoy_generator", "decoy_generator", 0, 5], ["decoy_clutter_rejected", "decoy_clutter", 0, 5]] as const) {
  test(`screenshot ${name}`, async ({ page }) => {
    mkdirSync(OUT, { recursive: true });
    await page.goto("/");
    await page.getByTestId("scenario").selectOption(scenario);
    await page.getByTestId("mode").selectOption("recall");
    await page.locator("#seed").fill(String(seed));
    await page.locator("#snr").fill(String(snr));
    await Promise.all([page.waitForResponse((r) => r.url().endsWith("/api/analyze")), page.getByTestId("run").click()]);
    await page.waitForTimeout(400);
    await page.screenshot({ path: join(OUT, `${name}.png`) });
  });
}
