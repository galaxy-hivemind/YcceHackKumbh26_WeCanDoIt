// ITERATION_007: pure helpers for the Part B screen (unit-tested; no DOM here).
import type { FieldDef, Source, StructElement } from "./api";

type P2 = [number, number];

/** Convex hull (Andrew's monotone chain) of 2-D points; collinear points are dropped. */
export function hull2d(pts: P2[]): P2[] {
  const p = [...pts].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (p.length < 3) return p;
  const cross = (o: P2, a: P2, b: P2) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lo: P2[] = [], up: P2[] = [];
  for (const q of p) { while (lo.length >= 2 && cross(lo[lo.length - 2], lo[lo.length - 1], q) <= 0) lo.pop(); lo.push(q); }
  for (const q of [...p].reverse()) { while (up.length >= 2 && cross(up[up.length - 2], up[up.length - 1], q) <= 0) up.pop(); up.push(q); }
  return [...lo.slice(0, -1), ...up.slice(0, -1)];
}

/** Outline of each element in the east-up plane (x, z): what a person sees looking north. */
export function sideOutlines(els: StructElement[]): { id: string; kind: string; material: string; poly: P2[] }[] {
  return els.map((e) => ({ id: e.id, kind: e.kind, material: e.material, poly: hull2d(e.vertices.map((v): P2 => [v[0], v[2]])) }));
}

export const SOURCE_LABEL: Record<Source, string> = { ai: "AI", manual: "manual", edited: "edited" };
export const sourceLabel = (s: Source): string => SOURCE_LABEL[s] ?? "unknown";

/** Plain band for a 0..1 confidence (shown next to the number so the number is never the only cue). */
export function confidenceBand(c: number): "low" | "medium" | "high" {
  return c < 0.4 ? "low" : c < 0.75 ? "medium" : "high";
}

export type EditPayload = { ok: true; payload: Record<string, unknown> } | { ok: false; error: string };

/** Turn what the person typed into a request. An empty entry clears the field; a non-number is refused here
 *  (JSON would turn NaN into null, which would silently clear the value). */
export function fieldEditPayload(def: FieldDef, raw: string, confidence: number | null): EditPayload {
  const base: Record<string, unknown> = { field: def.key, source: "manual" };
  if (confidence !== null) {
    if (!Number.isFinite(confidence) || confidence < 0 || confidence > 1) return { ok: false, error: "confidence must be between 0 and 1" };
    base.confidence = confidence;
  }
  const t = raw.trim();
  if (t === "") return { ok: true, payload: { ...base, value: null } };
  if (def.kind === "enum") return { ok: true, payload: { ...base, value: t } };
  if (def.kind === "bool") {
    if (t !== "yes" && t !== "no") return { ok: false, error: "choose yes or no" };
    return { ok: true, payload: { ...base, value: t === "yes" } };
  }
  if (!/^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$/.test(t)) return { ok: false, error: `${def.label} must be a number` };
  const v = Number(t);
  if (!Number.isFinite(v)) return { ok: false, error: `${def.label} must be a number` };
  return { ok: true, payload: { ...base, value: v, unit: def.unit } };
}

export const MATERIAL_FILL: Record<string, string> = {
  concrete: "#8a94a0", reinforced_concrete: "#6f8aa8", masonry: "#b0795a", steel: "#7ea08a", timber: "#b99a5c", mixed: "#9a8fb0",
};
