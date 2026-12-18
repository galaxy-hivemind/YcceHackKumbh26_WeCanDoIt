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
  result_id: string; verdict: "CANDIDATE" | "NO_SURVIVOR_SIGNAL" | "INSUFFICIENT_DATA" | "INVALID_INPUT"; headline: string;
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
