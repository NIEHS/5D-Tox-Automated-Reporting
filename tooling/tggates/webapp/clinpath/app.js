/* The clinical pathology pages: at a glance, all endpoints, one run in depth.
 *
 * Everything shown comes from api/summary, api/endpoints and api/run (clinpath_app.py), which
 * read what BMDExpress wrote. Nothing is modeled here: the benchmark doses and the effect
 * levels are the engine's own. The dose-response chart draws the animals behind a result.
 */
'use strict';

const $ = (sel, el = document) => el.querySelector(sel);
const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') e.className = v; else if (k === 'html') e.innerHTML = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v);
  }
  for (const kid of kids.flat(Infinity)) if (kid != null) e.append(kid.nodeType ? kid : document.createTextNode(kid));
  return e;
};
const get = async (path) => { const r = await fetch(path); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); };
const fmt = (x, d = 3) => (x == null || Number.isNaN(x)) ? '' : (Math.abs(x) >= 1000 ? x.toFixed(0) : Number(x.toPrecision(d)).toString());
const pfmt = (p) => p == null ? '' : (p < 0.001 ? '< 0.001' : p.toFixed(3));
const kindSays = (k) => k && k.endsWith('Single') ? 'Single dose' : 'Repeat dose';
const timeSays = (t) => String(t).replace(/^(\d+)(day|hr)$/, '$1 $2');

const VERDICT_COLOR = { dose: '#067647', level_only: '#0e7090', no_response: '#cbd2d9', not_run: '#b54708' };
const DATA_COLOR = { clinical_chemistry: '#b54708', hematology: '#0b6e99', organ_weight: '#5f6b7a' };
const PLOT = { displaylogo: false, responsive: true, modeBarButtonsToRemove: ['lasso2d', 'select2d', 'autoScale2d'] };
const BASE = { margin: { l: 60, r: 20, t: 10, b: 50 }, font: { family: 'system-ui, sans-serif', size: 12 }, paper_bgcolor: '#fff', plot_bgcolor: '#fff' };

/* What the list shows when nothing has been chosen yet, and what is remembered once something has.
 *
 * The defaults are one endpoint in every chemical, so the first thing seen is a chart that can be
 * read. What a person then chooses (the controls of the list, a box drawn on the chart, the
 * chart's own settings, the sort) is kept in the browser and is there on the next visit.
 */
const LIST_DEFAULTS = { q: '', exact: false, data: 'clinical_chemistry', kind: 'Repeat', verdict: '', endpoint: 'ALT(IU/L)', category: '' };
const CHART_DEFAULTS = { x: 'level', y: 'ratio', boxes: true };
const REMEMBERED = 'tggates.clinpath.list.v1';
const remembered = (() => { try { return JSON.parse(localStorage.getItem(REMEMBERED)) || {}; } catch (e) { return {}; } })();
const remember = () => {
  try {
    const f = state.filter;
    localStorage.setItem(REMEMBERED, JSON.stringify({ filter: { ...f, box: f.box ? [...f.box] : undefined }, chart: chartState, sort: state.sort, picked: state.picked }));
  } catch (e) { /* a browser that keeps nothing still shows the list */ }
};
const state = { summary: null, endpoints: [],
  filter: remembered.filter ? { ...remembered.filter, box: remembered.filter.box ? new Set(remembered.filter.box) : undefined } : { ...LIST_DEFAULTS },
  sort: remembered.sort || { key: 'COMPOUND_NAME', dir: 1 }, view: 'glance',
  picked: Array.isArray(remembered.picked) ? remembered.picked.slice(0, 6) : [] };   // the rows chosen in the list (picked.js)
if (!state.filter.box) delete state.filter.box;
const runKey = (r) => `${r.EXP_ID}/${r.TIME_POINT}/${r.KIND_OF_DATA}`;
const tag = (v) => el('span', { class: `tag v-${v}` }, state.summary.verdicts[v]);

/* ---------- moving about ---------- */

function show() {
  const parts = location.hash.replace('#', '').split('/');
  const view = parts[0];
  state.view = ['glance', 'list', 'run', 'bmdx', 'about'].includes(view) ? view : 'glance';
  document.querySelectorAll('.view').forEach((v) => v.classList.toggle('on', v.id === state.view));
  document.querySelectorAll('header nav a').forEach((n) => n.classList.toggle('on', n.dataset.view === state.view));
  if (state.view === 'glance') drawGlance();
  if (state.view === 'list') drawList();
  if (state.view === 'bmdx') drawBmdx(parts[1], parts[2], parts[3]);
  if (state.view === 'run') drawRun(parts[1], parts[2], parts[3], parts[4] && decodeURIComponent(parts[4]));
}
const openRun = (r, endpoint) => { location.hash = `#run/${runKey(r)}${endpoint ? '/' + encodeURIComponent(endpoint) : ''}`; };

/* ---------- at a glance ---------- */

function drawGlance() {
  const root = $('#glance'); root.replaceChildren();
  const s = state.summary;
  const n = Object.fromEntries(s.counts.map((c) => [c.verdict, c.n]));
  root.append(el('h2', {}, 'At a glance'),
    el('p', { class: 'note' }, `${s.runs_ok} runs of ${s.runs} went through: one test, at one time point, for one of clinical chemistry, `
      + `hematology and organ weight. ${s.says}`),
    el('div', { class: 'cards' },
      card(s.measured, 'endpoints measured in the runs that went through'),
      card(n.dose + n.level_only + n.no_response, 'through the trend test'),
      card(n.dose, 'with a benchmark dose', 'dose'),
      card(s.usable, 'doses through the usual checks', 'dose'),
      card(n.level_only, 'respond, but no dose reached', 'level_only'),
      card(state.endpoints.filter((e) => !(e.USABLE && e.BMD != null) && e.LOEL != null).length,
        'no usable dose, but an effect level', 'level_only'),
      card(s.runs - s.runs_ok, 'runs that did not go through')),
    el('div', { class: 'cards' },
      card(s.categories, 'category results, over every run'),
      card(s.categories_passed, 'of them with a benchmark dose after the engine\'s filters', 'dose'),
      card(s.categories_noted, 'where the mapping and the archive disagree')));

  const panels = [
    ['outcomes', 'How the endpoints came out', 'Every endpoint that went through the trend test, by kind of data and kind of test. A click on a bar lists them.'],
    ['sensitive', 'The lowest benchmark doses', 'The lowest benchmark dose of each compound and endpoint, as a share of the highest dose tested, so compounds given at '
      + 'very different doses can be set side by side. Bars are the lower and upper bounds. The 40 lowest are shown; a click opens the run. '
      + 'Doses that do not pass the usual checks are left out unless asked for: without them this chart is led by fits reaching a dose far below anything tested.'],
    ['map', 'Compounds by endpoint', 'Each square is the lowest benchmark dose of that compound and endpoint, as a share of the highest dose tested '
      + '(darker is lower, so more potent). A click opens the run.'],
    ['categories', 'The defined categories', 'The category analysis of every run, by category. The mapping names one category per endpoint, so a bar is '
      + 'that endpoint: how often it is in the category analysis, and how often a benchmark dose is left after the filters the engine applies in this step '
      + '(a dose above the highest dose tested, or an R\u00b2 under 0.6, is not counted). The kidney category has three components, the left, right and total weights. '
      + 'The histopathology is not here: its doses come from EPA\'s CatReg, not BMDExpress. A click lists the category.'],
    ['often', 'The endpoints that respond most often', 'How often each endpoint responded, over every compound and time point. A click lists it.'],
  ];
  for (const [id, title, say] of panels) {
    root.append(el('div', { class: 'panel' }, el('h3', {}, title), el('p', { class: 'say' }, say),
      el('div', { class: 'controls', id: `${id}-controls` }), el('div', { class: 'plot', id: `g-${id}` })));
  }
  glanceOutcomes(); glanceSensitive(); glanceMap(); glanceCategories(); glanceOften();
}

function glanceCategories() {
  const table = [...(state.summary.category_table || [])].reverse();
  if (!table.length) { $('#g-categories').replaceChildren(el('p', { class: 'note' }, 'The category analysis has not been gathered.')); return; }
  const label = (t) => `${t.id}: ${t.name}${t.noted ? ' *' : ''}`;
  const traces = [['passed', 'A benchmark dose after the engine\'s filters', VERDICT_COLOR.dose, (t) => t.passed],
    ['filtered', 'No benchmark dose, or filtered out', VERDICT_COLOR.no_response, (t) => t.results - t.passed]].map(([, name, color, n]) => ({
    type: 'bar', orientation: 'h', name, marker: { color }, y: table.map(label), x: table.map(n), customdata: table.map((t) => t.id),
    hovertemplate: '%{y}<br>%{fullData.name}: %{x}<extra></extra>' }));
  Plotly.newPlot('g-categories', traces, { ...BASE, barmode: 'stack', height: 120 + table.length * 18, margin: { l: 250, r: 20, t: 10, b: 40 },
    legend: { orientation: 'h', y: -0.06 }, xaxis: { title: 'runs with a result in this category' }, yaxis: { automargin: true } }, PLOT);
  $('#g-categories').on('plotly_click', (ev) => {
    state.filter = { q: '', kind: '', data: '', verdict: '', category: ev.points[0].customdata }; location.hash = '#list';
  });
  $('#categories-controls').replaceChildren(el('span', { class: 'note' },
    '* the mapping and the archive disagree about this category; the note is on each row of the list and of the run.'));
}
const card = (n, label, verdict) => el('div', { class: 'card' },
  el('div', { class: 'n', style: verdict ? `color:${VERDICT_COLOR[verdict]}` : '' }, String(n ?? 0)), el('div', { class: 'l' }, label));

function glanceOutcomes() {
  const groups = [];
  for (const data of Object.keys(state.summary.kinds_of_data)) for (const kind of ['Single', 'Repeat']) {
    groups.push({ data, kind, label: `${state.summary.kinds_of_data[data]}, ${kind.toLowerCase()} dose` });
  }
  const traces = Object.keys(state.summary.verdicts).filter((v) => v !== 'not_run').map((v) => ({
    type: 'bar', orientation: 'h', name: state.summary.verdicts[v], marker: { color: VERDICT_COLOR[v] },
    y: groups.map((g) => g.label), customdata: groups.map((g) => [g.data, g.kind, v]),
    x: groups.map((g) => state.endpoints.filter((e) => e.KIND_OF_DATA === g.data && e.KIND.endsWith(g.kind) && e.VERDICT === v).length),
    hovertemplate: '%{y}<br>%{fullData.name}: %{x}<extra></extra>',
  }));
  Plotly.newPlot('g-outcomes', traces, { ...BASE, barmode: 'stack', height: 320, margin: { l: 210, r: 20, t: 10, b: 40 },
    legend: { orientation: 'h', y: -0.22 }, xaxis: { title: 'endpoints' }, yaxis: { autorange: 'reversed' } }, PLOT);
  $('#g-outcomes').on('plotly_click', (ev) => {
    const [data, kind, verdict] = ev.points[0].customdata;
    state.filter = { q: '', kind, data, verdict }; location.hash = '#list';
  });
}

const sensitiveState = { usable: true };
function glanceSensitive() {
  const controls = $('#sensitive-controls'); controls.replaceChildren();
  for (const [v, says] of [[true, 'Through the usual checks'], [false, 'Every benchmark dose']]) {
    controls.append(el('button', { class: sensitiveState.usable === v ? 'on' : '',
      onclick: () => { sensitiveState.usable = v; glanceSensitive(); } }, says));
  }
  const best = new Map();
  for (const e of state.endpoints) {
    if (e.BMD_FRACTION == null) continue;
    if (sensitiveState.usable && !e.USABLE) continue;
    const key = `${e.COMPOUND_NAME}|${e.ENDPOINT}`;
    if (!best.has(key) || best.get(key).BMD_FRACTION > e.BMD_FRACTION) best.set(key, e);
  }
  const rows = [...best.values()].sort((a, b) => a.BMD_FRACTION - b.BMD_FRACTION).slice(0, 40).reverse();
  if (!rows.length) { $('#g-sensitive').replaceChildren(el('p', { class: 'note' }, 'No run has reached a benchmark dose yet.')); return; }
  const label = (e) => `${e.COMPOUND_NAME}: ${e.ENDPOINT}`;
  Plotly.newPlot('g-sensitive', [{
    type: 'scatter', mode: 'markers', y: rows.map(label), x: rows.map((e) => e.BMD_FRACTION),
    error_x: { type: 'data', symmetric: false, color: '#9aa5b1', thickness: 1.2,
      array: rows.map((e) => e.BMDU != null ? (e.BMDU - e.BMD) / e.DOSE_HIGH : 0),
      arrayminus: rows.map((e) => e.BMDL != null ? (e.BMD - e.BMDL) / e.DOSE_HIGH : 0) },
    marker: { size: 9, color: rows.map((e) => DATA_COLOR[e.KIND_OF_DATA]) },
    customdata: rows.map((e) => [e.EXP_ID, e.TIME_POINT, e.KIND_OF_DATA, e.ENDPOINT]),
    text: rows.map((e) => `${kindSays(e.KIND)}, ${timeSays(e.TIME_POINT)}<br>BMD ${fmt(e.BMD)} ${e.DOSE_UNIT} (${fmt(e.BMDL)} to ${fmt(e.BMDU)})`
      + `<br>highest dose tested: ${fmt(e.DOSE_HIGH)} ${e.DOSE_UNIT}<br>${e.FOLD_CHANGE != null ? `largest change ${fmt(e.FOLD_CHANGE)}-fold` : ''}`),
    hovertemplate: '<b>%{y}</b><br>%{text}<extra></extra>',
  }], { ...BASE, height: 120 + rows.length * 19, margin: { l: 330, r: 20, t: 10, b: 50 },
    xaxis: { type: 'log', title: 'benchmark dose, as a share of the highest dose tested', gridcolor: '#e4e7eb' }, yaxis: { automargin: true } }, PLOT);
  $('#g-sensitive').on('plotly_click', (ev) => {
    const [exp, time, data, endpoint] = ev.points[0].customdata;
    openRun({ EXP_ID: exp, TIME_POINT: time, KIND_OF_DATA: data }, endpoint);
  });
  controls.append(el('span', { class: 'legend-inline note',
    html: ' ' + Object.entries(DATA_COLOR).map(([k, c]) => `<span style="background:${c}"></span>${state.summary.kinds_of_data[k].toLowerCase()}`).join(' ') }));
}

const mapState = { data: 'clinical_chemistry', kind: 'Repeat', usable: true };
function glanceMap() {
  const controls = $('#map-controls'); controls.replaceChildren();
  const pick = (key, values, says) => values.forEach((v, i) => controls.append(
    el('button', { class: mapState[key] === v ? 'on' : '', onclick: () => { mapState[key] = v; glanceMap(); } }, says[i])));
  pick('data', Object.keys(state.summary.kinds_of_data), Object.values(state.summary.kinds_of_data));
  controls.append(el('span', {}, ' '));
  pick('kind', ['Single', 'Repeat'], ['Single dose', 'Repeat dose']);
  controls.append(el('span', {}, ' '));
  pick('usable', [true, false], ['Through the usual checks', 'Every benchmark dose']);
  const rows = state.endpoints.filter((e) => e.KIND_OF_DATA === mapState.data && e.KIND.endsWith(mapState.kind)
    && e.BMD_FRACTION != null && (!mapState.usable || e.USABLE));
  if (!rows.length) { Plotly.purge('g-map'); $('#g-map').replaceChildren(el('p', { class: 'note' }, 'No run of this kind has reached a benchmark dose.')); return; }
  const count = (list) => { const m = new Map(); list.forEach((k) => m.set(k, (m.get(k) || 0) + 1)); return [...m.entries()].sort((a, b) => b[1] - a[1]).map((e) => e[0]); };
  const xs = count(rows.map((e) => e.ENDPOINT)).slice(0, 45), ys = count(rows.map((e) => e.COMPOUND_NAME)).slice(0, 60).reverse();
  const z = ys.map(() => xs.map(() => null)), where = ys.map(() => xs.map(() => null)), text = ys.map(() => xs.map(() => ''));
  for (const e of rows) {
    const i = ys.indexOf(e.COMPOUND_NAME), j = xs.indexOf(e.ENDPOINT); if (i < 0 || j < 0) continue;
    if (z[i][j] != null && z[i][j] <= Math.log10(e.BMD_FRACTION)) continue;
    z[i][j] = Math.log10(e.BMD_FRACTION); where[i][j] = [e.EXP_ID, e.TIME_POINT, e.KIND_OF_DATA, e.ENDPOINT];
    text[i][j] = `BMD ${fmt(e.BMD)} ${e.DOSE_UNIT} (${fmt(e.BMDL)} to ${fmt(e.BMDU)})<br>${timeSays(e.TIME_POINT)}`
      + `<br>highest dose tested: ${fmt(e.DOSE_HIGH)} ${e.DOSE_UNIT}`;
  }
  Plotly.newPlot('g-map', [{ type: 'heatmap', x: xs, y: ys, z, customdata: where, text, xgap: 1, ygap: 1, hoverongaps: false,
    colorscale: [[0, '#7a0c2e'], [0.5, '#f29e4c'], [1, '#fef3c7']], zmin: -2, zmax: 0,
    colorbar: { title: 'share of<br>highest dose', tickvals: [-2, -1, 0], ticktext: ['1%', '10%', '100%'], thickness: 12 },
    hovertemplate: '<b>%{y}</b><br>%{x}<br>%{text}<extra></extra>' }],
  { ...BASE, height: Math.max(320, 150 + ys.length * 16), margin: { l: 210, r: 20, t: 10, b: 120 },
    xaxis: { tickangle: -50, automargin: true }, yaxis: { automargin: true } }, PLOT);
  $('#g-map').on('plotly_click', (ev) => {
    const w = ev.points[0].customdata; if (!w) return;
    openRun({ EXP_ID: w[0], TIME_POINT: w[1], KIND_OF_DATA: w[2] }, w[3]);
  });
}

function glanceOften() {
  const tally = new Map();
  for (const e of state.endpoints) {
    if (!tally.has(e.ENDPOINT)) tally.set(e.ENDPOINT, { all: 0 });
    const t = tally.get(e.ENDPOINT); t[e.VERDICT] = (t[e.VERDICT] || 0) + 1; t.all += 1;
  }
  const top = [...tally.entries()].filter((t) => (t[1].dose || 0) + (t[1].level_only || 0) > 0)
    .sort((a, b) => ((b[1].dose || 0) + (b[1].level_only || 0)) - ((a[1].dose || 0) + (a[1].level_only || 0))).slice(0, 25).reverse();
  if (!top.length) { $('#g-often').replaceChildren(el('p', { class: 'note' }, 'Nothing has responded yet.')); return; }
  Plotly.newPlot('g-often', ['dose', 'level_only'].map((v) => ({ type: 'bar', orientation: 'h', name: state.summary.verdicts[v],
    marker: { color: VERDICT_COLOR[v] }, y: top.map((t) => t[0]), x: top.map((t) => t[1][v] || 0),
    hovertemplate: '%{y}<br>%{fullData.name}: %{x}<extra></extra>' })),
  { ...BASE, barmode: 'stack', height: 620, margin: { l: 170, r: 20, t: 10, b: 40 }, legend: { orientation: 'h', y: -0.12 },
    xaxis: { title: 'runs in which it responded' } }, PLOT);
  $('#g-often').on('plotly_click', (ev) => { state.filter = { q: '', kind: '', data: '', verdict: '', endpoint: ev.points[0].y }; location.hash = '#list'; });
}

/* ---------- all endpoints ---------- */

function drawList() {
  const root = $('#list'); root.replaceChildren(el('h2', {}, 'All endpoints'));
  root.append(el('div', { class: 'pick-tabs' }), el('div', { class: 'controls', id: 'list-controls' }),
  el('div', { class: 'panel' }, el('h3', {}, 'Dose/Response'),
    el('p', { class: 'say', id: 'chart-says' }), el('div', { class: 'controls', id: 'chart-controls' }),
    el('p', { class: 'note', id: 'chart-box' }), el('div', { class: 'plot', id: 'p-list' }), el('p', { class: 'note', id: 'chart-left-out' })),
  el('p', { class: 'count', id: 'list-count' }), el('p', { class: 'note', id: 'pick-says' }),
  el('p', { class: 'note' }, '\u2020 A category BMD marked this way is computed here, not by BMDExpress: the mean of the component doses the engine kept, '
    + 'where the engine itself gives the category no average. It applies to the kidney category alone.'),
  el('div', { id: 'list-table' }));
  listControls();
  drawRows();
}

/* The controls of the list. The kind of data, the endpoint and the category go in that order:
 * each narrows what the ones after it offer, and never the ones before, so a wider choice can
 * always be changed. A choice that a wider one rules out is let go.
 */
function listControls() {
  const f = state.filter, root = $('#list-controls');
  const inCategory = (e, c) => c === 'none' ? !e.CATEGORY_IDS.length : e.CATEGORY_IDS.includes(c);
  const ofKind = state.endpoints.filter((e) => !f.data || e.KIND_OF_DATA === f.data);
  const names = [...new Set(ofKind.map((e) => e.ENDPOINT))].sort();
  if (f.endpoint && !names.includes(f.endpoint)) f.endpoint = '';
  const forCategory = ofKind.filter((e) => !f.endpoint || e.ENDPOINT === f.endpoint);
  const categories = new Set(forCategory.flatMap((e) => e.CATEGORY_IDS));
  if (f.category && !forCategory.some((e) => inCategory(e, f.category))) f.category = '';
  const select = (key, options, together) => el('select', { 'aria-label': options[0][1],
    onchange: (ev) => { f[key] = ev.target.value; if (together) listControls(); drawRows(); } },
  options.map(([v, says]) => { const o = el('option', { value: v }, says); if ((f[key] || '') === v) o.selected = true; return o; }));
  root.replaceChildren(
    chemicalBox(f),
    select('data', [['', 'Every kind of data'], ...Object.entries(state.summary.kinds_of_data)], true),
    select('kind', [['', 'Single and repeat dose'], ['Single', 'Single dose'], ['Repeat', 'Repeat dose']]),
    select('verdict', [['', 'Every outcome'], ['responds', 'Responds (either way)'], ...Object.entries(state.summary.verdicts).filter(([v]) => v !== 'not_run')]),
    select('endpoint', [['', f.data ? `Every ${state.summary.kinds_of_data[f.data].toLowerCase()} endpoint` : 'Every endpoint'], ...names.map((n) => [n, n])], true),
    select('category', [['', 'Every category'], ...(forCategory.some((e) => !e.CATEGORY_IDS.length) ? [['none', 'In no category']] : []),
      ...(state.summary.category_table || []).filter((t) => categories.has(t.id)).map((t) => [t.id, `${t.id}: ${t.name}`])], true),
    el('button', { title: 'Back to what the list shows at first: one endpoint in every chemical',
      onclick: () => { state.filter = { ...LIST_DEFAULTS }; Object.assign(chartState, CHART_DEFAULTS); drawList(); } }, 'Defaults'),
    el('button', { title: 'Every endpoint of every chemical', onclick: () => { state.filter = { q: '', kind: '', data: '', verdict: '' }; drawList(); } }, 'Clear'));
}

/* The chemical box: the chemicals whose name BEGINS with what is typed, offered as it is typed.
 *
 * Typing narrows the list to those chemicals; choosing one of the names offered (a click, or the
 * arrow keys and Enter) narrows it to that chemical alone. The endpoint has its own control.
 */
function chemicalBox(f) {
  const names = [...new Set(state.endpoints.map((e) => e.COMPOUND_NAME))].sort((a, b) => a.localeCompare(b));
  const offered = el('div', { class: 'offered', role: 'listbox' });
  const input = el('input', { type: 'search', placeholder: 'Chemical: the first letters of its name', value: f.q, size: 34,
    autocomplete: 'off', 'aria-label': 'Chemical', role: 'combobox', 'aria-autocomplete': 'list' });
  let at = -1, shown = [];
  const close = () => { offered.classList.remove('on'); at = -1; };
  const choose = (name) => { input.value = name; f.q = name; f.exact = true; close(); drawRows(); };
  const offer = () => {
    const q = input.value.trim().toLowerCase();
    shown = q ? names.filter((n) => n.toLowerCase().startsWith(q)) : [];
    offered.replaceChildren(...shown.slice(0, 12).map((name, i) => el('div', { class: `offer${i === at ? ' at' : ''}`, role: 'option',
      onmousedown: (ev) => { ev.preventDefault(); choose(name); } }, el('b', {}, name.slice(0, q.length)), name.slice(q.length))),
    ...(shown.length > 12 ? [el('div', { class: 'offer more' }, `and ${shown.length - 12} more: keep typing`)] : []),
    ...(q && !shown.length ? [el('div', { class: 'offer more' }, 'No chemical\u2019s name begins this way')] : []));
    offered.classList.toggle('on', Boolean(q) && !(f.exact && shown.length === 1));
  };
  input.addEventListener('input', () => { f.q = input.value; f.exact = false; at = -1; offer(); drawRows(); });
  input.addEventListener('focus', offer);
  input.addEventListener('blur', close);
  input.addEventListener('keydown', (ev) => {
    const last = Math.min(shown.length, 12) - 1;
    if (ev.key === 'ArrowDown' && last >= 0) { at = at >= last ? 0 : at + 1; offer(); ev.preventDefault(); }
    else if (ev.key === 'ArrowUp' && last >= 0) { at = at <= 0 ? last : at - 1; offer(); ev.preventDefault(); }
    else if (ev.key === 'Enter' && shown.length) { choose(shown[at >= 0 ? at : 0]); ev.preventDefault(); }
    else if (ev.key === 'Escape') close();
  });
  return el('span', { class: 'chemical-box' }, input, offered);
}

const COLUMNS = [
  ['COMPOUND_NAME', 'Compound'], ['KIND', 'Test'], ['TIME_POINT', 'Time point'], ['KIND_OF_DATA', 'Kind'], ['ENDPOINT', 'Endpoint'],
  ['P', 'Trend p', 'num'], ['FOLD_CHANGE', 'Largest change', 'num'], ['NOEL', 'NOEL', 'num'], ['LOEL', 'LOEL', 'num'], ['NTP_LOEL', 'LOEL (NTP biostats)', 'num'],
  ['BMD', 'BMD', 'num'], ['BMD_FRACTION', 'Share of highest dose', 'num'], ['USABLE', 'Checks'],
  ['CATEGORY_IDS', 'Category'], ['CATEGORY_BMD', 'Category BMD', 'num'], ['VERDICT', 'Outcome'],
];
function drawRows() {
  const f = state.filter, q = (f.q || '').trim().toLowerCase();
  remember();
  const rows = state.endpoints.filter((e) => (!f.data || e.KIND_OF_DATA === f.data) && (!f.kind || e.KIND.endsWith(f.kind))
    && (!f.verdict || (f.verdict === 'responds' ? ['dose', 'level_only'].includes(e.VERDICT) : e.VERDICT === f.verdict))
    && (!f.endpoint || e.ENDPOINT === f.endpoint) && (!f.box || f.box.has(e.COMPOUND_NAME))
    && (!f.category || (f.category === 'none' ? !e.CATEGORY_IDS.length : e.CATEGORY_IDS.includes(f.category)))
    && (!q || (f.exact ? e.COMPOUND_NAME.toLowerCase() === q : e.COMPOUND_NAME.toLowerCase().startsWith(q))));
  const { key, dir } = state.sort;
  rows.sort((a, b) => { const x = a[key], y = b[key]; if (x == null) return 1; if (y == null) return -1; return (x > y ? 1 : x < y ? -1 : 0) * dir; });
  const shown = rows.slice(0, 500);
  $('#list-count').textContent = `${rows.length} endpoints` + (rows.length > shown.length ? `; the first ${shown.length} are listed. Narrow the search to see the rest.` : '.');
  const head = el('tr', {}, COLUMNS.map(([k, says, cls]) => el('th', { class: cls || '', onclick: () => { state.sort = { key: k, dir: state.sort.key === k ? -state.sort.dir : 1 }; drawRows(); } },
    says + (state.sort.key === k ? (state.sort.dir > 0 ? ' \u25B2' : ' \u25BC') : ''))));
  const choose = (e) => {
    if (!togglePick(e)) { state.pickFull = true; drawRows(); return; }
    state.pickFull = false; drawRows();
  };
  const body = shown.map((e) => el('tr', { class: `pick${pickOf(e) ? ' picked' : ''}`, 'aria-selected': pickOf(e) ? 'true' : 'false', onclick: () => choose(e) },
    el('td', { class: 'choose' }, pickOf(e) ? pickSwatch(pickOf(e).slot) : el('span', { class: 'unchosen' })), COLUMNS.map(([k, , cls]) => {
    if (k === 'VERDICT') return el('td', {}, tag(e.VERDICT));
    if (k === 'KIND') return el('td', {}, kindSays(e.KIND));
    if (k === 'TIME_POINT') return el('td', {}, timeSays(e.TIME_POINT));
    if (k === 'KIND_OF_DATA') return el('td', {}, state.summary.kinds_of_data[e.KIND_OF_DATA] || e.KIND_OF_DATA);
    if (k === 'P') return el('td', { class: 'num' }, pfmt(e.P));
    if (k === 'FOLD_CHANGE') return el('td', { class: 'num' }, e.FOLD_CHANGE != null ? `${fmt(e.FOLD_CHANGE)}\u00d7` : '');
    if (k === 'NOEL' || k === 'LOEL') return el('td', { class: 'num' }, e[k] != null ? fmt(e[k]) : '');
    if (k === 'NTP_LOEL') return el('td', { class: 'num', title: e.NTP_TEST ? `NTP biostats (the NTP pairwise procedure, computed here and not by BMDExpress): ${e.NTP_TEST}, Jonckheere trend p ${pfmt(e.NTP_TREND_P)}` : '' },
      e.NTP_LOEL != null ? fmt(e.NTP_LOEL) : '');
    if (k === 'BMD') return el('td', { class: 'num', title: e.BMD != null ? `${fmt(e.BMDL)} to ${fmt(e.BMDU)} ${e.DOSE_UNIT}` : '' },
      e.BMD != null ? `${fmt(e.BMD)} ${e.DOSE_UNIT}` : '');
    if (k === 'CATEGORY_IDS') return el('td', { title: e.CATEGORY_NOTE || '' },
      e.CATEGORY_IDS.join(', '), e.CATEGORY_NOTE ? el('span', { class: 'flag' }, ' *') : '');
    if (k === 'CATEGORY_BMD' && e.CATEGORY_BMD == null && e.CATEGORY_BMD_COMPUTED_HERE != null) return el('td', { class: 'num flag',
      title: `Computed here, not by BMDExpress: the mean of the component doses the engine kept (${e.CATEGORY_COMPONENT_BMDS}). The engine gives this category no average, because one component has no benchmark dose.` },
      `${fmt(e.CATEGORY_BMD_COMPUTED_HERE)} ${e.DOSE_UNIT} \u2020`);
    if (k === 'CATEGORY_BMD') return el('td', { class: 'num', title: e.CATEGORY_PASSED === false ? 'The category has a result, but no benchmark dose is left after the filters the engine applies in the category analysis.' : '' },
      e.CATEGORY_BMD != null ? `${fmt(e.CATEGORY_BMD)} ${e.DOSE_UNIT}` : (e.CATEGORY_PASSED === false ? el('span', { style: 'color:#7b8794' }, 'none') : ''));
    if (k === 'BMD_FRACTION') return el('td', { class: 'num' }, e.BMD_FRACTION != null ? `${fmt(e.BMD_FRACTION * 100, 2)}%` : '');
    if (k === 'USABLE') return el('td', { title: e.NOT_USABLE_BECAUSE || '' },
      e.BMD == null ? '' : e.USABLE ? 'passes' : el('span', { style: 'color:#b54708' }, 'see note'));
    return el('td', { class: cls || '' }, e[k] == null ? '' : String(e[k]));
  })));
  head.prepend(el('th', { style: 'cursor:default', title: 'A click on a row chooses it, up to six' }, ''));
  $('#list-table').replaceChildren(el('table', { class: 't' }, el('thead', {}, head), el('tbody', {}, body)));
  $('#list .pick-tabs').replaceWith(pickTabs(null));
  const says = $('#pick-says'); says.className = state.pickFull ? 'alert' : 'note';
  says.textContent = state.pickFull ? 'Six rows are chosen, which is the most. Let one go, by a click on it or on the \u00d7 of its tab, to choose another.'
    : 'A click on a row chooses it, up to six. A chosen row is drawn on the chart in its own color and shape, gets a tab that opens its run, '
      + 'and stays chosen when the list is narrowed to something else.';
  listChart(rows);
}

/* The chart of the list: the rows listed, as dose and response, every chemical at once.
 *
 * A line is one row of the table: one endpoint of one chemical's run, from the control group
 * through each dosed group, at the group means BMDExpress was given. It answers to the same
 * controls as the table, and a box (or a lasso) drawn around points keeps the chemicals that
 * have a point inside it, in the chart and the table alike.
 */
const chartState = { ...CHART_DEFAULTS, ...(remembered.chart || {}) };
const LEVEL_NAMES = ['control', 'low', 'middle', 'high'];
// a place between -1 and 1 that is the same every time for the same point, so points do not jump when the chart is drawn again
const jitterOf = (n, i) => { const x = Math.sin((n + 1) * 12.9898 + (i + 1) * 78.233) * 43758.5453; return (x - Math.floor(x)) * 2 - 1; };
const quantile = (sorted, q) => { const at = (sorted.length - 1) * q, lo = Math.floor(at); return sorted[lo] + (sorted[Math.min(lo + 1, sorted.length - 1)] - sorted[lo]) * (at - lo); };
function listChart(rows) {
  const f = state.filter, one = f.endpoint || (new Set(rows.map((e) => e.ENDPOINT)).size === 1 ? rows[0].ENDPOINT : '');
  if (!one && chartState.y === 'mean') chartState.y = 'ratio';
  const controls = $('#chart-controls'); controls.replaceChildren();
  const select = (key, options) => el('select', { onchange: (ev) => { chartState[key] = ev.target.value; remember(); listChart(rows); } },
    options.map(([v, says]) => { const o = el('option', { value: v }, says); if (chartState[key] === v) o.selected = true; return o; }));
  controls.append(el('span', { class: 'note' }, 'Across: '),
    select('x', [['level', 'dose level (control, low, middle, high)'], ['dose', 'dose (mg/kg, log scale)']]),
    el('span', { class: 'note' }, ' Up: '),
    select('y', [['ratio', 'change from the control group (fold)'], ...(one ? [['mean', 'the group mean itself']] : [])]),
    el('label', { class: 'check' }, (() => { const c = el('input', { type: 'checkbox', onchange: (ev) => { chartState.boxes = ev.target.checked; remember(); listChart(rows); } });
      c.checked = chartState.boxes; return c; })(), ' Box and whiskers of each dose'));

  const drawn = rows.filter((e) => e.MEANS && (chartState.x !== 'dose' || e.DOSE_UNIT === 'mg/kg'));
  const left = 'Not drawn: ' + (state.summary.not_charted || []).map((l) => `the endpoints of ${l.n} runs, because ${l.why}`).join('; ') + '.';
  $('#chart-says').textContent = `${drawn.length} of the ${rows.length} endpoints listed are drawn`
    + (one ? `, all of them ${one}` : ', as change from the control group since their units differ')
    + `. Each point is one group of rats: the group mean of one endpoint, at one dose of one chemical\u2019s run. `
    + 'The points of a dose are spread sideways so they can be told apart; the box is the middle half of them with the median, and the whiskers reach the furthest point within one and a half box lengths. '
    + 'Only endpoints through the trend test are listed, so a run with no trend is not here. A click on a point opens the run.';
  $('#chart-left-out').textContent = drawn.length < rows.length || !rows.length ? left : '';

  // where a group stands across the chart: its dose level, or its dose on a log scale (two places to a tenfold step)
  const log = chartState.x === 'dose';
  const placeOf = (e, i) => log ? (i === 0 ? null : 2 * Math.log10(e.DOSES[i])) : i;
  const boxOf = (e, i) => log ? Math.round(placeOf(e, i)) : i;
  const spread = log ? 0.3 : 0.32;
  const ratio = chartState.y === 'ratio';
  const yOf = (e, i) => e.MEANS[i] == null ? null : !ratio ? e.MEANS[i] : (e.MEANS[0] > 0 && e.MEANS[i] > 0 ? e.MEANS[i] / e.MEANS[0] : null);
  const inBox = new Map();
  const traces = ['no_response', 'level_only', 'dose'].map((v) => {
    const x = [], y = [], custom = [], text = [];
    drawn.forEach((e, n) => {
      e.DOSES.forEach((dose, i) => {
        const at = placeOf(e, i), py = yOf(e, i); if (at == null || py == null) return;
        const box = boxOf(e, i);
        if (e.VERDICT !== v) return;
        if (!inBox.has(box)) inBox.set(box, []);
        inBox.get(box).push(py);
        x.push(box + jitterOf(n, i) * spread); y.push(py); custom.push(n);
        text.push(`<b>${e.COMPOUND_NAME}</b>: ${e.ENDPOINT}<br>${kindSays(e.KIND)}, ${timeSays(e.TIME_POINT)}<br>`
          + `${i === 0 ? 'control group' : `${fmt(dose)} ${e.DOSE_UNIT}`}: mean ${fmt(e.MEANS[i], 4)} (${e.N[i]} rats)`
          + (i && e.MEANS[0] ? `<br>${fmt(e.MEANS[i] / e.MEANS[0], 3)} times the control` : '')
          + (e.BMD != null ? `<br>BMD ${fmt(e.BMD)} ${e.DOSE_UNIT}` : '') + (e.LOEL != null ? `<br>LOEL ${fmt(e.LOEL)} ${e.DOSE_UNIT}` : ''));
      });
    });
    const color = VERDICT_COLOR[v] === '#cbd2d9' ? '#9aa5b1' : VERDICT_COLOR[v];
    return { type: 'scattergl', mode: 'markers', name: `${state.summary.verdicts[v]} (${drawn.filter((e) => e.VERDICT === v).length})`,
      x, y, customdata: custom, text, hovertemplate: '%{text}<extra></extra>',
      marker: { color, size: drawn.length > 2000 ? 3.5 : 5, opacity: (drawn.length > 2000 ? 0.35 : drawn.length > 400 ? 0.55 : 0.85) * (state.picked.length ? 0.5 : 1) } };
  });
  // the box and whiskers of each dose, worked out on the scale the chart is drawn in (log for a fold change)
  const places = [...inBox.keys()].sort((a, b) => a - b);
  const on = (v) => ratio ? Math.log(v) : v, off = (v) => ratio ? Math.exp(v) : v;
  const stats = places.map((place) => {
    const values = inBox.get(place).map(on).sort((a, b) => a - b);
    const q1 = quantile(values, 0.25), median = quantile(values, 0.5), q3 = quantile(values, 0.75), reach = 1.5 * (q3 - q1);
    return { q1, median, q3, low: values.find((v) => v >= q1 - reach), high: [...values].reverse().find((v) => v <= q3 + reach), n: values.length };
  });
  if (places.length && chartState.boxes) {
    traces.push({ type: 'box', name: 'Box and whiskers of each dose', x: places, q1: stats.map((t) => off(t.q1)), median: stats.map((t) => off(t.median)),
      q3: stats.map((t) => off(t.q3)), lowerfence: stats.map((t) => off(t.low)), upperfence: stats.map((t) => off(t.high)),
      width: 0.5, fillcolor: 'rgba(255,255,255,0.55)', line: { color: '#1f2933', width: 1.6 }, whiskerwidth: 0.5, hoverinfo: 'y',
      showlegend: false });
  }
  // a half step of ten is 3.16; it is named for the dose studies are run at, 3, 30, 300
  // the chosen rows over everything else: at the middle of each dose, joined, so one row can be followed
  const chosen = pickedTraces((e, i) => placeOf(e, i) == null ? null : boxOf(e, i), yOf, (e) => (!log || e.DOSE_UNIT === 'mg/kg') && (ratio || e.ENDPOINT === one));
  traces.push(...chosen.traces);
  const label = (place) => !log ? (LEVEL_NAMES[place] || `level ${place}`)
    : `about ${fmt(place % 2 === 0 ? 10 ** (place / 2) : 3 * 10 ** ((place - 1) / 2), 2)}`;
  const count = (place) => `${label(place)}<br><span style="font-size:10px;color:#7b8794">${inBox.get(place).length} groups</span>`;
  const xaxis = { title: log ? 'dose (mg/kg), gathered to the nearest half step of ten; the control group has no place on a log scale and is not drawn' : 'dose level of the run',
    tickvals: places, ticktext: places.map(count), range: places.length ? [places[0] - 0.6, places[places.length - 1] + 0.6] : undefined, showgrid: false, zeroline: false };
  const yaxis = ratio ? { title: `${one || 'endpoint'}: group mean, as a multiple of the control group\u2019s`, type: 'log', gridcolor: '#e4e7eb' }
    : { title: `${one}: group mean`, gridcolor: '#e4e7eb' };
  const shapes = ratio ? [{ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 1, y1: 1, line: { color: '#52606d', width: 1, dash: 'dot' } }] : [];
  // the tool bar sits above the plot, not over it, so a box can start in the top corner
  Plotly.react('p-list', traces, { ...BASE, height: 540 + 24 * chosen.traces.length,   // the legend grows with the chosen rows; the plot keeps its size
     margin: { l: 70, r: 20, t: 40, b: 55 }, dragmode: 'select', hovermode: 'closest',
    legend: { orientation: 'h', y: -0.2 }, xaxis, yaxis, shapes },
  { displaylogo: false, responsive: true, modeBarButtonsToRemove: ['autoScale2d'] });
  $('#chart-left-out').textContent += chosen.missing.length ? ` Chosen but not drawn: ${chosen.missing.map(pickSays).join('; ')}`
    + (ratio ? ' (the dose cannot place its groups).' : ' (another endpoint, whose units differ, or a dose that cannot place its groups).') : '';
  const plot = $('#p-list');
  plot.removeAllListeners('plotly_selected'); plot.removeAllListeners('plotly_click');
  plot.on('plotly_selected', (ev) => {
    if (!ev || !ev.points || !ev.points.length) return;
    const inside = new Set(ev.points.filter((p) => p.customdata != null).map((p) => drawn[p.customdata].COMPOUND_NAME));
    if (inside.size) { state.filter.box = inside; drawRows(); }
  });
  plot.on('plotly_click', (ev) => { const n = ev.points[0].customdata; if (n != null) openRun(drawn[n], drawn[n].ENDPOINT); });

  const box = $('#chart-box'); box.replaceChildren();
  if (!f.box) {
    box.append('To keep a set of chemicals, draw a box around some points: every chemical with a point inside the box is kept, in the chart and '
      + 'in the table, with all of its rows. The lasso in the chart\u2019s tool bar does the same for a free shape.');
  } else {
    const names = [...f.box].sort((a, b) => a.localeCompare(b));
    box.append(el('b', {}, `${names.length} chemical${names.length === 1 ? '' : 's'} kept by the box: `),
      ...names.map((name) => el('span', { class: 'chip' }, name,
        el('button', { title: `Leave ${name} out`, onclick: () => { f.box.delete(name); if (!f.box.size) delete f.box; drawRows(); } }, '\u00d7'))),
      ' ', el('button', { onclick: () => { delete f.box; drawRows(); } }, 'Clear the box'));
  }
}

/* ---------- one run in depth ---------- */

async function drawRun(exp, time, data, endpoint) {
  const root = $('#run'); root.replaceChildren(pickTabs(endpoint ? `${exp}|${time}|${data}|${endpoint}` : null));
  if (!exp) {
    root.append(el('h2', {}, 'One run in depth'), el('p', { class: 'note' }, 'No run is chosen. A run is opened from "At a glance" or from "All endpoints".'));
    return;
  }
  let d;
  try { d = await get(`api/run?exp=${exp}&time_point=${encodeURIComponent(time)}&kind_of_data=${data}`); }
  catch (e) { root.append(el('p', { class: 'alert stop' }, e.message)); return; }
  const a = d.about;
  root.append(el('h2', {}, `${a.COMPOUND_NAME}: ${state.summary.kinds_of_data[data] || data}`),
    el('p', { class: 'note' }, `${kindSays(a.KIND)} test (experiment ${exp}), ${timeSays(time)}. `
      + `${a.ANIMALS} rats, ${a.ENDPOINTS} endpoints measured, ${d.endpoints.length} through the trend test.`),
    el('p', { class: 'note' }, el('a', { href: `../explore/#compound?name=${encodeURIComponent(a.COMPOUND_NAME)}&exp=${exp}` },
      `${a.COMPOUND_NAME} in the data explorer`), ' \u00b7 ',
    el('a', { href: `#bmdx/${exp}/${time}/${data}` }, 'this run in the BMD Express UI layout'), ' \u00b7 ',
    el('a', { href: `../catreg/?q=${encodeURIComponent(a.COMPOUND_NAME)}` }, 'its histopathology')));

  const picked = endpoint && d.endpoints.find((e) => e.ENDPOINT === endpoint) ? endpoint : (d.endpoints[0] || {}).ENDPOINT;
  root.append(el('div', { class: 'panel' }, el('h3', {}, 'Dose and response'),
    el('p', { class: 'say' }, 'Every rat of the run, by the dose it was given. The bars are the group means. Where a benchmark dose was reached it is '
      + 'drawn with its lower and upper bounds. The marked levels are BMDExpress\'s own. A second reading, NTP biostats (the NTP pairwise '
      + 'procedure computed here), is in the table below for comparison; it decides nothing.'),
    el('div', { class: 'controls', id: 'endpoint-controls' }), el('div', { class: 'plot', id: 'p-dose' }),
    el('p', { class: 'note' }, el('a', { id: 'to-across', href: '#list' }, 'This endpoint in every chemical at once'))));
  const controls = $('#endpoint-controls');
  controls.append(el('span', { class: 'note' }, 'Endpoint: '));
  for (const e of d.endpoints) {
    controls.append(el('button', { class: e.ENDPOINT === picked ? 'on' : '',
      onclick: () => { history.replaceState(null, '', `#run/${exp}/${time}/${data}/${encodeURIComponent(e.ENDPOINT)}`); drawDose(d, e.ENDPOINT); redrawPicked(d, e.ENDPOINT); } }, e.ENDPOINT));
  }
  if (picked) { drawDose(d, picked); redrawPicked(d, picked); }
  const chosen = d.endpoints.find((e) => e.ENDPOINT === picked);
  if (chosen && chosen.BMD != null && !chosen.USABLE) {
    $('#p-dose').before(el('p', { class: 'alert' }, `This benchmark dose does not pass the usual checks: ${chosen.NOT_USABLE_BECAUSE}.`));
  }

  root.append(el('h3', {}, 'Every endpoint of this run'),
    el('p', { class: 'note' }, 'The checks a benchmark dose is usually held to are the ones the category analysis applies, and they are shown here '
      + 'per endpoint rather than used to drop rows. Nothing is left out: a dose that does not pass is given with the reason.'),
    el('p', { class: 'note' }, 'The NOEL and LOEL above are BMDExpress\'s own, which it calls the LOTEL: the first dose level whose Dunnett\'s p against '
      + 'the control is below 0.05. No fold change is required of a clinical measurement, so the gate the engine applies to transcripts is set to zero here.'),
    el('p', { class: 'note' }, 'The last columns are a second reading, NTP biostats: the NTP pairwise procedure this project\'s own reports state, computed here by bmdx_pipe.ntp_stats rather than by BMDExpress: the Jonckheere trend test '
      + 'chooses the test, Shirley or Dunn for clinical chemistry and hematology and Williams or Dunnett for organ weights, each dosed group against the control '
      + 'of the same run at p \u2264 0.05. It answers a different question from the engine\'s trend test and the two can disagree; both are given.'),
    table(['Endpoint', 'Trend p', 'Largest change', 'NOEL', 'LOEL', `BMD (${a.DOSE_UNIT})`, 'BMDL', 'BMDU', 'R\u00b2',
      'NTP biostats test', 'its trend p', 'its NOEL', 'its LOEL', 'Checks', 'Outcome'],
      d.endpoints.map((e) => [e.ENDPOINT, pfmt(e.P), e.FOLD_CHANGE != null ? `${fmt(e.FOLD_CHANGE)}\u00d7` : '',
        fmt(e.NOEL), fmt(e.LOEL), fmt(e.BMD), fmt(e.BMDL), fmt(e.BMDU), fmt(e.R_SQUARED),
        e.NTP_TEST || '', pfmt(e.NTP_TREND_P), fmt(e.NTP_NOEL), fmt(e.NTP_LOEL),
        e.BMD == null ? '' : (e.USABLE ? 'passes' : e.NOT_USABLE_BECAUSE), state.summary.verdicts[e.VERDICT]]), [1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12]));
  drawCategories(d, root);
}

function drawCategories(d, root) {
  const rows = d.categories || [];
  root.append(el('h3', {}, 'The defined categories of this run'));
  if (!rows.length) {
    root.append(el('p', { class: 'note' }, d.no_categories_because
      || 'The category analysis has no result for this run.'));
    return;
  }
  root.append(el('p', { class: 'note' }, 'The mapping the study director gave names one category per endpoint, so nothing is pooled here: '
    + 'the mean, the median and the lowest benchmark dose of a category are the same number, its endpoint\'s. What the step adds is the engine\'s '
    + 'own filters \u2014 a dose above the highest dose tested, or an R\u00b2 under 0.6, is not counted \u2014 and a note where the mapping and the archive disagree.'),
    el('p', { class: 'note' }, 'The histopathology is not here and cannot be: its benchmark doses come from EPA\'s CatReg, not from BMDExpress, '
      + 'so there is nothing for a category step to group.'),
    table(['Category', 'Endpoint named', 'Endpoints of this run in it', 'With a dose', 'Passed the filters',
      'Mean BMD', 'Median BMD', 'Lowest BMD', 'Mean BMDL', 'Mean BMDU', 'Each component\'s BMD',
      'Mean of the component BMDs (computed here, not by BMDExpress)', 'Note'],
      rows.map((c) => [c.CATEGORY_ID, c.CATEGORY_NAME, c.ENDPOINTS_IN_CATEGORY, c.WITH_A_DOSE, c.PASSED_ALL_FILTERS,
        fmt(c.BMD_MEAN), fmt(c.BMD_MEDIAN), fmt(c.BMD_MINIMUM), fmt(c.BMDL_MEAN), fmt(c.BMDU_MEAN), c.COMPONENT_BMDS || '',
        c.BMD_MEAN_COMPUTED_HERE_FROM_COMPONENT_BMDS != null ? `${fmt(c.BMD_MEAN_COMPUTED_HERE_FROM_COMPONENT_BMDS)} (of ${c.COMPONENTS_IN_THAT_MEAN})` : '',
        c.NOTE ? el('span', { class: 'flag' }, c.NOTE) : '']), [3, 4, 5, 6, 7, 8, 9]));
}
const redrawPicked = (d, endpoint) => {
  const tabs = $('#run .pick-tabs'); if (tabs) tabs.replaceWith(pickTabs(pickKey({ ...d.about, ENDPOINT: endpoint })));
  const link = $('#to-across'); if (link) link.onclick = () => { state.filter = { q: '', kind: '', data: '', verdict: '', endpoint }; };
  for (const b of $('#endpoint-controls').querySelectorAll('button')) b.classList.toggle('on', b.textContent === endpoint);
};
const table = (head, rows, numeric) => el('table', { class: 't', style: 'width:auto;min-width:60%' },
  el('thead', {}, el('tr', {}, head.map((h, i) => el('th', { class: numeric.includes(i) ? 'num' : '', style: 'cursor:default;position:static' }, h)))),
  el('tbody', {}, rows.map((r) => el('tr', {}, r.map((c, i) => el('td', { class: numeric.includes(i) ? 'num' : '' }, c))))));

function drawDose(d, endpoint) {
  const e = d.endpoints.find((x) => x.ENDPOINT === endpoint);
  const values = d.values[endpoint] || [];
  const doses = d.doses, unit = d.about.DOSE_UNIT;
  const levels = [...new Set(doses)].sort((a, b) => a - b);
  const mean = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;
  const byDose = levels.map((dose) => values.filter((v, i) => doses[i] === dose && v != null));
  const means = byDose.map((xs) => xs.length ? mean(xs) : null);
  const at = (dose) => levels.indexOf(dose);
  const traces = [
    { type: 'scatter', mode: 'markers', name: 'rats', x: doses.map((dose) => at(dose)), y: values,
      marker: { size: 9, color: '#52606d', opacity: 0.75 }, text: d.animals, hovertemplate: '%{text}<br>%{y}<extra></extra>' },
    { type: 'scatter', mode: 'markers', name: 'group mean', x: levels.map((dose, i) => i), y: means,
      marker: { symbol: 'line-ew-open', size: 34, line: { width: 3, color: '#0b6e99' } },
      hovertemplate: 'group mean %{y:.3g}<extra></extra>' },
  ];
  const shapes = [], notes = [];
  const mark = (dose, color, says, dash) => {
    if (dose == null) return;
    const x = levels.includes(dose) ? at(dose) : place(dose, levels);
    shapes.push({ type: 'line', x0: x, x1: x, yref: 'paper', y0: 0, y1: 1, line: { color, width: 2, dash: dash || 'solid' } });
    notes.push({ x, yref: 'paper', y: 1, yanchor: 'bottom', text: says, showarrow: false, font: { size: 11, color } });
  };
  if (e && e.BMD != null) {
    const lo = e.BMDL != null ? place(e.BMDL, levels) : null, hi = e.BMDU != null ? place(e.BMDU, levels) : null;
    if (lo != null && hi != null) shapes.push({ type: 'rect', x0: lo, x1: hi, yref: 'paper', y0: 0, y1: 1, fillcolor: '#067647', opacity: 0.08, line: { width: 0 } });
    mark(e.BMD, '#067647', `BMD ${fmt(e.BMD)}`);
  }
  if (e && e.NOEL != null) mark(e.NOEL, '#0e7090', `NOEL ${fmt(e.NOEL)}`, 'dot');
  if (e && e.LOEL != null) mark(e.LOEL, '#b54708', `LOEL ${fmt(e.LOEL)}`, 'dot');
  Plotly.newPlot('p-dose', traces, { ...BASE, height: 420, margin: { l: 70, r: 20, t: 34, b: 60 }, showlegend: false, shapes, annotations: notes,
    xaxis: { title: `dose (${unit}) \u2014 the dose levels are evenly spaced, not to scale`, tickvals: levels.map((dose, i) => i),
      ticktext: levels.map((dose) => fmt(dose)), range: [-0.4, levels.length - 0.6] },
    yaxis: { title: endpoint, gridcolor: '#e4e7eb' } }, PLOT);
}
/* A dose between two tested levels, placed between their positions (the axis is evenly spaced, not to scale). */
function place(dose, levels) {
  if (dose <= levels[0]) return Math.max(-0.4, -0.4 + (dose / (levels[0] || 1)) * 0.4);
  for (let i = 1; i < levels.length; i++) {
    if (dose <= levels[i]) return i - 1 + (dose - levels[i - 1]) / (levels[i] - levels[i - 1]);
  }
  return levels.length - 1;
}

/* ---------- start ---------- */

(async function start() {
  try {
    state.summary = await get('api/summary');
    state.endpoints = (await get('api/endpoints')).endpoints;
    state.summary.runs_list = (await get('api/runs')).runs.filter((r) => r.RUN === 'ok');
    window.addEventListener('hashchange', show);
    if (document.readyState === 'complete') show(); else window.addEventListener('load', show);   // bmdx.js is read after this file
  } catch (e) {
    $('main').prepend(el('p', { class: 'alert stop' }, `The results could not be read: ${e.message}`));
  }
})();
