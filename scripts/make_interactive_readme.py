#!/usr/bin/env python3
"""Generate docs/interactive-readme.html: one self-contained offline page (no CDN, no network) that explains SUB-SURFACE.

Every measured figure on the page is read from the recorded evaluation JSON files, never typed by hand
(docs/quality/eval_perception_images.json, eval_overlay.json). Part A and Part B figures are not copied here: the page
points to EVAL_REPORT.md, which is generated from its own JSON. Run: uv run python scripts/make_interactive_readme.py
"""

from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "interactive-readme.html"


def load(name: str) -> dict:
    return json.loads((ROOT / "docs" / "quality" / name).read_text())


def f2(v: float) -> str:
    return f"{v:.2f}"


def build() -> str:
    img, ovl = load("eval_perception_images.json"), load("eval_overlay.json")
    rows = []
    slider = []
    for cls, label in (("spalling", "Spalling"), ("exposed_rebar", "Exposed rebar"), ("corrosion_stain", "Corrosion")):
        t = img["classes"][cls]["test"]
        o = ovl["classes"][cls]
        lo, hi = t["precision_ci95"]
        olo, ohi = o["overlay_precision_ci95"]
        rows.append(
            f"<tr><td>{label}</td><td>{f2(t['precision'])} <span class=mut>({f2(lo)} to {f2(hi)})</span></td>"
            f"<td>{f2(t['recall'])}</td><td>{f2(o['overlay_precision'])} <span class=mut>({f2(olo)} to {f2(ohi)})</span></td>"
            f"<td>{f2(o['overlay_recall'])}</td></tr>"
        )
        slider.append({"label": label, "precision": round(t["precision"], 4)})
    n_photos = img["n_photos"]["test"]
    css = """
:root{--bg:#0e141b;--panel:#161d27;--line:#2a3441;--fg:#e6edf3;--mut:#8b98a8;--acc:#58a6ff;--warn:#e3b341;--ok:#3fb950}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 system-ui,-apple-system,Segoe UI,sans-serif}
header{padding:28px 24px 8px;max-width:980px;margin:auto}h1{margin:0;font-size:30px;letter-spacing:.5px}
.sub{color:var(--mut);margin:4px 0 12px}.warn{border:1px solid var(--warn);color:var(--warn);padding:8px 12px;border-radius:6px;margin:12px 0}
nav{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--line);z-index:5}
nav .in{max-width:980px;margin:auto;padding:0 24px;display:flex;gap:4px;flex-wrap:wrap}
nav button{background:none;border:0;color:var(--mut);padding:12px 14px;cursor:pointer;font:inherit;border-bottom:3px solid transparent}
nav button[aria-selected=true]{color:var(--fg);border-bottom-color:var(--acc)}nav button:focus-visible{outline:2px solid var(--acc)}
main{max-width:980px;margin:auto;padding:16px 24px 60px}section[hidden]{display:none}h2{margin:18px 0 8px}h3{margin:16px 0 6px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px 16px;margin:10px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}.mut{color:var(--mut)}code,pre{font:13px ui-monospace,Menlo,monospace}
pre{background:#0a0f15;border:1px solid var(--line);border-radius:6px;padding:10px 12px;overflow:auto;margin:6px 0}
.cmd{position:relative}.cmd button{position:absolute;right:6px;top:6px;font-size:12px}button.btn{background:#21303f;color:var(--fg);border:1px solid var(--line);border-radius:5px;padding:4px 10px;cursor:pointer}
button.btn:focus-visible{outline:2px solid var(--acc)}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left}th{color:var(--mut);font-weight:600}
.flow{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0}.node{background:#21303f;border:1px solid var(--line);color:var(--fg);padding:8px 12px;border-radius:6px;cursor:pointer;font:inherit}
.node[aria-pressed=true]{border-color:var(--acc);background:#1b3552}.arrow{color:var(--mut)}.node:focus-visible{outline:2px solid var(--acc)}
#why{min-height:5.5em}.pill{display:inline-block;border:1px solid var(--line);border-radius:99px;padding:0 8px;font-size:12px;color:var(--mut)}
.bar{height:10px;border-radius:5px;background:#21303f;overflow:hidden}.bar i{display:block;height:100%;background:var(--ok)}
.yes{color:var(--ok)}.no{color:var(--warn)}footer{color:var(--mut);padding:0 24px 30px;max-width:980px;margin:auto;font-size:13px}
"""
    parts = {
        "A": (
            "Part A: where is the survivor?",
            "Several seismic sensors on the surface listen. The program measures tiny arrival-time differences between "
            "sensors (GCC-PHAT) and solves for a position and depth (TDOA), with an uncertainty ellipse. A trained knock "
            "detector and a decoy test decide whether there is a candidate at all: an empty rubble pile with a running "
            "generator must give NO candidate.",
        ),
        "S": (
            "Scene and feature sheet",
            "A simulated rubble scene (or a scene file) is a set of blocks with contacts. The feature sheet records what a "
            "person (or the photo reader) sees: material, tilt, cracks, spalling, rebar, corrosion. Every value says who "
            "entered it and how sure they are; an AI value can never overwrite a person's.",
        ),
        "P": (
            "Photo reader",
            "Pick a photo of a surface. The browser cuts it into 32 x 32 tiles; a small CNN (plain NumPy at run time) scores "
            "each tile. A defect is suggested only if enough tiles agree, and the confidence shown is the precision that "
            "rule actually achieved on held-out photos. Cracks and materials are never filled from a photo.",
        ),
        "K": (
            "Keystones and removal ranking",
            "A rigid-block equilibrium solver removes each element in turn under many friction and damage assumptions and "
            "counts how often the rest of the structure moves: the elements that matter most are keystones. It is a "
            "screening estimate, not a displacement prediction.",
        ),
        "R": (
            "Cavity and routes",
            "The space around the victim is turned into a grid; A* finds entry routes and ranks them by length, clearance, "
            "exposure to loose pieces and the keystones they pass.",
        ),
        "F": (
            "Shoring and Factor of Safety",
            "A beam model (OpenSeesPy) adds props in stages and reports the lowest of bending, shear, prop and bearing "
            "capacity over demand, including a rescuer's weight. The target is 2.0; it is a target, not a certification.",
        ),
        "C": (
            "Commander screen",
            "One screen for the incident commander: candidate victim, keystones to avoid, ranked entry routes, the shoring "
            "proposal with its Factor of Safety, and the list of limitations. Results appear in a quick preliminary pass and "
            "are refined with more runs.",
        ),
    }
    flow_a = ["A", "S", "P", "K", "R", "F", "C"]
    nodes = "".join(
        f'<button class=node data-k="{k}" aria-pressed="false">{html.escape(parts[k][0])}</button>'
        + ("<span class=arrow aria-hidden=true>&rarr;</span>" if i < len(flow_a) - 1 else "")
        for i, k in enumerate(flow_a)
    )
    why = json.dumps({k: {"t": v[0], "d": v[1]} for k, v in parts.items()})
    cmds = [
        (
            "First time only (needs network once)",
            "uv sync\nnpm --prefix frontend install\nnpm --prefix frontend run build",
        ),
        (
            "Run the program (offline, loopback only)",
            "uv run python -m subsurface.api.app\n# open http://127.0.0.1:8765",
        ),
        ("Run the tests", "uv run pytest\nnpm --prefix frontend test\nnpm --prefix frontend run e2e"),
        (
            "Rebuild the photo model (optional; needs the CODEBRIM dataset, non-commercial, not in the repository)",
            "uv run python scripts/extract_codebrim.py\nuv run python scripts/train_perception.py",
        ),
        (
            "Regenerate the evaluation report and this page",
            "uv run python scripts/make_eval_report.py\nuv run python scripts/make_interactive_readme.py",
        ),
    ]
    cmd_html = "".join(
        f"<h3>{html.escape(t)}</h3><div class=cmd><pre>{html.escape(c)}</pre><button class=btn data-copy>Copy</button></div>"
        for t, c in cmds
    )
    body = f"""
<header><h1>SUB-SURFACE</h1>
<p class=sub>Zero-connectivity rescue decision support: where is the victim, and which way in is least bad? HackKumbh 2026, YCCE Nagpur.</p>
<div class=warn role=note>Decision-support prototype. Results come from simulated data and a few real photo datasets. Nothing here is a certified safety assessment; "lower risk" never means "safe".</div></header>
<nav aria-label="sections"><div class=in role=tablist>
<button role=tab data-t=overview aria-selected=true>Overview</button><button role=tab data-t=how aria-selected=false>How it works</button>
<button role=tab data-t=photo aria-selected=false>Photo reader</button><button role=tab data-t=run aria-selected=false>Run it</button>
<button role=tab data-t=limits aria-selected=false>Limits</button></div></nav>
<main>
<section id=overview><h2>What it is</h2>
<div class=grid>
<div class=card><h3>Part A: localise</h3><p>Seismic sensors on the surface give a victim position, depth and uncertainty, and reject decoys such as a running generator.</p></div>
<div class=card><h3>Part B: assess the structure</h3><p>Keystones, entry routes, shoring and a Factor of Safety for the rubble, from a scene plus what people (or a photo) report.</p></div>
<div class=card><h3>Offline by design</h3><p>No cloud, no CDN, no network call: it runs on one laptop, bound to the loopback address. All assets are vendored.</p></div>
</div>
<h2>Where to look first</h2>
<ul><li><code>EVAL_REPORT.md</code>: every measured figure, generated from recorded results, with what was not validated.</li>
<li><code>docs/development/DEMO_SCRIPT.md</code>: a three-minute demo.</li>
<li><code>docs/learning/CODEBASE_GUIDE.md</code>: how each part works, written to be defended to judges.</li>
<li><code>docs/development/Project_Status.md</code> and <code>DECISIONS.md</code>: what is done, and why it is built this way.</li></ul></section>

<section id=how hidden><h2>How it works (click a step)</h2>
<div class=flow role=group aria-label="pipeline">{nodes}</div>
<div class=card id=why aria-live=polite><span class=mut>Select a step to see what it does.</span></div>
<p class=mut>Part A and Part B are separate: Part B never changes the localisation code.</p></section>

<section id=photo hidden><h2>The photo reader, and why its numbers are what they are</h2>
<p>On <strong>{n_photos}</strong> held-out bridge photos (scored once, after the settings were fixed on separate photos):</p>
<table><thead><tr><th>Defect</th><th>Right when it says so (95% interval)</th><th>Defects it finds</th><th>Drawn tiles overlapping a real defect</th><th>Annotated tiles drawn</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
<p class=mut>Photo truth is a coarse annotated box, so these are rough proxies. Bridge photos only: collapsed buildings are not validated.</p>
<div class=card><h3>Try the confidence setting</h3>
<label for=thr>Minimum measured precision: <strong id=thrv>0.70</strong></label><br>
<input id=thr type=range min=0.55 max=0.99 step=0.01 value=0.70 style="width:100%">
<table><tbody id=thrt></tbody></table>
<p class=mut>A suggestion is offered only if the measured precision of its rule is at or above this setting. Above about 0.76 the spalling suggestion disappears; there is no way to make the model more sure than it was measured to be.</p></div>
<div class=card><h3>Three different numbers (never mixed)</h3>
<p><span class=pill>tile probability</span> one 32 x 32 tile's model output (shown on hover).<br>
<span class=pill>photo-level precision</span> how often a suggestion for a whole photo was right (legend and suggestion list).<br>
<span class=pill>overlay reliability</span> how often a drawn tile overlaps a real defect (under the picture).</p></div>
<div class=card><h3>What it will not do</h3><ul>
<li class=no>Cracks are not detected from photos; efflorescence is never suggested.</li>
<li class=no>"Not seen" is never turned into "none": the model misses most defects.</li>
<li class=no>Material is never filled from a photo (its head was trained on simulated patches only).</li>
<li class=no>Unshaded does not mean undamaged.</li></ul></div></section>

<section id=run hidden><h2>Run it</h2>{cmd_html}
<p class=mut>The photo reader needs the trained model file (<code>models/perception_v1.npz</code>, not in the repository); without it the rest of the program works and the reader says the model is missing.</p></section>

<section id=limits hidden><h2>Limits, plainly</h2><div class=card><ul>
<li>Targets (2 to 8 m depth, FoS at least 2.0 after shoring, keystone removal over 5 cm) are targets until measured: see <code>EVAL_REPORT.md</code>.</li>
<li>Rubble scenes are simulated. Nothing has been validated on real collapsed buildings or with real sensors.</li>
<li>Datasets used for the photo reader (CODEBRIM) and the knock detector (ESC-50) are non-commercial and are not in the repository.</li>
<li>Hidden damage cannot be seen; the feature sheet covers surface features only.</li>
<li>A person confirms or overrides every value. The program supports a decision; it does not make one.</li></ul></div></section>
</main>
<footer>Generated by <code>scripts/make_interactive_readme.py</code> from the recorded evaluation files. Works offline: this page loads nothing from the network.</footer>
"""
    js = """
const WHY=__WHY__, SL=__SL__;
const $=(s)=>document.querySelector(s);
document.querySelectorAll('nav [role=tab]').forEach(b=>b.addEventListener('click',()=>{
  document.querySelectorAll('nav [role=tab]').forEach(x=>x.setAttribute('aria-selected',String(x===b)));
  document.querySelectorAll('main section').forEach(s=>s.hidden=s.id!==b.dataset.t);
}));
document.querySelectorAll('.node').forEach(n=>n.addEventListener('click',()=>{
  document.querySelectorAll('.node').forEach(x=>x.setAttribute('aria-pressed',String(x===n)));
  const w=WHY[n.dataset.k],box=$('#why');box.textContent='';
  const h=document.createElement('strong');h.textContent=w.t;box.append(h,document.createElement('br'),document.createTextNode(w.d));
}));
const thr=$('#thr');function upd(){const v=+thr.value;$('#thrv').textContent=v.toFixed(2);const t=$('#thrt');t.textContent='';
  SL.forEach(s=>{const ok=s.precision>=v;const tr=document.createElement('tr');
    const a=document.createElement('td');a.textContent=s.label;
    const b=document.createElement('td');b.textContent='measured precision '+s.precision.toFixed(2);
    const c=document.createElement('td');c.textContent=ok?'offered as a suggestion':'not offered: ask the soldier';c.className=ok?'yes':'no';
    tr.append(a,b,c);t.append(tr);});}
thr.addEventListener('input',upd);upd();
document.querySelectorAll('[data-copy]').forEach(b=>b.addEventListener('click',async()=>{
  const txt=b.previousElementSibling.textContent;
  try{await navigator.clipboard.writeText(txt);b.textContent='Copied';}catch{const r=document.createRange();r.selectNodeContents(b.previousElementSibling);const s=getSelection();s.removeAllRanges();s.addRange(r);b.textContent='Selected: press copy';}
  setTimeout(()=>b.textContent='Copy',1500);
}));
""".replace("__WHY__", why).replace("__SL__", json.dumps(slider))
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>SUB-SURFACE: interactive README</title><style>"
        + css
        + "</style></head><body>"
        + body
        + "<script>"
        + js
        + "</script></body></html>\n"
    )


if __name__ == "__main__":
    OUT.write_text(build())
    print(f"{OUT.relative_to(ROOT)} written ({OUT.stat().st_size} bytes)")
