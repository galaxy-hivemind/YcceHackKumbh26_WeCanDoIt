// ITERATION_004: Canvas 2D drawing of the top-down map and the depth cross-section. Local drawing only, no assets.
import { fmt } from "./geometry";
import { ellipsePoints, fitBounds, makeProjector, makeProjectorStretch, niceStep } from "./layout";
import type { Ellipse2, MapModel, Projector } from "./layout";

const C = {
  bg: "#0e141b", grid: "#222c38", gridText: "#8fa0b3", text: "#e6edf3", halo: "#0e141b",
  target: "#ff4d6d", truth: "#4cc9f0", amber: "#f4a261", rejected: "#9aa7b5", ground: "#2a2018", groundLine: "#d9c9a8", sky: "#101821",
};
type G = CanvasRenderingContext2D;
/** FR-7: nothing on screen is smaller than this (px). */
export const MIN_FONT_PX = 12;
const MAX_GRID_LINES = 60; // hard bound on grid loops, whatever the coordinates (SEC-039)

export interface Box { x0: number; y0: number; x1: number; y1: number }
const overlaps = (a: Box, b: Box) => a.x0 < b.x1 && a.x1 > b.x0 && a.y0 < b.y1 && a.y1 > b.y0;
/** Where to put a text block of size (bw, bh) next to a marker at (mx, my) on a w x h canvas so that it fits entirely on
 *  the canvas and never covers the marker's box (half-size `half`). Tries right, left, above, below; else the position
 *  with the most room. Pure, unit-tested. */
export function placeBlock(mx: number, my: number, bw: number, bh: number, w: number, h: number, half = 28, gap = 4, avoid: Box[] = []): { x: number; y: number; side: string; clear: boolean } {
  const mark: Box = { x0: mx - half, y0: my - half, x1: mx + half, y1: my + half };
  const shifts = [0, 16, -16, 32, -32, 48, -48, 72, -72, 100, -100];
  const cands: { x: number; y: number; side: string }[] = [];
  for (const sh of shifts) cands.push({ side: "right", x: mx + half + gap, y: my - bh / 2 + sh });
  for (const sh of shifts) cands.push({ side: "left", x: mx - half - gap - bw, y: my - bh / 2 + sh });
  for (const sh of shifts) cands.push({ side: "above", x: mx - bw / 2 + sh, y: my - half - gap - bh });
  for (const sh of shifts) cands.push({ side: "below", x: mx - bw / 2 + sh, y: my + half + gap });
  const fits = (c: { x: number; y: number }) => c.x >= 4 && c.y >= 4 && c.x + bw <= w - 4 && c.y + bh <= h - 4;
  const hits = (c: { x: number; y: number }) => avoid.reduce((n, a) => n + (overlaps({ x0: c.x, y0: c.y, x1: c.x + bw, y1: c.y + bh }, a) ? 1 : 0), 0);
  let best: { x: number; y: number; side: string } | null = null, bestHits = Infinity;
  for (const c of cands) { // on canvas, off the marker, and the fewest collisions with sensors and their labels (first wins ties)
    if (!fits(c) || overlaps({ x0: c.x, y0: c.y, x1: c.x + bw, y1: c.y + bh }, mark)) continue;
    const n = hits(c);
    if (n < bestHits) { best = c; bestHits = n; if (n === 0) break; }
  }
  if (best) return { ...best, clear: true };
  // nothing fits cleanly: clamp each candidate into the canvas and keep one that still misses the marker
  for (const c of cands) {
    const x = Math.min(Math.max(c.x, 4), Math.max(4, w - bw - 4)), y = Math.min(Math.max(c.y, 4), Math.max(4, h - bh - 4));
    if (!overlaps({ x0: x, y0: y, x1: x + bw, y1: y + bh }, mark)) return { x, y, side: c.side, clear: true };
  }
  return { x: Math.min(Math.max(cands[0].x, 4), Math.max(4, w - bw - 4)), y: Math.min(Math.max(cands[0].y, 4), Math.max(4, h - bh - 4)), side: "forced", clear: false };
}

function prep(cv: HTMLCanvasElement): { g: G; w: number; h: number } {
  const dpr = window.devicePixelRatio || 1, w = Math.max(cv.clientWidth, 60), h = Math.max(cv.clientHeight, 60);
  cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
  const g = cv.getContext("2d")!;
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  return { g, w, h };
}

function label(g: G, text: string, x: number, y: number, w: number, o: { size?: number; bold?: boolean; color?: string; align?: "left" | "right" | "center"; plate?: boolean } = {}) {
  const size = Math.max(o.size ?? 12, MIN_FONT_PX);
  g.font = `${o.bold ? "600 " : ""}${size}px system-ui, sans-serif`;
  const tw = g.measureText(text).width;
  let px = o.align === "right" ? x - tw : o.align === "center" ? x - tw / 2 : x;
  px = Math.min(Math.max(px, 4), w - tw - 4);
  g.textBaseline = "middle";
  if (o.plate) { g.fillStyle = "rgba(14,20,27,0.88)"; g.fillRect(px - 4, y - size / 2 - 3, tw + 8, size + 6); }
  g.lineWidth = 3; g.strokeStyle = C.halo; g.strokeText(text, px, y);
  g.fillStyle = o.color ?? C.text; g.fillText(text, px, y);
}

function textW(g: G, text: string, size: number, bold = false): number {
  g.font = `${bold ? "600 " : ""}${Math.max(size, MIN_FONT_PX)}px system-ui, sans-serif`;
  return g.measureText(text).width;
}

export const sensorColour = (t: number | null): string => {
  if (t === null) return "#6ea8fe";
  const k = Math.min(1, Math.max(0, t)); // earliest = bright gold, latest = saturated blue; hue interpolation avoids a grey middle
  return `hsl(${Math.round(45 + 175 * k)}, 75%, ${Math.round(62 - 8 * k)}%)`;
};

function ellipsePath(g: G, p: Projector, cx: number, cy: number, e: Ellipse2) {
  g.beginPath();
  ellipsePoints(cx, cy, { ...e, a: Math.max(e.a, 0.05), b: Math.max(e.b, 0.05) }).forEach(([x, y], i) => { const [px, py] = p.toPx(x, y); i ? g.lineTo(px, py) : g.moveTo(px, py); });
  g.closePath();
}

function targetMarker(g: G, x: number, y: number) {
  g.fillStyle = "rgba(255,77,109,0.22)"; g.beginPath(); g.arc(x, y, 20, 0, Math.PI * 2); g.fill();
  g.strokeStyle = C.target; g.lineWidth = 2;
  g.beginPath(); g.moveTo(x - 26, y); g.lineTo(x + 26, y); g.moveTo(x, y - 26); g.lineTo(x, y + 26); g.stroke();
  g.fillStyle = C.target; g.strokeStyle = "#fff"; g.lineWidth = 2; g.beginPath(); g.arc(x, y, 7, 0, Math.PI * 2); g.fill(); g.stroke();
}
function ring(g: G, x: number, y: number, colour: string, dashed: boolean, r = 12) {
  g.strokeStyle = colour; g.lineWidth = 2.5; g.setLineDash(dashed ? [4, 3] : []);
  g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.stroke(); g.setLineDash([]);
}
function square(g: G, x: number, y: number, colour: string) {
  g.fillStyle = colour; g.strokeStyle = "#0b0e12"; g.lineWidth = 1.5; g.fillRect(x - 7, y - 7, 14, 14); g.strokeRect(x - 7, y - 7, 14, 14);
}

function scaleBar(g: G, p: Projector, w: number, h: number, step: number) {
  const len = step * p.scale, x = 14, y = h - 14;
  g.strokeStyle = C.text; g.lineWidth = 2; g.beginPath(); g.moveTo(x, y); g.lineTo(x + len, y); g.moveTo(x, y - 4); g.lineTo(x, y + 4); g.moveTo(x + len, y - 4); g.lineTo(x + len, y + 4); g.stroke();
  label(g, `${fmt(step, step < 1 ? 1 : 0)} m`, x + len + 6, y, w);
}

/** Top-down map: sensors, target, 90% horizontal region, distance rings, scale bar, compass. */
export function drawPlan(cv: HTMLCanvasElement, m: MapModel): void {
  const { g, w, h } = prep(cv);
  cv.dataset.truthPx = "";
  g.fillStyle = C.bg; g.fillRect(0, 0, w, h);
  const pts: [number, number][] = m.sensors.map((s) => [s.p[0], s.p[1]]);
  for (const q of [m.target, m.rejected, m.truth]) if (q) pts.push([q[0], q[1]]);
  if (m.target && m.ellipsePlan) { const r = Math.max(m.ellipsePlan.a, m.ellipsePlan.b); pts.push([m.target[0] - r, m.target[1] - r], [m.target[0] + r, m.target[1] + r]); }
  const b = fitBounds(pts), p = makeProjector(b, w, h, { l: 38, r: 14, t: 30, b: 36 });
  const step = niceStep(Math.max(b.x1 - b.x0, b.y1 - b.y0));

  g.font = `${MIN_FONT_PX}px system-ui, sans-serif`; g.lineWidth = 1;
  const k0x = Math.ceil((b.x0 - m.ref[0]) / step), k0y = Math.ceil((b.y0 - m.ref[1]) / step);
  for (let k = k0x, n = 0; m.ref[0] + k * step <= b.x1 && n < MAX_GRID_LINES; k++, n++) {
    const [x] = p.toPx(m.ref[0] + k * step, 0);
    g.strokeStyle = k === 0 ? "#3b4a5c" : C.grid; g.beginPath(); g.moveTo(x, 26); g.lineTo(x, h - 30); g.stroke();
    label(g, `${fmt(k * step, step < 1 ? 1 : 0)}`, x, h - 20, w, { size: 12, color: C.gridText, align: "center" });
  }
  for (let k = k0y, n = 0; m.ref[1] + k * step <= b.y1 && n < MAX_GRID_LINES; k++, n++) {
    const [, y] = p.toPx(0, m.ref[1] + k * step);
    g.strokeStyle = k === 0 ? "#3b4a5c" : C.grid; g.beginPath(); g.moveTo(34, y); g.lineTo(w - 10, y); g.stroke();
    label(g, `${fmt(k * step, step < 1 ? 1 : 0)}`, 32, y, w, { size: 12, color: C.gridText, align: "right" });
  }
  label(g, "TOP-DOWN MAP: looking straight down at the ground", 8, 12, w, { size: 12, bold: true });
  label(g, `east (m from ${m.refId}) →`, w - 10, h - 8, w, { size: 12, color: C.gridText, align: "right" });
  label(g, "north ↑", w - 10, 27, w, { size: 12, bold: true, align: "right" });
  if (m.sensors.some((x) => x.delayMs !== null)) label(g, "+ms = modelled arrival", 8, 27, w, { size: 12, color: C.gridText });

  const tp = m.target ? p.toPx(m.target[0], m.target[1]) : null;
  if (m.target && tp) {
    g.setLineDash([2, 4]); g.strokeStyle = "rgba(255,255,255,0.18)"; g.lineWidth = 1;
    for (const s of m.sensors) { const [sx, sy] = p.toPx(s.p[0], s.p[1]); g.beginPath(); g.moveTo(sx, sy); g.lineTo(tp[0], tp[1]); g.stroke(); }
    g.setLineDash([5, 4]); g.strokeStyle = "rgba(255,255,255,0.28)";
    for (const r of [step, 2 * step]) { g.beginPath(); g.arc(tp[0], tp[1], r * p.scale, 0, Math.PI * 2); g.stroke(); }
    for (const r of [step, 2 * step]) label(g, `${fmt(r, step < 1 ? 1 : 0)} m`, tp[0], tp[1] + r * p.scale, w, { size: 12, color: C.gridText, align: "center", plate: true });
    g.setLineDash([]);
    if (m.ellipsePlan) {
      ellipsePath(g, p, m.target[0], m.target[1], m.ellipsePlan);
      g.fillStyle = "rgba(244,162,97,0.28)"; g.fill(); g.strokeStyle = C.amber; g.lineWidth = 2; g.stroke();
    }
  }
  for (const s of m.sensors) {
    const [sx, sy] = p.toPx(s.p[0], s.p[1]);
    square(g, sx, sy, sensorColour(s.t));
    label(g, s.delayMs === null ? s.id : `${s.id} +${fmt(s.delayMs, 2)} ms`, sx + 11, sy - 11, w, { size: 12 });
  }
  if (m.truth && tp) {
    const [qx, qy] = p.toPx(m.truth[0], m.truth[1]);
    g.setLineDash([4, 3]); g.strokeStyle = C.truth; g.lineWidth = 1.5; g.beginPath(); g.moveTo(qx, qy); g.lineTo(tp[0], tp[1]); g.stroke(); g.setLineDash([]);
    ring(g, qx, qy, C.truth, false, 11);
    cv.dataset.truthPx = `${Math.round(qx * (cv.width / w))},${Math.round(qy * (cv.height / h))}`;
    label(g, `cyan ring = test: true location · error ${fmt(m.errorM, 2)} m`, w - 10, h - 44, w, { color: C.truth, bold: true, plate: true, align: "right" });
  }
  if (m.target && tp) {
    targetMarker(g, tp[0], tp[1]);
    const coords = `east ${fmt(m.target[0] - m.ref[0], 1)} m · north ${fmt(m.target[1] - m.ref[1], 1)} m`;
    const reg = m.horizHalf !== null ? `90% region: ±${fmt(m.horizHalf, 1)} m sideways${m.horizHalf * p.scale < 12 ? " (tiny)" : ""}` : "uncertainty unavailable";
    const lw = Math.max(textW(g, "Survivor candidate", 14, true), textW(g, coords, 12), textW(g, reg, 12)) + 8;
    const sensorBoxes: Box[] = m.sensors.flatMap((q) => {
      const [sx, sy] = p.toPx(q.p[0], q.p[1]), lt = q.delayMs === null ? q.id : `${q.id} +${fmt(q.delayMs, 2)} ms`, lwid = textW(g, lt, 12) + 8;
      return [{ x0: sx - 9, y0: sy - 9, x1: sx + 9, y1: sy + 9 }, { x0: sx + 7, y0: sy - 22, x1: sx + 11 + lwid, y1: sy - 2 }]; // square + its label
    });
    const pb = placeBlock(tp[0], tp[1], lw, 58, w, h, 28, 4, sensorBoxes), al = "left" as const, lx = pb.x + 4;
    label(g, "Survivor candidate", lx, pb.y + 10, w, { size: 14, bold: true, plate: true, align: al });
    label(g, coords, lx, pb.y + 29, w, { size: 12, plate: true, align: al });
    label(g, reg, lx, pb.y + 48, w, { size: 12, color: C.amber, plate: true, align: al });
    cv.dataset.targetPx = `${Math.round(tp[0] * (cv.width / w))},${Math.round(tp[1] * (cv.height / h))}`;
    cv.dataset.targetM = `${fmt(m.target[0], 2)},${fmt(m.target[1], 2)}`;
  } else if (m.rejected) {
    const [rx, ry] = p.toPx(m.rejected[0], m.rejected[1]);
    ring(g, rx, ry, C.rejected, true, 14);
    label(g, "rejected: not knock-like", rx + 20, ry, w, { color: C.rejected, bold: true });
    cv.dataset.targetPx = ""; cv.dataset.targetM = "";
  } else {
    label(g, "No target", w / 2, h / 2, w, { size: 22, bold: true, color: C.rejected, align: "center" });
    cv.dataset.targetPx = ""; cv.dataset.targetM = "";
  }
  scaleBar(g, p, w, h, step);
  cv.dataset.drawn = "1";
}

/** Side view: east against depth, with the ground line, a depth ruler, the depth uncertainty bar and a "dig here" marker. */
export function drawSection(cv: HTMLCanvasElement, m: MapModel): void {
  const { g, w, h } = prep(cv);
  cv.dataset.truthPx = "";
  g.fillStyle = C.sky; g.fillRect(0, 0, w, h);
  const pts: [number, number][] = [[0, 0.8]];
  for (const s of m.sensors) pts.push([s.p[0], s.p[2]]);
  for (const q of [m.target, m.rejected, m.truth]) if (q) pts.push([q[0], q[2]]);
  if (m.target && m.depthHalf !== null) pts.push([m.target[0], m.target[2] - m.depthHalf]);
  if (!m.target && !m.rejected) pts.push([0, -4]);
  const xs = m.sensors.map((s) => s.p[0]), ex = xs.length ? [Math.min(...xs), Math.max(...xs)] : [0, 4];
  pts.push([ex[0], 0], [ex[1], 0]);
  const b = fitBounds(pts, 0.14, 5), p = makeProjectorStretch(b, w, h, { l: 50, r: 14, t: 30, b: 34 }, 3);
  const [, gy] = p.toPx(0, 0);

  g.fillStyle = C.ground; g.fillRect(0, gy, w, h - gy);
  g.strokeStyle = "rgba(217,201,168,0.10)"; g.lineWidth = 1;
  const step = niceStep(b.y1 - b.y0, 5);
  for (let d = step, n = 0; -d >= b.y0 && n < MAX_GRID_LINES; d += step, n++) {
    const [, y] = p.toPx(0, -d);
    g.beginPath(); g.moveTo(46, y); g.lineTo(w - 8, y); g.stroke();
    label(g, `${fmt(d, step < 1 ? 1 : 0)} m`, 44, y, w, { size: 12, color: C.gridText, align: "right" });
  }
  g.strokeStyle = C.groundLine; g.lineWidth = 3; g.beginPath(); g.moveTo(46, gy); g.lineTo(w - 8, gy); g.stroke();
  label(g, "ground surface (0 m)", w - 10, gy + 14, w, { size: 12, color: C.groundLine, align: "right" });
  label(g, "SIDE VIEW: looking north, east →, depth ↓", 8, 12, w, { size: 12, bold: true });
  label(g, "depth", 44, 26, w, { size: 12, color: C.gridText, align: "right" });
  const ex2 = p.scaleY / p.scale;
  if (ex2 > 1.02) label(g, `depth drawn ×${fmt(ex2, 1)} larger than distance (not to scale)`, 8, h - 10, w, { size: 12, color: C.gridText });

  for (const s of m.sensors) { const [sx, sy] = p.toPx(s.p[0], s.p[2]); square(g, sx, sy - 7, sensorColour(s.t)); }
  label(g, "squares = sensors (at their installed heights)", 54, gy - 22, w, { size: 12, color: C.gridText });

  const tp = m.target ? p.toPx(m.target[0], m.target[2]) : null;
  if (m.target && tp) {
    if (m.ellipseSide) {
      g.save(); g.clip(new Path2D(`M0 ${gy} H${w} V${h} H0 Z`)); // never draw uncertainty above the ground
      ellipsePath(g, p, m.target[0], m.target[2], m.ellipseSide); g.fillStyle = "rgba(244,162,97,0.28)"; g.fill(); g.strokeStyle = C.amber; g.lineWidth = 2; g.stroke(); g.restore();
    }
    g.setLineDash([6, 4]); g.strokeStyle = "#fff"; g.lineWidth = 1.5; g.beginPath(); g.moveTo(tp[0], tp[1]); g.lineTo(tp[0], gy - 2); g.stroke(); g.setLineDash([]);
    g.fillStyle = "#fff"; g.beginPath(); g.moveTo(tp[0], gy - 2); g.lineTo(tp[0] - 7, gy - 14); g.lineTo(tp[0] + 7, gy - 14); g.closePath(); g.fill();
    label(g, "candidate spot ↑ (verify first)", tp[0] - 12, gy + 14, w, { size: 12, bold: true, align: "right" });
    const depthTxt = `estimated depth ${fmt(-m.target[2], 1)} m`, dw = textW(g, depthTxt, 14, true);
    const labelLeft = tp[0] - 26 - dw > 6; // else the label goes to the right of the marker
    let barSide = 1; // +1 = bar on the right of the marker, -1 = on the left
    if (m.depthHalf !== null) {
      const bt = `depth ±${fmt(m.depthHalf, 1)} m`, bw = textW(g, bt, 11, true);
      if (tp[0] + 42 + bw > w - 8) barSide = -1;
      const top = Math.min(p.toPx(0, m.target[2] + m.depthHalf)[1], tp[1]), bot = p.toPx(0, m.target[2] - m.depthHalf)[1], cl = Math.max(top, gy + 2), bx = tp[0] + barSide * 30;
      g.strokeStyle = C.amber; g.lineWidth = 4; g.beginPath(); g.moveTo(bx, cl); g.lineTo(bx, bot); g.stroke();
      g.lineWidth = 2; g.beginPath(); g.moveTo(bx - 6, cl); g.lineTo(bx + 6, cl); g.moveTo(bx - 6, bot); g.lineTo(bx + 6, bot); g.stroke();
      label(g, bt, bx + barSide * 12, (cl + bot) / 2, w, { size: 12, color: C.amber, bold: true, align: barSide > 0 ? "left" : "right" });
    }
    if (m.truth) { const [qx, qy] = p.toPx(m.truth[0], m.truth[2]); ring(g, qx, qy, C.truth, false, 11); cv.dataset.truthPx = `${Math.round(qx * (cv.width / w))},${Math.round(qy * (cv.height / h))}`; label(g, `cyan ring = test: true location · error ${fmt(m.errorM, 2)} m`, w - 10, gy + 34, w, { color: C.truth, bold: true, size: 12, align: "right", plate: true }); }
    targetMarker(g, tp[0], tp[1]);
    const sameSide = (labelLeft ? -1 : 1) === barSide;
    label(g, depthTxt, labelLeft ? tp[0] - 26 : tp[0] + 26, tp[1] - (sameSide ? 22 : 4), w, { size: 14, bold: true, align: labelLeft ? "right" : "left", plate: true });
    if (m.depthWeak) label(g, "Depth is much less certain than the horizontal position", 8, h - 28, w, { size: 12, color: C.amber, bold: true });
    if (m.uncertaintyMissing) label(g, "uncertainty unavailable", 8, h - 28, w, { size: 12, color: C.amber, bold: true });
    cv.dataset.targetPx = `${Math.round(tp[0] * (cv.width / w))},${Math.round(tp[1] * (cv.height / h))}`;
    cv.dataset.depthM = fmt(-m.target[2], 2);
  } else if (m.rejected) {
    const [rx, ry] = p.toPx(m.rejected[0], m.rejected[2]); ring(g, rx, ry, C.rejected, true, 14);
    label(g, "rejected: not knock-like", rx + 20, ry, w, { color: C.rejected, bold: true });
    cv.dataset.targetPx = ""; cv.dataset.depthM = "";
  } else {
    label(g, "No target", w / 2, (gy + h) / 2, w, { size: 22, bold: true, color: C.rejected, align: "center" });
    cv.dataset.targetPx = ""; cv.dataset.depthM = "";
  }
  cv.dataset.drawn = "1";
}

