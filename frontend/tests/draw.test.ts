import { describe, expect, it, vi } from "vitest";
import type { Result, Sensor } from "../src/api";
import { MIN_FONT_PX, drawPlan, drawSection, placeBlock, sensorColour } from "../src/draw";
import { buildModel } from "../src/layout";
import { esc } from "../src/text";

// A recording canvas: every font and text call is captured so we can assert on what would be drawn (no pixels needed).
function fakeCanvas(w: number, h: number) {
  const fonts: number[] = [], texts: { t: string; x: number; y: number }[] = [];
  let font = "12px sans";
  const ctx: Record<string, unknown> = new Proxy({}, {
    get: (_t, k: string) => {
      if (k === "measureText") return (t: string) => ({ width: t.length * 6.2 * (parseFloat(font) / 12) });
      if (k === "fillText" || k === "strokeText") return (t: string, x: number, y: number) => { if (k === "fillText") texts.push({ t, x, y }); };
      if (k === "font") return font;
      return () => undefined;
    },
    set: (_t, k: string, v: unknown) => { if (k === "font") { font = String(v); fonts.push(parseFloat(font.replace(/^\D*/, ""))); } return true; },
  });
  const cv = { clientWidth: w, clientHeight: h, width: 0, height: 0, dataset: {} as Record<string, string>, getContext: () => ctx };
  return { cv: cv as unknown as HTMLCanvasElement, fonts, texts };
}
vi.stubGlobal("window", { devicePixelRatio: 1 });
vi.stubGlobal("Path2D", class { constructor(_d?: string) {} });

const S = (id: string, x: number, y: number, z = 0): Sensor => ({ id, position_m: [x, y, z], type: "geophone" });
const I3 = [[1, 0, 0], [0, 1, 0], [0, 0, 1]] as [number, number, number][];
const res = (est: [number, number, number], semi: [number, number, number] | null = [0.2, 0.3, 0.5], v = 3000): Result => ({
  status: "DETECTED", estimate_m: est, velocity_m_s: v, credible_region: semi ? { level: 0.9, semi_axes_m: semi, axes_directions: I3 } : null,
} as unknown as Result);
const ring8 = Array.from({ length: 8 }, (_, i) => S(`S${i + 1}`, 10 * Math.cos(i), 10 * Math.sin(i), i % 2 ? 0 : 1));

describe("placeBlock keeps text off the marker", () => {
  const half = 28;
  for (const w of [240, 280, 330, 700]) for (const [fx, fy] of [[0.5, 0.5], [0.95, 0.5], [0.05, 0.3], [0.5, 0.9], [0.9, 0.1]]) {
    it(`canvas ${w} px wide, marker at (${fx}, ${fy})`, () => {
      const h = 330, mx = fx * w, my = fy * h, bw = Math.min(w - 12, 290), bh = 58;
      const r = placeBlock(mx, my, bw, bh, w, h, half);
      const inside = r.x >= 4 && r.y >= 4 && r.x + bw <= w - 4 && r.y + bh <= h - 4;
      const hits = r.x < mx + half && r.x + bw > mx - half && r.y < my + half && r.y + bh > my - half;
      expect(inside, `inside canvas (${r.side})`).toBe(true);
      expect(hits, `overlaps marker (${r.side})`).toBe(false);
    });
  }
  it("prefers a position that also misses the sensor squares", () => {
    const sensorBox = { x0: 0, y0: 0, x1: 0, y1: 0 };
    const base = placeBlock(400, 200, 200, 58, 800, 400, 28, 4); // nothing to avoid: goes to the right
    expect(base.side).toBe("right");
    Object.assign(sensorBox, { x0: base.x + 10, y0: base.y + 10, x1: base.x + 30, y1: base.y + 30 });
    const moved = placeBlock(400, 200, 200, 58, 800, 400, 28, 4, [sensorBox]);
    expect(moved.x !== base.x || moved.y !== base.y).toBe(true); // it moved (along the same side or to another)
    expect(moved.clear).toBe(true);
    expect(moved.x < sensorBox.x1 && moved.x + 200 > sensorBox.x0 && moved.y < sensorBox.y1 && moved.y + 58 > sensorBox.y0).toBe(false);
  });
  it("reports clear=false instead of pretending when nothing fits", () => {
    expect(placeBlock(30, 30, 100, 58, 60, 60).clear).toBe(false);
  });
});

describe("drawing never throws and respects the text rules", () => {
  const cases: [string, Sensor[], Result, "CANDIDATE" | "NO_CANDIDATE", number, number][] = [
    ["normal", ring8, res([3, 2, -4]), "CANDIDATE", 330, 330],
    ["narrow", ring8, res([9, 9, -4]), "CANDIDATE", 240, 300],
    ["no region", ring8, res([3, 2, -4], null), "CANDIDATE", 330, 330],
    ["zero sensors", [], res([3, 2, -4]), "CANDIDATE", 330, 330],
    ["one sensor", [S("S1", 0, 0)], res([3, 2, -4]), "CANDIDATE", 330, 330],
    ["identical sensors", [S("A", 1, 1), S("B", 1, 1)], res([1, 1, -4]), "CANDIDATE", 330, 330],
    ["huge extent", ring8, res([1e6, -1e6, -4]), "CANDIDATE", 330, 330],
    ["tiny extent", [S("A", 0, 0), S("B", 1e-4, 0)], res([5e-5, 0, -1e-4], [1e-5, 1e-5, 1e-5]), "CANDIDATE", 330, 330],
    ["1e15 coordinates", [S("A", 1e15, 1e15), S("B", 1e15 + 1, 1e15)], res([1e15, 1e15, -3]), "CANDIDATE", 330, 330],
    ["rejected", ring8, res([4, 4, -4]), "NO_CANDIDATE", 330, 330],
    ["tiny canvas", ring8, res([3, 2, -4]), "CANDIDATE", 70, 70],
  ];
  for (const [name, sensors, r, verdict, w, h] of cases) {
    it(name, () => {
      const m = buildModel(sensors, r, verdict, null);
      const a = fakeCanvas(w, h), b = fakeCanvas(w, h);
      expect(() => drawPlan(a.cv, m)).not.toThrow();
      expect(() => drawSection(b.cv, m)).not.toThrow();
      for (const f of [...a.fonts, ...b.fonts]) expect(f).toBeGreaterThanOrEqual(MIN_FONT_PX);
      expect(a.cv.dataset.drawn).toBe("1");
    });
  }
  it("a missing region says uncertainty is unavailable on both drawings", () => {
    const m = buildModel(ring8, res([3, 2, -4], null), "CANDIDATE", null);
    const a = fakeCanvas(500, 330), b = fakeCanvas(500, 330);
    drawPlan(a.cv, m); drawSection(b.cv, m);
    expect(a.texts.some((t) => t.t === "uncertainty unavailable")).toBe(true);
    expect(b.texts.some((t) => t.t === "uncertainty unavailable")).toBe(true);
  });
  it("sensor labels carry a modelled-arrival note and no draw text says 'dig here'", () => {
    const m = buildModel(ring8, res([3, 2, -4]), "CANDIDATE", null);
    const a = fakeCanvas(500, 330), b = fakeCanvas(500, 330);
    drawPlan(a.cv, m); drawSection(b.cv, m);
    expect(a.texts.some((t) => /modelled arrival/.test(t.t))).toBe(true);
    expect([...a.texts, ...b.texts].some((t) => /dig here/i.test(t.t))).toBe(false);
    expect(b.texts.some((t) => /verify first/.test(t.t))).toBe(true);
  });
  it("the not-to-scale note and the depth warning are on different lines", () => {
    const m = buildModel(ring8, res([3, 2, -4], [0.2, 0.3, 1.6]), "CANDIDATE", null);
    const b = fakeCanvas(330, 300); drawSection(b.cv, m);
    const ns = b.texts.find((t) => /not to scale/.test(t.t)), warn = b.texts.find((t) => /much less certain/.test(t.t));
    expect(ns && warn).toBeTruthy(); expect(Math.abs(ns!.y - warn!.y)).toBeGreaterThanOrEqual(12);
  });
  it("candidate text block does not sit on the target marker (narrow canvas)", () => {
    const m = buildModel(ring8, res([9, 9, -4]), "CANDIDATE", null);
    const a = fakeCanvas(330, 330); drawPlan(a.cv, m);
    const [tx, ty] = a.cv.dataset.targetPx!.split(",").map(Number);
    for (const t of a.texts.filter((q) => /Survivor candidate|^east |90% region/.test(q.t))) {
      const tw = t.t.length * 6.2;
      const hit = t.x < tx + 20 && t.x + tw > tx - 20 && t.y + 8 > ty - 20 && t.y - 8 < ty + 20;
      expect(hit, t.t).toBe(false);
    }
  });
});

describe("sensor colour ramp and escaping", () => {
  it("is saturated at both ends and in the middle (no grey)", () => {
    for (const t of [0, 0.5, 1]) expect(sensorColour(t)).toMatch(/75%/);
    expect(sensorColour(null)).toBe("#6ea8fe");
  });
  it("esc neutralises markup, quotes and ampersands", () => {
    expect(esc(`<img src=x onerror="alert(1)">&'`)).toBe("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;&amp;&#39;");
    expect(esc("plain 1.5 m")).toBe("plain 1.5 m");
  });
});
