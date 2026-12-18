// ITERATION_004: Canvas 2D drawing of the top-down map and the depth cross-section. Local drawing only, no assets.
import { fmt } from "./geometry";
import { ellipsePoints, fitBounds, makeProjector, makeProjectorStretch, niceStep } from "./layout";
import type { Ellipse2, MapModel, Projector } from "./layout";

const C = {
  bg: "#0e141b", grid: "#222c38", gridText: "#8fa0b3", text: "#e6edf3", halo: "#0e141b",
  target: "#ff4d6d", truth: "#4cc9f0", amber: "#f4a261", rejected: "#9aa7b5", ground: "#2a2018", groundLine: "#d9c9a8", sky: "#101821",
};
type G = CanvasRenderingContext2D;

function prep(cv: HTMLCanvasElement): { g: G; w: number; h: number } {
  const dpr = window.devicePixelRatio || 1, w = Math.max(cv.clientWidth, 60), h = Math.max(cv.clientHeight, 60);
  cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
  const g = cv.getContext("2d")!;
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  return { g, w, h };
}

function label(g: G, text: string, x: number, y: number, w: number, o: { size?: number; bold?: boolean; color?: string; align?: "left" | "right" | "center"; plate?: boolean } = {}) {
  g.font = `${o.bold ? "600 " : ""}${o.size ?? 12}px system-ui, sans-serif`;
  const tw = g.measureText(text).width;
  let px = o.align === "right" ? x - tw : o.align === "center" ? x - tw / 2 : x;
  px = Math.min(Math.max(px, 4), w - tw - 4);
  g.textBaseline = "middle";
  if (o.plate) { g.fillStyle = "rgba(14,20,27,0.88)"; g.fillRect(px - 4, y - (o.size ?? 12) / 2 - 3, tw + 8, (o.size ?? 12) + 6); }
  g.lineWidth = 3; g.strokeStyle = C.halo; g.strokeText(text, px, y);
  g.fillStyle = o.color ?? C.text; g.fillText(text, px, y);
}

function textW(g: G, text: string, size: number, bold = false): number {
  g.font = `${bold ? "600 " : ""}${size}px system-ui, sans-serif`;
  return g.measureText(text).width;
}

const sensorColour = (t: number | null) => {
  if (t === null) return "#6ea8fe";
  const k = Math.min(1, Math.max(0, t)); // earliest = bright gold, latest = muted blue
  const mix = (a: number, b: number) => Math.round(a + (b - a) * k);
  return `rgb(${mix(255, 91)},${mix(209, 125)},${mix(102, 177)})`;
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
  g.fillStyle = C.bg; g.fillRect(0, 0, w, h);
  const pts: [number, number][] = m.sensors.map((s) => [s.p[0], s.p[1]]);
  for (const q of [m.target, m.rejected, m.truth]) if (q) pts.push([q[0], q[1]]);
  if (m.target && m.ellipsePlan) { const r = Math.max(m.ellipsePlan.a, m.ellipsePlan.b); pts.push([m.target[0] - r, m.target[1] - r], [m.target[0] + r, m.target[1] + r]); }
  const b = fitBounds(pts), p = makeProjector(b, w, h, { l: 38, r: 14, t: 30, b: 36 });
  const step = niceStep(Math.max(b.x1 - b.x0, b.y1 - b.y0));

  g.font = "11px system-ui, sans-serif"; g.lineWidth = 1;
  for (let k = Math.ceil((b.x0 - m.ref[0]) / step); m.ref[0] + k * step <= b.x1; k++) {
    const [x] = p.toPx(m.ref[0] + k * step, 0);
    g.strokeStyle = k === 0 ? "#3b4a5c" : C.grid; g.beginPath(); g.moveTo(x, 26); g.lineTo(x, h - 30); g.stroke();
    label(g, `${fmt(k * step, step < 1 ? 1 : 0)}`, x, h - 20, w, { size: 11, color: C.gridText, align: "center" });
  }
  for (let k = Math.ceil((b.y0 - m.ref[1]) / step); m.ref[1] + k * step <= b.y1; k++) {
    const [, y] = p.toPx(0, m.ref[1] + k * step);
    g.strokeStyle = k === 0 ? "#3b4a5c" : C.grid; g.beginPath(); g.moveTo(34, y); g.lineTo(w - 10, y); g.stroke();
    label(g, `${fmt(k * step, step < 1 ? 1 : 0)}`, 32, y, w, { size: 11, color: C.gridText, align: "right" });
  }
  label(g, "TOP-DOWN MAP: looking straight down at the ground", 8, 12, w, { size: 12, bold: true });
  label(g, `east (m from ${m.refId}) →`, w - 10, h - 8, w, { size: 11, color: C.gridText, align: "right" });
  label(g, "north ↑", w - 10, 27, w, { size: 12, bold: true, align: "right" });

  const tp = m.target ? p.toPx(m.target[0], m.target[1]) : null;
  if (m.target && tp) {
    g.setLineDash([2, 4]); g.strokeStyle = "rgba(255,255,255,0.18)"; g.lineWidth = 1;
    for (const s of m.sensors) { const [sx, sy] = p.toPx(s.p[0], s.p[1]); g.beginPath(); g.moveTo(sx, sy); g.lineTo(tp[0], tp[1]); g.stroke(); }
    g.setLineDash([5, 4]); g.strokeStyle = "rgba(255,255,255,0.28)";
    for (const r of [step, 2 * step]) { g.beginPath(); g.arc(tp[0], tp[1], r * p.scale, 0, Math.PI * 2); g.stroke(); }
    g.setLineDash([]);
    if (m.ellipsePlan) {
      ellipsePath(g, p, m.target[0], m.target[1], m.ellipsePlan);
      g.fillStyle = "rgba(244,162,97,0.28)"; g.fill(); g.strokeStyle = C.amber; g.lineWidth = 2; g.stroke();
    }
  }
  for (const s of m.sensors) {
    const [sx, sy] = p.toPx(s.p[0], s.p[1]);
    square(g, sx, sy, sensorColour(s.t));
    label(g, s.delayMs === null ? s.id : `${s.id} +${fmt(s.delayMs, 2)} ms`, sx + 11, sy - 11, w, { size: 11 });
  }
  if (m.truth && tp) {
    const [qx, qy] = p.toPx(m.truth[0], m.truth[1]);
    g.setLineDash([4, 3]); g.strokeStyle = C.truth; g.lineWidth = 1.5; g.beginPath(); g.moveTo(qx, qy); g.lineTo(tp[0], tp[1]); g.stroke(); g.setLineDash([]);
    ring(g, qx, qy, C.truth, false, 11);
    label(g, `test: true location · error ${fmt(m.errorM, 2)} m`, qx, qy + 34, w, { color: C.truth, bold: true, plate: true, align: "center" });
  }
  if (m.target && tp) {
    targetMarker(g, tp[0], tp[1]);
    const coords = `east ${fmt(m.target[0] - m.ref[0], 1)} m · north ${fmt(m.target[1] - m.ref[1], 1)} m`;
    const lw = Math.max(textW(g, "Survivor candidate", 14, true), textW(g, coords, 12));
    const right = tp[0] + 24 + lw < w - 8; // flip to the left of the marker when there is no room, never on top of it
    const lx = right ? tp[0] + 24 : tp[0] - 24, al = right ? "left" : "right";
    label(g, "Survivor candidate", lx, tp[1] - 24, w, { size: 14, bold: true, plate: true, align: al });
    label(g, coords, lx, tp[1] - 6, w, { size: 12, plate: true, align: al });
    if (m.horizHalf !== null) label(g, `90% region: ±${fmt(m.horizHalf, 1)} m sideways${m.horizHalf * p.scale < 12 ? " (too small to see here)" : ""}`, lx, tp[1] + 12, w, { size: 11, color: C.amber, plate: true, align: al });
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
  for (let d = step; -d >= b.y0; d += step) {
    const [, y] = p.toPx(0, -d);
    g.beginPath(); g.moveTo(46, y); g.lineTo(w - 8, y); g.stroke();
    label(g, `${fmt(d, step < 1 ? 1 : 0)} m`, 44, y, w, { size: 12, color: C.gridText, align: "right" });
  }
  g.strokeStyle = C.groundLine; g.lineWidth = 3; g.beginPath(); g.moveTo(46, gy); g.lineTo(w - 8, gy); g.stroke();
  label(g, "ground surface (0 m)", w - 10, gy + 14, w, { size: 11, color: C.groundLine, align: "right" });
  label(g, "SIDE VIEW: looking north, east →, depth ↓", 8, 12, w, { size: 12, bold: true });
  label(g, "depth", 44, 26, w, { size: 11, color: C.gridText, align: "right" });
  const ex2 = p.scaleY / p.scale;
  if (ex2 > 1.15) label(g, `depth drawn ×${fmt(ex2, 1)} larger than distance (not to scale)`, 8, h - 10, w, { size: 11, color: C.gridText });

  for (const s of m.sensors) { const [sx, sy] = p.toPx(s.p[0], s.p[2]); square(g, sx, sy - 7, sensorColour(s.t)); }
  label(g, "squares = sensors (at their installed heights)", 54, gy - 22, w, { size: 11, color: C.gridText });

  const tp = m.target ? p.toPx(m.target[0], m.target[2]) : null;
  if (m.target && tp) {
    if (m.ellipseSide) {
      g.save(); g.clip(new Path2D(`M0 ${gy} H${w} V${h} H0 Z`)); // never draw uncertainty above the ground
      ellipsePath(g, p, m.target[0], m.target[2], m.ellipseSide); g.fillStyle = "rgba(244,162,97,0.28)"; g.fill(); g.strokeStyle = C.amber; g.lineWidth = 2; g.stroke(); g.restore();
    }
    g.setLineDash([6, 4]); g.strokeStyle = "#fff"; g.lineWidth = 1.5; g.beginPath(); g.moveTo(tp[0], tp[1]); g.lineTo(tp[0], gy - 2); g.stroke(); g.setLineDash([]);
    g.fillStyle = "#fff"; g.beginPath(); g.moveTo(tp[0], gy - 2); g.lineTo(tp[0] - 7, gy - 14); g.lineTo(tp[0] + 7, gy - 14); g.closePath(); g.fill();
    label(g, "dig here ↑", tp[0] - 12, gy + 14, w, { size: 12, bold: true, align: "right" });
    const depthTxt = `estimated depth ${fmt(-m.target[2], 1)} m`, dw = textW(g, depthTxt, 14, true);
    const labelLeft = tp[0] - 26 - dw > 6; // else the label goes to the right of the marker
    let barSide = 1; // +1 = bar on the right of the marker, -1 = on the left
    if (m.depthHalf !== null) {
      const bt = `depth ±${fmt(m.depthHalf, 1)} m`, bw = textW(g, bt, 11, true);
      if (tp[0] + 42 + bw > w - 8) barSide = -1;
      const top = Math.min(p.toPx(0, m.target[2] + m.depthHalf)[1], tp[1]), bot = p.toPx(0, m.target[2] - m.depthHalf)[1], cl = Math.max(top, gy + 2), bx = tp[0] + barSide * 30;
      g.strokeStyle = C.amber; g.lineWidth = 4; g.beginPath(); g.moveTo(bx, cl); g.lineTo(bx, bot); g.stroke();
      g.lineWidth = 2; g.beginPath(); g.moveTo(bx - 6, cl); g.lineTo(bx + 6, cl); g.moveTo(bx - 6, bot); g.lineTo(bx + 6, bot); g.stroke();
      label(g, bt, bx + barSide * 12, (cl + bot) / 2, w, { size: 11, color: C.amber, bold: true, align: barSide > 0 ? "left" : "right" });
    }
    if (m.truth) { const [qx, qy] = p.toPx(m.truth[0], m.truth[2]); ring(g, qx, qy, C.truth, false, 11); label(g, "test: true location", qx - 16, qy + 22, w, { color: C.truth, bold: true, size: 11, align: "right" }); }
    targetMarker(g, tp[0], tp[1]);
    const sameSide = (labelLeft ? -1 : 1) === barSide;
    label(g, depthTxt, labelLeft ? tp[0] - 26 : tp[0] + 26, tp[1] - (sameSide ? 22 : 4), w, { size: 14, bold: true, align: labelLeft ? "right" : "left", plate: true });
    if (m.depthWeak) label(g, "Depth is much less certain than the horizontal position", w / 2, h - 12, w, { size: 12, color: C.amber, bold: true, align: "center" });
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

