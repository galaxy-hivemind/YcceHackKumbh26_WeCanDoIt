import type { V3 } from "./geometry";

export interface Sensor { id: string; position_m: V3; type: string }
export interface RecordingSummary {
  recording_id: string; fs_hz: number; n_samples: number; duration_s: number; sensors: Sensor[];
  ground_truth: { source_m: V3 | null } | null; input_hash: string; notice: string;
}
export interface PairDelay { i: number; j: number; tau_s: number; psr: number; sigma_s: number; used: boolean; reason: string }
export interface Result {
  result_id: string; status: "DETECTED" | "NO_DETECTION" | "INSUFFICIENT_DATA" | "INVALID_INPUT"; reasons: string[];
  estimate_m: V3 | null; covariance_m2: number[][] | null;
  credible_region: { level: number; semi_axes_m: V3; axes_directions: V3[] } | null;
  detection_confidence: number | null; velocity_m_s: number | null; normalized_residual: number | null;
  pair_delays: PairDelay[]; qc: { channel: number; rms: number; flags: string[]; band_psd_ratio_db: number | null; usable: boolean }[];
  warnings: string[]; cloud: { points_m: V3[]; weights: number[]; mass_covered: number; peak_m: V3 } | null;
  ground_truth_m: V3 | null; error_m: number | null; runtime_s: number; input_hash: string; notice: string;
}
export interface TestRow { name: string; decisive: boolean; passed: boolean; detail: string }
export interface AnalyzeResult {
  result_id: string; verdict: "CANDIDATE" | "NO_CANDIDATE" | "INSUFFICIENT_DATA" | "INVALID_INPUT"; headline: string;
  localization: Result; tests: TestRow[]; events: { t_s: number; strength: number }[];
  timeline: { t_s: number[]; energy: number[] } | null; suppressed_lines_hz: number[];
  detector: { score: number; threshold: number; mode: string; top_contributions: { feature: string; value: number }[]; note: string } | null;
  notice: string;
}
export interface Channel { t_s: number[]; min: number[]; max: number[]; freq_hz: number[]; magnitude: number[] }

export class ApiError extends Error { constructor(public code: string, message: string) { super(message); } }

async function parse<T>(r: Response): Promise<T> {
  const body = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = body.detail ?? body;
    throw new ApiError(d.code ?? `HTTP_${r.status}`, d.message ?? `request failed (${r.status})`);
  }
  return body as T;
}
const post = <T>(url: string, json: unknown) =>
  fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(json) }).then((r) => parse<T>(r));

export const synth = (p: Record<string, unknown>) => post<RecordingSummary>("/api/synth", p);
export const localize = (p: Record<string, unknown>) => post<Result>("/api/localize", p);
export const analyze = (p: Record<string, unknown>) => post<AnalyzeResult>("/api/analyze", p);
export const channel = (rid: string, k: number) => fetch(`/api/recordings/${rid}/channel/${k}`).then((r) => parse<Channel>(r));
export const upload = (f: File) => {
  const fd = new FormData(); fd.append("file", f);
  return fetch("/api/recordings", { method: "POST", body: fd }).then((r) => parse<RecordingSummary>(r));
};

// ---- Part B (ITERATION_007): scenes and the editable feature sheet -------------------------------------------------
export type Source = "manual" | "ai" | "edited";
export interface FieldDef { key: string; label: string; kind: "enum" | "number" | "bool"; values?: string[]; unit?: string; min?: number; max?: number }
export interface FieldRec { value: string | number | boolean; unit: string | null; source: Source; confidence: number; updated_by: string; updated_at: string }
export interface SheetWarning { id: string; severity: string; message: string; fields: string[] }
export interface SheetView { fields: Record<string, FieldRec>; warnings: SheetWarning[]; missing: string[]; can_undo: boolean; log_length: number; notice: string }
export interface StructElement { id: string; kind: string; material: string; mass_kg: number; vertices: V3[] }
export interface Truth { critical: string[]; non_critical: string[]; keystone_of_interest: string | null; basis: string }
export interface StructPayload {
  structure_id: string; warnings: string[]; truth: Truth | null; sheet: SheetView; notice: string;
  scene: { summary: Record<string, unknown> & { name: string; n_elements: number; total_mass_kg: number; hash: string; n_contacts: number; case: string | null };
           ground_z: number; elements: StructElement[]; cavity: { min: V3; max: V3 } | null; victim_m: V3 | null };
}
const patch = <T>(url: string, json: unknown) =>
  fetch(url, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(json) }).then((r) => parse<T>(r));
export const structCases = () => fetch("/api/structure/cases").then((r) => parse<{ cases: { name: string; description: string }[] }>(r));
export const structSchema = () => fetch("/api/structure/schema").then((r) => parse<{ fields: FieldDef[]; core_fields: string[] }>(r));
export const structScene = (p: { case?: string; seed?: number; scene?: unknown }) => post<StructPayload>("/api/structure/scene", p);
export const structEdit = (sid: string, p: Record<string, unknown>) => patch<SheetView>(`/api/structure/${sid}/sheet`, p);
export const structUndo = (sid: string) => post<SheetView>(`/api/structure/${sid}/sheet/undo`, {});
export const structExport = (sid: string) => fetch(`/api/structure/${sid}/sheet/export`).then((r) => parse<Record<string, unknown>>(r));
export const structImport = (sid: string, sheet: unknown) => post<SheetView>(`/api/structure/${sid}/sheet/import`, { sheet });

// ---- ITERATION_008: keystone map, removal ranking, what-if ------------------------------------------------------
export type Status = "red" | "amber" | "green";
export interface RankedElement {
  id: string; status: Status; p_keystone: number; rank: number; risk: number; fallen: string[]; fallen_mass_kg: number;
  movement_potential_m: number | null; movement_unknown: boolean; margin_ratio: number; mass_kg: number; reason: string;
  low_confidence_inputs: string[]; intact_standing: boolean;
}
export interface Analysis {
  structure_id: string; elements: RankedElement[]; ranking: RankedElement[]; notice: string; elapsed_s: number;
  intact_stands_share: number; damage_table_status: string; low_confidence_inputs: string[];
  damage_applied: { field: string; value: string | number | boolean; factor: number; why: string; source: string; confidence: number }[];
  sensitivity: { variants: number; top3_share: Record<string, number> };
  settings: { runs: number; seed: number; mu_nominal: number; red_share: number; amber_share: number; displacement_limit_m: number; mu_range_sampled: [number, number] };
}
export interface WhatIf {
  removed: string; mu: number; fallen: string[]; fallen_mass_kg: number; keystone: boolean; movement_potential_m: number | null;
  movement_unknown: boolean; margin_ratio: number; already_fallen_at_this_friction: string[]; notice: string;
}
export const structAnalyze = (sid: string, p: { runs: number; seed: number }) => post<Analysis>(`/api/structure/${sid}/analyze`, p);
export interface RouteOut {
  rank: number; score: number; terms: Record<string, number>; length_m: number; exposure_m: number; max_exposure: number;
  min_width_m: number; min_height_m: number; retreat_ok: boolean; reason: string; points: number[][];
  worst_point: { exposure_m: number[]; narrowest_m: number[]; nearest_element: string | null };
  // ITERATION_015 (optional: older answers do not carry them)
  risk?: number; time_min?: { low: number; nominal: number; high: number }; travel_s?: number; regime_m?: { upright: number; crawl: number; squeeze: number };
  safety_rank?: number; time_rank?: number; labels?: string[]; dominated?: boolean; dominated_by?: number[]; lower_risk?: boolean;
}
export interface Routes {
  structure_id: string; routes: RouteOut[]; verdict: "lower_risk_route" | "no_lower_risk_route" | "no_route"; message: string;
  notice: string; victim_m: number[]; damage_table_status: string; elapsed_s: number;
  settings: { width_m: number; height_m: number; retreat_width_m: number; zone_radius_m: number; weights: Record<string, number>; exposure_margin_m: number; assumptions: string; time_model?: TimeModel };
  tradeoff?: { text: string; safest_rank: number | null; fastest_rank: number | null; not_beaten_ranks: number[]; ranking_note: string; time_note: string } | null;
}
export interface TimeModel {
  speeds_m_s: { upright: number; crawl: number; squeeze: number }; upright_head_m: number; upright_width_m: number; squeeze_margin_m: number;
  entry_setup_s: number; range_factor: number; round_min: number; includes: string; excludes: string; status: string;
}
export const structRoutes = (sid: string, p: { runs: number; seed: number; k: number }) => post<Routes>(`/api/structure/${sid}/routes`, p);
export interface ShoreCheckSet { fos: number; governing: string; checks: Record<string, number | null>; max_deflection_m: number; rescuer_at_m: number; range: { low: number; high: number } }
export interface Shore {
  structure_id: string; element_id: string; reached_target: boolean; target: number; summary: string; notice: string; warnings: string[];
  before: ShoreCheckSet; after: ShoreCheckSet;
  props: { x_m: number; position_m: number[]; height_m: number; lines_across: number; load_n: number }[];
  settings: { rescuer_kg: number; aftershock_fraction: number; strength_factor: number; review_status: string; definition: string; damage_rows_applied: { field: string; value: unknown; factor: number; why: string }[] };
}
export const structShore = (sid: string, p: { element_id: string; rescuer_kg: number; aftershock_pct: number; target_fos: number }) => post<Shore>(`/api/structure/${sid}/shore`, p);
export const structWhatIf = (sid: string, p: { element_id: string; mu: number }) => post<WhatIf>(`/api/structure/${sid}/whatif`, p);
export const structLimitations = () => fetch("/api/structure/limitations").then((r) => parse<{ decision_support: string; limitations: { id: string; title: string; text: string }[] }>(r));
export const structPerceive = (sid: string, p: { n_patches: number; patches_b64: string; threshold: number; grid_cols?: number; grid_rows?: number; tile_ids?: number[] }) =>
  post<import("./photo").Perceived>(`/api/structure/${sid}/perceive`, { ...p, size: 32 });
