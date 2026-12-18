// ITERATION_004: pure, unit-tested layout and wording helpers for the judge-readable map, side view and answer banner.
// Domain frame: x = east, y = north, z = up (surface z = 0, sources z < 0). Display only: nothing here changes an estimate.
import type { Result, Sensor } from "./api";
import { dist, fmt } from "./geometry";
import type { V3 } from "./geometry";

export type Verdict = "CANDIDATE" | "NO_CANDIDATE" | "INSUFFICIENT_DATA" | "INVALID_INPUT";
export interface Ellipse2 { a: number; b: number; angle: number } // semi-axes (m); angle of `a` from the first axis (rad)

/** Covariance-like matrix of the 90% region: the ellipsoid is { x : x' C^-1 x <= 1 }. */
export function regionCov(semi: V3, dirs: V3[]): number[][] {
  const C = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
  for (let k = 0; k < 3; k++) for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) C[i][j] += semi[k] ** 2 * dirs[k][i] * dirs[k][j];
  return C;
}

/** Shadow of the ellipsoid on the plane spanned by axes i and j (0 = east, 1 = north, 2 = up). */
export function ellipse2(C: number[][], i: number, j: number): Ellipse2 {
  const a = C[i][i], b = C[i][j], d = C[j][j];
  const tr = a + d, det = a * d - b * b, disc = Math.sqrt(Math.max(0, (tr * tr) / 4 - det));
  return { a: Math.sqrt(tr / 2 + disc), b: Math.sqrt(Math.max(0, tr / 2 - disc)), angle: 0.5 * Math.atan2(2 * b, a - d) };
}

/** A "nice" grid step (1, 2, 5 x 10^n) that gives roughly `target` divisions of `range`. */
export function niceStep(range: number, target = 5): number {
  if (!Number.isFinite(range) || range <= 0) return 1;
  const raw = range / target, mag = 10 ** Math.floor(Math.log10(raw)), n = raw / mag;
  return (n < 1.5 ? 1 : n < 3.5 ? 2 : n < 7.5 ? 5 : 10) * mag;
}

export interface Bounds { x0: number; x1: number; y0: number; y1: number }
/** Bounding box of points, padded, and never smaller than `minSpan` in either direction. */
export function fitBounds(pts: [number, number][], pad = 0.18, minSpan = 6): Bounds {
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const [x, y] of pts) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
  if (!Number.isFinite(x0)) { x0 = -minSpan / 2; x1 = minSpan / 2; y0 = -minSpan / 2; y1 = minSpan / 2; }
  const grow = (lo: number, hi: number): [number, number] => {
    const span = Math.max(hi - lo, minSpan), c = (lo + hi) / 2, h = (span * (1 + 2 * pad)) / 2;
    return [c - h, c + h];
  };
  const [ax, bx] = grow(x0, x1), [ay, by] = grow(y0, y1);
  return { x0: ax, x1: bx, y0: ay, y1: by };
}

export interface Projector { toPx: (x: number, y: number) => [number, number]; scale: number; scaleY: number }
/** Equal-aspect projection (same pixels per metre on both axes); +y (north / up) points up the screen. */
export function makeProjector(b: Bounds, w: number, h: number, margin: { l: number; r: number; t: number; b: number }): Projector {
  const aw = Math.max(w - margin.l - margin.r, 10), ah = Math.max(h - margin.t - margin.b, 10);
  const scale = Math.min(aw / (b.x1 - b.x0), ah / (b.y1 - b.y0));
  const cx = margin.l + aw / 2, cy = margin.t + ah / 2, mx = (b.x0 + b.x1) / 2, my = (b.y0 + b.y1) / 2;
  return { scale, scaleY: scale, toPx: (x, y) => [cx + (x - mx) * scale, cy - (y - my) * scale] };
}

/** Like makeProjector but the vertical scale may differ from the horizontal one (by at most `maxStretch`), so a shallow
 *  side view stays readable. `scaleY / scale` is the vertical exaggeration; the drawing must say so when it is not 1. */
export function makeProjectorStretch(b: Bounds, w: number, h: number, margin: { l: number; r: number; t: number; b: number }, maxStretch = 3): Projector {
  const aw = Math.max(w - margin.l - margin.r, 10), ah = Math.max(h - margin.t - margin.b, 10);
  let sx = aw / (b.x1 - b.x0), sy = ah / (b.y1 - b.y0);
  sy = Math.min(sy, sx * maxStretch); sx = Math.min(sx, sy * maxStretch);
  const cx = margin.l + aw / 2, cy = margin.t + ah / 2, mx = (b.x0 + b.x1) / 2, my = (b.y0 + b.y1) / 2;
  return { scale: sx, scaleY: sy, toPx: (x, y) => [cx + (x - mx) * sx, cy - (y - my) * sy] };
}

/** Points on an ellipse (centre, semi-axes, rotation of `a` from the first axis), for drawing under any projection. */
export function ellipsePoints(cx: number, cy: number, e: Ellipse2, n = 72): [number, number][] {
  const c = Math.cos(e.angle), s = Math.sin(e.angle), out: [number, number][] = [];
  for (let i = 0; i < n; i++) {
    const t = (2 * Math.PI * i) / n, u = e.a * Math.cos(t), v = e.b * Math.sin(t);
    out.push([cx + u * c - v * s, cy + u * s + v * c]);
  }
  return out;
}

export interface SensorView { id: string; p: V3; delayMs: number | null; t: number | null }
export interface MapModel {
  ref: V3; refId: string; sensors: SensorView[];
  target: V3 | null; rejected: V3 | null; truth: V3 | null; errorM: number | null;
  ellipsePlan: Ellipse2 | null; ellipseSide: Ellipse2 | null;
  depthHalf: number | null; horizHalf: number | null; depthWeak: boolean;
  uncertaintyMissing: boolean; // a candidate arrived without a 90% region: say so, never hide it
}

/** Depth is "much less certain" when its half-extent is above 1 m or above 3x the horizontal half-extent. */
export const HORIZ_FLOOR_M = 0.05; // a (near) zero horizontal extent must not make every depth look "weak" or hide the rule
export function isDepthWeak(depthHalf: number | null, horizHalf: number | null): boolean {
  if (depthHalf === null || horizHalf === null) return false; // unknown: reported separately as "uncertainty unavailable"
  if (!Number.isFinite(depthHalf) || !Number.isFinite(horizHalf)) return true; // fail safe: warn rather than stay silent
  return depthHalf > 1 || depthHalf > 3 * Math.max(horizHalf, HORIZ_FLOOR_M);
}

/** Modelled arrival delay (ms) at each sensor for a source at `src` and wave speed `v`; t = 0 earliest, 1 latest. */
export function modelledArrivals(sensors: Sensor[], src: V3, v: number): { delayMs: number; t: number }[] {
  if (!sensors.length) return [];
  const tt = sensors.map((s) => dist(s.position_m, src) / v);
  const lo = Math.min(...tt), hi = Math.max(...tt);
  return tt.map((x) => ({ delayMs: (x - lo) * 1e3, t: hi > lo ? (x - lo) / (hi - lo) : 0 }));
}

export function buildModel(sensors: Sensor[], loc: Result | null, verdict: Verdict, truth: V3 | null): MapModel {
  const ref: V3 = sensors.length ? sensors[0].position_m : [0, 0, 0];
  const cand = verdict === "CANDIDATE" && loc?.estimate_m ? loc.estimate_m : null;
  const rejected = verdict === "NO_CANDIDATE" && loc?.estimate_m ? loc.estimate_m : null;
  const anchor = cand ?? rejected;
  const v = loc?.velocity_m_s; // no silent default: without a usable fitted speed no arrival times are shown
  const arr = anchor && typeof v === "number" && Number.isFinite(v) && v > 0 ? modelledArrivals(sensors, anchor, v) : null;
  const m: MapModel = {
    ref, refId: sensors[0]?.id ?? "S1",
    sensors: sensors.map((s, i) => ({ id: s.id, p: s.position_m, delayMs: arr ? arr[i].delayMs : null, t: arr ? arr[i].t : null })),
    target: cand, rejected, truth: cand ? truth : null, errorM: cand && truth ? dist(cand, truth) : null,
    ellipsePlan: null, ellipseSide: null, depthHalf: null, horizHalf: null, depthWeak: false, uncertaintyMissing: !!cand && !loc?.credible_region,
  };
  const reg = cand ? loc?.credible_region : null;
  if (reg) {
    const C = regionCov(reg.semi_axes_m, reg.axes_directions);
    m.ellipsePlan = ellipse2(C, 0, 1);
    m.ellipseSide = ellipse2(C, 0, 2);
    m.depthHalf = Math.sqrt(C[2][2]);
    m.horizHalf = m.ellipsePlan.a;
    m.depthWeak = isDepthWeak(m.depthHalf, m.horizHalf);
  }
  return m;
}

export const verdictOfStatus = (s: Result["status"]): Verdict =>
  s === "DETECTED" ? "CANDIDATE" : s === "NO_DETECTION" ? "NO_CANDIDATE" : s;

export interface Banner { kind: "candidate" | "none" | "cannot"; text: string; depthNote: string | null; caveat: string | null }
export const VALIDATED_DEPTH_M: [number, number] = [2, 8];
const dir = (v: number, pos: string, neg: string) => `${fmt(Math.abs(v), 1)} m ${v >= 0 ? pos : neg}`;

/** Plain-language answer. Always "candidate ... for rescuer verification"; never claims a confirmed finding.
 *  `classic` = the legacy localize-only path, which runs no decoy or clutter test. */
export function bannerFor(verdict: Verdict, headline: string, m: MapModel, classic = false): Banner {
  if (verdict === "CANDIDATE" && m.target) {
    const e = m.target[0] - m.ref[0], n = m.target[1] - m.ref[1], d = -m.target[2];
    const depthNote = m.depthWeak && m.depthHalf !== null && m.horizHalf !== null
      ? `Depth is much less certain than horizontal position (about ±${fmt(m.depthHalf, 1)} m in depth, ±${fmt(m.horizHalf, 1)} m sideways).`
      : null;
    const cav: string[] = [];
    if (m.uncertaintyMissing) cav.push("Uncertainty is unavailable for this result.");
    if (d < VALIDATED_DEPTH_M[0] || d > VALIDATED_DEPTH_M[1]) cav.push(`Depth is outside the ${VALIDATED_DEPTH_M[0]}-${VALIDATED_DEPTH_M[1]} m range this prototype was evaluated on.`);
    if (classic) cav.push("Classic mode: no decoy or clutter test was run.");
    const where = d >= 0 ? `about ${fmt(d, 1)} m below ground` : `at an unexpected height of ${fmt(-d, 1)} m above ground (check the input)`;
    return {
      kind: "candidate", depthNote, caveat: cav.length ? cav.join(" ") : null,
      text: `Survivor candidate, for rescuer verification: ${where}, ${dir(e, "east", "west")} and ${dir(n, "north", "south")} of sensor ${m.refId}.`,
    };
  }
  if (verdict === "NO_CANDIDATE") {
    const rej = m.rejected ? ` A coherent source about ${dir(m.rejected[0] - m.ref[0], "east", "west")} and ${dir(m.rejected[1] - m.ref[1], "north", "south")} of sensor ${m.refId} was rejected as not knock-like.` : "";
    return { kind: "none", depthNote: null, caveat: classic ? "Classic mode: no decoy or clutter test was run." : null, text: `No survivor candidate found. This does not prove nobody is there.${rej}` };
  }
  return { kind: "cannot", depthNote: null, caveat: null, text: `Cannot decide: ${headline}` };
}

/** Text equivalent of the drawings for screen readers and tests. */
export function summaryText(b: Banner, m: MapModel): string {
  const s = m.sensors.map((x) => `${x.id} at east ${fmt(x.p[0] - m.ref[0], 1)} m, north ${fmt(x.p[1] - m.ref[1], 1)} m${x.delayMs === null ? "" : `, modelled arrival +${fmt(x.delayMs, 2)} ms (computed from the estimate, not measured)`}`).join("; ");
  const truth = m.truth && m.errorM !== null ? ` Test overlay: the true source is ${fmt(m.errorM, 2)} m from the estimate.` : "";
  return `${b.text}${b.depthNote ? " " + b.depthNote : ""}${b.caveat ? " " + b.caveat : ""} Sensors: ${s}.${truth}`;
}
