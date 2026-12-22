/* The gene expression pages: at a glance, all runs, one run in depth.
 *
 * Everything shown comes from api/summary, api/runs, api/run and api/probe (expression_app.py),
 * which read what BMDExpress wrote. Nothing is modeled here. The chart of one probe set draws
 * the arrays behind it and marks the engine's own benchmark dose.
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
const num = (x) => x == null ? '' : Number(x).toLocaleString('en-US');
const pfmt = (p) => p == null ? '' : (p < 0.001 ? '< 0.001' : p.toFixed(3));
const KIND = { 'Rat.in_vivo.Single': 'Rat, single dose', 'Rat.in_vivo.Repeat': 'Rat, repeat dose', 'Rat.in_vitro': 'Rat liver cells', 'Human.in_vitro': 'Human liver cells' };
const PLOT = { displaylogo: false, responsive: true, modeBarButtonsToRemove: ['lasso2d', 'select2d', 'autoScale2d'] };
const BASE = { margin: { l: 60, r: 20, t: 10, b: 50 }, font: { family: 'system-ui, sans-serif', size: 12 }, paper_bgcolor: '#fff', plot_bgcolor: '#fff' };
const state = { summary: null, runs: [], filter: { q: '', kind: '', organ: '', run: '' }, sort: { key: 'ID', dir: 1 } };
const runTag = (r) => el('span', { class: `tag ${r.RUN === 'ok' ? 'r-ok' : r.RUN === 'failed' ? 'r-failed' : 'r-not'}` }, r.RUN === 'ok' ? 'done' : r.RUN);
const card = (n, label) => el('div', { class: 'card' }, el('div', { class: 'n' }, typeof n === 'number' ? num(n) : n), el('div', { class: 'l' }, label));

async function show() {
  const parts = location.hash.replace('#', '').split('/');
  const view = ['glance', 'runs', 'run', 'about'].includes(parts[0]) ? parts[0] : 'glance';
  document.querySelectorAll('.view').forEach((v) => v.classList.toggle('on', v.id === view));
  document.querySelectorAll('header nav a').forEach((n) => n.classList.toggle('on', n.dataset.view === view));
  if (view === 'glance' || view === 'runs') {
    [state.summary, state.runs] = await Promise.all([get('api/summary'), get('api/runs').then((d) => d.runs)]);
  }
  if (view === 'glance') drawGlance();
  if (view === 'runs') drawRuns();
  if (view === 'run') drawRun(parts[1], parts[2] && decodeURIComponent(parts[2]));
}

function drawGlance() {
  const root = $('#glance'); root.replaceChildren();
  const s = state.summary;
  root.append(el('h2', {}, 'At a glance'),
    el('p', { class: 'note' }, `${num(s.ok)} of ${num(s.runs)} runs are done${s.failed ? `, ${num(s.failed)} failed` : ''}. `
      + 'One run is one test, in one organ, at one time point. The runs take several days in all; this page shows them as they stand. ' + s.says),
    el('div', { class: 'bar' }, el('div', { style: `width:${(100 * s.ok / s.runs).toFixed(1)}%` })),
    el('h3', {}, 'What came through each step, in the runs that are done'),
    el('div', { class: 'cards' },
      card(s.probes, 'probe sets measured'),
      card(s.through_trend_test, 'through the Williams trend test'),
      card(s.through_curve_fit, 'through the curve fit prefilter'),
      card(s.with_a_dose, 'with a benchmark dose'),
      card(s.usable, 'doses through the usual checks')),
    el('h3', {}, 'By kind of test'));
  const table = el('table', { class: 't', style: 'max-width:1100px' },
    el('tr', {}, ['Kind of test', 'Runs', 'Done', 'Failed', 'Through trend test', 'Through curve fit', 'With a dose', 'Through the checks']
      .map((h, i) => el('th', { class: i ? 'num' : '' }, h))));
  for (const k of s.by_kind) {
    table.append(el('tr', { class: 'pick', onclick: () => { state.filter = { q: '', kind: k.kind, organ: '', run: '' }; location.hash = '#runs'; } },
      el('td', {}, KIND[k.kind] || k.kind), ...[k.runs, k.ok, k.failed, k.through_trend_test, k.through_curve_fit, k.with_a_dose, k.usable]
        .map((v) => el('td', { class: 'num' }, num(v)))));
  }
  root.append(table, el('div', { class: 'panel' }, el('h3', {}, 'Probe sets with a usable benchmark dose, run by run'),
    el('p', { class: 'note' }, 'Each point is a finished run: how many probe sets the trend test passed, and how many ended with a benchmark dose through the usual checks. A click opens the run.'),
    el('div', { class: 'plot', id: 'g-runs' })));
  const done = state.runs.filter((r) => r.RUN === 'ok');
  if (!done.length) { $('#g-runs').replaceChildren(el('p', { class: 'note' }, 'No run has finished yet.')); return; }
  const kinds = [...new Set(done.map((r) => r.KIND))];
  Plotly.newPlot('g-runs', kinds.map((kind) => {
    const rows = done.filter((r) => r.KIND === kind);
    return { type: 'scattergl', mode: 'markers', name: KIND[kind] || kind, x: rows.map((r) => r.THROUGH_TREND_TEST), y: rows.map((r) => r.USABLE),
      customdata: rows.map((r) => r.ID), text: rows.map((r) => `${r.COMPOUND_NAME}, ${r.ORGAN}, ${r.TIME_POINT}`),
      hovertemplate: '<b>%{text}</b><br>through the trend test: %{x}<br>usable doses: %{y}<extra></extra>', marker: { size: 7, opacity: 0.75 } };
  }), { ...BASE, height: 420, xaxis: { title: 'probe sets through the trend test' }, yaxis: { title: 'with a usable benchmark dose' }, legend: { orientation: 'h', y: -0.2 } }, PLOT);
  $('#g-runs').on('plotly_click', (ev) => { location.hash = `#run/${ev.points[0].customdata}`; });
}

function drawRuns() {
  const root = $('#runs'); root.replaceChildren();
  const f = state.filter;
  const pick = (key, options, all) => el('select', { onchange: (e) => { f[key] = e.target.value; drawRuns(); } },
    el('option', { value: '' }, all), options.map(([v, says]) => { const o = el('option', { value: v }, says); if (f[key] === v) o.selected = true; return o; }));
  const search = el('input', { type: 'search', placeholder: 'compound', value: f.q, oninput: (e) => { f.q = e.target.value; fill(); } });
  root.append(el('h2', {}, 'All runs'), el('div', { class: 'controls' }, search,
    pick('kind', Object.entries(KIND), 'Every kind of test'), pick('organ', [['Liver', 'Liver'], ['Kidney', 'Kidney']], 'Both organs'),
    pick('run', [['ok', 'Done'], ['not run yet', 'Not run yet'], ['failed', 'Failed']], 'Done or not')),
    el('p', { class: 'count', id: 'runs-count' }));
  const cols = [['COMPOUND_NAME', 'Compound'], ['KIND', 'Kind of test'], ['ORGAN', 'Organ'], ['TIME_POINT', 'Time point'], ['SAMPLES', 'Arrays', 1], ['RUN', 'Run'],
    ['THROUGH_TREND_TEST', 'Through trend test', 1], ['THROUGH_CURVE_FIT', 'Through curve fit', 1], ['WITH_A_DOSE', 'With a dose', 1], ['USABLE', 'Through the checks', 1]];
  const table = el('table', { class: 't' }); root.append(table);
  function fill() {
    const q = f.q.trim().toLowerCase();
    const rows = state.runs.filter((r) => (!q || r.COMPOUND_NAME.toLowerCase().includes(q)) && (!f.kind || r.KIND === f.kind)
      && (!f.organ || r.ORGAN === f.organ) && (!f.run || r.RUN === f.run));
    const { key, dir } = state.sort;
    const val = (r) => cols.find((c) => c[0] === key)?.[2] ? Number(r[key] ?? -1) : (r[key] ?? '');
    rows.sort((a, b) => (val(a) > val(b) ? 1 : val(a) < val(b) ? -1 : a.ID - b.ID) * dir);
    $('#runs-count').textContent = `${num(rows.length)} runs${rows.length > 600 ? '; the first 600 are shown' : ''}`;
    table.replaceChildren(el('tr', {}, cols.map(([k, says, isNum]) => el('th', { class: isNum ? 'num' : '',
      onclick: () => { state.sort = { key: k, dir: state.sort.key === k ? -state.sort.dir : (isNum ? -1 : 1) }; fill(); } }, says))));
    for (const r of rows.slice(0, 600)) {
      table.append(el('tr', { class: r.RUN === 'ok' ? 'pick' : 'dim', title: r.WHY || '', onclick: () => { if (r.RUN === 'ok') location.hash = `#run/${r.ID}`; } },
        el('td', {}, r.COMPOUND_NAME), el('td', {}, KIND[r.KIND] || r.KIND), el('td', {}, r.ORGAN), el('td', {}, r.TIME_POINT), el('td', { class: 'num' }, r.SAMPLES),
        el('td', {}, runTag(r)), ...['THROUGH_TREND_TEST', 'THROUGH_CURVE_FIT', 'WITH_A_DOSE', 'USABLE'].map((k) => el('td', { class: 'num' }, num(r[k])))));
    }
  }
  fill();
}

async function drawRun(id, probe) {
  const root = $('#run'); root.replaceChildren();
  if (id == null || id === '') { root.append(el('h2', {}, 'One run in depth'), el('p', { class: 'note' }, 'Pick a finished run from "All runs".')); return; }
  let d;
  try { d = await get(`api/run?id=${id}`); } catch (e) { root.append(el('p', { class: 'note' }, e.message)); return; }
  const a = d.about;
  root.append(el('h2', {}, `${a.COMPOUND_NAME}: ${a.ORGAN.toLowerCase()}, ${a.TIME_POINT}`),
    el('div', { class: 'facts' },
      el('div', {}, el('b', {}, 'Kind of test'), KIND[a.KIND] || a.KIND), el('div', {}, el('b', {}, 'Arrays'), a.SAMPLES),
      el('div', {}, el('b', {}, 'Highest dose tested'), `${a.DOSE_HIGH} ${a.DOSE_UNIT}`),
      el('div', {}, el('b', {}, 'Probe sets'), num(a.PROBES)), el('div', {}, el('b', {}, 'Through the trend test'), num(a.THROUGH_TREND_TEST)),
      el('div', {}, el('b', {}, 'Through the curve fit prefilter'), num(a.THROUGH_CURVE_FIT)),
      el('div', {}, el('b', {}, 'With a benchmark dose'), num(a.WITH_A_DOSE)), el('div', {}, el('b', {}, 'Through the usual checks'), num(a.USABLE))));
  if (a.RUN !== 'ok') { root.append(el('p', { class: 'note' }, a.RUN === 'failed' ? `This run failed. ${a.WHY}` : 'This run has not finished yet.')); return; }
  const plot = el('div', { class: 'plot', id: 'g-probe' });
  const search = el('input', { type: 'search', placeholder: 'gene or probe set' });
  const onlyUsable = el('input', { type: 'checkbox' }); onlyUsable.checked = true;
  const count = el('p', { class: 'count' });
  const table = el('table', { class: 't' });
  root.append(el('div', { class: 'row' },
    el('div', {}, el('h3', {}, 'The probe sets with a benchmark dose'), el('div', { class: 'controls' }, search, el('label', {}, onlyUsable, ' only doses through the usual checks')), count,
      el('div', { style: 'max-height:640px; overflow:auto' }, table)),
    el('div', {}, el('h3', { id: 'probe-title' }, 'One probe set'), el('p', { class: 'note', id: 'probe-say' }, 'A click on a row draws the arrays behind it.'), plot)));
  function fill() {
    const q = search.value.trim().toLowerCase();
    const rows = d.probes.filter((p) => (!onlyUsable.checked || p.USABLE) && (!q || p.PROBE.toLowerCase().includes(q) || (p.SYMBOL || '').toLowerCase().includes(q)));
    count.textContent = `${num(rows.length)} probe sets, lowest dose first${rows.length > 500 ? '; the first 500 are shown' : ''}`;
    table.replaceChildren(el('tr', {}, ['Gene', 'Probe set', 'BMD', 'BMDL', 'BMDU', 'Largest change', 'Trend p', 'Fit r²', ''].map((h, i) => el('th', { class: i >= 2 && i <= 7 ? 'num' : '' }, h))));
    for (const p of rows.slice(0, 500)) {
      table.append(el('tr', { class: p.USABLE ? 'pick' : 'pick dim', title: p.GENE_NAME || '', onclick: () => { history.replaceState(null, '', `#run/${id}/${encodeURIComponent(p.PROBE)}`); drawProbe(id, p, a); } },
        el('td', {}, p.SYMBOL || ''), el('td', {}, p.PROBE), el('td', { class: 'num' }, fmt(p.BMD)), el('td', { class: 'num' }, fmt(p.BMDL)), el('td', { class: 'num' }, fmt(p.BMDU)),
        el('td', { class: 'num' }, p.FOLD_CHANGE == null ? '' : `${fmt(p.FOLD_CHANGE)}-fold`), el('td', { class: 'num' }, pfmt(p.P)), el('td', { class: 'num' }, fmt(p.R_SQUARED, 2)),
        el('td', {}, p.USABLE ? '' : p.NOT_USABLE_BECAUSE)));
    }
  }
  search.addEventListener('input', fill); onlyUsable.addEventListener('change', fill);
  fill();
  const first = probe ? d.probes.find((p) => p.PROBE === probe) : d.probes.find((p) => p.USABLE);
  if (first) drawProbe(id, first, a);
}

async function drawProbe(id, p, a) {
  const d = await get(`api/probe?id=${id}&probe=${encodeURIComponent(p.PROBE)}`);
  $('#probe-title').textContent = `${p.SYMBOL || p.PROBE}${p.SYMBOL ? ` (${p.PROBE})` : ''}`;
  $('#probe-say').textContent = `${p.GENE_NAME ? p.GENE_NAME + '. ' : ''}Each point is one array, on the log2 scale; the line joins the group means. `
    + (p.BMD != null ? `The engine's benchmark dose is ${fmt(p.BMD)} ${a.DOSE_UNIT} (lower bound ${fmt(p.BMDL)}${p.BMDU != null ? `, upper bound ${fmt(p.BMDU)}` : ''}).` : '')
    + (p.USABLE ? '' : ` Not through the usual checks: ${p.NOT_USABLE_BECAUSE}.`);
  const groups = [...new Set(d.doses)].sort((x, y) => x - y);
  const means = groups.map((g) => { const v = d.values.filter((_, i) => d.doses[i] === g); return v.reduce((s, x) => s + x, 0) / v.length; });
  const shapes = [];
  const top = Math.max(...groups);
  if (p.BMD != null && p.BMD <= top * 1.5) shapes.push({ type: 'line', x0: p.BMD, x1: p.BMD, yref: 'paper', y0: 0, y1: 1, line: { color: '#067647', width: 2 } });
  if (p.BMDL != null && p.BMDL <= top * 1.5) shapes.push({ type: 'line', x0: p.BMDL, x1: p.BMDL, yref: 'paper', y0: 0, y1: 1, line: { color: '#067647', width: 1, dash: 'dot' } });
  Plotly.newPlot('g-probe', [
    { type: 'scatter', mode: 'markers', name: 'arrays', x: d.doses, y: d.values, text: d.animals, hovertemplate: '%{text}<br>dose %{x}<br>%{y:.3f}<extra></extra>', marker: { size: 9, color: '#0b6e99', opacity: 0.8 } },
    { type: 'scatter', mode: 'lines', name: 'group means', x: groups, y: means, line: { color: '#52606d', width: 1.5 }, hoverinfo: 'skip' },
  ], { ...BASE, height: 420, shapes, xaxis: { title: `dose (${a.DOSE_UNIT})`, rangemode: 'tozero' }, yaxis: { title: 'log2 expression' }, legend: { orientation: 'h', y: -0.2 } }, PLOT);
}

window.addEventListener('hashchange', show);
show();
