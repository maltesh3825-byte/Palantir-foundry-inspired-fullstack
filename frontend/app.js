const state = {
  token: null,
  me: null,
  objectTypes: [],
  linkTypes: [],
  links: [],
  graph: { object_types: [], link_types: [], nodes: [], edges: [] },
  lineage: { connectors: [], datasets: [], object_types: [], dataset_to_object_type: [] },
  selectedTypeId: null,
  selectedNodeId: null,
  instances: [],
  datasets: [],
  rawRecords: [],
  graphMode: "instances",
  graphLayout: "dag",
  searchAroundOnly: false,
  hiddenTypes: new Set(),
  pan: { x: 0, y: 0, zoom: 1 },
  nodePos: {},
};

const TYPE_STYLE = {
  Department: { color: "#1d4ed8", icon: "🏢" },
  Employee: { color: "#be185d", icon: "👤" },
  Product: { color: "#15803d", icon: "📦" },
  Transaction: { color: "#b45309", icon: "🧾" },
};
function styleForType(name) {
  return TYPE_STYLE[name] || { color: "#4338ca", icon: "◆" };
}

function showToast(message, type = "success") {
  const el = document.getElementById("toast-banner");
  el.textContent = message;
  el.className = `toast ${type}`;
  setTimeout(() => el.classList.add("hidden"), 4500);
}

async function apiFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(path, { ...options, headers });
  const ms = res.headers.get("x-process-time-ms");
  if (ms) document.getElementById("latency-val").textContent = ms;

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.detail || `HTTP ${res.status}`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

async function login(email, password) {
  const res = await apiFetch("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  state.token = res.access_token;
  state.selectedNodeId = null;
  state.searchAroundOnly = false;
  state.hiddenTypes.clear();
  state.nodePos = {};
  state.me = await apiFetch("/api/v1/organizations/me");
  document.getElementById("tenant-badge").textContent =
    `${state.me.name} · ${state.me.username} (${state.me.role})`;
  await refreshAll();
}

function renderBarChart(containerId, items, colors) {
  const el = document.getElementById(containerId);
  if (!items.length) {
    el.innerHTML = `<p class="hint">No data yet.</p>`;
    return;
  }
  const maxVal = Math.max(1, ...items.map((i) => i.value));
  el.innerHTML = items
    .map((item, idx) => {
      const pct = Math.round((item.value / maxVal) * 100);
      const color = colors[idx % colors.length];
      return `
        <div class="bar-row">
          <span>${item.label}</span>
          <div class="bar-track">
            <div class="bar-fill" style="width:${pct}%; background:${color};"></div>
          </div>
          <span class="bar-num">${typeof item.value === "number" ? item.value.toLocaleString() : item.value}</span>
        </div>`;
    })
    .join("");
}

function nodeLabel(node) {
  const p = node.properties || {};
  return p.full_name || p.dept_name || p.product_name || node.external_key;
}

/* ==================== QUIVER ANALYTICS ==================== */
function setupQuiverSelectors() {
  const otSel = document.getElementById("quiver-ot-select");
  const ots = state.graph.object_types || [];
  otSel.innerHTML = ots.map((ot) => `<option value="${ot.id}">${ot.api_name}</option>`).join("");
  updateQuiverMetrics();
}

function updateQuiverMetrics() {
  const otId = Number(document.getElementById("quiver-ot-select").value);
  const metricSel = document.getElementById("quiver-metric-select");
  const nodes = (state.graph.nodes || []).filter((n) => n.object_type_id === otId);

  const numericKeys = new Set();
  nodes.forEach((n) => {
    Object.entries(n.properties || {}).forEach(([k, v]) => {
      if (typeof v === "number") numericKeys.add(k);
    });
  });

  const keys = Array.from(numericKeys);
  if (!keys.length) {
    metricSel.innerHTML = `<option value="">No numeric fields</option>`;
    document.getElementById("quiver-stats").innerHTML = "";
    document.getElementById("quiver-chart").innerHTML = `<p class="hint">No numeric metrics on this ObjectType.</p>`;
    return;
  }

  const prev = metricSel.value;
  metricSel.innerHTML = keys.map((k) => `<option value="${k}">${k}</option>`).join("");
  if (keys.includes(prev)) metricSel.value = prev;

  renderQuiverChart();
}

function renderQuiverChart() {
  const otId = Number(document.getElementById("quiver-ot-select").value);
  const field = document.getElementById("quiver-metric-select").value;
  const nodes = (state.graph.nodes || []).filter((n) => n.object_type_id === otId);
  if (!field || !nodes.length) return;

  const vals = nodes.map((n) => Number(n.properties?.[field] || 0));
  const sum = vals.reduce((a, b) => a + b, 0);
  const avg = sum / vals.length;
  const max = Math.max(...vals);
  const min = Math.min(...vals);

  document.getElementById("quiver-stats").innerHTML = `
    <div class="quiver-stat-chip">Count:<strong>${vals.length}</strong></div>
    <div class="quiver-stat-chip">Sum:<strong>${sum.toLocaleString(undefined, { maximumFractionDigits: 2 })}</strong></div>
    <div class="quiver-stat-chip">Average:<strong>${avg.toLocaleString(undefined, { maximumFractionDigits: 2 })}</strong></div>
    <div class="quiver-stat-chip">Min:<strong>${min.toLocaleString()}</strong></div>
    <div class="quiver-stat-chip">Max:<strong>${max.toLocaleString()}</strong></div>
  `;

  renderBarChart(
    "quiver-chart",
    nodes.map((n) => ({ label: nodeLabel(n), value: Number(n.properties?.[field] || 0) })),
    ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b"]
  );
}

/* ==================== VERTEX ONTOLOGY GRAPH ==================== */
function renderLayerPills() {
  const el = document.getElementById("graph-layer-pills");
  const legend = document.getElementById("vertex-legend");
  const types = state.graph.object_types || [];
  el.innerHTML = `<span style="color:#94a3d3;font-weight:600;">Layers:</span>` + types
    .map((ot) => {
      const st = styleForType(ot.api_name);
      const off = state.hiddenTypes.has(ot.id);
      return `<button class="layer-pill ${off ? "off" : ""}" data-ot-id="${ot.id}">
        <span class="layer-dot" style="background:${st.color};"></span>${ot.api_name}
      </button>`;
    })
    .join("");

  el.querySelectorAll(".layer-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.otId);
      if (state.hiddenTypes.has(id)) state.hiddenTypes.delete(id);
      else state.hiddenTypes.add(id);
      renderLayerPills();
      renderOntologyGraph();
    });
  });

  legend.innerHTML = types
    .map((ot) => {
      const st = styleForType(ot.api_name);
      return `<span><span class="layer-dot" style="background:${st.color};"></span> ${ot.api_name}</span>`;
    })
    .join("");
}

function computeGraphPositions(nodes, edges) {
  const width = 900, height = 420;
  if (!nodes.length) return {};

  if (state.graphLayout === "radial") {
    const cx = width / 2, cy = height / 2, rx = 280, ry = 140;
    const pos = {};
    nodes.forEach((n, i) => {
      const a = (2 * Math.PI * i) / nodes.length - Math.PI / 2;
      pos[n.key] = {
        x: nodes.length === 1 ? cx : cx + rx * Math.cos(a),
        y: nodes.length === 1 ? cy : cy + ry * Math.sin(a),
      };
    });
    return pos;
  }

  const outDeg = {}, inDeg = {};
  nodes.forEach((n) => { outDeg[n.key] = 0; inDeg[n.key] = 0; });
  edges.forEach((e) => {
    if (outDeg[e.src] !== undefined) outDeg[e.src]++;
    if (inDeg[e.tgt] !== undefined) inDeg[e.tgt]++;
  });

  const cols = {};
  nodes.forEach((n) => {
    let col = 1;
    if (outDeg[n.key] > 0 && inDeg[n.key] === 0) col = 0;
    else if (inDeg[n.key] > 0 && outDeg[n.key] === 0) col = 2;
    if (!cols[col]) cols[col] = [];
    cols[col].push(n);
  });

  const activeCols = Object.keys(cols).sort((a, b) => a - b);
  const pos = {};
  activeCols.forEach((cKey, cIdx) => {
    const list = cols[cKey];
    const x = activeCols.length === 1 ? width / 2 : 160 + (cIdx * (width - 320)) / (activeCols.length - 1);
    list.forEach((n, rIdx) => {
      const y = ((rIdx + 1) * height) / (list.length + 1);
      pos[n.key] = { x, y };
    });
  });
  return pos;
}

function renderOntologyGraph() {
  const svg = document.getElementById("ontology-graph");
  const g = state.graph;

  let nodes = [];
  let edges = [];

  if (state.graphMode === "schema") {
    nodes = (g.object_types || [])
      .filter((ot) => !state.hiddenTypes.has(ot.id))
      .map((ot) => ({
        key: `ot-${ot.id}`,
        rawId: ot.id,
        typeName: ot.api_name,
        title: ot.api_name,
        isSchema: true,
      }));
    const nodeSet = new Set(nodes.map((n) => n.key));
    edges = (g.link_types || [])
      .map((lt) => ({ src: `ot-${lt.source_type_id}`, tgt: `ot-${lt.target_type_id}`, label: lt.api_name }))
      .filter((e) => nodeSet.has(e.src) && nodeSet.has(e.tgt));
  } else {
    nodes = (g.nodes || [])
      .filter((n) => !state.hiddenTypes.has(n.object_type_id))
      .map((n) => ({
        key: `inst-${n.id}`,
        rawId: n.id,
        typeName: n.object_type_name,
        title: nodeLabel(n),
        isSchema: false,
      }));

    if (state.searchAroundOnly && state.selectedNodeId) {
      const selKey = `inst-${state.selectedNodeId}`;
      const keep = new Set([selKey]);
      (g.edges || []).forEach((e) => {
        if (`inst-${e.source}` === selKey) keep.add(`inst-${e.target}`);
        if (`inst-${e.target}` === selKey) keep.add(`inst-${e.source}`);
      });
      nodes = nodes.filter((n) => keep.has(n.key));
    }

    const nodeSet = new Set(nodes.map((n) => n.key));
    edges = (g.edges || [])
      .map((e) => ({ src: `inst-${e.source}`, tgt: `inst-${e.target}`, label: e.label }))
      .filter((e) => nodeSet.has(e.src) && nodeSet.has(e.tgt));
  }

  if (!nodes.length) {
    svg.innerHTML = `<text x="50%" y="50%" text-anchor="middle" fill="#64748b" font-size="14">No visible nodes</text>`;
    return;
  }

  const pos = computeGraphPositions(nodes, edges);
  const selKey = state.selectedNodeId ? `inst-${state.selectedNodeId}` : null;
  const connectedToSel = new Set();
  if (selKey) {
    connectedToSel.add(selKey);
    edges.forEach((e) => {
      if (e.src === selKey) connectedToSel.add(e.tgt);
      if (e.tgt === selKey) connectedToSel.add(e.src);
    });
  }

  let inner = "";
  edges.forEach((e) => {
    const s = pos[e.src], t = pos[e.tgt];
    if (!s || !t) return;
    const dx = (t.x - s.x) * 0.45;
    const pathD = `M ${s.x} ${s.y} C ${s.x + dx} ${s.y}, ${t.x - dx} ${t.y}, ${t.x} ${t.y}`;
    const mx = (s.x + t.x) / 2, my = (s.y + t.y) / 2;
    const activeEdge = !selKey || e.src === selKey || e.tgt === selKey;
    inner += `
      <g opacity="${activeEdge ? 1 : 0.22}">
        <path d="${pathD}" fill="none" stroke="${activeEdge && selKey ? '#3b82f6' : '#64748b'}"
          stroke-width="${activeEdge && selKey ? 2.4 : 1.6}" marker-end="url(#v-arrow)" />
        <rect x="${mx - 54}" y="${my - 10}" width="108" height="19" rx="5" fill="#ffffff" stroke="#cbd5e1" />
        <text x="${mx}" y="${my + 3}" text-anchor="middle" fill="#334155" font-size="9.5" font-weight="600">${e.label}</text>
      </g>`;
  });

  nodes.forEach((n) => {
    const p = pos[n.key];
    const st = styleForType(n.typeName);
    const isSel = selKey === n.key;
    const dim = selKey && !connectedToSel.has(n.key) ? 0.28 : 1;
    inner += `
      <g class="v-node" data-raw-id="${n.rawId}" data-schema="${n.isSchema}"
         transform="translate(${p.x}, ${p.y})" opacity="${dim}" style="cursor:pointer">
        ${isSel ? `<rect x="-32" y="-30" width="64" height="60" rx="12" fill="rgba(59,130,246,0.18)" stroke="#3b82f6" stroke-width="2.5" />` : ""}
        <rect x="-22" y="-22" width="44" height="44" rx="9" fill="${st.color}" stroke="#ffffff" stroke-width="2" />
        <text x="0" y="6" text-anchor="middle" font-size="19">${st.icon}</text>
        <rect x="-66" y="25" width="132" height="20" rx="4" fill="rgba(255,255,255,0.9)" />
        <text x="0" y="39" text-anchor="middle" fill="#0f172a" font-size="11.5" font-weight="700">${n.title.slice(0, 20)}</text>
      </g>`;
  });

  svg.innerHTML = `
    <defs>
      <marker id="v-arrow" viewBox="0 0 10 10" refX="26" refY="5" markerWidth="6" markerHeight="6" orient="auto">
        <path d="M 0 1 L 10 5 L 0 9 z" fill="#475569" />
      </marker>
    </defs>
    <g id="v-viewport" transform="translate(${state.pan.x}, ${state.pan.y}) scale(${state.pan.zoom})">${inner}</g>`;

  svg.querySelectorAll(".v-node").forEach((el) => {
    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const rawId = Number(el.dataset.rawId);
      if (el.dataset.schema === "true") selectObjectType(rawId);
      else selectGraphInstance(rawId);
    });
  });
}

function selectGraphInstance(instanceId) {
  state.selectedNodeId = instanceId;
  const node = (state.graph.nodes || []).find((n) => n.id === instanceId);
  const insp = document.getElementById("vertex-inspector");
  if (!node) {
    insp.classList.add("hidden");
    renderOntologyGraph();
    return;
  }

  insp.classList.remove("hidden");
  document.getElementById("insp-type-tag").textContent = node.object_type_name;
  document.getElementById("insp-title").textContent = nodeLabel(node);
  document.getElementById("insp-key").textContent = node.external_key;

  const props = node.properties || {};
  document.getElementById("insp-props").innerHTML = Object.entries(props)
    .map(([k, v]) => `<span class="k">${k}</span><span class="v">${v ?? "null"}</span>`)
    .join("");

  const nodeById = Object.fromEntries((state.graph.nodes || []).map((n) => [n.id, n]));
  const neighbors = [];
  (state.graph.edges || []).forEach((e) => {
    if (e.source === instanceId && nodeById[e.target]) neighbors.push({ dir: `—[${e.label}]→`, other: nodeById[e.target] });
    else if (e.target === instanceId && nodeById[e.source]) neighbors.push({ dir: `←[${e.label}]—`, other: nodeById[e.source] });
  });

  document.getElementById("insp-neighbors").innerHTML = neighbors.length
    ? neighbors.map((nb) => `<button class="neighbor-btn" data-id="${nb.other.id}"><strong>${nb.dir}</strong> ${nb.other.object_type_name}: ${nodeLabel(nb.other)}</button>`).join("")
    : `<span class="hint">No linked neighbors</span>`;

  document.querySelectorAll(".neighbor-btn").forEach((b) => {
    b.addEventListener("click", () => selectGraphInstance(Number(b.dataset.id)));
  });

  const peers = (state.graph.nodes || []).filter((n) => n.object_type_id === node.object_type_id);
  const numField = Object.keys(props).find((k) => typeof props[k] === "number");
  const seriesEl = document.getElementById("insp-series");
  if (!numField) {
    seriesEl.innerHTML = `<span class="hint">No numeric metric on ${node.object_type_name}</span>`;
  } else {
    const maxV = Math.max(1, ...peers.map((p) => Number(p.properties?.[numField] || 0)));
    seriesEl.innerHTML = `<div style="font-size:0.75rem;color:#475569;margin-bottom:4px;"><strong>${numField}</strong> across ${node.object_type_name}s</div>` +
      peers.map((p) => {
        const val = Number(p.properties?.[numField] || 0);
        const pct = Math.round((val / maxV) * 100);
        const hl = p.id === instanceId ? "#2563eb" : "#94a3b8";
        return `<div style="display:grid;grid-template-columns:85px 1fr 65px;gap:6px;align-items:center;font-size:0.74rem;margin:3px 0;">
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${nodeLabel(p)}</span>
          <div style="height:10px;background:#e2e8f0;border-radius:4px;overflow:hidden;">
            <div style="width:${pct}%;height:100%;background:${hl};"></div>
          </div>
          <span style="text-align:right;font-family:monospace;">${val.toLocaleString()}</span>
        </div>`;
      }).join("");
  }
  renderOntologyGraph();
}

/* ==================== WORKSHOP OPERATIONS ==================== */
function setupWorkshopForm() {
  const instSel = document.getElementById("ws-instance-select");
  const nodes = state.graph.nodes || [];
  instSel.innerHTML = nodes
    .map((n) => `<option value="${n.id}">[${n.object_type_name}] ${nodeLabel(n)} (${n.external_key})</option>`)
    .join("");
  updateWorkshopProps();
}

function updateWorkshopProps() {
  const id = Number(document.getElementById("ws-instance-select").value);
  const node = (state.graph.nodes || []).find((n) => n.id === id);
  const propSel = document.getElementById("ws-prop-key");
  const valInput = document.getElementById("ws-prop-val");
  if (!node) {
    propSel.innerHTML = "";
    valInput.value = "";
    return;
  }
  const props = node.properties || {};
  propSel.innerHTML = Object.keys(props).map((k) => `<option value="${k}">${k}</option>`).join("");
  valInput.value = props[propSel.value] ?? "";
}

/* ==================== CONTOUR RAW EXPLORER ==================== */
async function loadContourDataset() {
  const dsId = Number(document.getElementById("contour-ds-select").value);
  if (!dsId) return;
  state.rawRecords = await apiFetch(`/api/v1/datasets/${dsId}/raw-records`);

  const keys = new Set();
  const numKeys = new Set();
  state.rawRecords.forEach((r) => {
    Object.entries(r.raw_payload || {}).forEach(([k, v]) => {
      keys.add(k);
      if (typeof v === "number") numKeys.add(k);
    });
  });

  const gbSel = document.getElementById("contour-groupby-select");
  const aggSel = document.getElementById("contour-aggcol-select");
  gbSel.innerHTML = Array.from(keys).map((k) => `<option value="${k}">${k}</option>`).join("");
  aggSel.innerHTML = Array.from(numKeys).map((k) => `<option value="${k}">${k}</option>`).join("") || `<option value="">(none)</option>`;

  renderContourTables();
}

function renderContourTables() {
  const q = document.getElementById("contour-filter-input").value.toLowerCase();
  const filtered = state.rawRecords.filter((r) => JSON.stringify(r.raw_payload).toLowerCase().includes(q));
  document.getElementById("contour-row-count").textContent = filtered.length;

  document.getElementById("contour-raw-tbody").innerHTML = filtered
    .map((r) => `<tr><td>${r.id}</td><td><code>${r.batch_id}</code></td><td><code>${JSON.stringify(r.raw_payload)}</code></td></tr>`)
    .join("");

  const gbCol = document.getElementById("contour-groupby-select").value;
  const aggCol = document.getElementById("contour-aggcol-select").value;
  const groups = {};
  filtered.forEach((r) => {
    const gVal = String(r.raw_payload?.[gbCol] ?? "NULL");
    if (!groups[gVal]) groups[gVal] = { count: 0, sum: 0 };
    groups[gVal].count += 1;
    const num = Number(r.raw_payload?.[aggCol]);
    if (!Number.isNaN(num)) groups[gVal].sum += num;
  });

  document.getElementById("contour-agg-tbody").innerHTML = Object.entries(groups)
    .map(([gVal, stats]) => `
      <tr>
        <td><code>${gVal}</code></td>
        <td>${stats.count}</td>
        <td>${aggCol ? stats.sum.toLocaleString(undefined, { maximumFractionDigits: 2 }) : "—"}</td>
        <td>${aggCol ? (stats.sum / stats.count).toLocaleString(undefined, { maximumFractionDigits: 2 }) : "—"}</td>
      </tr>`)
    .join("");
}

/* ==================== DATA LINEAGE DAG ==================== */
function renderLineageGraph() {
  const svg = document.getElementById("lineage-svg");
  const lin = state.lineage;
  const conns = lin.connectors || [];
  const dss = lin.datasets || [];
  const ots = lin.object_types || [];

  if (!conns.length && !dss.length) {
    svg.innerHTML = `<text x="50%" y="50%" text-anchor="middle" fill="#64748b">No lineage data</text>`;
    return;
  }

  const pos = {};
  const layoutCol = (items, prefix, x) => {
    items.forEach((it, i) => {
      pos[`${prefix}-${it.id}`] = { x, y: ((i + 1) * 340) / (items.length + 1), it };
    });
  };
  layoutCol(conns, "c", 140);
  layoutCol(dss, "d", 460);
  layoutCol(ots, "o", 780);

  let inner = "";
  const drawEdge = (s, t, label) => {
    if (!s || !t) return;
    const dx = (t.x - s.x) * 0.45;
    const d = `M ${s.x + 85} ${s.y} C ${s.x + 85 + dx} ${s.y}, ${t.x - 85 - dx} ${t.y}, ${t.x - 85} ${t.y}`;
    const mx = (s.x + t.x) / 2, my = (s.y + t.y) / 2;
    inner += `<path d="${d}" fill="none" stroke="#6366f1" stroke-width="2" marker-end="url(#l-arrow)" />
      <rect x="${mx - 42}" y="${my - 9}" width="84" height="17" rx="4" fill="#ffffff" stroke="#cbd5e1" />
      <text x="${mx}" y="${my + 3}" text-anchor="middle" fill="#334155" font-size="9.5" font-weight="600">${label}</text>`;
  };

  dss.forEach((d) => {
    if (d.connector_id) drawEdge(pos[`c-${d.connector_id}`], pos[`d-${d.id}`], "INGEST");
  });
  (lin.dataset_to_object_type || []).forEach((edge) => {
    drawEdge(pos[`d-${edge.dataset_id}`], pos[`o-${edge.object_type_id}`], "CLEAN & LOAD");
  });

  conns.forEach((c) => {
    const p = pos[`c-${c.id}`];
    inner += `<g transform="translate(${p.x},${p.y})">
      <rect x="-85" y="-26" width="170" height="52" rx="9" fill="#1e293b" stroke="#38bdf8" stroke-width="2" />
      <text x="0" y="-4" text-anchor="middle" fill="#f8fafc" font-size="12" font-weight="700">${c.name}</text>
      <text x="0" y="14" text-anchor="middle" fill="#38bdf8" font-size="10">Connector · ${c.connector_type}</text>
    </g>`;
  });

  dss.forEach((d) => {
    const p = pos[`d-${d.id}`];
    const r = d.latest_run;
    const sub = r ? `${r.status} · ${r.records_loaded}/${r.records_read} rows` : `${d.raw_records} raw`;
    inner += `<g transform="translate(${p.x},${p.y})">
      <rect x="-85" y="-26" width="170" height="52" rx="9" fill="#312e81" stroke="#818cf8" stroke-width="2" />
      <text x="0" y="-4" text-anchor="middle" fill="#f8fafc" font-size="12" font-weight="700">${d.name}</text>
      <text x="0" y="14" text-anchor="middle" fill="#c7d2fe" font-size="10">${sub}</text>
    </g>`;
  });

  ots.forEach((o) => {
    const p = pos[`o-${o.id}`];
    const st = styleForType(o.api_name);
    inner += `<g transform="translate(${p.x},${p.y})">
      <rect x="-85" y="-26" width="170" height="52" rx="9" fill="${st.color}" stroke="#ffffff" stroke-width="2" />
      <text x="0" y="-4" text-anchor="middle" fill="#ffffff" font-size="12" font-weight="700">${st.icon} ${o.api_name}</text>
      <text x="0" y="14" text-anchor="middle" fill="#e2e8f0" font-size="10">${o.instance_count} Ontology objects</text>
    </g>`;
  });

  svg.innerHTML = `<defs>
    <marker id="l-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#6366f1" />
    </marker>
  </defs>${inner}`;
}

/* ==================== SHARED REFRESH ==================== */
async function selectObjectType(typeId) {
  state.selectedTypeId = typeId;
  const ot = state.objectTypes.find((t) => t.id === typeId);
  document.getElementById("instances-title").textContent =
    ot ? `Materialized ObjectInstances — ${ot.api_name}` : "Materialized ObjectInstances";

  state.instances = await apiFetch(`/api/v1/ontology/object-types/${typeId}/objects`);
  renderObjectTypesList();
  renderInstancesTable();
}

function renderObjectTypesList() {
  const el = document.getElementById("object-types-list");
  document.getElementById("ot-count-tag").textContent = `${state.objectTypes.length} types`;
  el.innerHTML = state.objectTypes
    .map((ot) => `
      <div class="type-item ${ot.id === state.selectedTypeId ? "active" : ""}" data-id="${ot.id}">
        <div><strong>${ot.api_name}</strong><div class="item-meta">PK: <code>${ot.primary_key_field}</code> · ${ot.display_name}</div></div>
        <span class="tag">${ot.instance_count} objects</span>
      </div>`)
    .join("");
  el.querySelectorAll(".type-item").forEach((item) => {
    item.addEventListener("click", () => selectObjectType(Number(item.dataset.id)));
  });
}

function renderInstancesTable() {
  const q = document.getElementById("instance-search").value.toLowerCase();
  const filtered = state.instances.filter((inst) => `${inst.external_key} ${JSON.stringify(inst.properties)}`.toLowerCase().includes(q));
  document.getElementById("instances-tbody").innerHTML = filtered
    .map((inst) => `<tr><td>${inst.id}</td><td><code>${inst.external_key}</code></td><td><code>${JSON.stringify(inst.properties)}</code></td></tr>`)
    .join("");
}

async function refreshAll() {
  const [overview, runs, objectTypes, linkTypes, links, graph, lineage, connectors, datasets] = await Promise.all([
    apiFetch("/api/v1/analytics/overview"),
    apiFetch("/api/v1/pipelines/runs"),
    apiFetch("/api/v1/ontology/object-types"),
    apiFetch("/api/v1/ontology/link-types"),
    apiFetch("/api/v1/ontology/links"),
    apiFetch("/api/v1/ontology/graph"),
    apiFetch("/api/v1/lineage"),
    apiFetch("/api/v1/connectors"),
    apiFetch("/api/v1/datasets"),
  ]);

  document.getElementById("kpi-datasets").textContent = overview.total_datasets;
  document.getElementById("kpi-object-types").textContent = overview.total_object_types;
  document.getElementById("kpi-instances").textContent = overview.total_object_instances;
  document.getElementById("kpi-links").textContent = overview.total_ontology_links;

  renderBarChart("chart-ontology", overview.ontology_breakdown.map((b) => ({ label: b.object_type, value: b.instance_count })), ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b"]);
  const qt = overview.quality_totals;
  renderBarChart("chart-quality", [
    { label: "Records Read", value: qt.records_read },
    { label: "Duplicates Removed", value: qt.duplicates_removed },
    { label: "Nulls Imputed", value: qt.nulls_imputed },
    { label: "Records Loaded", value: qt.records_loaded },
  ], ["#64748b", "#ef4444", "#f59e0b", "#10b981"]);

  document.getElementById("runs-count-tag").textContent = `${runs.length} runs`;
  document.getElementById("runs-tbody").innerHTML = runs.map((r) => `
    <tr><td>#${r.id}</td><td><strong>${r.dataset_name}</strong></td><td><span class="tag">${r.status}</span></td>
    <td>${r.records_read}</td><td>${r.duplicates_removed}</td><td>${r.nulls_imputed}</td><td>${r.records_loaded}</td></tr>`).join("");

  state.objectTypes = objectTypes;
  state.linkTypes = linkTypes;
  state.links = links;
  state.graph = graph;
  state.lineage = lineage;
  state.datasets = datasets;

  setupQuiverSelectors();
  setupWorkshopForm();
  renderLineageGraph();

  const contourSel = document.getElementById("contour-ds-select");
  contourSel.innerHTML = datasets.map((d) => `<option value="${d.id}">${d.name}</option>`).join("");
  await loadContourDataset();

  document.getElementById("links-count-tag").textContent = `${links.length} links`;
  document.getElementById("links-tbody").innerHTML = links.length
    ? links.map((l) => `<tr><td>${l.source_type_name} <code>${l.source_external_key}</code></td><td><strong>${l.link_type_name}</strong></td><td>${l.target_type_name} <code>${l.target_external_key}</code></td></tr>`).join("")
    : `<tr><td colspan="3" class="hint">No ObjectLinks</td></tr>`;

  renderLayerPills();
  renderOntologyGraph();

  if (objectTypes.length) {
    const keepId = objectTypes.some((t) => t.id === state.selectedTypeId) ? state.selectedTypeId : objectTypes[0].id;
    await selectObjectType(keepId);
  } else {
    state.instances = [];
    renderObjectTypesList();
    renderInstancesTable();
  }

  document.getElementById("connectors-list").innerHTML = connectors
    .map((c) => `<div class="stack-item"><div><strong>${c.name}</strong><div class="item-meta"><code>${JSON.stringify(c.config_json)}</code></div></div><span class="tag">${c.connector_type}</span></div>`)
    .join("");

  document.getElementById("datasets-list").innerHTML = datasets
    .map((d) => `<div class="stack-item"><div><strong>${d.name}</strong><div class="item-meta">${d.description || ""}</div></div><button class="btn btn-primary run-pipeline-btn" data-ds-id="${d.id}">Run Pipeline</button></div>`)
    .join("");

  document.querySelectorAll(".run-pipeline-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        const res = await apiFetch(`/api/v1/pipelines/run/${btn.dataset.dsId}`, { method: "POST" });
        showToast(`Pipeline #${res.pipeline_run_id} (${res.status}): read ${res.records_read}, deduped ${res.duplicates_removed}, imputed ${res.nulls_imputed}`, "success");
        await refreshAll();
      } catch (err) {
        showToast(`Pipeline blocked (${err.status}): ${err.message}`, "error");
      }
    });
  });

  const auditTbody = document.getElementById("audit-tbody");
  try {
    const logs = await apiFetch("/api/v1/audit-logs");
    auditTbody.innerHTML = logs
      .map((l) => `<tr><td>${l.id}</td><td><code>${l.action}</code></td><td>${l.resource}</td><td>${l.resource_id ?? "—"}</td><td><code>${JSON.stringify(l.details)}</code></td></tr>`)
      .join("");
  } catch (err) {
    auditTbody.innerHTML = `<tr><td colspan="5" class="hint">Access Denied (${err.status}): ${err.message}</td></tr>`;
  }
}

function setupGraphControls() {
  const svg = document.getElementById("ontology-graph");
  let dragging = false, startX = 0, startY = 0;

  svg.addEventListener("mousedown", (e) => {
    if (e.target.closest(".v-node")) return;
    dragging = true;
    startX = e.clientX - state.pan.x;
    startY = e.clientY - state.pan.y;
  });
  window.addEventListener("mousemove", (e) => {
    if (!dragging) return;
    state.pan.x = e.clientX - startX;
    state.pan.y = e.clientY - startY;
    const vp = document.getElementById("v-viewport");
    if (vp) vp.setAttribute("transform", `translate(${state.pan.x}, ${state.pan.y}) scale(${state.pan.zoom})`);
  });
  window.addEventListener("mouseup", () => { dragging = false; });

  svg.addEventListener("wheel", (e) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.1 : 0.9;
    state.pan.zoom = Math.min(2.4, Math.max(0.45, state.pan.zoom * factor));
    const vp = document.getElementById("v-viewport");
    if (vp) vp.setAttribute("transform", `translate(${state.pan.x}, ${state.pan.y}) scale(${state.pan.zoom})`);
  }, { passive: false });

  svg.addEventListener("click", () => {
    if (state.selectedNodeId) {
      state.selectedNodeId = null;
      state.searchAroundOnly = false;
      document.getElementById("search-around-btn").classList.remove("active");
      document.getElementById("vertex-inspector").classList.add("hidden");
      renderOntologyGraph();
    }
  });

  document.getElementById("graph-mode-instances").addEventListener("click", () => {
    state.graphMode = "instances";
    document.getElementById("graph-mode-instances").classList.add("active");
    document.getElementById("graph-mode-schema").classList.remove("active");
    renderOntologyGraph();
  });
  document.getElementById("graph-mode-schema").addEventListener("click", () => {
    state.graphMode = "schema";
    document.getElementById("graph-mode-schema").classList.add("active");
    document.getElementById("graph-mode-instances").classList.remove("active");
    renderOntologyGraph();
  });
  document.getElementById("layout-dag").addEventListener("click", () => {
    state.graphLayout = "dag";
    document.getElementById("layout-dag").classList.add("active");
    document.getElementById("layout-radial").classList.remove("active");
    renderOntologyGraph();
  });
  document.getElementById("layout-radial").addEventListener("click", () => {
    state.graphLayout = "radial";
    document.getElementById("layout-radial").classList.add("active");
    document.getElementById("layout-dag").classList.remove("active");
    renderOntologyGraph();
  });
  document.getElementById("search-around-btn").addEventListener("click", (e) => {
    if (!state.selectedNodeId) {
      showToast("Click any object node first, then click Search Around.", "error");
      return;
    }
    state.searchAroundOnly = !state.searchAroundOnly;
    e.target.classList.toggle("active", state.searchAroundOnly);
    renderOntologyGraph();
  });
  document.getElementById("zoom-in-btn").addEventListener("click", () => { state.pan.zoom = Math.min(2.4, state.pan.zoom * 1.15); renderOntologyGraph(); });
  document.getElementById("zoom-out-btn").addEventListener("click", () => { state.pan.zoom = Math.max(0.45, state.pan.zoom * 0.85); renderOntologyGraph(); });
  document.getElementById("zoom-fit-btn").addEventListener("click", () => { state.pan = { x: 0, y: 0, zoom: 1 }; renderOntologyGraph(); });
  document.getElementById("insp-close-btn").addEventListener("click", () => {
    state.selectedNodeId = null;
    state.searchAroundOnly = false;
    document.getElementById("search-around-btn").classList.remove("active");
    document.getElementById("vertex-inspector").classList.add("hidden");
    renderOntologyGraph();
  });
}

async function init() {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      tab.classList.add("active");
      document.getElementById(`tab-${tab.dataset.tab}`).classList.add("active");
    });
  });

  setupGraphControls();
  document.getElementById("instance-search").addEventListener("input", renderInstancesTable);
  document.getElementById("quiver-ot-select").addEventListener("change", updateQuiverMetrics);
  document.getElementById("quiver-metric-select").addEventListener("change", renderQuiverChart);

  document.getElementById("ws-instance-select").addEventListener("change", updateWorkshopProps);
  document.getElementById("ws-prop-key").addEventListener("change", () => {
    const id = Number(document.getElementById("ws-instance-select").value);
    const node = (state.graph.nodes || []).find((n) => n.id === id);
    const key = document.getElementById("ws-prop-key").value;
    document.getElementById("ws-prop-val").value = node?.properties?.[key] ?? "";
  });

  document.getElementById("workshop-action-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = Number(document.getElementById("ws-instance-select").value);
    const key = document.getElementById("ws-prop-key").value;
    const rawVal = document.getElementById("ws-prop-val").value;
    const actionName = document.getElementById("ws-action-name").value.trim();
    const parsedVal = rawVal !== "" && !Number.isNaN(Number(rawVal)) ? Number(rawVal) : rawVal;

    try {
      const res = await apiFetch(`/api/v1/ontology/objects/${id}/action`, {
        method: "POST",
        body: JSON.stringify({ action_name: actionName, updates: { [key]: parsedVal } }),
      });
      showToast(`Workshop Action '${actionName}' applied to ${res.external_key}!`, "success");
      await refreshAll();
    } catch (err) {
      showToast(`Action blocked (${err.status}): ${err.message}`, "error");
      await refreshAll();
    }
  });

  document.getElementById("contour-ds-select").addEventListener("change", loadContourDataset);
  document.getElementById("contour-filter-input").addEventListener("input", renderContourTables);
  document.getElementById("contour-groupby-select").addEventListener("change", renderContourTables);
  document.getElementById("contour-aggcol-select").addEventListener("change", renderContourTables);

  document.getElementById("create-ot-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/api/v1/ontology/object-types", {
        method: "POST",
        body: JSON.stringify({
          api_name: document.getElementById("ot-api-name").value.trim(),
          display_name: document.getElementById("ot-display-name").value.trim(),
          primary_key_field: document.getElementById("ot-pk-field").value.trim(),
        }),
      });
      showToast(`Created ObjectType '${res.api_name}' (id=${res.id})`, "success");
      e.target.reset();
      await refreshAll();
    } catch (err) {
      showToast(`RBAC / Error (${err.status}): ${err.message}`, "error");
      await refreshAll();
    }
  });

  document.getElementById("test-cross-tenant-btn").addEventListener("click", async () => {
    const otherId = state.me?.organization_id === 1 ? 3 : 1;
    const box = document.getElementById("security-test-result");
    box.classList.remove("hidden");
    try {
      await apiFetch(`/api/v1/datasets/${otherId}`);
    } catch (err) {
      box.textContent = `GET /api/v1/datasets/${otherId}\nHTTP ${err.status} -> ${JSON.stringify(err.data, null, 2)}`;
      showToast(`Cross-tenant access blocked (HTTP ${err.status}) & logged!`, "error");
      await refreshAll();
    }
  });

  document.getElementById("reset-demo-btn").addEventListener("click", async () => {
    await apiFetch("/api/v1/demo/reset", { method: "POST" });
    showToast("Demo database reset & reseeded!", "success");
    const sel = document.getElementById("quick-account-select");
    if (sel.value) {
      const acct = JSON.parse(sel.value);
      await login(acct.email, acct.password);
    }
  });

  const demo = await apiFetch("/api/v1/demo/accounts");
  const select = document.getElementById("quick-account-select");
  demo.accounts.forEach((a) => {
    const opt = document.createElement("option");
    opt.value = JSON.stringify(a);
    opt.textContent = a.label;
    select.appendChild(opt);
  });

  select.addEventListener("change", async () => {
    if (!select.value) return;
    const acct = JSON.parse(select.value);
    await login(acct.email, acct.password);
    showToast(`Signed in as ${acct.label}`, "success");
  });

  if (demo.accounts.length) {
    select.selectedIndex = 1;
    const first = demo.accounts[0];
    await login(first.email, first.password);
  }
}

init().catch((err) => showToast(err.message, "error"));
