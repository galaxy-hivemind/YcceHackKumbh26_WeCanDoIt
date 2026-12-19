// ITERATION_007: pure helpers for the Part B screen (unit-tested; no DOM here).
import { badgesFor, caveatFor, regimeText, riskText, ROUTE_COLOURS, timeText, type Badge } from "./tradeoff";
import type { Analysis, FieldDef, RankedElement, Routes, Shore, Source, Status, StructElement, WhatIf } from "./api";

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

// ---- ITERATION_008 helpers ---------------------------------------------------------------------------------------
export const STATUS_COLOUR: Record<Status, string> = { red: "#ff4d6d", amber: "#e3b341", green: "#3fb950" };
/** Wording is part of the safety message: the colour is never the only cue, and "safe" is never used. */
export const STATUS_LABEL: Record<Status, string> = { red: "KEYSTONE: avoid", amber: "WATCH", green: "lower risk" };
export const statusLabel = (s: Status): string => STATUS_LABEL[s] ?? "unknown";
export const pct = (p: number): string => `${Math.round(Math.min(Math.max(p, 0), 1) * 100)}%`;

/** Text for a ranking row: rank, id, status word, keystone share and the three numbers that drove the score. */
export function rankingRow(e: RankedElement) {
  return {
    rank: e.rank, id: e.id, status: statusLabel(e.status), share: pct(e.p_keystone),
    dropped: e.fallen.length ? `${e.fallen.length} element(s), ${Math.round(e.fallen_mass_kg)} kg` : "none",
    movement: e.fallen.length === 0 ? "-" : e.movement_potential_m === null ? "not bounded (treated as 5 cm or more)" : `${e.movement_potential_m.toFixed(2)} m`,
    reserve: pct(e.margin_ratio),
  };
}

export { ROUTE_COLOURS };

export function shoreSummary(s: { before: { fos: number; governing: string; range: { low: number; high: number }; max_deflection_m: number }; after: { fos: number; governing: string; range: { low: number; high: number }; max_deflection_m: number }; props: unknown[]; target: number; reached_target: boolean }): string {
  const f = (x: { fos: number; governing: string; range: { low: number; high: number }; max_deflection_m: number }) =>
    `FoS ${x.fos.toFixed(2)} (governing: ${x.governing}; beam-strength sensitivity only, +-20%: ${x.range.low.toFixed(1)} to ${x.range.high.toFixed(1)}; deflection ${(x.max_deflection_m * 1000).toFixed(1)} mm)`;
  return `Before: ${f(s.before)}. After ${s.props.length} prop line(s): ${f(s.after)}. Target ${s.target}: ${s.reached_target ? "reached on this model" : "NOT reached"}.`;
}

export function routeSummary(r: { rank: number; length_m: number; max_exposure: number; min_width_m: number; retreat_ok: boolean; reason: string }): string {
  return `#${r.rank}: ${r.length_m.toFixed(1)} m, narrowest ${r.min_width_m.toFixed(2)} m, ${r.retreat_ok ? "can back out" : "cannot back out with a casualty"}. ${r.reason}`;
}

export function whatIfSummary(w: WhatIf): string {
  const head = `Removing ${w.removed} at friction ${w.mu.toFixed(2)}:`;
  if (w.already_fallen_at_this_friction.length) return `${head} the intact scene already loses ${w.already_fallen_at_this_friction.join(", ")} at this friction, so this result is not reliable.`;
  if (!w.fallen.length) return `${head} nothing loses support; load reserve stays at ${pct(w.margin_ratio)} of before.`;
  const mv = w.movement_potential_m === null ? "movement not bounded (treated as 5 cm or more)" : `free drop up to ${w.movement_potential_m.toFixed(2)} m`;
  return `${head} ${w.fallen.length} element(s) lose support (${w.fallen.join(", ")}; ${Math.round(w.fallen_mass_kg)} kg); ${mv}.${w.keystone ? " Screening result: keystone." : ""}`;
}

// ---- ITERATION_013: Commander screen text. Every result carries its own evidence (confidence) beside it. -----------
export interface CmdRemovalRow { rank: number; id: string; status: Status; label: string; evidence: string }
/** Removal ranking for the commander: best (lowest-risk) first. Colour is always paired with a text label. */
export function removalRows(a: Analysis, n = 5): CmdRemovalRow[] {
  const stable = new Map<string, number>();
  for (const [i, v] of Object.entries(a.sensitivity.top3_share)) { const e = a.elements[Number(i)]; if (e) stable.set(e.id, v); }
  return a.ranking.slice(0, n).map((e) => ({
    rank: e.rank, id: e.id, status: e.status, label: statusLabel(e.status),
    evidence: `keystone in ${pct(e.p_keystone)} of ${a.settings.runs} runs`
      + (stable.has(e.id) ? `; stays in the top three in ${pct(stable.get(e.id) as number)} of other assumptions` : "")
      + (e.low_confidence_inputs.length ? "; uses low-confidence AI inputs" : ""),
  }));
}

export interface CmdRouteRow { rank: number; text: string; evidence: string; colour: string; risk: string; time: string; regime: string; badges: Badge[]; caveat: string }
export function routeRows(r: Routes, n = 3): CmdRouteRow[] {
  return r.routes.slice(0, n).map((x) => ({
    rank: x.rank, colour: ROUTE_COLOURS[(x.rank - 1) % ROUTE_COLOURS.length],
    text: `Route ${x.rank}: ${x.length_m.toFixed(1)} m, narrowest ${x.min_width_m.toFixed(2)} m, ${x.retreat_ok ? "can back out" : "cannot back out with a casualty"}`,
    evidence: `worst keystone exposure ${pct(x.max_exposure)} of runs; clearance and margin are assumed, not from a protocol`,
    risk: riskText(x, r.routes.length), time: timeText(x, r.routes.length), regime: regimeText(x), badges: badgesFor(x, r.routes.length), caveat: caveatFor(x),
  }));
}

export function victimText(v: number[] | null): string {
  return v ? `Victim position (given by the scene, not measured): east ${v[0].toFixed(1)} m, north ${v[1].toFixed(1)} m, height ${v[2].toFixed(1)} m.` : "No victim position in this scene.";
}

export function shoreLine(s: Shore): string {
  const b = s.before, a = s.after;
  return `${s.element_id}: FoS ${b.fos.toFixed(1)} (${b.governing}) before, ${a.fos.toFixed(1)} after ${s.props.length} prop line(s); target ${s.target} ${s.reached_target ? "reached for the beam only" : "NOT reached"}; beam-strength sensitivity ${a.range.low.toFixed(1)} to ${a.range.high.toFixed(1)}.`;
}

export type Stage = "idle" | "scene" | "preliminary" | "refining" | "refined" | "failed";
export function stageBadge(stage: Stage, runs: number): string {
  switch (stage) {
    case "idle": return "NOT RUN";
    case "scene": return "SCENE ONLY";
    case "preliminary": return `PRELIMINARY (${runs} runs) - refining`;
    case "refining": return "REFINING";
    case "refined": return `REFINED (${runs} runs)`;
    default: return "FAILED";
  }
}
