// ITERATION_007: the "Structure (Part B)" tab: create or load a scene, preview it, edit the feature sheet.
import * as api from "./api";
import type { Analysis, FieldDef, Routes, Shore, SheetView, StructPayload } from "./api";
import { fitBounds, makeProjector, niceStep } from "./layout";
import { MATERIAL_FILL, ROUTE_COLOURS, hull2d, routeSummary, shoreSummary, STATUS_COLOUR, confidenceBand, fieldEditPayload, pct, rankingRow, sideOutlines, sourceLabel, whatIfSummary } from "./structure";
import { esc } from "./text";
import { MAX_PHOTO_BYTES, scaledSize, suggestionText, tilePatches, toBase64, type Perceived, type Tiled } from "./photo";
import * as ov from "./overlay";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const MAX_SCENE_FILE = 2 * 1024 * 1024;
let current: StructPayload | null = null;
let defs: FieldDef[] = [];
let analysis: Analysis | null = null;
let highlight: Set<string> = new Set();
let routes: Routes | null = null;
let shoring: Shore | null = null;

export function drawPlan(cv: HTMLCanvasElement, p: StructPayload, rt: Routes | null): void {
  const dpr = window.devicePixelRatio || 1, w = Math.max(cv.clientWidth, 60), h = Math.max(cv.clientHeight, 60);
  cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
  const g = cv.getContext("2d")!; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
  const feet = p.scene.elements.map((e) => ({ id: e.id, hull: hull2d(e.vertices.map((v) => [v[0], v[1]] as [number, number])), material: e.material }));
  const pts: [number, number][] = feet.flatMap((f) => f.hull);
  if (p.scene.cavity) pts.push([p.scene.cavity.min[0], p.scene.cavity.min[1]], [p.scene.cavity.max[0], p.scene.cavity.max[1]]);
  const b = fitBounds(pts, 0.1, 4), pr = makeProjector(b, w, h, { l: 14, r: 14, t: 26, b: 26 });
  g.font = "12px system-ui, sans-serif"; g.textBaseline = "middle"; g.fillStyle = "#e6edf3";
  g.fillText("PLAN VIEW: north ↑, east → (simulated scene). Lines = candidate routes, entry to victim", 8, 11);
  for (const f of feet) {
    g.beginPath(); f.hull.forEach(([x, y], i) => { const [px, py] = pr.toPx(x, y); i ? g.lineTo(px, py) : g.moveTo(px, py); }); g.closePath();
    g.fillStyle = MATERIAL_FILL[f.material] ?? "#8a94a0"; g.globalAlpha = 0.35; g.fill(); g.globalAlpha = 1; g.strokeStyle = "#0b0e12"; g.lineWidth = 1; g.stroke();
  }
  if (p.scene.cavity) { const [x0, y0] = pr.toPx(p.scene.cavity.min[0], p.scene.cavity.max[1]), [x1, y1] = pr.toPx(p.scene.cavity.max[0], p.scene.cavity.min[1]); g.setLineDash([6, 4]); g.strokeStyle = "#f4a261"; g.lineWidth = 2; g.strokeRect(x0, y0, x1 - x0, y1 - y0); g.setLineDash([]); }
  if (rt) {
    [...rt.routes].reverse().forEach((r) => {
      g.strokeStyle = ROUTE_COLOURS[(r.rank - 1) % ROUTE_COLOURS.length]; g.lineWidth = r.rank === 1 ? 4 : 2; g.globalAlpha = r.rank === 1 ? 1 : 0.8;
      g.beginPath(); r.points.forEach((q, i) => { const [px, py] = pr.toPx(q[0], q[1]); i ? g.lineTo(px, py) : g.moveTo(px, py); }); g.stroke(); g.globalAlpha = 1;
      const e = r.points[0]; const [ex, ey] = pr.toPx(e[0], e[1]); g.fillStyle = g.strokeStyle; g.fillText(`${r.rank}${r.labels?.includes("safest") ? " lowest risk" : ""}${r.labels?.includes("fastest") ? " fastest" : ""}`, ex + 4, ey);
    });
    const v = rt.victim_m; const [vx, vy] = pr.toPx(v[0], v[1]);
    g.strokeStyle = "#ff4d6d"; g.lineWidth = 2.5; g.beginPath(); g.moveTo(vx - 7, vy - 7); g.lineTo(vx + 7, vy + 7); g.moveTo(vx + 7, vy - 7); g.lineTo(vx - 7, vy + 7); g.stroke();
  }
  cv.dataset.routes = String(rt?.routes.length ?? 0);
}

export function drawStructScene(cv: HTMLCanvasElement, p: StructPayload, showTruth: boolean, an: Analysis | null = null, hl: Set<string> = new Set(), sh: Shore | null = null): void {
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
    const st = an?.elements.find((e) => e.id === o.id);
    if (st) { g.lineWidth = 4; g.strokeStyle = STATUS_COLOUR[st.status]; g.stroke(); }
    if (hl.has(o.id)) { g.setLineDash([5, 3]); g.lineWidth = 3; g.strokeStyle = "#ffffff"; g.stroke(); g.setLineDash([]); }
  }
  if (an) {
    for (const o of outs) {
      const st = an.elements.find((e) => e.id === o.id);
      if (!st || o.poly.length === 0) continue;
      const cx = o.poly.reduce((a, q) => a + q[0], 0) / o.poly.length, cz = o.poly.reduce((a, q) => a + q[1], 0) / o.poly.length;
      const [px, py] = pr.toPx(cx, cz);
      g.fillStyle = "#04121f"; g.fillText(`${st.rank}`, px - 4, py);
    }
    g.fillStyle = "#e6edf3"; g.fillText("outline: red = keystone, amber = watch, green = lower risk; number = removal order", 8, h - 22);
  }
  if (showTruth && p.truth) {
    for (const o of outs) if (crit.has(o.id) && o.poly.length) {
      const cx = o.poly.reduce((a, q) => a + q[0], 0) / o.poly.length, cz = o.poly.reduce((a, q) => a + q[1], 0) / o.poly.length;
      const [px, py] = pr.toPx(cx, cz); g.fillStyle = "#fff"; g.fillText(o.id, px - 14, py);
    }
  }
  if (sh) {
    for (const pin of sh.props) {
      const [px0, py0] = pr.toPx(pin.position_m[0], pin.position_m[2]), [, py1] = pr.toPx(pin.position_m[0], pin.position_m[2] - pin.height_m);
      g.strokeStyle = "#2dd4bf"; g.lineWidth = 4; g.beginPath(); g.moveTo(px0, py0); g.lineTo(px0, py1); g.stroke();
      g.fillStyle = "#2dd4bf"; g.fillText("prop", px0 + 5, (py0 + py1) / 2);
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
  cv.dataset.analysed = an ? String(an.elements.length) : "0";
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
  analysis = null; highlight = new Set(); routes = null; shoring = null;
  clearOverlay();
  $("st-shore-out").textContent = ""; $("st-shore-note").classList.add("hidden");
  $("st-plan").classList.add("hidden"); $("st-routes-out").textContent = ""; $("st-routes-list").innerHTML = "";
  for (const id of ["st-rank", "st-sens", "st-damage", "st-whatif-out", "st-status"]) $(id).innerHTML = "";
  ($("st-sh-el") as HTMLSelectElement).innerHTML = p.scene.elements.filter((e) => e.kind !== "block" || e.id.includes("slab") || e.id.includes("lintel")).concat(p.scene.elements.filter((e) => e.kind === "block" && !(e.id.includes("slab") || e.id.includes("lintel")))).map((e) => `<option value="${esc(e.id)}">${esc(e.id)}</option>`).join("");
  ($("st-wi-el") as HTMLSelectElement).innerHTML = p.scene.elements.map((e) => `<option value="${esc(e.id)}">${esc(e.id)}</option>`).join("");
  for (const id of ["st-analyze", "st-routes", "st-shore", "st-sh-el", "st-wi", "st-wi-el", "st-photo-run"]) ($(id) as HTMLButtonElement).disabled = false;
  $("st-photo-msg").textContent = ""; $("st-photo-list").innerHTML = ""; $("st-photo-note").textContent = "";
  redrawStructure();
  renderSheet(p.sheet);
}

// ---- ITERATION_014: the photo with the tiles that led to each suggestion drawn on it. The picture itself is never uploaded or
// stored; 32 x 32 tiles of it are sent to the local server for analysis. ----
let ovRun = 0;
let ovState: { model: ov.Model; w: number; h: number; focusClass: string | null; focusTile: number | null } | null = null;

function clearOverlay() {
  ovRun++; ovState = null;
  const fig = $("st-ov"); fig.hidden = true;
  for (const id of ["st-ov-tip", "st-ov-legend", "st-ov-status", "st-ov-caveat", "st-ov-rel", "st-ov-list"]) $(id).textContent = "";
  for (const id of ["st-ov-photo", "st-ov-layer"]) { const c = $(id) as HTMLCanvasElement; c.width = 1; c.height = 1; }
}
function redrawOverlay() {
  if (!ovState) return;
  const cv = $("st-ov-layer") as HTMLCanvasElement, ctx = cv.getContext("2d");
  if (!ctx) return;
  ov.draw(ctx, ovState.model, ovState.w, ovState.h, ovState.focusClass, ovState.focusTile);
  document.querySelectorAll("#st-photo-list li[data-field]").forEach((li) => li.setAttribute("aria-pressed", String(ovState!.focusClass !== null && (li as HTMLElement).dataset.cls === ovState!.focusClass)));
  document.querySelectorAll("#st-ov-list button").forEach((b) => b.classList.toggle("on", Number((b as HTMLElement).dataset.id) === ovState!.focusTile));
}
function showTile(id: number | null) {
  if (!ovState) return;
  ovState.focusTile = id;
  const hits = id === null ? undefined : ovState.model.byId.get(id);
  $("st-ov-tip").textContent = id !== null && hits ? ov.tileText(id, ovState.model.cols, hits) : "";
  redrawOverlay();
}
function renderOverlay(r: Perceived, photo: HTMLCanvasElement | null) {
  clearOverlay();
  const fig = $("st-ov");
  if (!photo) return;
  const run = ovRun;
  fig.hidden = false;
  const base = $("st-ov-photo") as HTMLCanvasElement, layer = $("st-ov-layer") as HTMLCanvasElement;
  base.width = layer.width = photo.width; base.height = layer.height = photo.height;
  try { base.getContext("2d")!.drawImage(photo, 0, 0); } catch { $("st-ov-status").textContent = "The picture overlay is unavailable in this browser; the suggestions below still apply."; return; }
  const o = r.overlay;
  if (!o || !Array.isArray(o.classes)) { $("st-ov-status").textContent = "Overlay not available for this answer."; $("st-ov-caveat").textContent = r.notice; return; }
  const model = ov.buildModel(o);
  if (run !== ovRun) return;
  ovState = { model, w: photo.width, h: photo.height, focusClass: null, focusTile: null };
  layer.setAttribute("aria-label", ov.ariaSummary(model));
  $("st-ov-caveat").textContent = o.caveat;
  $("st-ov-rel").textContent = ov.reliabilityText(o);
  const legend = $("st-ov-legend"); legend.textContent = "";
  for (const c of o.classes) {
    const st = ov.styleOf(c.class), line = document.createElement("div");
    const sw = document.createElement("span"); sw.className = "ov-sw";
    sw.style.background = st.pattern === "hatch" ? `repeating-linear-gradient(45deg, ${st.color} 0 2px, ${st.color}33 2px 6px)` : st.pattern === "cross" ? `repeating-linear-gradient(45deg, ${st.color} 0 1.5px, transparent 1.5px 6px), repeating-linear-gradient(-45deg, ${st.color} 0 1.5px, ${st.color}33 1.5px 6px)` : `radial-gradient(${st.color} 1.5px, ${st.color}33 2px) 0 0/6px 6px`;
    sw.style.border = `2px ${st.outline} ${st.color}`;
    line.append(sw, document.createTextNode(ov.legendLabel(c) + (c.shown ? ` - ${c.tiles.length} tiles shaded` : ` - not shown: ${c.reason}`)));
    legend.append(line);
  }
  $("st-ov-status").textContent = model.shown.length ? `Shaded: ${model.list.length} tile hit${model.list.length === 1 ? "" : "s"} on ${model.shown.length} class${model.shown.length === 1 ? "" : "es"} (${o.n_examined} of ${o.n_grid_cells} tiles examined).` : `No highlights: ${r.message}`;
  const list = $("st-ov-list"); list.textContent = "";
  for (const t of model.list) {
    const b = document.createElement("button"); b.type = "button"; b.className = "secondary";
    b.dataset.id = String(t.id); b.dataset.cls = t.cls; b.setAttribute("data-testid", "ov-tile");
    b.textContent = `${t.field.replace(/_/g, " ")}: row ${t.row + 1}, column ${t.col + 1}, tile probability ${t.p.toFixed(2)}`;
    list.append(b);
  }
  redrawOverlay();
}
function wireOverlay() {
  const layer = $("st-ov-layer") as HTMLCanvasElement;
  const at = (ev: MouseEvent): number | null => {
    if (!ovState) return null;
    const rc = layer.getBoundingClientRect();
    if (!(rc.width > 0)) return null;
    const scale = rc.width / ovState.w;
    const id = ov.hitTest(ev.clientX - rc.left, ev.clientY - rc.top, ovState.model.cols, ovState.model.rows, scale);
    return id !== null && ovState.model.byId.has(id) ? id : null;
  };
  layer.addEventListener("mousemove", (ev) => showTile(at(ev)));
  layer.addEventListener("mouseleave", () => showTile(null));
  layer.addEventListener("click", (ev) => showTile(at(ev)));
  $("st-ov-list").addEventListener("click", (ev) => { const b = (ev.target as HTMLElement).closest("button[data-id]") as HTMLElement | null; if (b) showTile(Number(b.dataset.id)); });
  $("st-ov-list").addEventListener("focusin", (ev) => { const b = (ev.target as HTMLElement).closest("button[data-id]") as HTMLElement | null; if (b) showTile(Number(b.dataset.id)); });
  const toggleClass = (li: HTMLElement) => {
    if (!ovState) return;
    const cls = li.dataset.cls ?? null;
    ovState.focusClass = cls && ovState.focusClass !== cls ? cls : null;
    redrawOverlay();
  };
  $("st-photo-list").addEventListener("click", (ev) => { const t = ev.target as HTMLElement; if (t.closest("button")) return; const li = t.closest("li[data-cls]") as HTMLElement | null; if (li) toggleClass(li); });
  $("st-photo-list").addEventListener("keydown", (ev) => { const e = ev as KeyboardEvent; const li = (e.target as HTMLElement).closest("li[data-cls]") as HTMLElement | null; if (li && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); toggleClass(li); } });
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && ovState) { ovState.focusClass = null; showTile(null); } });
}

function renderPerceived(sid: string, r: Perceived) {
  $("st-photo-msg").textContent = r.message + (r.quality.usable ? "" : ` (brightness ${r.quality.metrics.mean_luma}, contrast ${r.quality.metrics.contrast_std}, sharpness ${r.quality.metrics.sharpness})`);
  const shownCls = new Map((r.overlay?.classes ?? []).filter((c) => c.shown && c.tiles.length).map((c) => [c.field, c.class]));
  $("st-photo-list").innerHTML = r.suggestions.map((s) => `<li data-testid="photo-suggestion" data-status="${esc(s.status)}" data-field="${esc(s.field)}"${shownCls.has(s.field) ? ` data-cls="${esc(shownCls.get(s.field)!)}" tabindex="0" aria-pressed="false" title="show where on the photo"` : ""}>${esc(suggestionText(s))} `
    + (s.status === "suggested" ? `<button class="secondary" style="width:auto;padding:2px 8px;margin:0" data-testid="photo-accept" data-accept="${esc(s.field)}" data-value="${esc(JSON.stringify(s.value))}" data-conf="${esc(String(s.confidence))}">accept as AI value</button>` : "") + "</li>").join("")
    + r.observations.map((o) => `<li data-testid="photo-observation">${esc(o.text)}</li>`).join("");
  $("st-photo-note").textContent = r.notice;
  void sid;
}

function renderAnalysis(a: Analysis) {
  analysis = a; highlight = new Set();
  const rows = a.ranking.map((e) => ({ r: rankingRow(e), e }));
  $("st-rank").innerHTML = '<table><thead><tr><th>#</th><th>element</th><th>status</th><th>keystone in</th><th>drops</th><th>movement</th><th>reserve left</th><th>why</th></tr></thead><tbody>'
    + rows.map(({ r, e }) => `<tr data-testid="rank-row" data-id="${esc(r.id)}" data-status="${esc(e.status)}"><td>${esc(String(r.rank))}</td><td>${esc(r.id)}</td>`
      + `<td><span class="stat ${esc(e.status)}">${esc(r.status)}</span></td><td>${esc(r.share)}</td><td>${esc(r.dropped)}</td><td>${esc(r.movement)}</td><td>${esc(r.reserve)}</td><td>${esc(e.reason)}</td></tr>`).join("")
    + "</tbody></table>";
  const s = a.settings;
  $("st-status").textContent = `Done in ${a.elapsed_s} s: ${s.runs} runs, seed ${s.seed}, typical friction ${s.mu_nominal.toFixed(2)} (sampled ${s.mu_range_sampled[0]} to ${s.mu_range_sampled[1]}). `
    + `Red = keystone in at least ${pct(s.red_share)} of runs, amber = at least ${pct(s.amber_share)}. The intact scene stands in ${pct(a.intact_stands_share)} of runs.`
    + (a.intact_stands_share < 1 ? " WARNING: in the other runs the scene already loses pieces, so every element is flagged." : "");
  const top = Object.entries(a.sensitivity.top3_share).map(([i, v]) => `${esc(a.elements[Number(i)]?.id ?? i)} ${pct(v)}`).join(", ");
  $("st-sens").innerHTML = `Ranking sensitivity: the three lowest-risk elements stay in the top three in this share of ${esc(String(a.sensitivity.variants))} other friction and damage assumptions: ${top}.`;
  $("st-damage").innerHTML = (a.damage_applied.length
    ? "Damage factors applied (UNREVIEWED engineering assumptions, to be checked by a civil engineer): " + a.damage_applied.map((d) => `${esc(d.field)}=${esc(String(d.value))} x${esc(String(d.factor))} (${esc(d.source)}, conf ${esc(String(d.confidence))})`).join("; ")
    : "No damage factors applied (feature sheet empty or no matching values).")
    + ` Damage table status: ${esc(a.damage_table_status)}.`
    + (a.low_confidence_inputs.length ? ` Low-confidence AI inputs, treated conservatively: ${a.low_confidence_inputs.map(esc).join(", ")}.` : "");
  redrawStructure();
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
  wireOverlay();
  $("st-photo-run").addEventListener("click", () => guard(async () => {
    if (!current) return;
    const f = ($("st-photo-file") as HTMLInputElement).files?.[0];
    if (!f) throw new api.ApiError("NO_FILE", "choose a photo first");
    if (f.size > MAX_PHOTO_BYTES) throw new api.ApiError("FILE_TOO_LARGE", "photo is larger than 15 MB");
    if (!["image/png", "image/jpeg", "image/webp"].includes(f.type)) throw new api.ApiError("BAD_IMAGE", "use a PNG, JPEG or WebP photo");
    const thr = Number(($("st-photo-thr") as HTMLInputElement).value);
    if (!Number.isFinite(thr) || thr < 0.55 || thr > 0.99) throw new api.ApiError("BAD_PARAMETER", "minimum measured precision must be between 0.55 and 0.99");
    let bmp: ImageBitmap;
    try { bmp = await createImageBitmap(f); } catch { throw new api.ApiError("BAD_IMAGE", "that file could not be read as an image"); }
    if (bmp.width * bmp.height > 100e6) { bmp.close(); throw new api.ApiError("BAD_IMAGE", "that image is too large (over 100 megapixels)"); }
    const { w, h } = scaledSize(bmp.width, bmp.height);
    const cv = document.createElement("canvas"); cv.width = w; cv.height = h;
    const g = cv.getContext("2d", { willReadFrequently: true })!; g.fillStyle = "#808080"; g.fillRect(0, 0, w, h); /* transparent areas become neutral grey, not black */ g.drawImage(bmp, 0, 0, w, h); bmp.close();
    let tiles: Tiled;
    try { tiles = tilePatches(g.getImageData(0, 0, w, h).data, w, h); } catch (e) { throw new api.ApiError("BAD_IMAGE", (e as Error).message); }
    const sid = current.structure_id, btn = $("st-photo-run") as HTMLButtonElement;
    btn.disabled = true; $("st-photo-msg").textContent = "Reading the photo ...";
    try {
      clearOverlay(); // a failed or slow request must not leave the previous photo and its suggestions next to a new message
      $("st-photo-list").textContent = ""; $("st-photo-note").textContent = "";
      const run = ovRun;
      const r = await api.structPerceive(sid, { n_patches: tiles.n, patches_b64: toBase64(tiles.bytes), threshold: thr, grid_cols: tiles.cols, grid_rows: tiles.rows, tile_ids: tiles.ids });
      if (current?.structure_id === sid && run === ovRun) { renderPerceived(sid, r); renderOverlay(r, cv); }
    } finally { btn.disabled = false; }
  }));
  $("st-photo-list").addEventListener("click", (ev) => {
    const b = (ev.target as HTMLElement).closest("button[data-accept]") as HTMLButtonElement | null;
    if (!b || !current) return;
    void guard(async () => {
      const sid = current!.structure_id;
      const view = await api.structEdit(sid, { field: b.dataset.accept, value: JSON.parse(b.dataset.value ?? "null"), source: "ai", confidence: Number(b.dataset.conf), updated_by: "photo model" });
      if (current?.structure_id === sid) { renderSheet(view); b.disabled = true; b.textContent = "accepted"; }
    });
  });
  $("st-analyze").addEventListener("click", () => guard(async () => {
    if (!current) return;
    const sid = current.structure_id, btn = $("st-analyze") as HTMLButtonElement;
    const runs = Math.round(Number(($("st-runs") as HTMLInputElement).value));
    if (!Number.isFinite(runs) || runs < 10 || runs > 1000) throw new api.ApiError("BAD_PARAMETER", "runs must be a whole number from 10 to 1000");
    btn.disabled = true; $("st-status").textContent = "Analysing ... (each removal is solved at several friction values)";
    try {
      const a = await api.structAnalyze(sid, { runs, seed: 0 });
      if (current?.structure_id === sid) renderAnalysis(a);
    } finally { btn.disabled = false; }
  }));
  $("st-routes").addEventListener("click", () => guard(async () => {
    if (!current) return;
    const sid = current.structure_id, btn = $("st-routes") as HTMLButtonElement;
    const runs = Math.round(Number(($("st-runs") as HTMLInputElement).value));
    if (!Number.isFinite(runs) || runs < 10 || runs > 1000) throw new api.ApiError("BAD_PARAMETER", "runs must be a whole number from 10 to 1000");
    btn.disabled = true; $("st-routes-out").textContent = "Finding routes ... (the keystone analysis runs first)";
    try {
      const r = await api.structRoutes(sid, { runs, seed: 0, k: 5 });
      if (current?.structure_id !== sid) return;
      routes = r;
      $("st-plan").classList.remove("hidden");
      $("st-routes-out").textContent = `${r.message} ${r.notice} Clearance ${r.settings.width_m} m wide x ${r.settings.height_m} m high (assumed, not from a protocol; adjustable in the API). Exposure margin ${r.settings.exposure_margin_m} m is also assumed. Rescuer load on the surfaces is not modelled.`;
      $("st-routes-list").innerHTML = r.routes.length
        ? "<ol>" + r.routes.map((x) => `<li data-testid="route-row" data-rank="${esc(String(x.rank))}" style="color:${ROUTE_COLOURS[(x.rank - 1) % ROUTE_COLOURS.length]}"><span style="color:var(--fg)">${esc(routeSummary(x))} score ${esc(x.score.toFixed(3))} (lower is better)</span></li>`).join("") + "</ol>"
        : "<div data-testid=\"no-route\">No route found.</div>";
      redrawStructure();
    } finally { btn.disabled = false; }
  }));
  $("st-shore").addEventListener("click", () => guard(async () => {
    if (!current) return;
    const sid = current.structure_id, btn = $("st-shore") as HTMLButtonElement, id = ($("st-sh-el") as HTMLSelectElement).value;
    btn.disabled = true; $("st-shore-out").textContent = "Solving the beam model ...";
    try {
      const r = await api.structShore(sid, { element_id: id, rescuer_kg: 200, aftershock_pct: 10, target_fos: 2 });
      if (current?.structure_id !== sid) return;
      shoring = r;
      $("st-shore-out").textContent = `${r.summary} ${shoreSummary(r)} Load cases: ${r.settings.rescuer_kg} kg rescuer at the worst position, ${Math.round(r.settings.aftershock_fraction * 100)}% lateral aftershock, strength factor from the sheet ${r.settings.strength_factor.toFixed(2)}. ${r.settings.definition}.`;
      const n = $("st-shore-note"); n.classList.remove("hidden");
      n.textContent = `${r.notice} Strengths, prop capacity and loads are unreviewed assumptions. ${r.warnings.join(" ")}`;
      redrawStructure();
    } finally { btn.disabled = false; }
  }));
  $("st-wi").addEventListener("click", () => guard(async () => {
    if (!current) return;
    const sid = current.structure_id, id = ($("st-wi-el") as HTMLSelectElement).value;
    const w = await api.structWhatIf(sid, { element_id: id, mu: analysis?.settings.mu_nominal ?? 0.6 });
    if (current?.structure_id !== sid) return;
    $("st-whatif-out").textContent = whatIfSummary(w);
    highlight = new Set([w.removed, ...w.fallen]); redrawStructure();
  }));
  $("st-truth").addEventListener("change", () => { if (current) redrawStructure(); });
  window.addEventListener("resize", () => { if (current && !$("structure").classList.contains("hidden")) redrawStructure(); });
}

export function redrawStructure() {
  if (current) drawStructScene($("st-canvas") as HTMLCanvasElement, current, ($("st-truth") as HTMLInputElement).checked, analysis, highlight, shoring);
  if (current && routes) drawPlan($("st-plan") as HTMLCanvasElement, current, routes);
}
