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
