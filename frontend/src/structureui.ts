// ITERATION_007: the "Structure (Part B)" tab: create or load a scene, preview it, edit the feature sheet.
import * as api from "./api";
import type { FieldDef, SheetView, StructPayload } from "./api";
import { fitBounds, makeProjector, niceStep } from "./layout";
import { MATERIAL_FILL, confidenceBand, fieldEditPayload, sideOutlines, sourceLabel } from "./structure";
import { esc } from "./text";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const MAX_SCENE_FILE = 2 * 1024 * 1024;
let current: StructPayload | null = null;
let defs: FieldDef[] = [];

export function drawStructScene(cv: HTMLCanvasElement, p: StructPayload, showTruth: boolean): void {
  const dpr = window.devicePixelRatio || 1, w = Math.max(cv.clientWidth, 60), h = Math.max(cv.clientHeight, 60);
  cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
  const g = cv.getContext("2d")!; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
  const outs = sideOutlines(p.scene.elements);
  const pts: [number, number][] = outs.flatMap((o) => o.poly);
  const gz = p.scene.ground_z;
  pts.push([0, gz]);
  if (p.scene.cavity) pts.push([p.scene.cavity.min[0], p.scene.cavity.min[2]], [p.scene.cavity.max[0], p.scene.cavity.max[2]]);
  if (p.scene.victim_m) pts.push([p.scene.victim_m[0], p.scene.victim_m[2]]);
  const b = fitBounds(pts, 0.12, 4), pr = makeProjector(b, w, h, { l: 14, r: 14, t: 26, b: 26 });
  const crit = new Set(showTruth ? p.truth?.critical ?? [] : []);
  g.font = "12px system-ui, sans-serif"; g.textBaseline = "middle";
  g.fillStyle = "#e6edf3"; g.fillText("SIDE VIEW: looking north, east →, up ↑ (simulated scene)", 8, 11);
  const [gx0, gy] = pr.toPx(b.x0, gz), [gx1] = pr.toPx(b.x1, gz);
  g.strokeStyle = "#d9c9a8"; g.lineWidth = 3; g.beginPath(); g.moveTo(gx0, gy); g.lineTo(gx1, gy); g.stroke();
  if (p.scene.cavity) {
    const [cx0, cy0] = pr.toPx(p.scene.cavity.min[0], p.scene.cavity.max[2]), [cx1, cy1] = pr.toPx(p.scene.cavity.max[0], p.scene.cavity.min[2]);
    g.setLineDash([6, 4]); g.strokeStyle = "#f4a261"; g.lineWidth = 2; g.strokeRect(cx0, cy0, cx1 - cx0, cy1 - cy0); g.setLineDash([]);
    g.fillStyle = "#f4a261"; g.fillText("cavity", cx0 + 4, cy0 + 10);
  }
  for (const o of outs) {
    if (o.poly.length < 3) continue;
    g.beginPath();
    o.poly.forEach(([x, z], i) => { const [px, py] = pr.toPx(x, z); i ? g.lineTo(px, py) : g.moveTo(px, py); });
    g.closePath();
    g.fillStyle = MATERIAL_FILL[o.material] ?? "#8a94a0"; g.globalAlpha = 0.85; g.fill(); g.globalAlpha = 1;
    g.lineWidth = crit.has(o.id) ? 3 : 1; g.strokeStyle = crit.has(o.id) ? "#ff4d6d" : "#0b0e12"; g.stroke();
  }
  if (showTruth && p.truth) {
    for (const o of outs) if (crit.has(o.id) && o.poly.length) {
      const cx = o.poly.reduce((a, q) => a + q[0], 0) / o.poly.length, cz = o.poly.reduce((a, q) => a + q[1], 0) / o.poly.length;
      const [px, py] = pr.toPx(cx, cz); g.fillStyle = "#fff"; g.fillText(o.id, px - 14, py);
    }
  }
  if (p.scene.victim_m) {
    const [vx, vy] = pr.toPx(p.scene.victim_m[0], p.scene.victim_m[2]);
    g.strokeStyle = "#ff4d6d"; g.lineWidth = 2.5; g.beginPath(); g.moveTo(vx - 8, vy - 8); g.lineTo(vx + 8, vy + 8); g.moveTo(vx + 8, vy - 8); g.lineTo(vx - 8, vy + 8); g.stroke();
    g.fillStyle = "#ff4d6d"; g.fillText("victim (given)", vx + 12, vy);
  }
  const step = niceStep(b.x1 - b.x0, 4), len = step * pr.scale;
  g.strokeStyle = "#e6edf3"; g.lineWidth = 2; g.beginPath(); g.moveTo(14, h - 10); g.lineTo(14 + len, h - 10); g.stroke();
  g.fillStyle = "#e6edf3"; g.fillText(`${step} m`, 20 + len, h - 10);
  cv.dataset.drawn = String(outs.length);
}

function showError(msg: string) { $("st-error").textContent = msg; }

function renderSheet(view: SheetView) {
  if (current) current.sheet = view;
  const grid = $("st-sheet-grid");
  const rows: string[] = ['<div class="hd">Field</div><div class="hd">Value</div><div class="hd">Unit</div><div class="hd">Source</div><div class="hd">Confidence</div>'];
  for (const d of defs) {
    const rec = view.fields[d.key];
    let input: string;
    if (d.kind === "enum") {
      input = `<select data-field="${esc(d.key)}" data-testid="f-${esc(d.key)}" aria-label="${esc(d.label)}"><option value="">- not set -</option>${(d.values ?? []).map((v) => `<option value="${esc(v)}"${rec && rec.value === v ? " selected" : ""}>${esc(v.replace(/_/g, " "))}</option>`).join("")}</select>`;
    } else if (d.kind === "bool") {
      const cur = rec ? (rec.value ? "yes" : "no") : "";
      input = `<select data-field="${esc(d.key)}" data-testid="f-${esc(d.key)}" aria-label="${esc(d.label)}"><option value="">- not set -</option><option value="yes"${cur === "yes" ? " selected" : ""}>yes</option><option value="no"${cur === "no" ? " selected" : ""}>no</option></select>`;
    } else {
      input = `<input type="text" inputmode="decimal" data-field="${esc(d.key)}" data-testid="f-${esc(d.key)}" aria-label="${esc(d.label)}" value="${rec ? esc(String(rec.value)) : ""}" placeholder="${Number(d.min)}-${Number(d.max)}" />`;
    }
    const conf = rec
      ? `<input type="number" min="0" max="1" step="0.05" value="${Number(rec.confidence)}" data-conf="${esc(d.key)}" data-testid="c-${esc(d.key)}" aria-label="confidence for ${esc(d.label)}" /><div class="confbar" title="${confidenceBand(rec.confidence)} confidence"><i style="width:${Math.round(Number(rec.confidence) * 100)}%"></i></div>`
      : '<span class="mut">-</span>';
    rows.push(`<div>${esc(d.label)}</div><div>${input}</div><div class="mut">${esc(d.unit ?? "")}</div>`
      + `<div>${rec ? `<span class="src ${esc(rec.source)}" data-testid="s-${esc(d.key)}" title="by ${esc(rec.updated_by)} at ${esc(rec.updated_at)}">${esc(sourceLabel(rec.source))}</span>` : '<span class="src none">-</span>'}</div><div>${conf}</div>`);
  }
  grid.innerHTML = rows.join("");
  $("st-sheet-warnings").innerHTML = view.warnings.map((w) => `<li data-testid="st-warning" data-rule="${esc(w.id)}">⚠ ${esc(w.message)}</li>`).join("");
  $("st-missing").textContent = view.missing.length ? `Not yet entered (core): ${view.missing.map((m) => m.replace(/_/g, " ")).join(", ")}` : "All core fields entered.";
  ($("st-undo") as HTMLButtonElement).disabled = !view.can_undo;
  ($("st-export") as HTMLButtonElement).disabled = !current;
}

function renderScene(p: StructPayload) {
  current = p;
  const s = p.scene.summary;
  $("st-summary").textContent = `${s.name}${s.case ? ` (case ${s.case}, seed ${String(s.seed)})` : ""}: ${s.n_elements} elements, ${Math.round(s.total_mass_kg)} kg, ${s.n_contacts} contacts, hash ${s.hash.slice(0, 10)}`;
  $("st-warnings").innerHTML = p.warnings.map((w) => `<li>${esc(w)}</li>`).join("");
  showError("");
  drawStructScene($("st-canvas") as HTMLCanvasElement, p, ($("st-truth") as HTMLInputElement).checked);
  renderSheet(p.sheet);
}

async function guard(fn: () => Promise<void>) {
  try { await fn(); } catch (e) { const err = e as api.ApiError; showError(err.message ?? String(e)); }
}

async function onEdit(target: HTMLElement) {
  if (!current) return;
  const key = target.getAttribute("data-field") ?? target.getAttribute("data-conf");
  const def = defs.find((d) => d.key === key);
  if (!def) return;
  const grid = $("st-sheet-grid");
  const valEl = grid.querySelector(`[data-field="${def.key}"]`) as HTMLInputElement | HTMLSelectElement;
  const confEl = grid.querySelector(`[data-conf="${def.key}"]`) as HTMLInputElement | null;
  const conf = confEl && confEl.value !== "" ? Number(confEl.value) : null;
  const r = fieldEditPayload(def, valEl.value, target.hasAttribute("data-conf") ? conf : null);
  if (!r.ok) { showError(r.error); renderSheet(current.sheet); return; }
  const sid = current.structure_id;
  await guard(async () => {
    showError("");
    const view = await api.structEdit(sid, r.payload);
    if (current?.structure_id === sid) renderSheet(view); // ignore a reply for a scene that is no longer open
  });
  if (current) renderSheet(current.sheet);
}

export async function initStructure() {
  const [cases, sch] = await Promise.all([api.structCases(), api.structSchema()]);
  defs = sch.fields;
  $("st-case").innerHTML = cases.cases.map((c) => `<option value="${esc(c.name)}" title="${esc(c.description)}">${esc(c.name.replace(/_/g, " "))}</option>`).join("");
  renderSheet({ fields: {}, warnings: [], missing: sch.core_fields, can_undo: false, log_length: 0, notice: "" });
  ($("st-export") as HTMLButtonElement).disabled = true;
  $("st-make").addEventListener("click", () => guard(async () => {
    renderScene(await api.structScene({ case: ($("st-case") as HTMLSelectElement).value, seed: Number(($("st-seed") as HTMLInputElement).value) || 0 }));
  }));
  $("st-load").addEventListener("click", () => guard(async () => {
    const f = ($("st-file") as HTMLInputElement).files?.[0];
    if (!f) throw new api.ApiError("NO_FILE", "choose a scene .json file first");
    if (f.size > MAX_SCENE_FILE) throw new api.ApiError("FILE_TOO_LARGE", "scene file is larger than 2 MB");
    let scene: unknown;
    try { scene = JSON.parse(await f.text()); } catch { throw new api.ApiError("BAD_FILE_FORMAT", "that file is not valid JSON"); }
    renderScene(await api.structScene({ scene }));
  }));
  $("st-sheet-grid").addEventListener("change", (ev) => { void onEdit(ev.target as HTMLElement); });
  $("st-undo").addEventListener("click", () => guard(async () => {
    if (!current) return;
    const sid = current.structure_id, view = await api.structUndo(sid);
    if (current?.structure_id === sid) renderSheet(view);
  }));
  $("st-export").addEventListener("click", () => guard(async () => {
    if (!current) return;
    const blob = new Blob([JSON.stringify(await api.structExport(current.structure_id), null, 2)], { type: "application/json" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "feature_sheet.json"; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }));
  $("st-import").addEventListener("change", () => guard(async () => {
    const f = ($("st-import") as HTMLInputElement).files?.[0];
    if (!f || !current) return;
    if (f.size > MAX_SCENE_FILE) throw new api.ApiError("FILE_TOO_LARGE", "sheet file is larger than 2 MB");
    let sheet: unknown;
    try { sheet = JSON.parse(await f.text()); } catch { throw new api.ApiError("BAD_FILE_FORMAT", "that file is not valid JSON"); }
    const sid = current.structure_id, view = await api.structImport(sid, sheet);
    if (current?.structure_id === sid) renderSheet(view);
  }));
  $("st-truth").addEventListener("change", () => { if (current) drawStructScene($("st-canvas") as HTMLCanvasElement, current, ($("st-truth") as HTMLInputElement).checked); });
  window.addEventListener("resize", () => { if (current && !$("structure").classList.contains("hidden")) drawStructScene($("st-canvas") as HTMLCanvasElement, current, ($("st-truth") as HTMLInputElement).checked); });
}

export function redrawStructure() {
  if (current) drawStructScene($("st-canvas") as HTMLCanvasElement, current, ($("st-truth") as HTMLInputElement).checked);
}
