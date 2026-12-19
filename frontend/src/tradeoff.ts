// ITERATION_015: risk-versus-time display for the routes. Pure helpers (no DOM) except drawChart. The SERVER decides
// ranks, labels, dominance and the sentence; nothing here recomputes them. Every server string is shown as text.
// The time model uses ASSUMED speeds (not from a protocol or measurement): the screen says so.
export const ROUTE_COLOURS = ["#2dd4bf", "#60a5fa", "#c084fc", "#f472b6", "#fbbf24"];

export interface TimeMin { low: number; nominal: number; high: number }
export interface TradeRoute {
  rank: number; risk?: number; time_min?: TimeMin; travel_s?: number; regime_m?: { upright: number; crawl: number; squeeze: number };
  safety_rank?: number; time_rank?: number; labels?: string[]; dominated?: boolean; dominated_by?: number[]; lower_risk?: boolean;
  max_exposure?: number; retreat_ok?: boolean; worst_point?: { nearest_element: string | null };
}
export interface TradeBlock { text: string; safest_rank: number | null; fastest_rank: number | null; not_beaten_ranks: number[]; ranking_note: string; time_note: string }

export const LABEL_TEXT = new Map<string, string>([["safest", "SAFEST (lowest estimated risk)"], ["fastest", "FASTEST (lowest estimated time)"]]);
export const NA = "estimate not available";
const fin = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);

export function hasEstimate(x: TradeRoute): boolean {
  return fin(x.risk) && !!x.time_min && fin(x.time_min.nominal) && fin(x.time_min.low) && fin(x.time_min.high);
}

export const riskText = (x: TradeRoute, n: number): string =>
  hasEstimate(x) ? `risk ${x.risk!.toFixed(2)} on a 0 to 1 scale (lower is lower estimated risk; safety rank ${x.safety_rank ?? "?"} of ${n})` : `risk: ${NA}`;
export const timeText = (x: TradeRoute, n: number): string =>
  hasEstimate(x) ? `about ${x.time_min!.nominal.toFixed(1)} min (model range ${x.time_min!.low.toFixed(1)} to ${x.time_min!.high.toFixed(1)} with assumed speeds; time rank ${x.time_rank ?? "?"} of ${n})` : `time: ${NA}`;
export const regimeText = (x: TradeRoute): string =>
  x.regime_m ? `${x.regime_m.upright.toFixed(1)} m upright, ${x.regime_m.crawl.toFixed(1)} m crawling, ${x.regime_m.squeeze.toFixed(1)} m squeezing (assumed speeds)` : "";

export interface Badge { kind: "safest" | "fastest" | "not-beaten" | "beaten" | "only"; text: string }
/** Badges come only from the server's fields. Unknown label strings are ignored (fixed whitelist). */
export function badgesFor(x: TradeRoute, n: number): Badge[] {
  if (!hasEstimate(x)) return [];
  if (n <= 1) return [{ kind: "only", text: "ONLY ROUTE FOUND" }];
  const out: Badge[] = [];
  for (const l of Array.isArray(x.labels) ? x.labels : []) {
    const t = typeof l === "string" && LABEL_TEXT.has(l) ? LABEL_TEXT.get(l)! : null;
    if (t && (l === "safest" || l === "fastest")) out.push({ kind: l, text: t });
  }
  if (x.dominated) {
    const by = (x.dominated_by ?? []).filter(fin);
    out.push({ kind: "beaten", text: by.length ? `BEATEN by Route ${by.join(", ")}` : "BEATEN" });
  } else out.push({ kind: "not-beaten", text: "NOT BEATEN" });
  return out;
}

/** Why a route labelled safest still deserves care; empty when nothing applies. Uses the phrase "lower-risk" only negated. */
export function caveatFor(x: TradeRoute): string {
  if (!Array.isArray(x.labels) || !x.labels.includes("safest") || x.lower_risk !== false) return "";
  const bits: string[] = [];
  if (fin(x.max_exposure) && x.max_exposure > 0) bits.push(`still passes within 0.4 m of a possible keystone${x.worst_point?.nearest_element ? ` (${x.worst_point.nearest_element})` : ""}`);
  if (x.retreat_ok === false) bits.push("cannot be backed out with a casualty");
  return `${bits.join(" and ") || "has a limitation"}; not a lower-risk route`;
}

export interface ChartPoint { rank: number; x: number; y: number; xLow: number; xHigh: number; label: string; filled: boolean; colour: string; dy: number }
export interface ChartModel { points: ChartPoint[]; front: ChartPoint[]; xMax: number; yMax: number; box: { x0: number; y0: number; x1: number; y1: number }; aria: string; dataFront: string }
const ceilTo = (v: number, step: number) => Math.round(Math.ceil(Math.round((v / step) * 1e6) / 1e6) * step * 1e6) / 1e6;

/** Pixel frame: origin top-left, y down. px = x0 + t/xMax*(x1-x0); py = y1 - risk/yMax*(y1-y0). */
export function chartModel(routes: TradeRoute[], w: number, h: number): ChartModel | null {
  const rs = routes.filter(hasEstimate);
  if (!rs.length) return null;
  const box = { x0: 48, y0: 14, x1: Math.max(w - 18, 120), y1: Math.max(h - 38, 60) };
  const xMax = Math.max(1.0, ceilTo(Math.max(...rs.map((r) => r.time_min!.high)), 0.5));
  const yMax = Math.max(0.2, ceilTo(Math.max(...rs.map((r) => r.risk!)), 0.1));
  const seen = new Map<string, number>();
  const points = rs.map((r) => {
    const x = box.x0 + (r.time_min!.nominal / xMax) * (box.x1 - box.x0), y = box.y1 - (r.risk! / yMax) * (box.y1 - box.y0);
    const key = `${Math.round(x)},${Math.round(y)}`, k = seen.get(key) ?? 0; seen.set(key, k + 1);
    const tag = (Array.isArray(r.labels) && r.labels.includes("safest") ? "S" : "") + (Array.isArray(r.labels) && r.labels.includes("fastest") ? "F" : "");
    return {
      rank: r.rank, x, y, xLow: box.x0 + (r.time_min!.low / xMax) * (box.x1 - box.x0), xHigh: box.x0 + (r.time_min!.high / xMax) * (box.x1 - box.x0),
      label: `R${r.rank}${tag ? " " + tag : ""}`, filled: !r.dominated, colour: ROUTE_COLOURS[(r.rank - 1) % ROUTE_COLOURS.length], dy: -10 - 13 * k,
    };
  });
  const front = points.filter((p) => p.filled).sort((a, b) => a.x - b.x || a.y - b.y);
  const sr = rs.find((r) => r.labels?.includes("safest"))?.rank, fr = rs.find((r) => r.labels?.includes("fastest"))?.rank;
  const aria = `Risk against estimated time for ${rs.length} route${rs.length === 1 ? "" : "s"}. ` +
    `${sr !== undefined ? `Lowest estimated risk: Route ${sr}. ` : ""}${fr !== undefined ? `Lowest estimated time: Route ${fr}. ` : ""}` +
    `Not beaten on both: ${[...front].sort((a, b) => a.rank - b.rank).map((p) => `Route ${p.rank}`).join(", ") || "none"}. A table with the same numbers follows.`;
  return { points, front, xMax, yMax, box, aria, dataFront: front.map((p) => p.rank).sort((a, b) => a - b).join(",") };
}

export function tableRows(routes: TradeRoute[]): string[][] {
  return routes.map((x) => hasEstimate(x)
    ? [`Route ${x.rank}`, x.risk!.toFixed(2), x.time_min!.nominal.toFixed(1), `${x.time_min!.low.toFixed(1)} to ${x.time_min!.high.toFixed(1)}`, String(x.safety_rank ?? "?"), String(x.time_rank ?? "?"),
      (Array.isArray(x.labels) ? x.labels.filter((l) => LABEL_TEXT.has(l)).join(", ") : "") || "none", x.dominated ? `Route ${(x.dominated_by ?? []).filter(fin).join(", ")}` : "no one"]
    : [`Route ${x.rank}`, NA, NA, NA, "?", "?", "none", "?"]);
}

export function drawChart(cv: HTMLCanvasElement, m: ChartModel | null, w: number, h: number): void {
  const dpr = window.devicePixelRatio || 1;
  cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
  const g = cv.getContext("2d")!; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
  if (!m) return;
  const { x0, y0, x1, y1 } = m.box;
  g.font = "12px system-ui, sans-serif"; g.fillStyle = "#e6edf3"; g.strokeStyle = "#5b6878"; g.lineWidth = 1; g.textBaseline = "middle";
  g.beginPath(); g.moveTo(x0, y0); g.lineTo(x0, y1); g.lineTo(x1, y1); g.stroke();
  g.textAlign = "right"; g.fillText("0", x0 - 4, y1); g.fillText(m.yMax.toFixed(1), x0 - 4, y0 + 4);
  g.textAlign = "center"; g.fillText("0", x0, y1 + 12); g.fillText(`${m.xMax.toFixed(1)}`, x1, y1 + 12);
  g.fillText("time (min, assumed speeds)", (x0 + x1) / 2, h - 8);
  g.save(); g.translate(12, (y0 + y1) / 2); g.rotate(-Math.PI / 2); g.fillText("risk (0 to 1)", 0, 0); g.restore();
  if (m.front.length > 1) { g.strokeStyle = "#e6edf3"; g.lineWidth = 2; g.beginPath(); m.front.forEach((p, i) => (i ? g.lineTo(p.x, p.y) : g.moveTo(p.x, p.y))); g.stroke(); }
  for (const p of m.points) {
    g.strokeStyle = p.colour; g.fillStyle = p.colour; g.lineWidth = 1.5;
    g.beginPath(); g.moveTo(p.xLow, p.y); g.lineTo(p.xHigh, p.y); g.stroke();
    g.beginPath();
    if (p.filled) { g.moveTo(p.x, p.y - 6); g.lineTo(p.x + 6, p.y); g.lineTo(p.x, p.y + 6); g.lineTo(p.x - 6, p.y); g.closePath(); g.fill(); }
    else { g.arc(p.x, p.y, 5, 0, Math.PI * 2); g.stroke(); }
    g.fillStyle = "#e6edf3"; g.textAlign = "left"; g.fillText(p.label, p.x + 9, p.y + p.dy + 8);
  }
}
