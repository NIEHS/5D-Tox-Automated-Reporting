/* explore/app.js: what every view of the explore pages shares: asking the server, the address
   (the part after "#"), small builders of HTML, and the charts drawn the same way everywhere. */
"use strict";

const VIEWS = {};          // name -> function(root, params), filled by the other files
let OV = null;             // the answer of api/overview, asked once
const LEVELS = ["Control", "Low", "Middle", "High"];
const LEVEL_COLOR = { Control: "#8a94a0", Low: "#84b9f3", Middle: "#338ced", High: "#0e3d7e" };
const DIVERGING = [[0, "#0f4a96"], [0.2, "#338ced"], [0.4, "#b6d5f8"], [0.5, "#efefef"], [0.6, "#f7c4b4"], [0.8, "#dd5b45"], [1, "#96190f"]];
const SEQUENTIAL = [[0, "#f3f5f7"], [0.15, "#fde3c8"], [0.4, "#f6a961"], [0.7, "#d1601b"], [1, "#7a2e05"]];
const FONT = { family: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif', size: 12, color: "#1f2933" };
const CONFIG = { displaylogo: false, responsive: true, modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"] };

// ── small things ────────────────────────────────────────────────────────────
function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "html") el.innerHTML = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  add(el, children);
  return el;
}
/* Children may be nodes, text, or lists of them; nothing is put in for null or false. */
const nodes = (children) => children.flat(Infinity).filter((c) => c != null && c !== false).map((c) => (c.nodeType ? c : document.createTextNode(c)));
function add(el, ...children) { el.append(...nodes(children)); }
function put(el, ...children) { el.replaceChildren(...nodes(children)); }
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmt = (v, digits = 3) => (v == null || Number.isNaN(v) ? "" : Math.abs(v) >= 1000 ? Math.round(v).toLocaleString("en-US") : String(+Number(v).toPrecision(digits)));
const signed = (v, digits = 2) => (v == null ? "" : (v > 0 ? "+" : "") + Number(v).toFixed(digits));
const fold = (log2) => (log2 == null ? "" : log2 >= 0 ? `${fmt(2 ** log2)}-fold` : `1/${fmt(2 ** -log2)}`);
const clip = (s, n) => (s.length > n ? s.slice(0, n - 1) + "\u2026" : s);

const asked = new Map();
function api(path, params) {
  const query = new URLSearchParams(Object.entries(params || {}).filter(([, v]) => v != null && v !== "")).toString();
  const url = "api/" + path + (query ? "?" + query : "");
  if (!asked.has(url)) {
    asked.set(url, fetch(url).then(async (r) => {
      if (!r.ok) {
        let why = r.statusText;
        try { why = (await r.json()).detail || why; } catch (e) { /* not JSON */ }
        asked.delete(url);
        throw new Error(why);
      }
      return r.json();
    }));
    if (asked.size > 300) asked.delete(asked.keys().next().value);
  }
  return asked.get(url);
}

function href(view, params) {
  const query = new URLSearchParams(Object.entries(params || {}).filter(([, v]) => v != null && v !== "")).toString();
  return "#" + view + (query ? "?" + query : "");
}
function go(view, params) { location.hash = href(view, params); }
/* Change what the address says without drawing the page again (a choice inside a view). */
function remember(view, params) { history.replaceState(null, "", href(view, params)); }
function here() {
  const [view, query] = location.hash.replace(/^#/, "").split("?");
  return { view: view || "overview", params: Object.fromEntries(new URLSearchParams(query || "")) };
}

let drawing = 0;
async function route() {
  const { view, params } = here();
  const draw = VIEWS[view] || VIEWS.overview;
  for (const a of document.querySelectorAll("#nav a[data-view]")) a.classList.toggle("on", a.dataset.view === view);
  const root = document.getElementById("main");
  document.getElementById("drawer").hidden = true;
  const mine = ++drawing;
  const fresh = h("div", {});
  try {
    put(root, fresh);
    await draw(fresh, params, () => mine === drawing);
  } catch (e) {
    console.error(e);
    if (mine === drawing) fresh.append(h("p", { class: "error" }, "This could not be shown: " + e.message));
  }
  window.scrollTo(0, 0);
}

async function start() {
  document.getElementById("drawer-close").addEventListener("click", () => { document.getElementById("drawer").hidden = true; });
  const warming = async () => {
    const w = await fetch("api/warm").then((r) => r.json()).catch(() => ({ warm: true }));
    document.getElementById("warming").hidden = w.warm;
    if (!w.warm) setTimeout(warming, 3000);
  };
  warming();
  try {
    OV = await api("overview");
    OV.byName = Object.fromEntries(OV.compounds.map((c) => [c.compound_name, c]));
    OV.kind = Object.fromEntries(OV.kinds.map((k) => [k.key, k]));
    OV.endpoint = Object.fromEntries(OV.endpoints.map((e) => [e.key, e]));
    OV.system = Object.fromEntries(OV.systems.map((s) => [s.key, s]));
  } catch (e) {
    document.getElementById("main").replaceChildren(h("p", { class: "error" }, e.message));
    return;
  }
  window.addEventListener("hashchange", route);
  route();
}

/* The test of a compound of one kind (or the first there is). */
function testOf(compound, kind) {
  const c = OV.byName[compound];
  return c && (c.tests.find((t) => t.kind === kind) || c.tests[0]);
}

// ── controls ────────────────────────────────────────────────────────────────
function select(options, value, onchange, attrs) {
  const el = h("select", { ...(attrs || {}), onchange: (e) => onchange(e.target.value) });
  let group = null, parent = el;
  for (const o of options) {
    const opt = typeof o === "string" ? { value: o, label: o } : o;
    if (opt.group !== undefined && opt.group !== group) { group = opt.group; parent = h("optgroup", { label: group }); el.append(parent); }
    parent.append(h("option", { value: opt.value, selected: String(opt.value) === String(value) }, opt.label));
  }
  return el;
}
function segmented(options, value, onchange) {
  const el = h("span", { class: "seg" });
  for (const o of options) {
    const opt = typeof o === "string" ? { value: o, label: o } : o;
    el.append(h("button", { class: String(opt.value) === String(value) ? "on" : "", title: opt.title, onclick: () => {
      for (const b of el.children) b.classList.remove("on");
      el.children[options.indexOf(o)].classList.add("on");
      onchange(opt.value);
    } }, opt.label));
  }
  return el;
}
const labeled = (text, control) => h("label", {}, text, control);
function compoundSelect(value, onchange, only) {
  const list = OV.compounds.filter((c) => !only || only(c)).map((c) => ({ value: c.compound_name, label: c.compound_name }));
  return select(list, value, onchange);
}
function endpointSelect(value, onchange, only) {
  return select(OV.endpoints.filter((e) => !only || only(e)).map((e) => ({ value: e.key, group: e.kind,
    label: e.name === e.full_name ? e.name : `${e.name}: ${e.full_name}` })), value, onchange);
}

/* A table whose columns sort on a click.  cols: {key, label, num, show(row) -> text or node, title}. */
function table(cols, rows, opts = {}) {
  let sortKey = opts.sort, descending = opts.descending ?? true;
  const el = h("table", { class: "t" + (opts.class ? " " + opts.class : "") });
  const draw = () => {
    const sorted = [...rows];
    if (sortKey) {
      sorted.sort((a, b) => {
        const x = a[sortKey], y = b[sortKey];
        if (x == null && y == null) return 0;
        if (x == null) return 1;
        if (y == null) return -1;
        return (typeof x === "number" ? x - y : String(x).localeCompare(String(y), "en", { sensitivity: "base" })) * (descending ? -1 : 1);
      });
    }
    put(el, 
      h("thead", {}, h("tr", {}, cols.map((c) => h("th", { class: c.num ? "num" : "", title: c.title || "Sort by this column",
        onclick: () => { descending = sortKey === c.key ? !descending : !!c.num; sortKey = c.key; draw(); } },
      c.label + (sortKey === c.key ? (descending ? " \u25BE" : " \u25B4") : ""))))),
      h("tbody", {}, sorted.map((r) => h("tr", { class: (opts.onRow ? "pick" : "") + (opts.selected && opts.selected(r) ? " sel" : ""),
        onclick: opts.onRow ? (e) => { if (e.target.tagName !== "A") opts.onRow(r, e.currentTarget); } : null },
      cols.map((c) => h("td", { class: (c.num ? "num " : "") + (c.class || "") }, c.show ? c.show(r) : (c.num ? fmt(r[c.key]) : r[c.key] ?? ""))))))
    );
  };
  draw();
  return el;
}

// ── charts ──────────────────────────────────────────────────────────────────
function plot(el, traces, layout, onClick) {
  const full = { font: FONT, paper_bgcolor: "#fff", plot_bgcolor: "#fff", hoverlabel: { font: FONT, align: "left" }, ...layout,
    margin: { l: 60, r: 20, t: 30, b: 50, ...(layout.margin || {}) } };
  for (const axis of ["xaxis", "yaxis"]) full[axis] = { gridcolor: "#e9eef3", zerolinecolor: "#c5ced8", linecolor: "#c5ced8", ...(full[axis] || {}) };
  Plotly.react(el, traces, full, CONFIG);
  if (onClick) { el.removeAllListeners && el.removeAllListeners("plotly_click"); el.on("plotly_click", (e) => e.points && e.points[0] && onClick(e.points[0], e)); }
}

const levelLetter = (level) => level[0];
/* A grid of colored cells: rows down, (kind of test, time point, dose level) across, with the time
   points and the kinds of test named above the columns.
   spec: rows [label], cols [{kind,time,level}], z [[number]], hover [[text]], cells [[text]] (written in the cell),
         diverging (true: blue-gray-red around 0; false: light to dark), limit (the value at full color),
         bar (title of the color bar), rowHeight, left (margin for the labels), breaks [row numbers a line is drawn above],
         onClick(rowNumber, colNumber) */
function gridChart(el, spec) {
  const n = spec.cols.length, rows = spec.rows.length;
  if (!rows || !n) { Plotly.purge(el); put(el, h("div", { class: "empty" }, spec.empty || "Nothing to show.")); return; }
  if (el.querySelector(".empty")) put(el, );
  const rowHeight = spec.rowHeight || 17, top = 44;
  const body = Math.max(rows * rowHeight, 120), bottom = 26 + body - rows * rowHeight;  // room for the color bar beside a few rows
  const kinds = [...new Set(spec.cols.map((c) => c.kind))];
  const shapes = [], annotations = [];
  let i = 0;
  while (i < n) {  // one time point: its name above, a white line after
    let j = i;
    while (j + 1 < n && spec.cols[j + 1].time === spec.cols[i].time && spec.cols[j + 1].kind === spec.cols[i].kind) j++;
    annotations.push({ x: (i + j) / 2, y: 1, yref: "paper", yanchor: "bottom", yshift: 2, text: spec.cols[i].time, showarrow: false, font: { size: 11 } });
    if (j + 1 < n) {
      const edge = spec.cols[j + 1].kind !== spec.cols[i].kind;
      shapes.push({ type: "line", x0: j + 0.5, x1: j + 0.5, y0: 0, y1: 1, yref: "paper", line: { color: "#fff", width: edge ? 8 : 3 } });
    }
    i = j + 1;
  }
  if (kinds.length > 1 || spec.nameKinds) {
    for (const kind of kinds) {
      const at = spec.cols.map((c, k) => (c.kind === kind ? k : -1)).filter((k) => k >= 0);
      annotations.push({ x: (at[0] + at[at.length - 1]) / 2, y: 1, yref: "paper", yanchor: "bottom", yshift: 20,
        text: `<b>${OV.kind[kind] ? OV.kind[kind].label : kind}</b>`, showarrow: false, font: { size: 12 } });
    }
  }
  for (const b of spec.breaks || []) shapes.push({ type: "line", x0: 0, x1: 1, xref: "paper", y0: b - 0.5, y1: b - 0.5, line: { color: "#fff", width: 5 } });
  const limit = spec.limit || 1;
  const trace = {
    type: "heatmap", x: spec.cols.map((_, k) => k), y: spec.rows.map((_, k) => k), z: spec.z, customdata: spec.hover,
    colorscale: spec.diverging ? DIVERGING : SEQUENTIAL, zmin: spec.diverging ? -limit : 0, zmax: limit, xgap: 1, ygap: 1,
    hoverongaps: false,
    hovertemplate: "%{customdata}<extra></extra>",
    colorbar: { title: { text: spec.bar || "", side: "right", font: { size: 11 } }, thickness: 10, len: Math.min(220, body), lenmode: "pixels", y: 1, yanchor: "top", outlinewidth: 0 },
  };
  if (spec.cells) { trace.text = spec.cells; trace.texttemplate = "%{text}"; trace.textfont = { size: 10 }; }
  el.style.minHeight = "0";
  plot(el, [trace], {
    height: body + top + 26, margin: { l: spec.left || 200, r: 70, t: top, b: bottom },
    xaxis: { tickmode: "array", tickvals: spec.cols.map((_, k) => k), ticktext: spec.cols.map((c) => levelLetter(c.level)), side: "bottom",
      showgrid: false, zeroline: false, fixedrange: true, ticks: "", tickfont: { size: 10 }, range: [-0.5, n - 0.5], showline: false },
    yaxis: { tickmode: "array", tickvals: spec.rows.map((_, k) => k), ticktext: spec.rows, autorange: false, range: [rows - 0.5, -0.5],
      showgrid: false, zeroline: false, fixedrange: true, ticks: "", showline: false },
    shapes, annotations,
  }, spec.onClick ? (p) => spec.onClick(p.y, p.x) : null);
}

/* Points of single animals (or arrays) by time point and dose level, with each group's mean as a bar.
   rows: {time, level, value, sample, hover, open (drawn hollow)}; opts: times, yTitle, log, onClick(row) */
function stripChart(el, rows, opts) {
  const times = opts.times.filter((t) => rows.some((r) => r.time === t));
  const levels = LEVELS.filter((l) => rows.some((r) => r.level === l));
  const traces = [], shapes = [];
  const width = 0.8 / Math.max(levels.length, 1);
  levels.forEach((level, li) => {
    const mine = rows.filter((r) => r.level === level && r.value != null && (!opts.log || r.value > 0));
    const x = mine.map((r) => {
      const peers = mine.filter((p) => p.time === r.time);
      const k = peers.indexOf(r);
      return times.indexOf(r.time) - 0.4 + width * (li + 0.5) + (peers.length > 1 ? (k / (peers.length - 1) - 0.5) * width * 0.55 : 0);
    });
    traces.push({ type: "scatter", mode: "markers", name: level, x, y: mine.map((r) => r.value), customdata: mine.map((r) => r.hover),
      hovertemplate: "%{customdata}<extra></extra>",
      marker: { color: mine.map((r) => (r.open ? "#fff" : LEVEL_COLOR[level])), size: 8, line: { color: LEVEL_COLOR[level], width: 1.5 } } });
    traces[traces.length - 1].rows = mine;
    times.forEach((time, ti) => {
      const values = mine.filter((r) => r.time === time).map((r) => r.value);
      if (!values.length) return;
      const mean = values.reduce((a, b) => a + b, 0) / values.length;
      const x0 = ti - 0.4 + width * li + width * 0.1, x1 = ti - 0.4 + width * (li + 1) - width * 0.1;
      shapes.push({ type: "line", x0, x1, y0: mean, y1: mean, line: { color: LEVEL_COLOR[level], width: 2 } });
    });
  });
  plot(el, traces, {
    height: opts.height || 330, shapes, showlegend: true, legend: { orientation: "h", y: 1.02, yanchor: "bottom", x: 0 },
    margin: { t: 40, l: 70 },
    xaxis: { tickmode: "array", tickvals: times.map((_, k) => k), ticktext: times, range: [-0.5, times.length - 0.5], showgrid: false, zeroline: false },
    yaxis: { title: { text: opts.yTitle }, type: opts.log ? "log" : "linear", zeroline: false },
  }, opts.onClick ? (p) => opts.onClick(p.data.rows[p.pointNumber]) : null);
}

/* What a number is, said under a chart. */
const from = (text) => h("div", { class: "from", html: text });

// ── one animal, in a panel at the side ──────────────────────────────────────
async function showAnimal(sample) {
  const drawer = document.getElementById("drawer"), body = document.getElementById("drawer-body");
  drawer.hidden = false;
  put(body, h("p", { class: "note" }, "Loading\u2026"));
  let a;
  try { a = await api("animal", { sample }); } catch (e) { put(body, h("p", { class: "error" }, e.message)); return; }
  const vivo = a.kind.includes("in_vivo");
  const kinds = [...new Set(a.measured.map((m) => m.kind))];
  put(body, 
    h("h2", {}, (vivo ? "Animal " : "Culture sample ") + a.sample),
    h("div", { class: "small" }, "Test " + a.exp + ", group " + a.group + ", individual " + a.sample.split("-")[2]),
    h("dl", { class: "kv" },
      h("dt", {}, "Compound"), h("dd", {}, h("a", { href: href("compound", { name: a.compound, exp: a.exp }), onclick: () => { drawer.hidden = true; } }, a.compound)),
      h("dt", {}, "Test"), h("dd", {}, a.kind_label + (a.route ? ", " + a.route.toLowerCase() : "")),
      h("dt", {}, "Dose"), h("dd", {}, `${a.level}: ${a.dose} ${a.unit}`),
      h("dt", {}, vivo ? "Sacrifice" : "Exposure"), h("dd", {}, a.time),
      vivo ? [h("dt", {}, "Animal"), h("dd", {}, `${a.sex} ${a.strain}, ${a.age_weeks} weeks`)] : null,
      h("dt", {}, "Arrays"), h("dd", {}, a.arrays.length ? a.arrays.map((x) => `${x.organ} (${x.chip}, barcode ${x.barcode})`).join("; ") : "none"),
      a.died ? [h("dt", {}, "Fate"), h("dd", {}, h("span", { class: "tag bad" }, "died; not examined"))] : null),
    vivo ? h("h3", {}, "Histopathology") : null,
    vivo ? (a.findings.length ? table([{ key: "organ", label: "Organ" }, { key: "finding", label: "Finding" }, { key: "topography", label: "Site" },
      { key: "grade", label: "Grade", show: (r) => (r.grade === "P" ? "present" : r.grade) },
      { key: "spontaneous", label: "", show: (r) => (r.spontaneous ? h("span", { class: "tag" }, "judged spontaneous") : "") }], a.findings)
      : h("p", { class: "small" }, a.died ? "Not examined." : "No finding recorded in liver or kidney.")) : null,
    a.body_weight.length > 1 ? [h("h3", {}, "Body weight"), h("p", { class: "small" }, a.body_weight.map((w) => `day ${w.day}: ${w.value} g`).join("; "))] : null,
    kinds.map((kind) => [h("h3", {}, kind), table([
      { key: "name", label: "Endpoint", show: (r) => h("span", { title: r.full_name }, r.name) },
      { key: "value", label: "This " + (vivo ? "animal" : "sample"), num: true, show: (r) => fmt(r.value, 5) },
      { key: "unit", label: "Unit" },
      { key: "control_mean", label: "Control mean", num: true, title: "Mean of the control group of the same test and time point", show: (r) => fmt(r.control_mean, 4) },
      { key: "ratio", label: "Ratio", num: true, title: "This value divided by the control mean", show: (r) => (r.control_mean > 0 ? fmt(r.value / r.control_mean, 3) : "") },
    ], a.measured.filter((m) => m.kind === kind))]),
    from("Values as in the archive's tables; relative organ weights are computed here. The control mean is that of the control group of the same test and time point.")
  );
}

VIEWS.about = (root) => {
  const m = OV.meta;
  add(root, 
    h("h2", {}, "What the numbers are"),
    h("div", { class: "lead", html: `
<p><b>The design.</b> Each compound was given in up to four kinds of test: to rats once (sacrifice 3, 6, 9 and 24 hours after the dose),
to rats daily (sacrifice on day 4, 8, 15 and 29, 24 hours after the last dose), and to rat and human hepatocytes in culture (2, 8 and 24 hours).
Every test is a grid of dose level (control, low, middle, high) by time point; a cell of the grid is a group of five rats, three of them with arrays,
or two culture samples. All rats are male Crj:CD(SD)IGS, six weeks old at the start.</p>
<p><b>A change</b> is always that of a dosed group against the <i>control group of the same test and the same time point</i>.
For body and organ weights, clinical chemistry and hematology: the log2 ratio of the group mean to the control mean (1 = doubled, &minus;1 = halved),
or the same as a percent change. The p value is that of Welch's t test between the two groups (five animals each, as a rule); it is <i>not</i> adjusted for the number of
comparisons and is a guide to the eye, not a finding. Relative organ weights (organ weight / terminal body weight &times; 100) are computed here; everything else is as the archive has it.</p>
<p><b>Histopathology.</b> The archive records findings, not their absence: an examined animal with no record of a finding is taken not to have had it.
Incidence is the number of animals with the finding out of those examined; the ${OV.counts.died} animals recorded as dead were not examined and are left out.
Mean severity counts none as 0, minimal as 1, slight as 2, moderate as 3, severe as 4, and "present" (no grade given) as 1, averaged over the examined animals of the group.
Where a finding is recorded twice for an animal the higher grade stands. The pathologists' judgment that a finding was spontaneous is shown, and nothing is left out because of it.</p>
<p><b>Gene expression.</b> ${(m.counts.arrays_rat + m.counts.arrays_human).toLocaleString("en-US")} arrays: Affymetrix Rat230_2 (${m.counts.probes_rat.toLocaleString("en-US")} probe sets) and HG-U133_Plus_2 (${m.counts.probes_human.toLocaleString("en-US")}).
The CEL files were normalized with RMA, one test and organ at a time, so a log2 value is comparable within a test and less so between tests; for that reason every comparison across compounds uses
the <i>log2 ratio to the time-matched control</i>: the mean log2 value of the arrays of a dosed group less the mean of the control arrays of the same test and time point (three against three in the animals, two against two in culture).
With so few arrays a single large ratio can be one animal; the list of a compound's most changed genes therefore can require that every dosed array lies beyond every control array.
Probe sets are named after the Bioconductor annotation packages (${esc(m.genes)}).</p>
<p><b>Alike and following.</b> "Similar responses" is the Pearson correlation between the log2 ratios of two conditions over the probe sets that change most in the condition asked about.
"Genes and findings" is the Pearson correlation, across all dosed groups of one set of arrays, between a probe set's log2 ratio and an endpoint's log2 ratio, a finding's incidence, or another probe set.
The apical side uses all animals of a group, the arrays three of them; the animal-by-animal chart pairs each array with the same animal's own value.
A correlation across many compounds says which genes move with a finding in this data set; it does not say why.</p>
<p><b>The store.</b> Built ${esc(m.built)} by tooling/tggates/webapp/build_explore_store.py from the archive's tables and the normalized arrays.</p>` }));
};
