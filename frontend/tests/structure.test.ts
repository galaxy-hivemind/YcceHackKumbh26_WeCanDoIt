import { describe, expect, it } from "vitest";
import type { FieldDef } from "../src/api";
import { confidenceBand, fieldEditPayload, hull2d, sideOutlines, sourceLabel } from "../src/structure";

const num: FieldDef = { key: "tilt_deg", label: "Tilt", kind: "number", unit: "deg", min: 0, max: 90 };
const en: FieldDef = { key: "material", label: "Material", kind: "enum", values: ["concrete", "steel"] };
const bool: FieldDef = { key: "exposed_rebar", label: "Rebar", kind: "bool" };

describe("hull2d", () => {
  it("returns the 4 corners of a square and drops interior and collinear points", () => {
    const h = hull2d([[0, 0], [2, 0], [2, 2], [0, 2], [1, 1], [1, 0], [0, 1]]);
    expect(h.length).toBe(4);
    expect(new Set(h.map((p) => p.join(",")))).toEqual(new Set(["0,0", "2,0", "2,2", "0,2"]));
  });
  it("handles degenerate input without throwing", () => {
    expect(hull2d([])).toEqual([]);
    expect(hull2d([[1, 1]])).toEqual([[1, 1]]);
    expect(hull2d([[0, 0], [1, 1], [2, 2]]).length).toBe(2); // collinear: a segment, not a polygon
  });
  it("has area equal to a known triangle", () => {
    const h = hull2d([[0, 0], [4, 0], [0, 3], [1, 1]]);
    let a = 0; for (let i = 0; i < h.length; i++) { const [x1, y1] = h[i], [x2, y2] = h[(i + 1) % h.length]; a += x1 * y2 - x2 * y1; }
    expect(Math.abs(a) / 2).toBeCloseTo(6);
  });
});

describe("sideOutlines", () => {
  it("projects a 3-D box onto east-up and ignores north", () => {
    const v: [number, number, number][] = [];
    for (const x of [0, 1]) for (const y of [0, 5]) for (const z of [2, 3]) v.push([x, y, z]);
    const [o] = sideOutlines([{ id: "a", kind: "block", material: "concrete", mass_kg: 1, vertices: v }]);
    expect(o.poly.length).toBe(4);
    expect(Math.max(...o.poly.map((p) => p[1]))).toBe(3);
  });
});

describe("fieldEditPayload", () => {
  it("builds a numeric manual edit with the field's unit", () => {
    expect(fieldEditPayload(num, " 12.5 ", null)).toEqual({ ok: true, payload: { field: "tilt_deg", source: "manual", value: 12.5, unit: "deg" } });
  });
  it("refuses non-numbers instead of sending null (which would clear the value)", () => {
    for (const bad of ["abc", "1,5", "NaN", "Infinity", "1e999", "--3", "0x10"]) expect(fieldEditPayload(num, bad, null).ok).toBe(false);
  });
  it("empty entry clears the field", () => {
    expect(fieldEditPayload(num, "  ", null)).toEqual({ ok: true, payload: { field: "tilt_deg", source: "manual", value: null } });
  });
  it("passes enums through and maps yes/no to booleans", () => {
    expect(fieldEditPayload(en, "steel", null)).toMatchObject({ ok: true, payload: { value: "steel" } });
    expect(fieldEditPayload(bool, "yes", null)).toMatchObject({ ok: true, payload: { value: true } });
    expect(fieldEditPayload(bool, "no", null)).toMatchObject({ ok: true, payload: { value: false } });
    expect(fieldEditPayload(bool, "maybe", null).ok).toBe(false);
  });
  it("validates confidence range", () => {
    expect(fieldEditPayload(num, "3", 0.5)).toMatchObject({ ok: true, payload: { confidence: 0.5 } });
    for (const c of [-0.1, 1.01, NaN]) expect(fieldEditPayload(num, "3", c).ok).toBe(false);
  });
});

describe("labels", () => {
  it("confidence bands at the boundaries", () => {
    expect([0, 0.39, 0.4, 0.74, 0.75, 1].map(confidenceBand)).toEqual(["low", "low", "medium", "medium", "high", "high"]);
  });
  it("source labels", () => {
    expect(sourceLabel("ai")).toBe("AI");
    expect(sourceLabel("edited")).toBe("edited");
  });
});

import type { RankedElement, WhatIf } from "../src/api";
import { STATUS_COLOUR, pct, rankingRow, statusLabel, whatIfSummary } from "../src/structure";

const el = (o: Partial<RankedElement>): RankedElement => ({
  id: "x", status: "green", p_keystone: 0, rank: 1, risk: 0, fallen: [], fallen_mass_kg: 0, movement_potential_m: 0, movement_unknown: false,
  margin_ratio: 1, mass_kg: 1, reason: "", low_confidence_inputs: [], intact_standing: true, ...o,
});

describe("ITERATION_008 wording and rows", () => {
  it("status words never say 'safe' and colour is not the only cue", () => {
    for (const s of ["red", "amber", "green"] as const) {
      expect(statusLabel(s).toLowerCase()).not.toContain("safe");
      expect(STATUS_COLOUR[s]).toMatch(/^#[0-9a-f]{6}$/);
    }
    expect(statusLabel("red")).toBe("KEYSTONE: avoid");
    expect(statusLabel("green")).toBe("lower risk");
  });
  it("pct clamps and rounds", () => {
    expect([-0.2, 0, 0.004, 0.005, 0.2, 0.999, 1, 1.7].map(pct)).toEqual(["0%", "0%", "0%", "1%", "20%", "100%", "100%", "100%"]);
  });
  it("ranking row shows the three driving numbers", () => {
    const r = rankingRow(el({ id: "v4", status: "red", p_keystone: 0.85, rank: 7, fallen: ["a", "b"], fallen_mass_kg: 1234.4, movement_potential_m: 0.1234, margin_ratio: 0 }));
    expect(r).toMatchObject({ rank: 7, id: "v4", share: "85%", dropped: "2 element(s), 1234 kg", movement: "0.12 m", reserve: "0%" });
  });
  it("unknown movement is stated as treated like 5 cm or more; no collapse shows a dash", () => {
    expect(rankingRow(el({ fallen: ["a"], movement_potential_m: null })).movement).toContain("5 cm or more");
    expect(rankingRow(el({})).movement).toBe("-");
    expect(rankingRow(el({})).dropped).toBe("none");
  });
  const w = (o: Partial<WhatIf>): WhatIf => ({ removed: "c", mu: 0.6, fallen: [], fallen_mass_kg: 0, keystone: false, movement_potential_m: 0, movement_unknown: false, margin_ratio: 0.9, already_fallen_at_this_friction: [], notice: "", ...o });
  it("what-if summary covers no-collapse, collapse, and an already failing scene", () => {
    expect(whatIfSummary(w({}))).toContain("nothing loses support");
    expect(whatIfSummary(w({}))).toContain("90%");
    const c = whatIfSummary(w({ fallen: ["l"], fallen_mass_kg: 4800, keystone: true, movement_potential_m: null }));
    expect(c).toContain("4800 kg"); expect(c).toContain("keystone"); expect(c).toContain("5 cm or more");
    expect(whatIfSummary(w({ already_fallen_at_this_friction: ["s"] }))).toContain("not reliable");
  });
});

describe("route summary (ITERATION_009)", () => {
  it("states length, narrowest point and whether a rescuer can back out", async () => {
    const { routeSummary } = await import("../src/structure");
    const ok = routeSummary({ rank: 1, length_m: 1.74, max_exposure: 0, min_width_m: 2, retreat_ok: true, reason: "r." });
    expect(ok).toContain("#1: 1.7 m");
    expect(ok).toContain("can back out");
    const bad = routeSummary({ rank: 2, length_m: 3, max_exposure: 0.6, min_width_m: 0.7, retreat_ok: false, reason: "r." });
    expect(bad).toContain("cannot back out with a casualty");
    expect(bad).not.toMatch(/\bsafe\b/i);
  });
});

describe("shoring summary (ITERATION_011)", () => {
  it("states before and after Factor of Safety, the governing check, the range and whether the target was reached", async () => {
    const { shoreSummary } = await import("../src/structure");
    const ev = (fos: number, g: string) => ({ fos, governing: g, range: { low: fos * 0.8, high: fos * 1.2 }, max_deflection_m: 0.0123 });
    const t = shoreSummary({ before: ev(0.37, "bending"), after: ev(4.08, "bending"), props: [1, 2, 3], target: 2, reached_target: true });
    expect(t).toContain("FoS 0.37");
    expect(t).toContain("FoS 4.08");
    expect(t).toContain("governing: bending");
    expect(t).toContain("3 prop line(s)");
    expect(t).toContain("12.3 mm");
    expect(t).toContain("reached on this model");
    const miss = shoreSummary({ before: ev(0.3, "shear"), after: ev(1.1, "shear"), props: [1], target: 2, reached_target: false });
    expect(miss).toContain("NOT reached");
    expect(miss).not.toMatch(/\bsafe\b/i);
  });
});

describe("commander text (ITERATION_013)", () => {
  const el = (id: string, rank: number, status: "red" | "amber" | "green", p: number, low: string[] = []) => ({
    id, status, p_keystone: p, rank, risk: 0, fallen: [], fallen_mass_kg: 0, movement_potential_m: null, movement_unknown: false,
    margin_ratio: 1, mass_kg: 10, reason: "", low_confidence_inputs: low, intact_standing: true,
  });
  const an = (): any => {
    const elements = [el("a", 3, "red", 1), el("b", 1, "green", 0), el("c", 2, "amber", 0.1, ["tilt_deg"])];
    return { elements, ranking: [elements[1], elements[2], elements[0]], sensitivity: { variants: 6, top3_share: { "1": 0.83 } }, settings: { runs: 20 } };
  };

  it("pairs every colour with a text label and shows the evidence beside it, lowest risk first", async () => {
    const { removalRows } = await import("../src/structure");
    const rows = removalRows(an(), 5);
    expect(rows.map((r) => r.id)).toEqual(["b", "c", "a"]);
    expect(rows.map((r) => r.label)).toEqual(["lower risk", "WATCH", "KEYSTONE: avoid"]);
    expect(rows[0].evidence).toContain("keystone in 0% of 20 runs");
    expect(rows[0].evidence).toContain("83%");
    expect(rows[1].evidence).toContain("low-confidence AI inputs");
    expect(removalRows(an(), 2)).toHaveLength(2);
  });

  it("says when a route cannot back out and that clearances are assumed", async () => {
    const { routeRows } = await import("../src/structure");
    const r: any = { routes: [{ rank: 1, length_m: 4.2, min_width_m: 0.71, retreat_ok: false, max_exposure: 0.15 }, { rank: 2, length_m: 5, min_width_m: 0.9, retreat_ok: true, max_exposure: 0 }] };
    const rows = routeRows(r, 3);
    expect(rows[0].text).toContain("cannot back out with a casualty");
    expect(rows[1].text).toContain("can back out");
    expect(rows[0].evidence).toContain("15%");
    expect(rows[0].evidence).toContain("assumed");
  });

  it("labels the stage so a preliminary answer is never shown as final", async () => {
    const { stageBadge, victimText, shoreLine } = await import("../src/structure");
    expect(stageBadge("preliminary", 20)).toMatch(/PRELIMINARY \(20 runs\)/);
    expect(stageBadge("refined", 200)).toBe("REFINED (200 runs)");
    expect(stageBadge("idle", 0)).toBe("NOT RUN");
    expect(victimText([1, 2.5, 0.3])).toContain("given by the scene, not measured");
    expect(victimText(null)).toContain("No victim");
    const ev = (fos: number) => ({ fos, governing: "shear", range: { low: fos * 0.8, high: fos * 1.2 }, max_deflection_m: 0 });
    const s: any = { element_id: "roof", before: ev(17.4), after: ev(17.4), props: [], target: 2, reached_target: true };
    const line = shoreLine(s);
    expect(line).toContain("reached for the beam only");
    expect(line.toLowerCase()).not.toMatch(/\bsafe\b/);
  });
});

describe("photo patches (ITERATION_010)", () => {
  it("tiles RGBA pixels into 32x32 RGB patches in reading order and drops alpha", async () => {
    const { tilePatches } = await import("../src/photo");
    const w = 64, h = 64, px = new Uint8ClampedArray(w * h * 4);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = (y * w + x) * 4; px[i] = x; px[i + 1] = y; px[i + 2] = (x >> 5) + 2 * (y >> 5); px[i + 3] = 255; }
    const { n, bytes } = tilePatches(px, w, h);
    expect(n).toBe(4);
    expect(bytes.length).toBe(4 * 32 * 32 * 3);
    expect([bytes[0], bytes[1], bytes[2]]).toEqual([0, 0, 0]);
    const t1 = 1 * 32 * 32 * 3; // second tile starts at x=32, y=0
    expect([bytes[t1], bytes[t1 + 1], bytes[t1 + 2]]).toEqual([32, 0, 1]);
    const t2 = 2 * 32 * 32 * 3 + (5 * 32 + 7) * 3; // third tile, row 5, col 7 -> source x=7, y=37
    expect([bytes[t2], bytes[t2 + 1], bytes[t2 + 2]]).toEqual([7, 37, 2]);
  });
  it("limits the number of patches evenly and refuses photos that are too small", async () => {
    const { tilePatches, scaledSize } = await import("../src/photo");
    const w = 320, h = 320;
    expect(tilePatches(new Uint8Array(w * h * 4), w, h, 20).n).toBe(20);
    expect(tilePatches(new Uint8Array(w * h * 4), w, h).n).toBe(100);
    expect(() => tilePatches(new Uint8Array(40 * 40 * 4), 40, 40)).toThrow(/too small/);
    expect(() => tilePatches(new Uint8Array(10), 64, 64)).toThrow(/does not match/);
    expect(scaledSize(4000, 3000)).toEqual({ w: 480, h: 360 });
    expect(scaledSize(10, 10)).toEqual({ w: 32, h: 32 });
    expect(() => scaledSize(0, 5)).toThrow();
  });
  it("encodes base64 the same way the server decodes it and never shows a value for a low-confidence suggestion", async () => {
    const { toBase64, suggestionText } = await import("../src/photo");
    expect(toBase64(new Uint8Array([0, 1, 2, 253, 254, 255]))).toBe("AAEC/f7/");
    const low = suggestionText({ field: "exposed_rebar", value: null, confidence: 0.61, band: "low", status: "ask_the_soldier", note: "not detected with enough confidence" });
    expect(low).toContain("ask the soldier");
    expect(low).not.toContain("null");
    const ok = suggestionText({ field: "crack_pattern", value: "none", confidence: 0.9, band: "high", status: "suggested", note: "no crack seen" });
    expect(ok).toContain("crack pattern: none");
    expect(ok).toContain("high confidence 0.90");
  });
});
