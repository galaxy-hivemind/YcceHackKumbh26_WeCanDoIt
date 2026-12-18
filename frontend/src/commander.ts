// ITERATION_013: the Commander screen: one view with the scene (colour + text), removal ranking, routes, victim,
// shoring and the limitations. Staged ("fast mode"): scene and a coarse analysis first (PRELIMINARY), then refined.
import * as api from "./api";
import type { Analysis, Routes, Shore, StructPayload } from "./api";
import { drawPlan, drawStructScene } from "./structureui";
import { removalRows, routeRows, shoreLine, stageBadge, victimText, STATUS_COLOUR, type Stage } from "./structure";
import { esc } from "./text";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
export const FAST_RUNS = 20, REFINED_RUNS = 200;
let scene: StructPayload | null = null, analysis: Analysis | null = null, routes: Routes | null = null, shoring: Shore | null = null;
let stage: Stage = "idle", runId = 0, shoreMsg = "";

function say(msg: string) { $("cmd-status").textContent = msg; }
function fail(e: unknown) {
  const err = e as api.ApiError; $("cmd-error").textContent = err.message ?? String(e); stage = "failed";
  const partial = analysis || routes || shoring;
  $("cmd-stage").textContent = partial ? "FAILED - what is shown below is partial or preliminary, do not read it as final" : "FAILED";
  $("cmd-stage").dataset.stage = "failed";
}
function badge(runs: number) { const b = $("cmd-stage"); b.textContent = stageBadge(stage, runs); b.dataset.stage = stage; }

export function redrawCommander() {
  if (!scene) return;
  drawStructScene($("cmd-side") as HTMLCanvasElement, scene, false, analysis, new Set(), shoring);
  if (routes) drawPlan($("cmd-plan") as HTMLCanvasElement, scene, routes);
}

function render(runs: number) {
  badge(runs);
  $("cmd-removal").innerHTML = analysis
    ? removalRows(analysis).map((r) => `<li data-testid="cmd-removal-row" data-status="${esc(r.status)}"><span class="stat ${esc(r.status)}">${esc(r.label)}</span> `
      + `<b>${esc(r.id)}</b> <span class="mut">(removal order ${esc(String(r.rank))}; ${esc(r.evidence)})</span></li>`).join("")
    : '<li class="mut">Waiting for the analysis.</li>';
  $("cmd-routes").innerHTML = routes
    ? (routes.routes.length ? routeRows(routes).map((r) => `<li data-testid="cmd-route-row"><span style="color:${esc(r.colour)}">&#9632;</span> ${esc(r.text)} <span class="mut">(${esc(r.evidence)})</span></li>`).join("")
      : `<li data-testid="cmd-no-route">No route found. ${esc(routes.message)}</li>`)
    : '<li class="mut">Waiting for the routes.</li>';
  $("cmd-route-msg").textContent = routes ? `${routes.message} ${routes.notice}` : "";
  $("cmd-victim").textContent = victimText(scene?.scene.victim_m ?? null);
  $("cmd-fos").textContent = shoring ? shoreLine(shoring) : shoreMsg || "Waiting for the Factor of Safety.";
  $("cmd-fos-note").textContent = shoring ? `${shoring.notice} ${shoring.warnings.join(" ")}` : "";
  $("cmd-plan").classList.toggle("hidden", !routes);
  redrawCommander();
}

async function run() {
  const id = ++runId, btn = $("cmd-run") as HTMLButtonElement;
  btn.disabled = true; $("cmd-error").textContent = ""; analysis = routes = shoring = null; scene = null; shoreMsg = "";
  const live = () => id === runId;
  const t0 = performance.now(), el = () => `${((performance.now() - t0) / 1000).toFixed(1)} s`;
  try {
    stage = "scene"; say("Creating the simulated scene ...");
    const sc = await api.structScene({ case: ($("cmd-case") as HTMLSelectElement).value, seed: Math.min(Math.max(Math.trunc(Number(($("cmd-seed") as HTMLInputElement).value) || 0), 0), 2147483647) });
    if (!live()) return;
    scene = sc; $("cmd-summary").textContent = `${sc.scene.summary.name}: ${sc.scene.summary.n_elements} elements, ${Math.round(sc.scene.summary.total_mass_kg)} kg (simulated)`;
    render(0);
    say(`Scene ready after ${el()}. Coarse keystone analysis (${FAST_RUNS} runs) ...`);
    analysis = await api.structAnalyze(sc.structure_id, { runs: FAST_RUNS, seed: 0 });
    if (!live()) return;
    stage = "preliminary"; render(FAST_RUNS);
    say(`Preliminary keystone map after ${el()}. Finding routes ...`);
    routes = await api.structRoutes(sc.structure_id, { runs: FAST_RUNS, seed: 0, k: 3 });
    if (!live()) return;
    render(FAST_RUNS);
    const beam = sc.scene.elements.find((e) => e.kind === "slab") ?? sc.scene.elements.find((e) => e.kind === "beam");
    if (!beam) shoreMsg = "No beam or slab in this scene, so no Factor of Safety is computed.";
    if (beam) {
      say(`Preliminary routes after ${el()}. Factor of Safety of ${beam.id} ...`);
      let got: Shore | null = null, msg = "";
      try { got = await api.structShore(sc.structure_id, { element_id: beam.id, rescuer_kg: 200, aftershock_pct: 10, target_fos: 2 }); } catch (e) { msg = `Not modelled: ${beam.id} - ${(e as api.ApiError).message ?? "cannot be treated as a beam"}.`; }
      if (!live()) return;
      shoring = got; shoreMsg = msg;
    }
    render(FAST_RUNS);
    stage = "refining"; render(FAST_RUNS); say(`Preliminary result complete after ${el()}. Refining with ${REFINED_RUNS} runs ...`);
    analysis = await api.structAnalyze(sc.structure_id, { runs: REFINED_RUNS, seed: 0 });
    if (!live()) return;
    routes = await api.structRoutes(sc.structure_id, { runs: REFINED_RUNS, seed: 0, k: 3 });
    if (!live()) return;
    stage = "refined"; render(REFINED_RUNS);
    say(`Refined result after ${el()}. A screening estimate on simulated rubble, for rescuer judgement.`);
  } catch (e) { if (live()) fail(e); } finally { if (live()) btn.disabled = false; }
}

export async function initCommander() {
  const [cases, lim] = await Promise.all([api.structCases(), api.structLimitations()]);
  $("cmd-case").innerHTML = cases.cases.map((c) => `<option value="${esc(c.name)}" title="${esc(c.description)}">${esc(c.name.replace(/_/g, " "))}</option>`).join("");
  ($("cmd-case") as HTMLSelectElement).value = "staged_cavity";
  $("cmd-banner").textContent = lim.decision_support;
  $("cmd-limits").innerHTML = lim.limitations.map((l) => `<li data-testid="cmd-limit"><b>${esc(l.title)}.</b> ${esc(l.text)}</li>`).join("");
  $("cmd-legend").innerHTML = (["red", "amber", "green"] as const).map((s) => `<span><i class="dot" style="background:${STATUS_COLOUR[s]}"></i>${s === "red" ? "red = keystone: avoid" : s === "amber" ? "amber = watch" : "green = lower risk"}</span>`).join("");
  $("cmd-run").addEventListener("click", () => { void run(); });
  window.addEventListener("resize", () => { if (!$("commander").classList.contains("hidden")) redrawCommander(); });
  badge(0);
}
