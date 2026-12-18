import { describe, expect, it } from "vitest";
import type { Result, Sensor } from "../src/api";
import { VALIDATED_DEPTH_M, bannerFor, buildModel, ellipse2, ellipsePoints, fitBounds, isDepthWeak, makeProjector, makeProjectorStretch, modelledArrivals, niceStep, regionCov, summaryText, verdictOfStatus } from "../src/layout";

const S = (id: string, x: number, y: number, z = 0): Sensor => ({ id, position_m: [x, y, z], type: "geophone" });
const sensors = [S("S1", 1, 1), S("S2", 5, 1), S("S3", 1, 5), S("S4", 5, 5)];
const I3 = [[1, 0, 0], [0, 1, 0], [0, 0, 1]] as [number, number, number][];
const loc = (est: [number, number, number], semi: [number, number, number], v = 3000): Result => ({
  status: "DETECTED", estimate_m: est, velocity_m_s: v, credible_region: { level: 0.9, semi_axes_m: semi, axes_directions: I3 },
} as unknown as Result);

describe("ellipse projection", () => {
  it("axis-aligned region gives the semi-axes back and angle 0", () => {
    const C = regionCov([2, 1, 3], I3);
    const e = ellipse2(C, 0, 1);
    expect(e.a).toBeCloseTo(2, 9); expect(e.b).toBeCloseTo(1, 9); expect(Math.abs(e.angle)).toBeCloseTo(0, 9);
    expect(Math.sqrt(C[2][2])).toBeCloseTo(3, 9);
  });
  it("a region rotated 45 degrees in the horizontal plane keeps its semi-axes and reports a 45 degree angle", () => {
    const r = Math.SQRT1_2, dirs: [number, number, number][] = [[r, r, 0], [-r, r, 0], [0, 0, 1]];
    const e = ellipse2(regionCov([2, 1, 1], dirs), 0, 1);
    expect(e.a).toBeCloseTo(2, 9); expect(e.b).toBeCloseTo(1, 9); expect(e.angle).toBeCloseTo(Math.PI / 4, 9);
  });
  it("the shadow of a tilted ellipsoid is larger than its horizontal semi-axis alone (depth leaks into x)", () => {
    const r = Math.SQRT1_2, dirs: [number, number, number][] = [[r, 0, r], [0, 1, 0], [-r, 0, r]];
    expect(ellipse2(regionCov([1, 1, 3], dirs), 0, 1).a).toBeGreaterThan(2);
  });
});

describe("scales and bounds", () => {
  it("niceStep picks 1-2-5 steps", () => {
    expect(niceStep(10)).toBe(2); expect(niceStep(4)).toBe(1); expect(niceStep(25)).toBe(5); expect(niceStep(100)).toBe(20);
    expect(niceStep(0)).toBe(1); expect(niceStep(NaN)).toBe(1);
  });
  it("fitBounds never goes below the minimum span and handles no points", () => {
    const b = fitBounds([[0, 0], [0.1, 0.1]], 0, 6);
    expect(b.x1 - b.x0).toBeGreaterThanOrEqual(6); expect(b.y1 - b.y0).toBeGreaterThanOrEqual(6);
    expect(fitBounds([]).x1).toBeGreaterThan(fitBounds([]).x0);
  });
  it("projector is equal-aspect, keeps north up and fits inside the canvas", () => {
    const p = makeProjector({ x0: 0, x1: 10, y0: 0, y1: 10 }, 400, 200, { l: 0, r: 0, t: 0, b: 0 });
    expect(p.scale).toBeCloseTo(20, 9); // limited by the height
    const [x0, y0] = p.toPx(0, 0), [x1, y1] = p.toPx(10, 10);
    expect(y1).toBeLessThan(y0); // +y goes up the screen
    expect((x1 - x0) / (y0 - y1)).toBeCloseTo(1, 9); // same scale on both axes
    expect(x0).toBeGreaterThanOrEqual(0); expect(x1).toBeLessThanOrEqual(400); expect(y1).toBeGreaterThanOrEqual(0);
  });
});

describe("side-view projection and ellipse sampling", () => {
  it("stretch projector exaggerates depth only up to the limit and reports it", () => {
    const p = makeProjectorStretch({ x0: 0, x1: 20, y0: -4, y1: 1 }, 400, 300, { l: 0, r: 0, t: 0, b: 0 }, 3);
    expect(p.scale).toBeCloseTo(20, 9); expect(p.scaleY / p.scale).toBeCloseTo(3, 9); // would be 60/20 = 3 -> clamped at 3
    const q = makeProjectorStretch({ x0: 0, x1: 20, y0: -2, y1: 0 }, 400, 600, { l: 0, r: 0, t: 0, b: 0 }, 3);
    expect(q.scaleY / q.scale).toBeLessThanOrEqual(3 + 1e-9);
    const [, y0] = p.toPx(0, 1), [, y1] = p.toPx(0, -4);
    expect(y1).toBeGreaterThan(y0); expect(y1).toBeLessThanOrEqual(300 + 1e-9);
  });
  it("ellipse points lie on the ellipse: x'C^-1x = 1 for an axis-aligned and a rotated one", () => {
    for (const ang of [0, Math.PI / 3]) {
      const e = { a: 2, b: 1, angle: ang };
      for (const [x, y] of ellipsePoints(5, -3, e, 24)) {
        const dx = x - 5, dy = y + 3, u = dx * Math.cos(ang) + dy * Math.sin(ang), v = -dx * Math.sin(ang) + dy * Math.cos(ang);
        expect((u / 2) ** 2 + v ** 2).toBeCloseTo(1, 9);
      }
    }
  });
});

describe("modelled arrivals and the model", () => {
  it("nearer sensors hear it first, delay equals the distance difference over the speed", () => {
    const a = modelledArrivals(sensors, [1, 1, -3], 3000);
    expect(a[0].t).toBe(0); expect(a[0].delayMs).toBe(0);
    expect(a[3].t).toBe(1);
    const d = (s: Sensor) => Math.hypot(s.position_m[0] - 1, s.position_m[1] - 1, s.position_m[2] + 3);
    expect(a[3].delayMs).toBeCloseTo(((d(sensors[3]) - d(sensors[0])) / 3000) * 1e3, 9);
  });
  it("equal distances give t = 0 for all (no divide by zero)", () => {
    expect(modelledArrivals([S("a", 1, 0), S("b", -1, 0)], [0, 0, -2], 3000).every((x) => x.t === 0)).toBe(true);
  });
  it("candidate model has a target, error against truth and a region; decoy/rejected has no target", () => {
    const m = buildModel(sensors, loc([3, 3, -5], [0.2, 0.3, 1.4]), "CANDIDATE", [3, 3, -5.5]);
    expect(m.target).toEqual([3, 3, -5]); expect(m.errorM).toBeCloseTo(0.5, 9);
    expect(m.depthHalf).toBeCloseTo(1.4, 9); expect(m.horizHalf).toBeCloseTo(0.3, 9); expect(m.depthWeak).toBe(true);
    const r = buildModel(sensors, loc([3, 3, -5], [0.2, 0.3, 1.4]), "NO_CANDIDATE", [3, 3, -5]);
    expect(r.target).toBeNull(); expect(r.rejected).toEqual([3, 3, -5]); expect(r.truth).toBeNull(); expect(r.ellipsePlan).toBeNull();
  });
});

describe("depth warning rule", () => {
  it("fires above 1 m or above 3x the horizontal half-extent, not otherwise or when unknown", () => {
    expect(isDepthWeak(1.4, 0.3)).toBe(true); expect(isDepthWeak(0.9, 0.2)).toBe(true); // 0.9 > 3 x 0.2
    expect(isDepthWeak(0.5, 0.4)).toBe(false); expect(isDepthWeak(null, 0.3)).toBe(false);
  });
});

describe("answer banner wording", () => {
  const cand = buildModel(sensors, loc([3.1 + 1, 1.9 + 1, -5], [0.2, 0.3, 1.4]), "CANDIDATE", null);
  it("candidate: depth and east/north offsets from the reference sensor, with the verification wording", () => {
    const b = bannerFor("CANDIDATE", "", cand);
    expect(b.kind).toBe("candidate");
    expect(b.text).toContain("about 5.0 m below ground"); expect(b.text).toContain("3.1 m east"); expect(b.text).toContain("1.9 m north");
    expect(b.text).toContain("sensor S1"); expect(b.text).toContain("for rescuer verification");
    expect(b.depthNote).toContain("much less certain");
  });
  it("uses west/south for negative offsets", () => {
    const m = buildModel(sensors, loc([-1, -2, -4], [0.2, 0.2, 0.3]), "CANDIDATE", null);
    const t = bannerFor("CANDIDATE", "", m).text;
    expect(t).toContain("2.0 m west"); expect(t).toContain("3.0 m south");
    expect(bannerFor("CANDIDATE", "", m).depthNote).toBeNull();
  });
  it("no candidate says absence is not proof; a rejected source is named; other verdicts say cannot decide", () => {
    const rej = buildModel(sensors, loc([3, 3, -5], [0.2, 0.3, 1.4]), "NO_CANDIDATE", null);
    const b = bannerFor("NO_CANDIDATE", "x", rej);
    expect(b.kind).toBe("none"); expect(b.text).toContain("does not prove nobody is there"); expect(b.text).toContain("rejected as not knock-like");
    const c = bannerFor("INSUFFICIENT_DATA", "model not loaded", rej);
    expect(c.kind).toBe("cannot"); expect(c.text).toBe("Cannot decide: model not loaded");
  });
  it("no wording ever claims a confirmed or detected victim", () => {
    const all = [bannerFor("CANDIDATE", "", cand), bannerFor("NO_CANDIDATE", "", cand), bannerFor("INVALID_INPUT", "bad", cand)];
    for (const b of all) expect(`${b.text} ${b.depthNote ?? ""}`).not.toMatch(/confirm|victim detected|survivor detected|found a (victim|survivor)/i);
  });
  it("summary text mirrors the banner and lists every sensor", () => {
    const t = summaryText(bannerFor("CANDIDATE", "", cand), cand);
    expect(t).toContain("S4 at east 4.0 m, north 4.0 m"); expect(t).toContain("arrival +");
  });
  it("legacy status maps to verdicts", () => {
    expect(verdictOfStatus("DETECTED")).toBe("CANDIDATE"); expect(verdictOfStatus("NO_DETECTION")).toBe("NO_CANDIDATE"); expect(verdictOfStatus("INVALID_INPUT")).toBe("INVALID_INPUT");
  });
});

describe("review fixes (QA-021..027, SEC-033..038)", () => {
  it("depth rule: exact boundaries and each rule alone", () => {
    expect(isDepthWeak(1, 1)).toBe(false); expect(isDepthWeak(1.01, 1)).toBe(true); // the 1 m rule is strict: exactly 1 m is not weak
    expect(isDepthWeak(1.2, 0.9)).toBe(true); // 1 m rule alone (1.2 < 3 x 0.9)
    expect(isDepthWeak(0.75, 0.25)).toBe(false); expect(isDepthWeak(0.76, 0.25)).toBe(true); // 3x rule alone, strict boundary (exact in binary)
    expect(isDepthWeak(0.7, 0.5)).toBe(false); expect(isDepthWeak(0.7, 0.2)).toBe(true); expect(isDepthWeak(0.5, 0.2)).toBe(false);
  });
  it("depth rule fails safe on non-finite input and ignores a zero horizontal extent", () => {
    expect(isDepthWeak(NaN, 0.3)).toBe(true); expect(isDepthWeak(0.3, Infinity)).toBe(true);
    expect(isDepthWeak(0.1, 0)).toBe(false); // 0.1 < 3 x floor(0.05) would be 0.15
    expect(isDepthWeak(0.2, 0)).toBe(true);
  });
  it("side-view ellipse and depth half-extent with tilted axes", () => {
    const r = Math.SQRT1_2, dirs: [number, number, number][] = [[r, 0, r], [0, 1, 0], [-r, 0, r]];
    const C = regionCov([1, 1, 3], dirs);
    expect(Math.sqrt(C[2][2])).toBeCloseTo(Math.sqrt(0.5 * 1 + 0.5 * 9), 9);
    const side = ellipse2(C, 0, 2);
    expect(side.a).toBeCloseTo(3, 9); expect(side.b).toBeCloseTo(1, 9); // axes (1,3) rotated 45 degrees in the x-z plane
    const m = buildModel(sensors, { status: "DETECTED", estimate_m: [3, 3, -5], velocity_m_s: 3000, credible_region: { level: 0.9, semi_axes_m: [1, 1, 3], axes_directions: dirs } } as unknown as Result, "CANDIDATE", null);
    expect(m.depthHalf).toBeCloseTo(Math.sqrt(5), 9); expect(m.ellipseSide!.a).toBeCloseTo(3, 9);
  });
  it("a rejected source exists only for NO_CANDIDATE", () => {
    for (const v of ["INSUFFICIENT_DATA", "INVALID_INPUT"] as const) expect(buildModel(sensors, loc([3, 3, -5], [0.2, 0.3, 1.4]), v, null).rejected).toBeNull();
  });
  it("the stretch limit defaults to 3", () => {
    const q = makeProjectorStretch({ x0: 0, x1: 20, y0: -2, y1: 0 }, 400, 900, { l: 0, r: 0, t: 0, b: 0 });
    expect(q.scaleY / q.scale).toBeCloseTo(3, 9);
  });
  it("no default speed: without a usable fitted speed no arrival times are shown or claimed", () => {
    for (const v of [0, -5, NaN]) {
      const m = buildModel(sensors, loc([3, 3, -5], [0.2, 0.3, 0.4], v), "CANDIDATE", null);
      expect(m.sensors.every((x) => x.delayMs === null)).toBe(true);
      expect(summaryText(bannerFor("CANDIDATE", "", m), m)).not.toContain("arrival");
    }
  });
  it("arrival wording says modelled and not measured", () => {
    const m = buildModel(sensors, loc([3, 3, -5], [0.2, 0.3, 0.4]), "CANDIDATE", null);
    const t = summaryText(bannerFor("CANDIDATE", "", m), m);
    expect(t).toContain("modelled arrival +"); expect(t).toContain("not measured");
    expect(t).toMatch(/modelled arrival \+\d+\.\d\d ms/); // value-level: two decimals
  });
  it("missing region: banner and model say uncertainty is unavailable", () => {
    const r = { status: "DETECTED", estimate_m: [3, 3, -5], velocity_m_s: 3000, credible_region: null } as unknown as Result;
    const m = buildModel(sensors, r, "CANDIDATE", null);
    expect(m.uncertaintyMissing).toBe(true); expect(bannerFor("CANDIDATE", "", m).caveat).toContain("Uncertainty is unavailable");
  });
  it("depth outside the evaluated range gets a caveat, inside does not", () => {
    for (const z of [-1.5, -9]) expect(bannerFor("CANDIDATE", "", buildModel(sensors, loc([3, 3, z], [0.2, 0.2, 0.3]), "CANDIDATE", null)).caveat).toContain(`${VALIDATED_DEPTH_M[0]}-${VALIDATED_DEPTH_M[1]} m`);
    for (const z of [-2, -5, -8]) expect(bannerFor("CANDIDATE", "", buildModel(sensors, loc([3, 3, z], [0.2, 0.2, 0.3]), "CANDIDATE", null)).caveat).toBeNull();
  });
  it("classic mode says no decoy test was run", () => {
    const m = buildModel(sensors, loc([3, 3, -5], [0.2, 0.2, 0.3]), "CANDIDATE", null);
    expect(bannerFor("CANDIDATE", "", m, true).caveat).toContain("no decoy or clutter test");
    expect(bannerFor("CANDIDATE", "", m).caveat).toBeNull();
  });
  it("zero offsets read east/north, and an estimate above ground is flagged, not called 'below ground'", () => {
    const m0 = buildModel(sensors, loc([1, 1, -4], [0.2, 0.2, 0.3]), "CANDIDATE", null);
    expect(bannerFor("CANDIDATE", "", m0).text).toContain("0.0 m east");
    const up = bannerFor("CANDIDATE", "", buildModel(sensors, loc([1, 1, 2], [0.2, 0.2, 0.3]), "CANDIDATE", null)).text;
    expect(up).toContain("above ground"); expect(up).not.toContain("below ground");
  });
  it("the summary includes the depth note and the test overlay", () => {
    const m = buildModel(sensors, loc([3, 3, -5], [0.2, 0.3, 1.4]), "CANDIDATE", [3, 3, -5.5]);
    const t = summaryText(bannerFor("CANDIDATE", "", m), m);
    expect(t).toContain("much less certain"); expect(t).toContain("0.50 m from the estimate");
  });
  it("a rejected source is described relative to the reference sensor", () => {
    const m = buildModel(sensors, loc([3, 4, -5], [0.2, 0.3, 0.4]), "NO_CANDIDATE", null);
    expect(bannerFor("NO_CANDIDATE", "", m).text).toContain("2.0 m east and 3.0 m north of sensor S1");
  });
});
