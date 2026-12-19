import { describe, expect, it } from "vitest";
import strideRaw from "../../tests/fixtures/stride_cases.json?raw";
import { ariaSummary, buildModel, hitTest, legendLabel, reliabilityText, styleOf, tileRect, tileText, STYLES, type Overlay, type OverlayClass } from "../src/overlay";
import { scaledSize, tilePatches } from "../src/photo";

const SHAPES: [string, number, number][] = [["landscape", 480, 320], ["portrait", 320, 480], ["square", 320, 320], ["strip", 480, 32], ["non-multiple", 470, 301]];

describe("tile geometry", () => {
  for (const [name, w, h] of SHAPES) {
    it(`every tile id maps to its rectangle and hit-tests back to itself (${name} ${w}x${h})`, () => {
      const cols = Math.floor(w / 32), rows = Math.floor(h / 32);
      for (let id = 0; id < cols * rows; id++) {
        const r = tileRect(id, cols);
        expect(r.w).toBe(32); expect(r.h).toBe(32);
        expect(r.x).toBe((id % cols) * 32); expect(r.y).toBe(Math.floor(id / cols) * 32);
        expect(hitTest(r.x + 16, r.y + 16, cols, rows)).toBe(id);
        expect(hitTest(r.x, r.y, cols, rows)).toBe(id);                 // top-left corner belongs to the tile
        expect(hitTest(r.x + 31.999, r.y + 31.999, cols, rows)).toBe(id); // bottom-right inside pixel
      }
    });
  }
  it("the unanalysed strip and points outside are null; boundary pixels between tiles go to the next tile", () => {
    const cols = 14, rows = 9; // 470 x 301 photo
    expect(hitTest(14 * 32, 10, cols, rows)).toBeNull();
    expect(hitTest(10, 9 * 32, cols, rows)).toBeNull();
    expect(hitTest(-0.1, 5, cols, rows)).toBeNull();
    expect(hitTest(NaN, 5, cols, rows)).toBeNull();
    expect(hitTest(5, 5, cols, rows, 0)).toBeNull();
    expect(hitTest(32, 0, cols, rows)).toBe(1);
    expect(hitTest(31.99, 0, cols, rows)).toBe(0);
  });
  it("a canvas shown at 0.5x and 2x still hits the right tile", () => {
    const cols = 15, rows = 10;
    for (const scale of [0.5, 2, 1.37]) {
      for (const id of [0, 14, 15, 77, 149]) {
        const r = tileRect(id, cols, scale);
        expect(r.w).toBeCloseTo(32 * scale);
        expect(hitTest(r.x + r.w / 2, r.y + r.h / 2, cols, rows, scale)).toBe(id);
      }
    }
  });
});

describe("tilePatches ids", () => {
  const fixture = JSON.parse(strideRaw) as { cases: { total: number; take: number; ids: number[] }[] };
  it("uses the stride rule shared with the server for every fixture case that fits the cap", () => {
    for (const c of fixture.cases) {
      // build a w x h photo whose grid has exactly `total` cells: total x 1 tiles
      if (c.total > 15 * 15) continue;
      const cols = Math.min(c.total, 15), rows = Math.ceil(c.total / cols);
      if (cols * rows !== c.total) continue;
      const w = cols * 32, h = rows * 32;
      const t = tilePatches(new Uint8ClampedArray(w * h * 4), w, h, c.take);
      expect(t.ids).toEqual(c.ids);
    }
  });
  it("a 15x15 grid strided to 192 gives strictly increasing in-range ids and the bytes of exactly those tiles", () => {
    const w = 480, h = 480, cols = 15;
    const rgba = new Uint8ClampedArray(w * h * 4);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const id = Math.floor(y / 32) * cols + Math.floor(x / 32), i = (y * w + x) * 4;
      rgba[i] = id & 255; rgba[i + 1] = id >> 8; rgba[i + 2] = 7; rgba[i + 3] = 255;
    }
    const t = tilePatches(rgba, w, h);
    expect(t.n).toBe(192); expect(t.cols).toBe(15); expect(t.rows).toBe(15); expect(t.ids.length).toBe(192);
    for (let k = 1; k < t.ids.length; k++) expect(t.ids[k]).toBeGreaterThan(t.ids[k - 1]);
    expect(t.ids[0]).toBe(0); expect(t.ids[191]).toBeLessThan(225);
    t.ids.forEach((id, k) => {
      const o = k * 32 * 32 * 3;
      expect(t.bytes[o]).toBe(id & 255); expect(t.bytes[o + 1]).toBe(id >> 8);
      expect(t.bytes[o + 32 * 32 * 3 - 3]).toBe(id & 255); // last pixel of the tile belongs to the same tile
    });
  });
  it("a 480x320 photo scales and tiles to 15 x 10 with all 150 ids", () => {
    const s = scaledSize(4000, 2667);
    const t = tilePatches(new Uint8ClampedArray(s.w * s.h * 4), s.w, s.h);
    expect(t.cols * t.rows).toBe(Math.floor(s.w / 32) * Math.floor(s.h / 32));
    expect(t.ids).toEqual([...Array(t.n).keys()]);
  });
});

const cls = (c: string, field: string, tiles: { id: number; row: number; col: number; p: number }[], shown = true): OverlayClass => ({
  class: c, field, shown, reason: shown ? "shown" : "no", n_hits: tiles.length, photo_precision: 0.7568, photo_precision_ci95: [0.65, 0.84],
  overlay_precision: { value: 0.74, ci95: [0.62, 0.83], n_tiles: 2023, n_photos: 73 }, tiles: shown ? tiles : [],
});
const O: Overlay = { tile_px: 32, grid_cols: 5, grid_rows: 4, n_examined: 20, n_grid_cells: 20, tile_threshold: 0.7, caveat: "c", classes: [
  cls("spalling", "spalling", [{ id: 7, row: 1, col: 2, p: 0.82 }, { id: 99, row: 9, col: 9, p: 0.9 }]),
  cls("exposed_rebar", "exposed_rebar", [{ id: 7, row: 1, col: 2, p: 0.9 }]),
  cls("corrosion_stain", "corrosion", [], false),
] };

describe("model, legend and text", () => {
  it("the three classes differ in colour, pattern and outline, so colour is not the only cue", () => {
    const s = Object.values(STYLES);
    for (const k of ["color", "pattern", "outline"] as const) expect(new Set(s.map((x) => x[k])).size).toBe(3);
    expect(styleOf("nonsense").color).toBe("#888888");
  });
  it("builds per-tile hits, drops ids outside the grid, and lists a tile with two classes once per class", () => {
    const m = buildModel(O);
    expect(m.byId.get(7)?.map((h) => h.cls)).toEqual(["spalling", "exposed_rebar"]);
    expect(m.byId.has(99)).toBe(false);
    expect(m.list.length).toBe(3 - 1);
    expect(m.shown.length).toBe(2); expect(m.hidden.length).toBe(1);
    expect(ariaSummary(m)).toContain("spalling 2");
  });
  it("legend shows the whole-photo precision with its interval; the tooltip says tile probability, not precision", () => {
    expect(legendLabel(O.classes[0])).toBe("spalling (photo-level precision 0.76, 95% 0.65 to 0.84)");
    const t = tileText(7, 5, [{ cls: "spalling", field: "spalling", p: 0.82 }]);
    expect(t).toContain("Tile row 2, column 3"); expect(t).toContain("tile probability 0.82"); expect(t).toContain("not the photo-level precision");
    expect(reliabilityText(O)).toContain("2023 tiles from 73 photos");
  });
  it("markup in a label stays literal text (the UI sets it with textContent)", () => {
    const evil = { ...O.classes[0], field: "<img src=x onerror=alert(1)>" };
    expect(legendLabel(evil)).toContain("<img src=x onerror=alert(1)>");
  });
  it("a malformed answer without tiles does not throw", () => {
    const m = buildModel({ ...O, classes: [cls("spalling", "spalling", [], true)] });
    expect(m.list).toEqual([]); expect(ariaSummary(m)).toContain("spalling 0");
  });
});
