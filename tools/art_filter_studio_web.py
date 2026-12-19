#!/usr/bin/env python3
"""Local web GUI for the Art Filter Studio (no dependencies).

  python3 tools/art_filter_studio_web.py            # opens your browser
  python3 tools/art_filter_studio_web.py --no-browser --port 8765

Serves a small single-page editor on 127.0.0.1: browse the built-in Art
Filters, shape their tone curve, edit colour parameters / matrix / registers,
then build and verify a checksum-valid firmware.  Data-only: no code patches.
"""
import argparse
import json
import os
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import art_filter_dump as afd  # noqa: E402
import art_filter_effects as afe  # noqa: E402
import art_filter_studio as studio  # noqa: E402
import patch_art_styles as pas  # noqa: E402

INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Art Filter Studio</title>
<style>
  :root { color-scheme: dark; --bg:#0f1218; --panel:#151a23; --panel2:#1b2230;
          --line:#26303f; --text:#d7deea; --dim:#8b96a8; --accent:#3b82f6;
          --warn:#d9a441; --bad:#e46a6a; --good:#57c785; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--text);
         font:14px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
  header { display:flex; align-items:baseline; gap:14px; padding:12px 18px;
           border-bottom:1px solid var(--line); background:var(--panel); }
  header h1 { font-size:17px; margin:0; letter-spacing:.2px; }
  header .sub { color:var(--dim); font-size:12px; overflow:hidden;
                text-overflow:ellipsis; white-space:nowrap; }
  #app { display:grid; grid-template-columns:250px 1fr; height:calc(100vh - 104px); }
  aside { border-right:1px solid var(--line); background:var(--panel);
          display:flex; flex-direction:column; min-height:0; }
  aside input { margin:10px; }
  #filters { list-style:none; margin:0; padding:0 6px 10px; overflow:auto; flex:1; }
  #filters li { padding:5px 9px; border-radius:6px; cursor:pointer;
                color:var(--text); white-space:nowrap; overflow:hidden;
                text-overflow:ellipsis; }
  #filters li:hover { background:var(--panel2); }
  #filters li.active { background:var(--accent); color:white; }
  main { padding:14px 18px; overflow:auto; min-height:0; }
  .title-row { display:flex; align-items:baseline; gap:12px; }
  .title-row h2 { margin:0; font-size:18px; }
  .key { color:var(--dim); font:12px ui-monospace, SFMono-Regular, Menlo, monospace; }
  #shared { color:var(--warn); font-size:12px; min-height:17px; margin:3px 0 8px; }
  .tabs { display:flex; gap:4px; border-bottom:1px solid var(--line);
          margin-bottom:12px; }
  .tabs button { background:none; border:none; color:var(--dim); padding:7px 11px;
                 cursor:pointer; border-bottom:2px solid transparent; font:inherit; }
  .tabs button.active { color:var(--text); border-bottom-color:var(--accent); }
  .tab { display:none; }
  .tab.active { display:block; }
  .toolbar { display:flex; gap:6px; align-items:center; flex-wrap:wrap;
             margin-bottom:8px; }
  .toolbar .grow { flex:1; }
  button { background:var(--panel2); color:var(--text); border:1px solid var(--line);
           border-radius:6px; padding:5px 11px; cursor:pointer; font:inherit; }
  button:hover { border-color:#3b4a61; }
  button.primary { background:var(--accent); border-color:var(--accent); color:white; }
  button:disabled { opacity:.45; cursor:default; }
  select, input[type=text], input[type=number] { background:var(--panel2);
    color:var(--text); border:1px solid var(--line); border-radius:6px;
    padding:5px 8px; font:inherit; }
  input:disabled { opacity:.4; }
  #curve { width:100%; max-width:820px; height:auto; display:block;
           border:1px solid var(--line); border-radius:8px; cursor:crosshair;
           background:#121722; touch-action:none; }
  .stats { color:var(--dim); font:12px ui-monospace, SFMono-Regular, Menlo,
           monospace; margin-top:6px; }
  .hint, .warn { color:var(--dim); font-size:12px; }
  .warn { color:var(--warn); }
  h3 { font-size:13px; text-transform:uppercase; letter-spacing:.6px;
       color:var(--dim); margin:16px 0 6px; }
  .row { display:flex; gap:10px; align-items:center; margin:5px 0; }
  .row > label { width:18px; color:var(--dim); }
  .inputs { display:flex; gap:5px; flex-wrap:wrap; }
  .inputs input { width:72px; }
  .grid8 { max-width:720px; }
  .grid8 input { width:84px; font-family:ui-monospace, SFMono-Regular, Menlo,
                 monospace; font-size:12px; }
  .effect { display:flex; gap:10px; align-items:flex-start; padding:8px 10px;
            border:1px solid var(--line); border-radius:7px; margin:6px 0;
            background:var(--panel); cursor:pointer; max-width:760px; }
  .effect input { margin-top:3px; }
  .effect .who { color:var(--warn); font-size:12px; }
  .effect .what { color:var(--dim); font-size:12px; display:block; }
  .status { margin-top:12px; min-height:20px; font-size:13px; color:var(--dim); }
  .status.bad { color:var(--bad); }
  .status.good { color:var(--good); }
  footer { display:flex; gap:8px; align-items:center; padding:8px 18px;
           border-top:1px solid var(--line); background:var(--panel);
           height:52px; }
  footer input { flex:1; min-width:120px; }
  footer input#verify-bin { flex:1; }
</style>
</head>
<body>
<header>
  <h1>Art Filter Studio</h1>
  <div class="sub" id="fw">loading firmware...</div>
</header>
<div id="app">
  <aside>
    <input id="search" type="text" placeholder="Search filters...">
    <ul id="filters"></ul>
  </aside>
  <main>
    <div class="title-row">
      <h2 id="title">Select a filter</h2>
      <span class="key" id="key"></span>
    </div>
    <div id="shared"></div>
    <nav class="tabs">
      <button data-tab="curve" class="active">Tone curve</button>
      <button data-tab="colour">Parameters</button>
      <button data-tab="registers">Registers</button>
      <button data-tab="effects">Effects</button>
    </nav>
    <section id="tab-curve" class="tab active">
      <div class="toolbar">
        <select id="preset"></select>
        <button id="apply-preset">Apply preset</button>
        <button id="stock">Stock</button>
        <button id="linear">Linear</button>
        <span class="grow"></span>
        <button id="apply-curve" class="primary">Apply curve</button>
      </div>
      <canvas id="curve" width="820" height="430"></canvas>
      <div class="stats" id="curve-stats"></div>
      <p class="hint">Click to add a point, drag to shape it, right-click to
        remove. Grey = stock, blue = edited.</p>
    </section>
    <section id="tab-colour" class="tab">
      <h3>Colour parameters A / B <span class="warn">(visual meaning unproven)</span></h3>
      <div class="row"><label>A</label><div class="inputs" id="a-inputs"></div></div>
      <div class="row"><label>B</label><div class="inputs" id="b-inputs"></div></div>
      <div class="hint">A0-A5 then B0-B5, written as raw s16 to request +100..+122.</div>
      <h3>Colour matrix <span class="warn">(Pop Art only, 256 = 1.0)</span></h3>
      <div class="row"><label></label><div class="inputs" id="m-inputs"></div></div>
      <h3>Coefficient windows <span class="warn">(read-only, 12 groups)</span></h3>
      <div class="stats" id="coeffs"></div>
      <button id="apply-values" class="primary">Apply values</button>
    </section>
    <section id="tab-registers" class="tab">
      <h3>Register words <span class="warn">(16 x 24-bit, experimental)</span></h3>
      <div class="inputs grid8" id="r-inputs"></div>
      <button id="apply-registers" class="primary">Apply registers</button>
      <p class="hint">Hex (0x.. or a-f digits) or decimal. Their visual meaning
        is not decoded.</p>
    </section>
    <section id="tab-effects" class="tab">
      <h3>Effect modules <span class="warn">(experimental code patches)</span></h3>
      <div id="effects"></div>
      <p class="hint">Unchecking disables that effect's processing modules for
        every filter that uses them; tone and colour stay. Each toggle needs a
        camera test.</p>
      <div class="stats" id="not-decoded"></div>
    </section>
    <div class="status" id="status"></div>
  </main>
</div>
<footer>
  <input id="out" type="text" value="build/E1399999_ArtStudio.BIN">
  <button id="build">Build firmware</button>
  <input id="verify-bin" type="text" placeholder="built firmware to verify">
  <button id="verify">Verify</button>
</footer>
<script>
"use strict";
const $ = (id) => document.getElementById(id);
const state = { filters: [], presets: {}, effects: [], current: null,
                data: null, points: [], drag: null, dirty: false };

function setStatus(text, kind) {
  const el = $("status");
  el.textContent = text;
  el.className = "status" + (kind ? " " + kind : "");
}

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  };
  const res = await fetch(path, opts);
  const data = await res.json();
  if (!res.ok || data.error) throw new Error(data.error || res.statusText);
  return data;
}

async function loadState() {
  const s = await api("/api/state");
  $("fw").textContent = "firmware " + s.firmware + "  ·  version " + s.version +
    "  ·  " + s.edits + " filter edit(s)  ·  " + s.config;
  state.filters = s.filters;
  state.presets = s.presets;
  state.effects = s.effects;
  renderEffects();
  $("not-decoded").textContent = "not decoded yet: " + s.not_decoded.map(
    x => x.label + " - " + x.why).join("   ·   ");
  $("out").value = s.default_out;
  const preset = $("preset");
  for (const name of Object.keys(state.presets)) {
    const opt = document.createElement("option");
    opt.value = name; opt.textContent = name;
    preset.appendChild(opt);
  }
  preset.value = "contrast";
  renderFilters();
}

function renderFilters() {
  const q = $("search").value.trim().toLowerCase();
  const ul = $("filters");
  ul.innerHTML = "";
  for (const f of state.filters) {
    if (q && !f.title.toLowerCase().includes(q) && !f.id.includes(q)) continue;
    const li = document.createElement("li");
    li.textContent = f.title;
    li.title = f.title + "  " + f.key;
    if (state.current === f.id) li.classList.add("active");
    li.addEventListener("click", () => selectFilter(f.id));
    ul.appendChild(li);
  }
}

async function selectFilter(id) {
  state.current = id;
  renderFilters();
  await refreshFilter();
}

async function refreshFilter() {
  if (!state.current) return;
  const d = await api("/api/filter?id=" + encodeURIComponent(state.current));
  state.data = d;
  $("title").textContent = d.title;
  $("key").textContent = d.key;
  renderShared(d);
  initCurve(d);
  renderColour(d);
  renderRegisters(d);
  renderCoefficients(d);
}

function renderShared(d) {
  const bits = [];
  const add = (label, f) => {
    if (f && f.shared && f.shared.length) {
      const names = f.shared.slice(0, 4).join(", ") +
        (f.shared.length > 4 ? ", ... (" + (f.shared.length - 4) + " more)" : "");
      bits.push(label + " shared with " + names);
    }
  };
  add("curve", d.curve); add("colour A", d.colour_a);
  add("colour B", d.colour_b); add("matrix", d.matrix);
  add("registers", d.register);
  $("shared").textContent = bits.join("   ·   ");
}

/* ---------------------------------------------------------- curve */

const canvas = $("curve");
const ctx = canvas.getContext("2d");

function samplePoints(values, n) {
  const pts = [];
  for (let i = 0; i < n; i++) {
    const x = Math.round(i * 255 / (n - 1));
    pts.push([x, Math.round(values[x] * 255 / 1023)]);
  }
  return pts;
}

function initCurve(d) {
  const c = d.curve;
  state.dirty = false;
  if (!c.editable) {
    state.points = [[0, 0], [255, 255]];
    setStatus("This filter has a conditional curve; it cannot be edited here.", "bad");
  } else {
    state.points = samplePoints(c.edit || c.stock, 17);
    $("apply-curve").disabled = false;
  }
  drawCurve();
}

function toCanvas(x, y) {
  const m = 44, w = canvas.width, h = canvas.height;
  return [m + x / 255 * (w - m - 18), h - m - y / 255 * (h - m - 18)];
}

function fromCanvas(cx, cy) {
  const m = 44, w = canvas.width, h = canvas.height;
  const x = (cx - m) / (w - m - 18) * 255;
  const y = (h - m - cy) / (h - m - 18) * 255;
  return [Math.max(0, Math.min(255, Math.round(x))),
          Math.max(0, Math.min(255, Math.round(y)))];
}

function previewValues() {
  const out = new Array(256).fill(0);
  const pts = state.points;
  for (let x = 0; x < 256; x++) {
    let i = 0;
    while (i < pts.length - 2 && pts[i + 1][0] < x) i++;
    const p = pts[i], q = pts[i + 1] || p;
    const t = q[0] === p[0] ? 0 : (x - p[0]) / (q[0] - p[0]);
    out[x] = Math.max(0, Math.min(255, p[1] + t * (q[1] - p[1])));
  }
  return out;
}

function drawCurve() {
  const d = state.data;
  if (!d) return;
  const w = canvas.width, h = canvas.height, m = 44;
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#121722"; ctx.fillRect(0, 0, w, h);
  ctx.strokeStyle = "#232a36"; ctx.lineWidth = 1;
  for (let v = 0; v <= 255; v += 32) {
    const [gx] = toCanvas(v, 0);
    const [, gy] = toCanvas(0, v);
    ctx.beginPath(); ctx.moveTo(gx, 16); ctx.lineTo(gx, h - m); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(m, gy); ctx.lineTo(w - 18, gy); ctx.stroke();
  }
  ctx.fillStyle = "#6b7280"; ctx.font = "11px ui-monospace, Menlo, monospace";
  ctx.fillText("0", m - 18, h - m + 4);
  ctx.fillText("255", m - 30, 20);

  if (d.curve.stock) drawValues(d.curve.stock, "#6b7280", 2);
  if (d.curve.edit && !state.dirty) {
    drawValues(d.curve.edit, "#3b82f6", 2);
  } else {
    drawPolyline(previewValues(), "#3b82f6", 2);
  }
  for (const p of state.points) {
    const [x, y] = toCanvas(p[0], p[1]);
    ctx.beginPath(); ctx.arc(x, y, 4, 0, Math.PI * 2);
    ctx.fillStyle = "#0f1218"; ctx.fill();
    ctx.strokeStyle = "#3b82f6"; ctx.lineWidth = 2; ctx.stroke();
  }
  const vals = previewValues().map(v => Math.round(v * 1023 / 255));
  const sorted = [...vals].sort((a, b) => a - b);
  const p5 = sorted[12], p95 = sorted[242];
  $("curve-stats").textContent =
    "edited  black " + vals[0] + "  mid " + vals[128] + "  white " + vals[255] +
    "  contrast " + (p95 - p5) +
    (d.curve.editable ? "" : "   (conditional curve - not editable)");
}

function drawValues(values, colour, width) {
  const pts = values.map((v, i) => [i, v * 255 / 1023]);
  drawPolyline(pts, colour, width);
}

function drawPolyline(values, colour, width) {
  ctx.beginPath();
  values.forEach((v, i) => {
    const [x, y] = toCanvas(i, v);
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.strokeStyle = colour; ctx.lineWidth = width; ctx.stroke();
}

function nearestPoint(cx, cy) {
  for (let i = 0; i < state.points.length; i++) {
    const [x, y] = toCanvas(state.points[i][0], state.points[i][1]);
    if ((x - cx) ** 2 + (y - cy) ** 2 <= 100) return i;
  }
  return null;
}

function canvasPos(e) {
  const rect = canvas.getBoundingClientRect();
  return [(e.clientX - rect.left) * canvas.width / rect.width,
          (e.clientY - rect.top) * canvas.height / rect.height];
}

canvas.addEventListener("contextmenu", e => e.preventDefault());
canvas.addEventListener("mousedown", e => {
  if (!state.data || !state.data.curve.editable) return;
  const [cx, cy] = canvasPos(e);
  const i = nearestPoint(cx, cy);
  if (e.button === 2) {
    if (i !== null && i > 0 && i < state.points.length - 1) {
      state.points.splice(i, 1); state.dirty = true; drawCurve();
    }
    return;
  }
  if (e.button !== 0) return;
  if (i === null) {
    const p = fromCanvas(cx, cy);
    state.points.push(p);
    state.points.sort((a, b) => a[0] - b[0]);
    state.drag = state.points.findIndex(q => q[0] === p[0] && q[1] === p[1]);
  } else {
    state.drag = i;
  }
  state.dirty = true;
  drawCurve();
});
canvas.addEventListener("mousemove", e => {
  if (state.drag === null) return;
  const [cx, cy] = canvasPos(e);
  let [x, y] = fromCanvas(cx, cy);
  const p = state.points[state.drag];
  if (state.drag === 0) x = 0;
  else if (state.drag === state.points.length - 1) x = 255;
  else x = Math.max(state.points[state.drag - 1][0] + 1,
                   Math.min(state.points[state.drag + 1][0] - 1, x));
  p[0] = x; p[1] = y;
  drawCurve();
});
canvas.addEventListener("mouseup", () => { state.drag = null; });
canvas.addEventListener("mouseleave", () => { state.drag = null; });

$("apply-preset").addEventListener("click", () => {
  const preset = state.presets[$("preset").value];
  if (!preset || !state.data || !state.data.curve.editable) return;
  state.points = preset.points.split(" ").map(pair => {
    const [x, y] = pair.split(":").map(Number);
    return [x, y];
  });
  state.dirty = true;
  drawCurve();
});
$("stock").addEventListener("click", () => {
  if (!state.data || !state.data.curve.editable) return;
  state.points = samplePoints(state.data.curve.stock, 17);
  state.dirty = true;
  drawCurve();
});
$("linear").addEventListener("click", () => {
  state.points = [[0, 0], [255, 255]];
  state.dirty = true;
  drawCurve();
});
$("apply-curve").addEventListener("click", async () => {
  if (!state.data || !state.data.curve.editable) return;
  try {
    const points = state.points.map(p => p[0] + ":" + p[1]).join(" ");
    const d = await api("/api/curve", { id: state.current, points });
    state.data = d;
    initCurve(d);
    setStatus("curve applied to " + d.title, "good");
  } catch (err) { setStatus(err.message, "bad"); }
});

/* ---------------------------------------------------------- values */

function fillInputs(containerId, field, n, type, prefix) {
  const box = $(containerId);
  box.innerHTML = "";
  if (!field) return;
  const values = field.edit || field.stock || new Array(n).fill("");
  for (let i = 0; i < n; i++) {
    const input = document.createElement("input");
    input.type = type;
    input.value = values[i] === undefined ? "" : values[i];
    input.disabled = !field.editable;
    input.title = prefix + i;
    input.setAttribute("aria-label", prefix + i);
    box.appendChild(input);
  }
}

function readInputs(containerId, parser) {
  return [...$(containerId).querySelectorAll("input")].map(
    input => parser(input.value));
}

function renderColour(d) {
  fillInputs("a-inputs", d.colour_a, 6, "number", "A");
  fillInputs("b-inputs", d.colour_b, 6, "number", "B");
  fillInputs("m-inputs", d.matrix, 9, "number", "M");
}

function renderRegisters(d) {
  fillInputs("r-inputs", d.register, 16, "text", "W");
}

function renderCoefficients(d) {
  $("coeffs").textContent = d.coefficients.map(
    (t, i) => "G" + i + " (" + t.join(", ") + ")").join("   ");
}

function renderEffects() {
  const box = $("effects");
  box.innerHTML = "";
  for (const e of state.effects) {
    const row = document.createElement("label");
    row.className = "effect";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = e.enabled;
    cb.addEventListener("change", async () => {
      const wanted = cb.checked;
      try {
        state.effects = await api("/api/effects", { id: e.id, enabled: wanted });
        renderEffects();
        setStatus((wanted ? "enabled " : "disabled ") + e.label, "good");
      } catch (err) {
        cb.checked = !wanted;
        setStatus(err.message, "bad");
      }
    });
    const text = document.createElement("div");
    const title = document.createElement("div");
    const strong = document.createElement("b");
    strong.textContent = e.label;
    const who = document.createElement("span");
    who.className = "who";
    who.textContent = "  " + e.targets;
    title.appendChild(strong);
    title.appendChild(who);
    const what = document.createElement("span");
    what.className = "what";
    what.textContent = e.summary;
    text.appendChild(title);
    text.appendChild(what);
    row.appendChild(cb);
    row.appendChild(text);
    box.appendChild(row);
  }
}

async function postValues(field, values) {
  const d = await api("/api/values", { id: state.current, field, values });
  state.data = d;
}

$("apply-values").addEventListener("click", async () => {
  try {
    if (state.data.matrix) {
      await postValues("matrix", readInputs("m-inputs", Number));
    }
    if (state.data.colour_a.editable) {
      await postValues("colour_a", readInputs("a-inputs", Number));
      await postValues("colour_b", readInputs("b-inputs", Number));
    }
    renderColour(state.data);
    setStatus("values applied to " + state.data.title, "good");
  } catch (err) { setStatus(err.message, "bad"); }
});

$("apply-registers").addEventListener("click", async () => {
  try {
    const values = readInputs("r-inputs", v => {
      const s = v.trim().toLowerCase();
      if (s.startsWith("0x")) return parseInt(s, 16);
      if (/[a-f]/.test(s)) return parseInt(s, 16);
      return parseInt(s, 10);
    });
    await postValues("register_words", values);
    renderRegisters(state.data);
    setStatus("registers applied to " + state.data.title, "good");
  } catch (err) { setStatus(err.message, "bad"); }
});

/* ---------------------------------------------------------- build */

$("build").addEventListener("click", async () => {
  try {
    setStatus("building " + $("out").value + " ...");
    const r = await api("/api/build", { out: $("out").value.trim() });
    $("verify-bin").value = r.out;
    setStatus("built " + r.out + "  ·  version " + r.version +
              "  ·  sha256 " + r.sha256.slice(0, 20) + "…", "good");
  } catch (err) { setStatus(err.message, "bad"); }
});

$("verify").addEventListener("click", async () => {
  try {
    const r = await api("/api/verify", { bin: $("verify-bin").value.trim() });
    if (r.ok) setStatus("all edits present in " + $("verify-bin").value, "good");
    else setStatus("verify failed: " + r.failures.map(f => f.join(" - ")).join("; "), "bad");
  } catch (err) { setStatus(err.message, "bad"); }
});

$("search").addEventListener("input", renderFilters);

document.querySelectorAll(".tabs button").forEach(button => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".tabs button").forEach(
      b => b.classList.toggle("active", b === button));
    document.querySelectorAll(".tab").forEach(
      tab => tab.classList.toggle("active", tab.id === "tab-" + button.dataset.tab));
    if (button.dataset.tab === "curve") drawCurve();
  });
});

loadState().then(() => {
  if (state.filters.length) selectFilter(state.filters[0].id);
}).catch(err => setStatus(err.message, "bad"));
</script>
</body>
</html>
"""


class Studio:
    """Firmware + pending edits, shared by all HTTP requests."""

    def __init__(self, firmware, config):
        self.firmware = firmware
        self.config = config
        self.blocks = studio.load_blocks(firmware)
        self.main = self.blocks[0]["plain"]
        self.cfg = studio.load_config(config)

    def state(self):
        return {
            "firmware": self.firmware,
            "version": "%#06x" % studio.version_of(self.blocks),
            "config": self.config,
            "edits": len(self.cfg),
            "default_out": studio.DEFAULT_OUT,
            "presets": {name: {"points": points, "desc": desc}
                        for name, (points, desc) in studio.PRESETS.items()},
            "filters": [{"id": studio.key_name(k), "title": pas.title(k),
                         "key": pas.key_str(k)} for k in pas.all_keys()],
            "effects": [{"id": eid, "label": meta["label"],
                         "targets": meta["targets"],
                         "summary": meta["summary"],
                         "enabled": self.cfg.effects.get(eid, True)}
                        for eid, meta in afe.EFFECTS.items()],
            "not_decoded": [{"label": label, "why": why}
                            for label, why in afe.NOT_DECODED],
        }

    def _table(self, field, key):
        addr = studio.TABLE_FNS[field](key)
        return None if addr is None else "%#x" % addr

    def _field(self, field, key, spec):
        values = studio.read_field(self.main, key, field)
        return {
            "editable": studio.TABLE_FNS[field](key) is not None,
            "addr": self._table(field, key),
            "stock": values,
            "edit": spec.get(field),
            "shared": [pas.title(u) for u in studio.table_users(field, key)],
        }

    def filter_data(self, ident):
        key = studio.resolve_filter(ident)
        spec = self.cfg.get(key, {})
        data = {"id": studio.key_name(key), "title": pas.title(key),
                "key": pas.key_str(key)}

        curve = self._field("curve", key, spec)
        if pas.curve_table(key) is None:
            curve["stock"] = None
        data["curve"] = curve

        if afd.A.get(key) == "zero":
            data["colour_a"] = {"editable": False, "stock": None,
                                "edit": spec.get("colour_a"), "shared": []}
            data["colour_b"] = {"editable": False, "stock": None,
                                "edit": spec.get("colour_b"), "shared": []}
        else:
            data["colour_a"] = self._field("colour_a", key, spec)
            data["colour_b"] = self._field("colour_b", key, spec)

        for name in ("matrix", "register"):
            field = "matrix" if name == "matrix" else "register_words"
            data[name] = (self._field(field, key, spec)
                          if studio.TABLE_FNS[field](key) is not None else None)
        rec = pas.coeff_record(key)
        block = pas.coeff_block(self.main, rec)
        data["coefficients"] = [list(t) for t in
                                pas.coeff_windows(self.main, block)]
        return data

    def apply_curve(self, ident, points):
        key = studio.resolve_filter(ident)
        studio.set_field(self.cfg, key, "curve", pas.parse_curve(points))
        studio.save_config(self.config, self.cfg)
        return self.filter_data(ident)

    def apply_values(self, ident, field, values):
        key = studio.resolve_filter(ident)
        if field in ("colour_a", "colour_b"):
            parsed = pas.parse_ints(values, 6, field)
        elif field == "matrix":
            parsed = pas.parse_ints(values, 9, field)
        elif field == "register_words":
            parsed = pas.parse_words(values)
        else:
            raise ValueError("unknown field %r" % field)
        studio.set_field(self.cfg, key, field, parsed)
        studio.save_config(self.config, self.cfg)
        return self.filter_data(ident)

    def reset(self, ident):
        key = studio.resolve_filter(ident)
        self.cfg.pop(key, None)
        studio.save_config(self.config, self.cfg)
        return self.filter_data(ident)

    def set_effect(self, eid, enabled):
        if eid not in afe.EFFECTS:
            raise ValueError("unknown effect %r" % eid)
        self.cfg.effects[eid] = bool(enabled)
        studio.save_config(self.config, self.cfg)
        return self.state()["effects"]

    def build(self, out):
        if not self.cfg and not self.cfg.effects:
            raise ValueError("no edits yet - shape a curve, apply values or toggle an effect")
        out = out or studio.DEFAULT_OUT
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        sha, version = studio.build_firmware(self.firmware, self.cfg, out, None)
        return {"out": out, "sha256": sha, "version": "%#06x" % version}

    def verify(self, path):
        blocks = studio.load_blocks(path)
        main = blocks[0]["plain"]
        failures = []
        for key in sorted(self.cfg, key=studio.sort_key):
            for field, expected in self.cfg[key].items():
                if studio.read_field(main, key, field) != expected:
                    failures.append([pas.title(key), studio.FIELD_LABEL[field]])
        return {"ok": not failures, "failures": failures}


class Handler(BaseHTTPRequestHandler):
    def _send(self, body, status=200, content_type="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, message, status=400):
        self._send({"error": message}, status)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._send(INDEX_HTML.encode(), content_type="text/html; charset=utf-8")
            return
        try:
            if parsed.path == "/api/state":
                self._send(self.server.studio.state())
            elif parsed.path == "/api/filter":
                ident = parse_qs(parsed.query).get("id", [""])[0]
                self._send(self.server.studio.filter_data(ident))
            else:
                self._error("not found", 404)
        except SystemExit as exc:
            self._error(str(exc.code or exc))
        except (ValueError, OSError) as exc:
            self._error(str(exc))

    def do_POST(self):
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError as exc:
            self._error("bad request: %s" % exc)
            return
        st = self.server.studio
        try:
            if parsed.path == "/api/curve":
                self._send(st.apply_curve(body["id"], body["points"]))
            elif parsed.path == "/api/values":
                self._send(st.apply_values(body["id"], body["field"], body["values"]))
            elif parsed.path == "/api/effects":
                self._send(st.set_effect(body["id"], body["enabled"]))
            elif parsed.path == "/api/reset":
                self._send(st.reset(body["id"]))
            elif parsed.path == "/api/build":
                self._send(st.build(body.get("out")))
            elif parsed.path == "/api/verify":
                self._send(st.verify(body["bin"]))
            else:
                self._error("not found", 404)
        except SystemExit as exc:
            self._error(str(exc.code or exc))
        except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
            self._error(str(exc))

    def log_message(self, fmt, *args):
        pass


class StudioServer(ThreadingHTTPServer):
    def __init__(self, address, studio_obj):
        super().__init__(address, Handler)
        self.studio = studio_obj


def serve(firmware, config, port=8765, open_browser=True):
    httpd = StudioServer(("127.0.0.1", port), Studio(firmware, config))
    url = "http://127.0.0.1:%d/" % httpd.server_address[1]
    print("Art Filter Studio web GUI: %s" % url)
    print("Ctrl-C to stop.")
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        httpd.server_close()


def launch(firmware=studio.STOCK_FIRMWARE, config=studio.DEFAULT_CONFIG,
           port=8765, open_browser=True):
    serve(firmware, config, port, open_browser)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Art Filter Studio web GUI")
    parser.add_argument("--firmware", default=studio.STOCK_FIRMWARE)
    parser.add_argument("--config", default=studio.DEFAULT_CONFIG)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    launch(args.firmware, args.config, args.port, not args.no_browser)
    return 0


if __name__ == "__main__":
    sys.exit(main())
