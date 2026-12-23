# -*- coding: utf-8 -*-
"""生成单文件交互式图谱浏览器：out/explorer.html

用法：python build_explorer.py
"""
from __future__ import annotations

import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))

TYPE_COLORS = {
    "Department": "#64748b",
    "Employee": "#0ea5e9",
    "Customer": "#22c55e",
    "Product": "#f59e0b",
    "Supplier": "#ef4444",
    "Material": "#a855f7",
    "ProductionOrder": "#14b8a6",
    "Order": "#3b82f6",
    "Issue": "#dc2626",
    "Document": "#eab308",
    "Policy": "#f97316",
    "Process": "#06b6d4",
    "Term": "#84cc16",
}

TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>企业 Ontology 知识库 · 图谱浏览器</title>
<style>
  :root {
    --bg: #0b1220; --panel: #111c2e; --line: #1e2f47;
    --text: #e2e8f0; --muted: #94a3b8; --accent: #60a5fa;
  }
  * { box-sizing: border-box; }
  html, body { height: 100%; }
  body {
    margin: 0; background: var(--bg); color: var(--text);
    font-family: "Microsoft YaHei", "PingFang SC", system-ui, sans-serif;
    display: flex; flex-direction: column; overflow: hidden;
  }
  header {
    display: flex; align-items: center; gap: 14px; padding: 10px 16px;
    background: var(--panel); border-bottom: 1px solid var(--line); flex: none;
  }
  .brand { font-size: 15px; font-weight: 600; white-space: nowrap; }
  .brand span { color: var(--muted); font-weight: 400; font-size: 12px; margin-left: 8px; }
  #search {
    flex: 1; max-width: 420px; background: #0b1424; color: var(--text);
    border: 1px solid var(--line); border-radius: 6px; padding: 7px 10px; font-size: 13px; outline: none;
  }
  #search:focus { border-color: var(--accent); }
  .btn {
    background: #1a2a44; color: var(--text); border: 1px solid var(--line);
    border-radius: 6px; padding: 6px 10px; font-size: 12px; cursor: pointer;
  }
  .btn:hover { border-color: var(--accent); }
  #stats { margin-left: auto; color: var(--muted); font-size: 12px; white-space: nowrap; }
  main { flex: 1; display: flex; min-height: 0; }
  aside#legend {
    width: 168px; flex: none; overflow-y: auto; padding: 10px 8px;
    border-right: 1px solid var(--line); background: #0d1728;
  }
  .legend-title { font-size: 12px; color: var(--muted); margin: 2px 4px 8px; }
  .legend-item {
    display: flex; align-items: center; gap: 7px; padding: 4px 6px; border-radius: 5px;
    font-size: 12px; cursor: pointer; user-select: none;
  }
  .legend-item:hover { background: #16253d; }
  .legend-item.off { opacity: 0.35; text-decoration: line-through; }
  .dot { width: 10px; height: 10px; border-radius: 50%; flex: none; }
  .legend-item .cnt { margin-left: auto; color: var(--muted); font-size: 11px; }
  #stage { flex: 1; position: relative; min-width: 0; }
  #graph { display: block; width: 100%; height: 100%; cursor: grab; }
  #graph.dragging { cursor: grabbing; }
  #hint {
    position: absolute; left: 12px; bottom: 10px; font-size: 11px; color: var(--muted);
    background: rgba(11, 18, 32, 0.75); padding: 4px 8px; border-radius: 5px; pointer-events: none;
  }
  aside#detail {
    width: 320px; flex: none; overflow-y: auto; padding: 14px;
    border-left: 1px solid var(--line); background: #0d1728;
  }
  .empty { color: var(--muted); font-size: 13px; line-height: 1.7; margin-top: 20px; }
  .d-title { font-size: 16px; font-weight: 600; margin-bottom: 6px; }
  .chip {
    display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: 10px;
    color: #0b1220; font-weight: 600; margin-bottom: 12px;
  }
  .section-title { font-size: 12px; color: var(--muted); margin: 14px 0 6px; border-bottom: 1px solid var(--line); padding-bottom: 4px; }
  .prop { display: flex; gap: 8px; font-size: 12px; padding: 3px 0; line-height: 1.5; }
  .prop .k { color: var(--muted); width: 92px; flex: none; word-break: break-all; }
  .prop .v { word-break: break-word; white-space: pre-wrap; }
  .rel { font-size: 12px; padding: 4px 6px; border-radius: 5px; cursor: pointer; line-height: 1.5; }
  .rel:hover { background: #16253d; }
  .rel .arrow { color: var(--muted); }
  .rel .rtype { color: var(--accent); }
  .hidden { display: none; }
</style>
</head>
<body>
<header>
  <div class="brand">企业 Ontology 知识库<span>图谱浏览器 · 合成示例数据</span></div>
  <input id="search" placeholder="搜索对象：订单 / 物料 / 停供 / 王芳 …" autocomplete="off">
  <button class="btn" id="fit">适应屏幕</button>
  <button class="btn" id="reset">重置筛选</button>
  <div id="stats"></div>
</header>
<main>
  <aside id="legend"><div class="legend-title">对象类型（点击筛选）</div><div id="legend-list"></div></aside>
  <section id="stage">
    <canvas id="graph"></canvas>
    <div id="hint">拖拽节点 · 滚轮缩放 · 空白处拖动平移 · 点击节点查看属性与关系</div>
  </section>
  <aside id="detail"><div class="empty">点击一个节点，查看它的属性、关系和它在知识网络中的位置。</div></aside>
</main>
<script>
const DATA = __DATA__;

const canvas = document.getElementById('graph');
const ctx = canvas.getContext('2d');
const stage = document.getElementById('stage');
const detailEl = document.getElementById('detail');
const legendList = document.getElementById('legend-list');
const statsEl = document.getElementById('stats');
const searchEl = document.getElementById('search');

const nodes = DATA.nodes.map((n, i) => ({ ...n, x: 0, y: 0, vx: 0, vy: 0, fx: null, fy: null, _i: i }));
const nodeById = {};
nodes.forEach(n => { nodeById[n.id] = n; });
const links = DATA.links.filter(l => nodeById[l.from] && nodeById[l.to]);

let W = 0, H = 0;
const DPR = Math.max(1, window.devicePixelRatio || 1);
const view = { x: 0, y: 0, k: 1 };
const hiddenTypes = new Set();
let selected = null;
let dragging = null;      // {node, moved}
let panning = null;       // {sx, sy, vx, vy}
let alpha = 1;
let anchors = {};
let matchSet = new Set();
let searchQuery = '';

function visibleType(t) { return !hiddenTypes.has(t); }

function resize() {
  const r = stage.getBoundingClientRect();
  W = Math.max(200, r.width);
  H = Math.max(200, r.height);
  canvas.width = Math.round(W * DPR);
  canvas.height = Math.round(H * DPR);
  canvas.style.width = W + 'px';
  canvas.style.height = H + 'px';
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  computeAnchors();
}

function computeAnchors() {
  const types = DATA.typeOrder;
  anchors = {};
  const rx = W * 0.36, ry = H * 0.34;
  types.forEach((t, i) => {
    const ang = -Math.PI / 2 + (i / types.length) * Math.PI * 2;
    anchors[t] = { x: W / 2 + Math.cos(ang) * rx, y: H / 2 + Math.sin(ang) * ry };
  });
}

function initPositions() {
  const byType = {};
  nodes.forEach(n => { (byType[n.type] = byType[n.type] || []).push(n); });
  DATA.typeOrder.forEach(t => {
    const a = anchors[t] || { x: W / 2, y: H / 2 };
    (byType[t] || []).forEach((n, i) => {
      const ang = i * 2.39996;
      const rad = 18 + i * 9;
      n.x = a.x + Math.cos(ang) * rad;
      n.y = a.y + Math.sin(ang) * rad;
      n.vx = 0; n.vy = 0; n.fx = null; n.fy = null;
    });
  });
}

function toWorld(sx, sy) { return [(sx - view.x) / view.k, (sy - view.y) / view.k]; }

function simulate() {
  if (alpha > 0.015) {
    const ns = nodes.filter(n => visibleType(n.type));
    for (let i = 0; i < ns.length; i++) {
      const a = ns[i];
      for (let j = i + 1; j < ns.length; j++) {
        const b = ns[j];
        let dx = b.x - a.x, dy = b.y - a.y;
        let d2 = dx * dx + dy * dy;
        if (d2 < 1) { d2 = 1; dx = (Math.random() - 0.5); dy = (Math.random() - 0.5); }
        if (d2 > 90000) continue;
        const d = Math.sqrt(d2);
        const f = 2600 / d2;
        const fx = dx / d * f, fy = dy / d * f;
        if (a.fx == null) { a.vx -= fx; a.vy -= fy; }
        if (b.fx == null) { b.vx += fx; b.vy += fy; }
      }
    }
    for (const l of links) {
      const a = nodeById[l.from], b = nodeById[l.to];
      if (!visibleType(a.type) || !visibleType(b.type)) continue;
      const dx = b.x - a.x, dy = b.y - a.y;
      const d = Math.sqrt(dx * dx + dy * dy) || 0.01;
      const f = (d - 105) * 0.005;
      const fx = dx / d * f, fy = dy / d * f;
      if (a.fx == null) { a.vx += fx; a.vy += fy; }
      if (b.fx == null) { b.vx -= fx; b.vy -= fy; }
    }
    for (const n of ns) {
      const a = anchors[n.type];
      if (n.fx != null) { n.x = n.fx; n.y = n.fy; n.vx = 0; n.vy = 0; continue; }
      if (a) { n.vx += (a.x - n.x) * 0.0025; n.vy += (a.y - n.y) * 0.0025; }
      n.vx *= 0.88; n.vy *= 0.88;
      n.x += n.vx; n.y += n.vy;
    }
    alpha *= 0.992;
  } else {
    for (const n of nodes) {
      if (n.fx != null) { n.x = n.fx; n.y = n.fy; }
    }
  }
  draw();
  requestAnimationFrame(simulate);
}

function draw() {
  ctx.clearRect(0, 0, W, H);
  ctx.save();
  ctx.translate(view.x, view.y);
  ctx.scale(view.k, view.k);

  // links
  ctx.lineWidth = 1 / view.k;
  for (const l of links) {
    const a = nodeById[l.from], b = nodeById[l.to];
    if (!visibleType(a.type) || !visibleType(b.type)) continue;
    const hot = selected && (l.from === selected.id || l.to === selected.id);
    const dim = searchQuery && !(matchSet.has(a.id) && matchSet.has(b.id));
    ctx.strokeStyle = hot ? 'rgba(96,165,250,0.9)' : 'rgba(148,163,184,0.16)';
    if (dim) ctx.strokeStyle = 'rgba(148,163,184,0.05)';
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
  }

  // nodes
  const drawnLabels = [];
  for (const n of nodes) {
    if (!visibleType(n.type)) continue;
    const isSel = selected && selected.id === n.id;
    const isMatch = matchSet.has(n.id);
    const dimmed = searchQuery && !isMatch;
    const r = isSel ? 11 : (isMatch ? 9 : 7);
    ctx.globalAlpha = dimmed ? 0.18 : 1;
    ctx.beginPath();
    ctx.arc(n.x, n.y, r, 0, Math.PI * 2);
    ctx.fillStyle = DATA.typeColors[n.type] || '#94a3b8';
    ctx.fill();
    ctx.lineWidth = 2 / view.k;
    ctx.strokeStyle = isSel ? '#ffffff' : 'rgba(15,23,42,0.95)';
    ctx.stroke();

    // label（带简单碰撞避让，选中/搜索命中优先）
    if (!dimmed && (isSel || isMatch || view.k > 0.75)) {
      const label = n.label.length > 12 ? n.label.slice(0, 12) + '…' : n.label;
      ctx.font = (11 / view.k) + 'px "Microsoft YaHei", sans-serif';
      const lw = ctx.measureText(label).width;
      const lx = n.x - lw / 2;
      const ly = n.y + r + 3 / view.k;
      const rect = { x: lx, y: ly, w: lw, h: 13 / view.k };
      let collide = false;
      if (!isSel && !isMatch) {
        for (const rr of drawnLabels) {
          if (rect.x < rr.x + rr.w && rect.x + rect.w > rr.x && rect.y < rr.y + rr.h && rect.y + rect.h > rr.y) {
            collide = true;
            break;
          }
        }
      }
      if (!collide) {
        drawnLabels.push(rect);
        ctx.textAlign = 'center';
        ctx.textBaseline = 'top';
        ctx.lineWidth = 3 / view.k;
        ctx.strokeStyle = 'rgba(11,18,32,0.9)';
        ctx.strokeText(label, n.x, ly);
        ctx.fillStyle = isSel ? '#ffffff' : '#cbd5e1';
        ctx.fillText(label, n.x, ly);
      }
    }
    ctx.globalAlpha = 1;
  }
  ctx.restore();
}

function hitTest(mx, my) {
  const [wx, wy] = toWorld(mx, my);
  let best = null, bestD = 16 / view.k;
  for (const n of nodes) {
    if (!visibleType(n.type)) continue;
    const dx = n.x - wx, dy = n.y - wy;
    const d = Math.sqrt(dx * dx + dy * dy);
    if (d < bestD) { bestD = d; best = n; }
  }
  return best;
}

function canvasPos(ev) {
  const r = canvas.getBoundingClientRect();
  return [ev.clientX - r.left, ev.clientY - r.top];
}

canvas.addEventListener('mousedown', ev => {
  const [mx, my] = canvasPos(ev);
  const n = hitTest(mx, my);
  if (n) {
    const [wx, wy] = toWorld(mx, my);
    dragging = { node: n, moved: false, offX: wx - n.x, offY: wy - n.y };
    n.fx = n.x; n.fy = n.y;
    canvas.classList.add('dragging');
  } else {
    panning = { sx: mx, sy: my, vx: view.x, vy: view.y };
    canvas.classList.add('dragging');
  }
});

window.addEventListener('mousemove', ev => {
  const [mx, my] = canvasPos(ev);
  if (dragging) {
    const [wx, wy] = toWorld(mx, my);
    dragging.node.fx = wx - dragging.offX;
    dragging.node.fy = wy - dragging.offY;
    dragging.moved = true;
    alpha = Math.max(alpha, 0.5);
  } else if (panning) {
    view.x = panning.vx + (mx - panning.sx);
    view.y = panning.vy + (my - panning.sy);
  }
});

window.addEventListener('mouseup', () => {
  if (dragging) {
    const { node, moved } = dragging;
    node.fx = null; node.fy = null;
    if (!moved) { selectNode(node); }
    dragging = null;
    canvas.classList.remove('dragging');
  }
  if (panning) { panning = null; canvas.classList.remove('dragging'); }
});

canvas.addEventListener('wheel', ev => {
  ev.preventDefault();
  const [mx, my] = canvasPos(ev);
  const before = toWorld(mx, my);
  const factor = ev.deltaY < 0 ? 1.12 : 0.9;
  view.k = Math.max(0.25, Math.min(3, view.k * factor));
  view.x = mx - before[0] * view.k;
  view.y = my - before[1] * view.k;
}, { passive: false });

function selectNode(n) {
  selected = n;
  renderDetail(n);
}

function renderDetail(n) {
  detailEl.innerHTML = '';
  const title = document.createElement('div');
  title.className = 'd-title';
  title.textContent = n.label;
  detailEl.appendChild(title);

  const chip = document.createElement('span');
  chip.className = 'chip';
  chip.textContent = n.typeLabel;
  chip.style.background = DATA.typeColors[n.type] || '#94a3b8';
  detailEl.appendChild(chip);

  const idLine = document.createElement('div');
  idLine.className = 'prop';
  const k0 = document.createElement('div'); k0.className = 'k'; k0.textContent = '对象引用';
  const v0 = document.createElement('div'); v0.className = 'v'; v0.textContent = n.id;
  idLine.appendChild(k0); idLine.appendChild(v0);
  detailEl.appendChild(idLine);

  const pt = document.createElement('div');
  pt.className = 'section-title';
  pt.textContent = '属性';
  detailEl.appendChild(pt);

  const skip = new Set(['id']);
  Object.keys(n.props).forEach(key => {
    if (skip.has(key)) return;
    const row = document.createElement('div');
    row.className = 'prop';
    const k = document.createElement('div'); k.className = 'k'; k.textContent = key;
    const v = document.createElement('div'); v.className = 'v';
    const val = n.props[key];
    v.textContent = (typeof val === 'object' && val !== null) ? JSON.stringify(val, null, 1) : String(val);
    row.appendChild(k); row.appendChild(v);
    detailEl.appendChild(row);
  });

  const rt = document.createElement('div');
  rt.className = 'section-title';
  rt.textContent = '关系（点击可跳转）';
  detailEl.appendChild(rt);

  const rels = links.filter(l => l.from === n.id || l.to === n.id);
  if (!rels.length) {
    const e = document.createElement('div');
    e.className = 'empty';
    e.textContent = '暂无关系';
    detailEl.appendChild(e);
  }
  rels.forEach(l => {
    const other = nodeById[l.from === n.id ? l.to : l.from];
    if (!other) return;
    const row = document.createElement('div');
    row.className = 'rel';
    const arrow = l.from === n.id ? '→' : '←';
    row.innerHTML = '';
    const s1 = document.createElement('span'); s1.className = 'arrow'; s1.textContent = arrow + ' ';
    const s2 = document.createElement('span'); s2.className = 'rtype'; s2.textContent = l.label + ' ';
    const s3 = document.createElement('span'); s3.textContent = other.label;
    row.appendChild(s1); row.appendChild(s2); row.appendChild(s3);
    row.addEventListener('click', () => {
      selectNode(other);
      view.k = Math.max(view.k, 1);
      view.x = W / 2 - other.x * view.k;
      view.y = H / 2 - other.y * view.k;
    });
    detailEl.appendChild(row);
  });
}

// ---- legend ---------------------------------------------------------------
function renderLegend() {
  const counts = {};
  nodes.forEach(n => { counts[n.type] = (counts[n.type] || 0) + 1; });
  legendList.innerHTML = '';
  DATA.typeOrder.forEach(t => {
    if (!counts[t]) return;
    const item = document.createElement('div');
    item.className = 'legend-item' + (hiddenTypes.has(t) ? ' off' : '');
    const dot = document.createElement('span');
    dot.className = 'dot';
    dot.style.background = DATA.typeColors[t] || '#94a3b8';
    const name = document.createElement('span');
    name.textContent = DATA.typeLabels[t] || t;
    const cnt = document.createElement('span');
    cnt.className = 'cnt';
    cnt.textContent = counts[t];
    item.appendChild(dot); item.appendChild(name); item.appendChild(cnt);
    item.addEventListener('click', () => {
      if (hiddenTypes.has(t)) hiddenTypes.delete(t); else hiddenTypes.add(t);
      renderLegend();
      alpha = Math.max(alpha, 0.4);
    });
    legendList.appendChild(item);
  });
}

// ---- search ---------------------------------------------------------------
searchEl.addEventListener('input', () => {
  searchQuery = searchEl.value.trim().toLowerCase();
  matchSet = new Set();
  if (searchQuery) {
    for (const n of nodes) {
      const text = (n.label + ' ' + n.typeLabel + ' ' + n.id + ' ' + JSON.stringify(n.props)).toLowerCase();
      if (text.includes(searchQuery)) matchSet.add(n.id);
    }
  }
});

// ---- buttons --------------------------------------------------------------
document.getElementById('fit').addEventListener('click', () => {
  const ns = nodes.filter(n => visibleType(n.type));
  if (!ns.length) return;
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  ns.forEach(n => {
    minX = Math.min(minX, n.x); minY = Math.min(minY, n.y);
    maxX = Math.max(maxX, n.x); maxY = Math.max(maxY, n.y);
  });
  const pad = 60;
  const k = Math.min(2, Math.max(0.25, Math.min((W - pad * 2) / (maxX - minX + 1), (H - pad * 2) / (maxY - minY + 1))));
  view.k = k;
  view.x = W / 2 - (minX + maxX) / 2 * k;
  view.y = H / 2 - (minY + maxY) / 2 * k;
});

document.getElementById('reset').addEventListener('click', () => {
  hiddenTypes.clear();
  searchEl.value = '';
  searchQuery = '';
  matchSet = new Set();
  selected = null;
  detailEl.innerHTML = '<div class="empty">点击一个节点，查看它的属性、关系和它在知识网络中的位置。</div>';
  renderLegend();
  view.k = 1; view.x = 0; view.y = 0;
  alpha = 0.8;
});

// ---- boot -----------------------------------------------------------------
statsEl.textContent = nodes.length + ' 个对象 · ' + links.length + ' 条关系 · ' + DATA.typeOrder.length + ' 种类型';

resize();
initPositions();
renderLegend();
window.addEventListener('resize', () => {
  resize();
  alpha = Math.max(alpha, 0.4);
});
simulate();
</script>
</body>
</html>
"""


def main() -> None:
    with open(os.path.join(BASE, "model", "ontology.json"), encoding="utf-8") as f:
        model = json.load(f)
    p = os.environ.get("ONTOLOGY_DATA") or os.path.join("data", "sample.json")
    data_file = p if os.path.isabs(p) else os.path.join(BASE, p)
    with open(data_file, encoding="utf-8") as f:
        data = json.load(f)

    type_labels = {o["name"]: o.get("displayName", o["name"]) for o in model["objectTypes"]}
    link_labels = {l["name"]: l.get("displayName", l["name"]) for l in model["linkTypes"]}

    nodes = []
    for t, items in data["objects"].items():
        for obj in items:
            ref = f"{t}:{obj['id']}"
            nodes.append({
                "id": ref,
                "type": t,
                "typeLabel": type_labels.get(t, t),
                "label": obj.get("name") or obj.get("title") or ref,
                "props": obj,
            })
    links = [
        {"type": l["type"], "label": link_labels.get(l["type"], l["type"]), "from": l["from"], "to": l["to"]}
        for l in data["links"]
    ]
    payload = {
        "meta": model["meta"],
        "typeOrder": [o["name"] for o in model["objectTypes"]],
        "typeLabels": type_labels,
        "typeColors": TYPE_COLORS,
        "nodes": nodes,
        "links": links,
    }
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.replace("__DATA__", data_json)
    out_path = os.path.join(BASE, "out", "explorer.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"已生成：{out_path}（{len(nodes)} 个对象，{len(links)} 条关系）")


if __name__ == "__main__":
    main()
