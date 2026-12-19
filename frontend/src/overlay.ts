// ITERATION_014: geometry, hit-testing and drawing of the photo overlay. The geometry functions are pure (no DOM) and unit-tested;
// `draw` takes a 2D context. Frame: the scaled photo in pixels, origin top-left, y down, 32 px per tile. The server sends tile
// ids (row-major grid index) and the browser, which owns the pixels, turns them into rectangles.
export const TILE = 32;

export interface Rect { x: number; y: number; w: number; h: number }
export interface OverlayTile { id: number; row: number; col: number; p: number }
export interface OverlayClass {
  class: string; field: string; shown: boolean; reason: string; n_hits: number;
  photo_precision: number; photo_precision_ci95: [number, number];
  overlay_precision: { value: number; ci95: [number, number]; n_tiles: number; n_photos: number } | null;
  tiles: OverlayTile[];
}
export interface Overlay {
  tile_px: number; grid_cols: number; grid_rows: number; n_examined: number; n_grid_cells: number;
  tile_threshold: number; caveat: string; classes: OverlayClass[];
}

/** Pixel rectangle of grid cell `id` in the scaled photo (scale 1) or on a canvas shown at `scale` x that size. */
export function tileRect(id: number, cols: number, scale = 1): Rect {
  const row = Math.floor(id / cols), col = id % cols;
  return { x: col * TILE * scale, y: row * TILE * scale, w: TILE * scale, h: TILE * scale };
}

/** Grid id under a point (px, py measured on a canvas shown at `scale` x the scaled photo), or null outside the tiled area
 *  (the strip at the right and bottom that is not a whole tile is never analysed). */
export function hitTest(px: number, py: number, cols: number, rows: number, scale = 1): number | null {
  if (!Number.isFinite(px) || !Number.isFinite(py) || !(scale > 0)) return null;
  const x = px / scale, y = py / scale;
  if (x < 0 || y < 0 || x >= cols * TILE || y >= rows * TILE) return null;
  return Math.floor(y / TILE) * cols + Math.floor(x / TILE);
}

export type Pattern = "hatch" | "cross" | "dots";
export type Outline = "solid" | "dashed" | "dotted";
export interface Style { color: string; pattern: Pattern; outline: Outline }
/** Okabe-Ito colours; pattern and outline differ per class so the classes are distinguishable without colour. */
export const STYLES: Record<string, Style> = {
  spalling: { color: "#D55E00", pattern: "hatch", outline: "solid" },
  exposed_rebar: { color: "#0072B2", pattern: "cross", outline: "dashed" },
  corrosion_stain: { color: "#E69F00", pattern: "dots", outline: "dotted" },
};
const FALLBACK: Style = { color: "#888888", pattern: "hatch", outline: "solid" };
export const styleOf = (cls: string): Style => STYLES[cls] ?? FALLBACK;

const name = (s: string) => s.replace(/_/g, " ");
const f2 = (v: number) => v.toFixed(2);

/** Legend line per class: field, whole-photo measured precision with its interval. Never a tile probability. */
export function legendLabel(c: OverlayClass): string {
  return `${name(c.field)} (photo-level precision ${f2(c.photo_precision)}, 95% ${f2(c.photo_precision_ci95[0])} to ${f2(c.photo_precision_ci95[1])})`;
}
export function reliabilityText(o: Overlay): string {
  const parts = o.classes.map((c) => c.overlay_precision
    ? `${name(c.field)} ${f2(c.overlay_precision.value)} (95% ${f2(c.overlay_precision.ci95[0])} to ${f2(c.overlay_precision.ci95[1])}; ${c.overlay_precision.n_tiles} tiles from ${c.overlay_precision.n_photos} photos)`
    : `${name(c.field)} not yet measured`);
  return `Overlay reliability, share of shaded tiles that overlap an annotated defect of that class on held-out bridge photos: ${parts.join("; ")}. Annotations are coarse; this is a rough proxy.`;
}

export interface TileHit { cls: string; field: string; p: number }
/** Everything the canvas, tooltip and text list need, built once from the server answer. */
export interface Model {
  cols: number; rows: number; byId: Map<number, TileHit[]>;
  list: { cls: string; field: string; id: number; row: number; col: number; p: number }[];
  shown: OverlayClass[]; hidden: OverlayClass[];
}
export function buildModel(o: Overlay): Model {
  const byId = new Map<number, TileHit[]>();
  const list: Model["list"] = [];
  const shown = o.classes.filter((c) => c.shown), hidden = o.classes.filter((c) => !c.shown);
  for (const c of shown) {
    for (const t of c.tiles) {
      if (t.id < 0 || t.id >= o.grid_cols * o.grid_rows) continue; // a malformed answer cannot draw outside the grid
      if (!byId.has(t.id)) byId.set(t.id, []);
      byId.get(t.id)!.push({ cls: c.class, field: c.field, p: t.p });
      list.push({ cls: c.class, field: c.field, id: t.id, row: t.row, col: t.col, p: t.p });
    }
  }
  return { cols: o.grid_cols, rows: o.grid_rows, byId, list, shown, hidden };
}
/** Tooltip text for one tile: tile probability, explicitly not the photo-level precision. */
export function tileText(id: number, cols: number, hits: TileHit[]): string {
  const row = Math.floor(id / cols), col = id % cols;
  return `Tile row ${row + 1}, column ${col + 1}: ` + hits.map((h) => `${name(h.field)} tile probability ${f2(h.p)}`).join("; ") + " (this one tile; not the photo-level precision)";
}
/** One-sentence summary for the canvas aria-label. */
export function ariaSummary(m: Model): string {
  if (!m.shown.length) return "Photo with no highlighted tiles.";
  return "Photo with highlighted tiles: " + m.shown.map((c) => `${name(c.field)} ${c.tiles.length}`).join(", ") + ".";
}

function dashFor(o: Outline): number[] { return o === "solid" ? [] : o === "dashed" ? [6, 3] : [1.5, 3]; }

/** Draw all shaded tiles. `focusClass` dims the other classes; `focusTile` gets a heavy ring. */
export function draw(ctx: CanvasRenderingContext2D, m: Model, w: number, h: number, focusClass: string | null, focusTile: number | null) {
  ctx.clearRect(0, 0, w, h);
  for (const [id, hits] of m.byId) {
    const r = tileRect(id, m.cols);
    hits.forEach((hit, k) => {
      const st = styleOf(hit.cls), dim = focusClass !== null && focusClass !== hit.cls;
      ctx.save();
      ctx.beginPath(); ctx.rect(r.x, r.y, r.w, r.h); ctx.clip();
      ctx.globalAlpha = dim ? 0.12 : 1;
      ctx.fillStyle = st.color + "40"; ctx.fillRect(r.x, r.y, r.w, r.h);
      ctx.strokeStyle = st.color; ctx.fillStyle = st.color; ctx.lineWidth = 1.5;
      const off = k * 3; // a second class on the same tile is offset so both patterns stay visible
      if (st.pattern === "hatch" || st.pattern === "cross") {
        ctx.beginPath();
        for (let d = -r.h; d < r.w; d += 8) { ctx.moveTo(r.x + d + off, r.y + r.h); ctx.lineTo(r.x + d + r.h + off, r.y); }
        ctx.stroke();
      }
      if (st.pattern === "cross") {
        ctx.beginPath();
        for (let d = 0; d < r.w + r.h; d += 8) { ctx.moveTo(r.x + d + off, r.y + r.h); ctx.lineTo(r.x + d - r.h + off, r.y); }
        ctx.stroke();
      }
      if (st.pattern === "dots") {
        for (let dx = 4 + off; dx < r.w; dx += 8) for (let dy = 4; dy < r.h; dy += 8) { ctx.beginPath(); ctx.arc(r.x + dx, r.y + dy, 1.6, 0, Math.PI * 2); ctx.fill(); }
      }
      ctx.restore();
      ctx.save();
      ctx.globalAlpha = dim ? 0.2 : 1; ctx.strokeStyle = st.color; ctx.lineWidth = 2; ctx.setLineDash(dashFor(st.outline));
      ctx.strokeRect(r.x + 1 + k * 2, r.y + 1 + k * 2, r.w - 2 - k * 4, r.h - 2 - k * 4);
      ctx.restore();
    });
  }
  if (focusTile !== null && focusTile >= 0 && focusTile < m.cols * m.rows) {
    const r = tileRect(focusTile, m.cols);
    ctx.save(); ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 3; ctx.strokeRect(r.x + 1.5, r.y + 1.5, r.w - 3, r.h - 3);
    ctx.strokeStyle = "#000000"; ctx.lineWidth = 1; ctx.strokeRect(r.x + 3.5, r.y + 3.5, r.w - 7, r.h - 7); ctx.restore();
  }
}
