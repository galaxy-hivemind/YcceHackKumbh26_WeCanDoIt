import * as api from "./api";
import type { Channel, RecordingSummary, Result } from "./api";
import { dist, fmt } from "./geometry";
import type { V3 } from "./geometry";
import { View } from "./scene";
import { esc } from "./text";
import { initStructure, redrawStructure } from "./structureui";
import { initCommander, redrawCommander } from "./commander";import { drawPlan, drawSection } from "./draw";
import { buildModel, bannerFor, summaryText, verdictOfStatus } from "./layout";
import type { MapModel, Verdict } from "./layout";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const view = new View($("view") as HTMLCanvasElement);
let rec: RecordingSummary | null = null;
let res: Result | null = null;
let model: MapModel | null = null;
const BAND: [number, number] = [40, 800];

const num = (id: string) => Number(($(id) as HTMLInputElement).value);

/** ITERATION_004: plain-language answer + top-down map + depth cross-section, all from the API result only. */
function showAnswer(sensors: api.Sensor[], loc: Result, verdict: Verdict, headline: string, truth: V3 | null, classic = false) {
  try {
    model = buildModel(sensors, loc, verdict, truth);
    const b = bannerFor(verdict, headline, model, classic);
    const el = $("answer");
    el.className = b.kind;
    el.innerHTML = `<span data-testid="answer-text">${esc(b.text)}</span>${b.depthNote ? `<span class="depthnote" data-testid="depth-warning">${esc(b.depthNote)}</span>` : ""}${b.caveat ? `<span class="depthnote" data-testid="answer-caveat">${esc(b.caveat)}</span>` : ""}`;
    $("map-summary").textContent = summaryText(b, model);
    redrawMaps();
  } catch (e) { // a display problem must never leave a stale answer or an unrendered result panel
    clearMaps();
    $("answer").className = "cannot"; $("answer").textContent = "Cannot draw the map for this result. Use the panel on the right.";
    console.error(e);
  }
}
/** Remove any previous drawing so an old candidate can never sit next to an error message. */
function clearMaps() {
  model = null; $("map-summary").textContent = "";
  for (const id of ["plan", "side"]) {
    const cv = $(id) as HTMLCanvasElement; cv.getContext("2d")?.clearRect(0, 0, cv.width, cv.height);
    cv.dataset.targetPx = ""; cv.dataset.targetM = ""; cv.dataset.depthM = ""; cv.dataset.drawn = "";
  }
}
function redrawMaps() {
  if (!model || $("maps").classList.contains("hidden")) return;
  drawPlan($("plan") as HTMLCanvasElement, model);
  drawSection($("side") as HTMLCanvasElement, model);
}
type Tab = "map" | "3d" | "struct" | "cmd";
function selectTab(tab: Tab) {
  $("maps").classList.toggle("hidden", tab !== "map"); $("view3d").classList.toggle("hidden", tab !== "3d"); $("structure").classList.toggle("hidden", tab !== "struct"); $("commander").classList.toggle("hidden", tab !== "cmd");
  $("answer").classList.toggle("hidden", tab === "struct" || tab === "cmd"); $("howto").classList.toggle("hidden", tab === "struct" || tab === "cmd");
  $("tab-map").setAttribute("aria-selected", String(tab === "map")); $("tab-3d").setAttribute("aria-selected", String(tab === "3d"));
  $("tab-struct").setAttribute("aria-selected", String(tab === "struct")); $("tab-cmd").setAttribute("aria-selected", String(tab === "cmd"));
  window.dispatchEvent(new Event("resize"));
  if (tab === "map") requestAnimationFrame(redrawMaps);
  if (tab === "struct") requestAnimationFrame(redrawStructure);
  if (tab === "cmd") requestAnimationFrame(redrawCommander);
}
$("tab-map").addEventListener("click", () => selectTab("map"));
$("tab-3d").addEventListener("click", () => selectTab("3d"));
$("tab-struct").addEventListener("click", () => selectTab("struct"));
$("tab-cmd").addEventListener("click", () => selectTab("cmd"));
new ResizeObserver(() => redrawMaps()).observe($("maps"));

function setBusy(b: boolean) { ($("run") as HTMLButtonElement).disabled = b; ($("runfile") as HTMLButtonElement).disabled = b; }
function fail(e: unknown) {
  const err = e as api.ApiError;
  $("status").innerHTML = `<span class="badge INVALID_INPUT" data-testid="error">ERROR ${esc(err.code ?? "")}</span>`;
  $("result").innerHTML = `<p class="err">${esc(err.message ?? String(e))}</p>`;
  clearMaps();
  $("answer").className = "cannot"; $("answer").textContent = `Cannot analyse: ${err.message ?? String(e)}`;
}

function renderResult(r: Result) {
  const icon = r.status === "DETECTED" ? "● " : r.status === "INVALID_INPUT" ? "✖ " : "▲ ";
  $("status").innerHTML = `<span class="badge ${esc(r.status)}" data-testid="result-status">${icon}${esc(r.status)}</span>`;
  const parts: string[] = [];
  if (r.estimate_m && r.credible_region) {
    const [a, b, c] = r.credible_region.semi_axes_m;
    parts.push(`<h3>Estimate (x, y, z) m</h3><div data-testid="result-estimate"><code>${r.estimate_m.map((v) => v.toFixed(2)).join(", ")}</code></div>
      <div class="mut">depth ${fmt(-r.estimate_m[2])} m · ${Math.round(r.credible_region.level * 100)}% model-based region (calibrated on synthetic data only; coverage 66-100% in tests, not a guarantee) semi-axes ${fmt(a)} / ${fmt(b)} / ${fmt(c)} m</div>`);
    if (r.error_m !== null) parts.push(`<div class="warn" data-testid="synthetic-note">Synthetic recording: the generator and the analysis assume the same physics model, so this is a best case.</div>`);
    if (r.error_m !== null) parts.push(`<div>error vs ground truth: <b data-testid="result-error">${fmt(r.error_m, 3)} m</b></div>`);
    parts.push(`<div class="mut">fitted velocity ${fmt(r.velocity_m_s, 0)} m/s · χ²/dof ${fmt(r.normalized_residual, 2)} · confidence score ${fmt(r.detection_confidence, 2)} <i>(heuristic, uncalibrated, not a probability)</i></div>`);
  }
  if (r.reasons.length) parts.push(`<h3>Why not detected</h3><ul>${r.reasons.map((x) => `<li class="warn">${esc(x)}</li>`).join("")}</ul>`);
  if (r.warnings.length) parts.push(`<h3>Warnings</h3><ul data-testid="warnings">${r.warnings.map((x) => `<li class="warn">${esc(x)}</li>`).join("")}</ul>`);
  parts.push(`<h3>Channel QC</h3><table data-testid="qc-table"><tr><th>ch</th><th>rms</th><th>band PSD ratio dB*</th><th>flags</th></tr>${r.qc.map((q) =>
    `<tr><td>${q.channel + 1}</td><td>${q.rms.toExponential(2)}</td><td>${fmt(q.band_psd_ratio_db, 1)}</td><td>${esc(q.flags.join(",") || "ok")}</td></tr>`).join("")}</table>
    <div class="mut">*proxy for signal quality, not a true SNR.</div>`);
  const used = r.pair_delays.filter((p) => p.used).length;
  parts.push(`<h3>Evidence</h3><div class="mut">${used}/${r.pair_delays.length} channel pairs used · analysis ${fmt(r.runtime_s, 2)} s · input ${r.input_hash.slice(0, 12)}…</div>
    <details><summary>pair delays</summary><table><tr><th>pair</th><th>τ ms</th><th>PSR</th><th>used</th></tr>${r.pair_delays.map((p) =>
      `<tr><td>${p.i + 1}-${p.j + 1}</td><td>${(p.tau_s * 1e3).toFixed(3)}</td><td>${p.psr.toFixed(1)}</td><td>${p.used ? "yes" : esc(p.reason || "no")}</td></tr>`).join("")}</table></details>`);
  $("result").innerHTML = parts.join("");
}

function drawWave(c: Channel) {
  const cv = $("wave") as HTMLCanvasElement; const g = cv.getContext("2d")!;
  cv.width = cv.clientWidth; cv.height = cv.clientHeight; g.clearRect(0, 0, cv.width, cv.height);
  const m = Math.max(...c.max.map(Math.abs), ...c.min.map(Math.abs), 1e-12);
  g.strokeStyle = "#58a6ff"; g.beginPath();
  c.t_s.forEach((_, i) => { const x = (i / c.t_s.length) * cv.width; g.moveTo(x, cv.height / 2 - (c.max[i] / m) * (cv.height / 2 - 4)); g.lineTo(x, cv.height / 2 - (c.min[i] / m) * (cv.height / 2 - 4)); });
  g.stroke();
}
function drawSpec(c: Channel) {
  const cv = $("spec") as HTMLCanvasElement; const g = cv.getContext("2d")!;
  cv.width = cv.clientWidth; cv.height = cv.clientHeight; g.clearRect(0, 0, cv.width, cv.height);
  const fmax = Math.max(...c.freq_hz), m = Math.max(...c.magnitude, 1e-18);
  g.fillStyle = "rgba(88,166,255,0.12)"; g.fillRect((BAND[0] / fmax) * cv.width, 0, ((BAND[1] - BAND[0]) / fmax) * cv.width, cv.height);
  g.strokeStyle = "#e3b341"; g.beginPath();
  c.freq_hz.forEach((f, i) => { const y = cv.height - 4 - (Math.log10(c.magnitude[i] / m + 1e-6) + 6) / 6 * (cv.height - 8); const x = (f / fmax) * cv.width; i ? g.lineTo(x, y) : g.moveTo(x, y); });
  g.stroke();
}
async function showChannel() { if (!rec) return; const c = await api.channel(rec.recording_id, Number(($("chan") as HTMLSelectElement).value)); drawWave(c); drawSpec(c); }

function renderVerdict(a: api.AnalyzeResult) {
  const cls = esc(a.verdict);
  const parts = [`<div class="badge ${cls}" data-testid="verdict-badge">${a.verdict === "CANDIDATE" ? "● " : "▲ "}${cls}</div>`,
    `<p data-testid="verdict-headline">${esc(a.headline)}</p>`];
  if (a.detector) parts.push(`<div class="mut" data-testid="detector-score">knock score ${fmt(a.detector.score, 2)} vs ${esc(a.detector.mode)} threshold ${a.detector.threshold.toFixed(2)} <i>(model output on synthetic + ESC-50 data, not a probability)</i></div>`);
  parts.push(`<h3>Decoy / clutter tests</h3><ul data-testid="tests" class="nolist">${a.tests.map((t) =>
    `<li><span class="${t.passed ? "pass" : "fail"}">${t.passed ? "✔" : "✖"}</span> <b>${esc(t.name)}</b>${t.decisive ? "" : " <span class=mut>(info)</span>"}<div class="mut">${esc(t.detail)}</div></li>`).join("")}</ul>`);
  if (a.events.length) parts.push(`<div class="mut" data-testid="events">knock times (s): ${a.events.map((e) => e.t_s.toFixed(2)).join(", ")}</div>`);
  parts.push(`<canvas id="timeline" class="tl" data-testid="timeline"></canvas>`);
  $("verdict").innerHTML = parts.join("");
  const cv = $("timeline") as HTMLCanvasElement, g = cv.getContext("2d")!;
  cv.width = cv.clientWidth; cv.height = cv.clientHeight; g.clearRect(0, 0, cv.width, cv.height);
  if (a.timeline) {
    const T = a.timeline.t_s[a.timeline.t_s.length - 1] || 1; g.fillStyle = "#58a6ff";
    a.timeline.energy.forEach((v, i) => { const x = (a.timeline!.t_s[i] / T) * cv.width; g.fillRect(x, cv.height - v * (cv.height - 4), 2, v * (cv.height - 4)); });
    g.fillStyle = "#3fb950"; a.events.forEach((e) => g.fillRect((e.t_s / T) * cv.width, 0, 2, 8));
  }
}

async function analyse(r: RecordingSummary, forceNew = false) {
  rec = r;
  $("chan").innerHTML = r.sensors.map((s, i) => `<option value="${i}">${esc(s.id)}</option>`).join("");
  const gt = r.ground_truth as { source_m: V3 | null; label?: number } | null;
  const truth = gt && gt.label === 0 ? null : gt?.source_m ?? null; // decoys have no buried person: no "true source" marker
  const req = { recording_id: r.recording_id, band_low_hz: BAND[0], band_high_hz: BAND[1], velocity_mean_m_s: num("vmean"), velocity_std_m_s: num("vstd") };
  if (forceNew || ($("scenario") as HTMLSelectElement).value !== "legacy") {
    const a = await api.analyze({ ...req, mode: ($("mode") as HTMLSelectElement).value });
    renderVerdict(a);
    const loc = a.localization;
    res = a.verdict === "CANDIDATE" ? loc : { ...loc, estimate_m: null, credible_region: null, cloud: null, covariance_m2: null };
    view.show(r.sensors, truth, res);
    showAnswer(r.sensors, loc, a.verdict, a.headline, truth);
    renderResult(res);
    $("status").innerHTML = a.verdict !== "CANDIDATE" && loc.estimate_m ? `<div class="warn" data-testid="rejected-source">coherent source at (${loc.estimate_m.map((v) => v.toFixed(1)).join(", ")}) m was rejected: not knock-like</div>` : "";
    await showChannel();
    return;
  }
  $("verdict").innerHTML = "";
  res = await api.localize(req);
  view.show(r.sensors, truth, res);
  showAnswer(r.sensors, res, verdictOfStatus(res.status), res.reasons.join("; "), truth, true);
  renderResult(res);
  await showChannel();
  if (res.estimate_m && truth) console.debug("distance", dist(res.estimate_m, truth));
}
async function guarded(fn: () => Promise<void>) { setBusy(true); try { await fn(); } catch (e) { fail(e); } finally { setBusy(false); } }

$("run").addEventListener("click", () => guarded(async () => {
  const r = await api.synth({ x_m: num("x"), y_m: num("y"), depth_m: num("depth"), snr_db: num("snr"), noise_type: ($("noise") as HTMLSelectElement).value,
    seed: num("seed"), noise_only: ($("noiseonly") as HTMLInputElement).checked,
    coplanar: ($("coplanar") as HTMLInputElement).checked, scenario: ($("scenario") as HTMLSelectElement).value });
  await analyse(r);
}));
$("runfile").addEventListener("click", () => guarded(async () => {
  const f = ($("file") as HTMLInputElement).files?.[0];
  if (!f) throw new api.ApiError("NO_FILE", "choose a .npz recording first");
  await analyse(await api.upload(f), true); // uploaded files always get the clutter tests
}));
$("chan").addEventListener("change", () => showChannel().catch(fail));

// Scenario scenarios ignore the ground-truth source fields: say so and disable them (only SNR and seed apply).
function syncScenario() {
  const legacy = ($("scenario") as HTMLSelectElement).value === "legacy";
  for (const id of ["x", "y", "depth", "noise", "noiseonly", "coplanar"]) ($(id) as HTMLInputElement).disabled = !legacy;
  $("scn-note").textContent = legacy ? "" : "Scenario mode: only SNR and seed apply; position, noise and array options are used by the classic scenario.";
}
$("scenario").addEventListener("change", syncScenario);
syncScenario();
initStructure().catch((e) => console.error(e));
initCommander().catch((e) => console.error(e));
