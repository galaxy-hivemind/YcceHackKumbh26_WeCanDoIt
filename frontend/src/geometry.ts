// Pure helpers (unit-tested). Domain frame: +Z up, surface z=0, sources z<0.
// Three.js frame: +Y up. Mapping: (x, y, z) -> (x, z, -y). Right-handed in both.
export type V3 = [number, number, number];

export const toThree = (p: V3): V3 => [p[0], p[2], -p[1]];

/** Euclidean distance (m). */
export const dist = (a: V3, b: V3): number => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

/** Colour ramp for cloud weights, w in [0,1] -> [r,g,b] in [0,1] (dim -> bright yellow). */
export function weightColour(w: number): V3 {
  const t = Math.min(1, Math.max(0, w));
  return [0.35 + 0.65 * t, 0.3 + 0.6 * t, 0.1 + 0.1 * t];
}

/** Axis directions (domain frame rows) -> three.js frame. */
export const dirToThree = (d: V3): V3 => toThree(d);

export function fmt(v: number | null | undefined, digits = 2): string {
  return v === null || v === undefined || !Number.isFinite(v) ? "—" : v.toFixed(digits);
}
