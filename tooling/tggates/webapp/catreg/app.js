/* The CatReg pages: at a glance, all findings, one fit in depth.
 *
 * Everything shown comes from api/sets, api/units, api/erc and api/fit (catreg_app.py).
 * The curves of "one fit in depth" are drawn from the coefficients CatReg estimated, with
 * CatReg's cumulative odds model:
 *     Pr(severity >= s) = H(alpha_s + beta1 * log10(dose + gamma) + beta2 * log10(time))
 * (checked against CatReg's own deviance and extra risk doses).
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
const kindSays = (k) => k.endsWith('Single') ? 'Single dose' : 'Repeat dose';

const VERDICT_COLOR = { supported: '#067647', estimate: '#0e7090', uninformative: '#9aa5b1', no_dose: '#dc6803', no_time: '#f79009',
  singular: '#b54708', one_group: '#cbd2d9', controls: '#e4e7eb' };
const GRADE_COLOR = { minimal: '#f6d55c', slight: '#f29e4c', moderate: '#e4572e', severe: '#8f1d21', present: '#7b8794' };
const PLOT = { displaylogo: false, responsive: true, modeBarButtonsToRemove: ['lasso2d', 'select2d', 'autoScale2d'] };
const BASE = { margin: { l: 60, r: 20, t: 10, b: 50 }, font: { family: 'system-ui, sans-serif', size: 12 }, paper_bgcolor: '#fff', plot_bgcolor: '#fff' };

const state = { set: 'both', sets: [], verdicts: {}, units: [], erc: [], filter: { q: '', organ: '', kind: '', verdict: '' }, sort: { key: 'COMPOUND_NAME', dir: 1 }, fitId: null };

/* ---------- loading and moving about ---------- */

async function loadSet(which) {
  state.set = which;
  const [u, e] = await Promise.all([get(`api/units?set=${which}`), get(`api/erc?set=${which}`)]);
  state.units = u.units; state.erc = e.erc;
  drawSets();
}

function drawSets() {
  const box = $('#sets'); box.replaceChildren(el('span', { class: 'note' }, 'Fits: '));
  for (const s of state.sets) {
    box.append(el('button', { class: s.set === state.set ? 'on' : '', title: s.says,
      onclick: async () => { await loadSet(s.set); location.hash = state.view === 'fit' ? '#list' : `#${state.view}`; show(); } },
      s.set === 'both' ? 'Dose and time together' : 'Dose alone, per time point'));
  }
}

function show() {
  const [view, a, b] = location.hash.replace('#', '').split('/');
  state.view = ['glance', 'list', 'fit', 'about'].includes(view) ? view : 'glance';
  document.querySelectorAll('.view').forEach((v) => v.classList.toggle('on', v.id === state.view));
  document.querySelectorAll('header nav a').forEach((n) => n.classList.toggle('on', n.dataset.view === state.view));
  if (state.view === 'glance') drawGlance();
  if (state.view === 'list') drawList();
  if (state.view === 'fit') {
    if (a && a !== state.set && state.sets.some((s) => s.set === a)) { loadSet(a).then(() => drawFit(Number(b))); return; }
    drawFit(b != null ? Number(b) : state.fitId);
  }
}
const openFit = (id) => { location.hash = `#fit/${state.set}/${id}`; };
const tag = (verdict) => el('span', { class: `tag v-${verdict}` }, state.verdicts[verdict]);

/* ---------- at a glance ---------- */

function drawGlance() {
  const root = $('#glance'); root.replaceChildren();
  const set = state.sets.find((s) => s.set === state.set);
  const n = Object.fromEntries(set.counts.map((c) => [c.verdict, c.n]));
  const fitted = set.findings - n.one_group - n.controls;
  const ran = n.supported + n.estimate + n.uninformative;
  root.append(el('h2', {}, 'At a glance'),
    el('p', { class: 'note' }, `${set.says}. A finding is one microscopic finding at one location in one organ, in one test of one compound. `
      + 'Each was fitted with EPA\'s CatReg; the verdicts are explained under "How this was done".'),
    el('div', { class: 'cards' },
      card(set.findings, 'findings in tests'), card(fitted, 'fitted with CatReg'), card(ran, 'fits ran through'),
      card(n.supported, 'dose-response supported', 'supported'), card(n.estimate, 'estimate only', 'estimate'),
      card(n.no_dose + n.no_time + n.singular, 'fits CatReg stopped'),
      el('div', { class: 'card', style: 'cursor:pointer', title: 'Lists them', onclick: () => { state.filter = { q: '', organ: '', kind: '', verdict: 'loel_only' }; location.hash = '#list'; } },
        el('div', { class: 'n' }, String(state.units.filter((u) => u.LOEL != null && !['supported', 'estimate'].includes(u.VERDICT)).length)),
        el('div', { class: 'l' }, 'without a usable CatReg result, but with a lowest effect level by incidence'))));

  const panels = [
    ['outcomes', 'How the fits came out', 'Every finding, by organ and kind of test. A click on a bar lists those findings.'],
    ['sensitive', 'The lowest extra risk doses', 'Supported fits only: the lowest extra risk dose of each (ERC10, with CatReg\'s one-sided 95% bounds), '
      + 'as a share of the highest dose tested, so compounds given at very different doses can be set side by side. The 40 lowest are shown. A click opens the fit.'],
    ['map', 'Compounds by findings', 'Each square is one fit: its lowest usable extra risk dose as a share of the highest dose tested (darker is lower, so more potent). '
      + 'A click opens the fit.'],
    ['findings', 'The findings fitted most often', 'How the fits of the 25 most frequent findings came out. A click lists that finding.'],
  ];
  for (const [id, title, say] of panels) {
    const controls = el('div', { class: 'controls', id: `${id}-controls` });
    root.append(el('div', { class: 'panel' }, el('h3', {}, title), el('p', { class: 'say' }, say), controls, el('div', { class: 'plot', id: `g-${id}` })));
  }
  glanceOutcomes(); glanceSensitive(); glanceMap(); glanceFindings();
}
const card = (n, label, verdict) => el('div', { class: 'card' }, el('div', { class: 'n', style: verdict ? `color:${VERDICT_COLOR[verdict]}` : '' }, String(n)), el('div', { class: 'l' }, label));

function glanceOutcomes() {
  const groups = [];
  for (const organ of ['Liver', 'Kidney']) for (const kind of ['Single', 'Repeat']) groups.push({ organ, kind, label: `${organ}, ${kind.toLowerCase()} dose` });
  const traces = Object.keys(state.verdicts).map((v) => ({
    type: 'bar', orientation: 'h', name: state.verdicts[v], marker: { color: VERDICT_COLOR[v] },
    y: groups.map((g) => g.label), customdata: groups.map((g) => [g.organ, g.kind, v]),
    x: groups.map((g) => state.units.filter((u) => u.ORGAN === g.organ && u.KIND.endsWith(g.kind) && u.VERDICT === v).length),
    hovertemplate: '%{y}<br>%{fullData.name}: %{x}<extra></extra>',
  }));
  Plotly.newPlot('g-outcomes', traces, { ...BASE, barmode: 'stack', height: 300, margin: { l: 150, r: 20, t: 10, b: 40 },
    legend: { orientation: 'h', y: -0.25 }, xaxis: { title: 'findings' }, yaxis: { autorange: 'reversed' } }, PLOT);
  $('#g-outcomes').on('plotly_click', (ev) => {
    const [organ, kind, verdict] = ev.points[0].customdata;
    state.filter = { q: '', organ, kind, verdict }; location.hash = '#list';
  });
}

function glanceSensitive() {
  const rows = state.units.filter((u) => u.VERDICT === 'supported').sort((a, b) => a.ERC_FRACTION - b.ERC_FRACTION).slice(0, 40).reverse();
  if (!rows.length) { $('#g-sensitive').replaceChildren(el('p', { class: 'note' }, 'No fit of this set has a supported dose-response.')); return; }
  const label = (u) => `${u.COMPOUND_NAME}: ${u.FINDING}${u.LOCATION ? ', ' + u.LOCATION.toLowerCase() : ''} (${u.ORGAN.toLowerCase()}${u.TIME_POINT !== 'all' ? ', ' + u.TIME_POINT : ''})`;
  Plotly.newPlot('g-sensitive', [{
    type: 'scatter', mode: 'markers', y: rows.map(label), x: rows.map((u) => u.ERC_FRACTION),
    error_x: { type: 'data', symmetric: false, array: rows.map((u) => (u.ERC10_UPPER - u.ERC10) / u.DOSE_HIGH), arrayminus: rows.map((u) => (u.ERC10 - u.ERC10_LOWER) / u.DOSE_HIGH), color: '#9aa5b1', thickness: 1.2 },
    marker: { size: 9, color: rows.map((u) => u.ORGAN === 'Liver' ? '#b54708' : '#0b6e99') }, customdata: rows.map((u) => u.ID),
    text: rows.map((u) => `${kindSays(u.KIND)}${u.TIME_POINT !== 'all' ? ', ' + u.TIME_POINT : ''}<br>ERC10 ${fmt(u.ERC10)} ${u.DOSE_UNIT} (${fmt(u.ERC10_LOWER)} to ${fmt(u.ERC10_UPPER)})`
      + `<br>${u.ERC_SEVERITY}${state.set === 'both' ? `, at ${u.ERC_AT} ${u.TIME_UNIT.toLowerCase()}` : ''}<br>highest dose tested: ${fmt(u.DOSE_HIGH)} ${u.DOSE_UNIT}`),
    hovertemplate: '<b>%{y}</b><br>%{text}<extra></extra>',
  }], { ...BASE, height: 120 + rows.length * 19, margin: { l: 430, r: 20, t: 10, b: 50 },
    xaxis: { type: 'log', title: 'lowest extra risk dose (ERC10), as a share of the highest dose tested', gridcolor: '#e4e7eb' }, yaxis: { automargin: true } }, PLOT);
  $('#g-sensitive').on('plotly_click', (ev) => openFit(ev.points[0].customdata));
  $('#sensitive-controls').replaceChildren(el('span', { class: 'legend-inline note', html: '<span style="background:#b54708"></span>liver <span style="background:#0b6e99"></span>kidney' }));
}

const mapState = { organ: 'Liver', kind: 'Repeat', strict: false };
function glanceMap() {
  const controls = $('#map-controls'); controls.replaceChildren();
  const pick = (key, values, says) => values.forEach((v, i) => controls.append(el('button', { class: mapState[key] === v ? 'on' : '', onclick: () => { mapState[key] = v; glanceMap(); } }, says[i])));
  pick('organ', ['Liver', 'Kidney'], ['Liver', 'Kidney']); controls.append(el('span', {}, ' '));
  pick('kind', ['Single', 'Repeat'], ['Single dose', 'Repeat dose']); controls.append(el('span', {}, ' '));
  pick('strict', [false, true], ['Supported and estimates', 'Supported only']);
  const rows = state.units.filter((u) => u.ORGAN === mapState.organ && u.KIND.endsWith(mapState.kind) && (u.VERDICT === 'supported' || (!mapState.strict && u.VERDICT === 'estimate')));
  if (!rows.length) { Plotly.purge('g-map'); $('#g-map').replaceChildren(el('p', { class: 'note' }, 'No fit of this kind has a usable extra risk dose.')); return; }
  const finding = (u) => u.FINDING + (u.LOCATION ? ', ' + u.LOCATION.toLowerCase() : '');
  const count = (list) => { const m = new Map(); list.forEach((k) => m.set(k, (m.get(k) || 0) + 1)); return [...m.entries()].sort((a, b) => b[1] - a[1]).map((e) => e[0]); };
  const xs = count(rows.map(finding)).slice(0, 45), ys = count(rows.map((u) => u.COMPOUND_NAME)).reverse();
  const z = ys.map(() => xs.map(() => null)), ids = ys.map(() => xs.map(() => null)), text = ys.map(() => xs.map(() => ''));
  for (const u of rows) {
    const i = ys.indexOf(u.COMPOUND_NAME), j = xs.indexOf(finding(u)); if (j < 0) continue;
    if (z[i][j] != null && z[i][j] <= Math.log10(u.ERC_FRACTION)) continue;      // per time point there can be several: the lowest stands
    z[i][j] = Math.log10(u.ERC_FRACTION); ids[i][j] = u.ID;
    text[i][j] = `ERC10 ${fmt(u.ERC10)} ${u.DOSE_UNIT} (${fmt(u.ERC10_LOWER)} to ${fmt(u.ERC10_UPPER)})<br>${u.ERC_SEVERITY}${state.set === 'both' ? `, at ${u.ERC_AT} ${u.TIME_UNIT.toLowerCase()}` : `, ${u.TIME_POINT}`}`
      + `<br>${state.verdicts[u.VERDICT]}<br>highest dose tested: ${fmt(u.DOSE_HIGH)} ${u.DOSE_UNIT}`;
  }
  Plotly.newPlot('g-map', [{ type: 'heatmap', x: xs, y: ys, z, customdata: ids, text, xgap: 1, ygap: 1, hoverongaps: false,
    colorscale: [[0, '#7a0c2e'], [0.5, '#f29e4c'], [1, '#fef3c7']], zmin: -2, zmax: 0,
    colorbar: { title: 'share of<br>highest dose', tickvals: [-2, -1, 0], ticktext: ['1%', '10%', '100%'], thickness: 12 },
    hovertemplate: '<b>%{y}</b><br>%{x}<br>%{text}<extra></extra>' }],
  { ...BASE, height: Math.max(320, 150 + ys.length * 16), margin: { l: 220, r: 20, t: 10, b: 190 }, xaxis: { tickangle: -50, automargin: true }, yaxis: { automargin: true } }, PLOT);
  $('#g-map').on('plotly_click', (ev) => { const id = ev.points[0].customdata; if (id != null) openFit(id); });
}

function glanceFindings() {
  const tally = new Map();
  for (const u of state.units) { if (!tally.has(u.FINDING)) tally.set(u.FINDING, {}); const t = tally.get(u.FINDING); t[u.VERDICT] = (t[u.VERDICT] || 0) + 1; t.all = (t.all || 0) + 1; }
  const top = [...tally.entries()].sort((a, b) => b[1].all - a[1].all).slice(0, 25).reverse();
  Plotly.newPlot('g-findings', Object.keys(state.verdicts).map((v) => ({ type: 'bar', orientation: 'h', name: state.verdicts[v], marker: { color: VERDICT_COLOR[v] },
    y: top.map((t) => t[0]), x: top.map((t) => t[1][v] || 0), hovertemplate: '%{y}<br>%{fullData.name}: %{x}<extra></extra>' })),
  { ...BASE, barmode: 'stack', height: 620, margin: { l: 230, r: 20, t: 10, b: 40 }, showlegend: false, xaxis: { title: 'findings in tests' } }, PLOT);
  $('#g-findings').on('plotly_click', (ev) => { state.filter = { q: ev.points[0].y, organ: '', kind: '', verdict: '' }; location.hash = '#list'; });
}

/* ---------- all findings ---------- */

function drawList() {
  const root = $('#list'); root.replaceChildren(el('h2', {}, 'All findings'));
  const f = state.filter;
  const again = () => drawRows();
  const select = (key, options) => el('select', { onchange: (ev) => { f[key] = ev.target.value; again(); } },
    options.map(([v, says]) => { const o = el('option', { value: v }, says); if (f[key] === v) o.selected = true; return o; }));
  root.append(el('div', { class: 'controls' },
    el('input', { type: 'search', placeholder: 'Compound, finding or location', value: f.q, size: 34, oninput: (ev) => { f.q = ev.target.value; again(); } }),
    select('organ', [['', 'Liver and kidney'], ['Liver', 'Liver'], ['Kidney', 'Kidney']]),
    select('kind', [['', 'Single and repeat dose'], ['Single', 'Single dose'], ['Repeat', 'Repeat dose']]),
    select('verdict', [['', 'Every verdict'], ['usable', 'Supported or estimate'], ['loel_only', 'No usable CatReg result, but a lowest effect level'], ...Object.entries(state.verdicts)]),
    el('button', { onclick: () => { state.filter = { q: '', organ: '', kind: '', verdict: '' }; drawList(); } }, 'Clear')),
  el('p', { class: 'count', id: 'list-count' }), el('div', { id: 'list-table' }));
  drawRows();
}

const COLUMNS = [
  ['COMPOUND_NAME', 'Compound'], ['KIND', 'Test'], ['TIME_POINT', 'Time point'], ['ORGAN', 'Organ'], ['FINDING', 'Finding'], ['LOCATION', 'Location'],
  ['ANIMALS_AFFECTED', 'Rats with it', 'num'], ['VERDICT', 'Verdict'], ['P_DOSE', 'Dose term p', 'num'], ['ERC10', 'Lowest ERC10', 'num'], ['ERC_FRACTION', 'Share of highest dose', 'num'], ['LOEL', 'Lowest effect level, by incidence', 'num'],
];
function drawRows() {
  const f = state.filter, q = f.q.trim().toLowerCase();
  let rows = state.units.filter((u) => (!f.organ || u.ORGAN === f.organ) && (!f.kind || u.KIND.endsWith(f.kind))
    && (!f.verdict || (f.verdict === 'usable' ? ['supported', 'estimate'].includes(u.VERDICT) : f.verdict === 'loel_only' ? (u.LOEL != null && !['supported', 'estimate'].includes(u.VERDICT)) : u.VERDICT === f.verdict))
    && (!q || `${u.COMPOUND_NAME} ${u.FINDING} ${u.LOCATION}`.toLowerCase().includes(q)));
  const { key, dir } = state.sort;
  rows.sort((a, b) => { const x = a[key], y = b[key]; if (x == null) return 1; if (y == null) return -1; return (x > y ? 1 : x < y ? -1 : 0) * dir; });
  const shown = rows.slice(0, 500);
  $('#list-count').textContent = `${rows.length} findings` + (rows.length > shown.length ? `; the first ${shown.length} are listed. Narrow the search to see the rest.` : '.');
  const columns = COLUMNS.filter((c) => state.set === 'time' || c[0] !== 'TIME_POINT');
  const head = el('tr', {}, columns.map(([k, says, cls]) => el('th', { class: cls || '', onclick: () => { state.sort = { key: k, dir: state.sort.key === k ? -state.sort.dir : 1 }; drawRows(); } },
    says + (state.sort.key === k ? (state.sort.dir > 0 ? ' \u25B2' : ' \u25BC') : ''))));
  const body = shown.map((u) => el('tr', { class: 'pick', onclick: () => openFit(u.ID) }, columns.map(([k, , cls]) => {
    if (k === 'VERDICT') return el('td', {}, tag(u.VERDICT));
    if (k === 'KIND') return el('td', {}, kindSays(u.KIND));
    if (k === 'ANIMALS_AFFECTED') return el('td', { class: 'num' }, `${u.ANIMALS_AFFECTED} of ${u.ANIMALS_EXAMINED}`);
    if (k === 'P_DOSE') return el('td', { class: 'num' }, pfmt(u.P_DOSE));
    if (k === 'ERC10') return el('td', { class: 'num', title: u.ERC10 != null ? `${u.ERC_SEVERITY}${state.set === 'both' ? `, at ${u.ERC_AT} ${u.TIME_UNIT.toLowerCase()}` : ''}` : '' },
      u.ERC10 != null ? `${fmt(u.ERC10)} (${fmt(u.ERC10_LOWER)} to ${fmt(u.ERC10_UPPER)}) ${u.DOSE_UNIT}` : '');
    if (k === 'LOEL') return el('td', { class: 'num', title: u.LOEL != null ? `${u.LOEL_SAYS}; p ${pfmt(u.LOEL_P)}` : '' },
      u.LOEL != null ? `${fmt(u.LOEL)} ${u.DOSE_UNIT}${state.set === 'both' ? `, ${u.LOEL_TIME}` : ''}` : '');
    if (k === 'ERC_FRACTION') return el('td', { class: 'num' }, u.ERC_FRACTION != null ? `${fmt(u.ERC_FRACTION * 100, 2)}%` : '');
    return el('td', { class: cls || '' }, u[k] == null ? '' : String(u[k]));
  })));
  $('#list-table').replaceChildren(el('table', { class: 't' }, el('thead', {}, head), el('tbody', {}, body)));
}

/* ---------- one fit in depth ---------- */

/* CatReg's cumulative odds model, from its coefficients. */
function model(coefficients, hasTime) {
  const by = Object.fromEntries(coefficients.map((c) => [c.name, c.estimate]));
  const alpha = ['SEV1', 'SEV2', 'SEV3', 'SEV4'].map((n) => by[n]).filter((a) => a != null);
  const b1 = by.LG10CONC, b2 = hasTime && by.LG10TIME != null ? by.LG10TIME : 0, gamma = by.Gamma != null ? by.Gamma : 1e-10;
  const H = (x) => 1 / (1 + Math.exp(-Math.max(-80, Math.min(80, x))));
  const lin = (dose, time) => b1 * Math.log10(dose + gamma) + (b2 ? b2 * Math.log10(time) : 0);
  const atLeast = (s, dose, time) => s <= 0 ? 1 : s > alpha.length ? 0 : H(alpha[s - 1] + lin(dose, time));
  /* the dose at which the extra risk of severity >= s is q */
  const erc = (s, q, time) => {
    const p0 = atLeast(s, 0, time), pc = p0 + (1 - p0) * q;
    return Math.pow(10, (Math.log(pc / (1 - pc)) - alpha[s - 1] - (b2 ? b2 * Math.log10(time) : 0)) / b1) - gamma;
  };
  return { levels: alpha.length, atLeast, erc, ok: b1 != null && alpha.length > 0 };
}

async function drawFit(id) {
  const root = $('#fit'); root.replaceChildren();
  if (id == null || Number.isNaN(id)) {
    root.append(el('h2', {}, 'One fit in depth'), el('p', { class: 'note' }, 'No fit is chosen. A fit is opened from "At a glance" or from "All findings".'));
    return;
  }
  state.fitId = id;
  let d;
  try { d = await get(`api/fit?id=${id}&set=${state.set}`); } catch (e) { root.append(el('p', { class: 'alert stop' }, e.message)); return; }
  const u = d.unit, hasTime = state.set === 'both';
  const names = Object.fromEntries((u.SEVERITY_LEVELS || '').split('; ').filter(Boolean).map((p) => { const [n, g] = p.split(' = '); return [Number(n), g]; }));
  const levels = Object.keys(names).map(Number);
  root.append(
    el('h2', {}, `${u.COMPOUND_NAME}: ${u.FINDING}${u.LOCATION ? ', ' + u.LOCATION.toLowerCase() : ''}`),
    el('p', {}, tag(u.VERDICT), ' ', el('span', { class: 'note' }, `${u.ORGAN}, ${kindSays(u.KIND).toLowerCase()} test (experiment ${u.EXP_ID})`
      + `${u.TIME_POINT !== 'all' ? ', ' + u.TIME_POINT : ''}. ${d.set_says}.`)),
    el('div', { class: 'facts' },
      fact('Rats with the finding', `${u.ANIMALS_AFFECTED} of ${u.ANIMALS_EXAMINED} examined`),
      fact('Of them', `${u.TREATED_AFFECTED} treated, ${u.CONTROLS_AFFECTED} control`),
      fact('Groups with the finding', String(u.GROUPS_AFFECTED)),
      fact('Severity levels', u.SEVERITY_LEVELS.replaceAll(';', ',') || 'none'),
      fact('Doses tested', `${fmt(u.DOSE_LOW)} to ${fmt(u.DOSE_HIGH)} ${u.DOSE_UNIT}`),
      fact('Marked spontaneous by the pathologist', `${u.SPONTANEOUS} of ${u.ANIMALS_AFFECTED} records`),
      u.PRESENT_WITHOUT_GRADE > 0 ? fact('Present without a grade', `${u.PRESENT_WITHOUT_GRADE} records, entered as a range`) : null));
  if (u.SAID) root.append(el('p', { class: 'alert stop' }, `CatReg ended this fit. In its words: "${u.SAID.replace('stopped: ', '')}"`));
  if (u.VERDICT === 'one_group' || u.VERDICT === 'controls') root.append(el('p', { class: 'alert' }, `${d.verdict_label}. Nothing was fitted.`));
  for (const w of d.warnings || []) root.append(el('p', { class: 'alert' }, w));
  if (d.other_set && d.other_set.units.length) {
    root.append(el('p', { class: 'note' }, `The same finding, fitted the other way (${d.other_set.says.toLowerCase()}): `,
      d.other_set.units.map((o, i) => [i ? ', ' : '', el('a', { href: `#fit/${d.other_set.set}/${o.ID}` }, `${o.TIME_POINT === 'all' ? 'all time points' : o.TIME_POINT} (${o.label.toLowerCase()})`)])));
  }
  root.append(el('p', { class: 'note' }, el('a', { href: `../explore/#compound?name=${encodeURIComponent(u.COMPOUND_NAME)}&exp=${u.EXP_ID}` }, `${u.COMPOUND_NAME} in the data explorer`)));
  if (d.pairs && d.pairs.length) {
    const usable = ['supported', 'estimate'].includes(u.VERDICT);
    root.append(el('h3', {}, 'Lowest effect level, by incidence'),
      el('p', { class: 'note' }, u.LOEL != null
        ? `${fmt(u.LOEL)} ${u.DOSE_UNIT} (${u.LOEL_LEVEL.toLowerCase()} dose${hasTime ? `, ${u.LOEL_TIME}` : ''}): ${u.LOEL_SAYS}, p ${pfmt(u.LOEL_P)}. `
          + (usable ? 'CatReg also gave an extra risk dose for this finding.' : 'CatReg gave no usable extra risk dose for this finding; this level stands in its place.')
        : 'No dosed group differs from its control at p < 0.05, so no lowest effect level is called.'),
      el('p', { class: 'note' }, 'Each dosed group against the control group of the same time point: rats with the finding, at any grade, by Fisher\'s exact test, one-sided, not adjusted for the number of comparisons. '
        + 'With five rats a group, only 4 or 5 of 5 against none in the control (or 5 of 5 against 1) reaches p < 0.05.'),
      table(['Time point', 'Dose level', `Dose (${u.DOSE_UNIT})`, 'Rats with the finding', 'In the control', 'p', 'Differs'],
        d.pairs.map((r) => [r.TIME_POINT, r.DOSE_LEVEL, fmt(r.DOSE), `${r.AFFECTED} of ${r.EXAMINED}`, `${r.CONTROL_AFFECTED} of ${r.CONTROL_EXAMINED}`, pfmt(r.P), r.DIFFERS ? 'yes' : '']), [2, 3, 4, 5]));
  }
  if (!d.input) return;

  const rows = d.input, timeName = u.TIME_UNIT;
  const m = d.coefficients && d.coefficients.length ? model(d.coefficients, hasTime) : { ok: false };
  const groups = groupsOf(rows, hasTime ? timeName : null, levels.length);
  const ctx = { d, u, rows, groups, m, names, levels, hasTime, timeName };

  const panel = (id, title, say, from) => {
    const controls = el('div', { class: 'controls', id: `${id}-controls` });
    root.append(el('div', { class: 'panel' }, el('h3', {}, title), el('p', { class: 'say' }, say), controls, el('div', { class: 'plot', id }),
      from ? el('p', { class: 'from' }, from) : null));
  };
  const drawn = 'Drawn here from the coefficients CatReg estimated; not an image made by CatReg.';
  panel('p-bar', 'Observed and predicted, group by group',
    'Each bar is one group of rats. Its colored height is the share of the group with the finding, split by grade, the worst grade at the bottom. '
    + 'Each diamond is the model\'s probability of that grade or worse: where the diamonds sit on the tops of the colored segments, the model agrees with what was seen.',
    m.ok ? `After CatReg's barplot (User Guide, section 7.11), without its error bars. ${drawn}` : 'After CatReg\'s barplot (User Guide, section 7.11); observed shares only, since there is no fit.');
  if (m.ok) panel('p-pr', 'Probability against dose',
    hasTime ? 'The fitted probability of each grade or worse against dose, at one time point; the points are the observed shares at that time. The time is chosen below.'
      : 'The fitted probability of each grade or worse against dose; the points are the observed shares.',
    `After CatReg's prplot (User Guide, section 7.8), with every severity level on one chart. ${drawn}`);
  if (hasTime) panel('p-plane', 'Dose and time',
    'Every group, placed by its time point and dose. The size of a mark is the share of the group with the finding; its color is the worst grade seen. '
    + (m.ok ? 'The line is the dose that raises the risk of the chosen grade or worse by the chosen amount; the bars at the tested time points are CatReg\'s one-sided 95% bounds (given for 10% extra risk, and drawn where the lower bound is above zero).' : ''),
    m.ok ? `After CatReg's catplot and dataplot (User Guide, sections 7.5 and 7.9). The line moves with the controls; CatReg draws it for one setting. ${drawn}`
      : 'After CatReg\'s dataplot (User Guide, section 7.9).');
  if (d.erc && d.erc.length) panel('p-conf', 'Extra risk doses with their bounds',
    'CatReg\'s ERC10 for each grade or worse' + (hasTime ? ' at each time point' : '') + ', with its one-sided 95% lower and upper bounds. The dotted lines are the doses tested. '
    + 'A bound at or below zero cannot be drawn on this scale and is listed in the table below.',
    'After CatReg\'s confplot (User Guide, section 7.7). The values are CatReg\'s own.');
  if (m.ok) panel('p-dev', 'How well each observation is explained',
    'Each point is one line of the input (a group and a grade): its contribution to the deviance, minus twice the count times the log of the probability the model gives it. '
    + 'One or two points far above the rest mean the fit rests on, or fails on, those observations.',
    `After CatReg's devplot (User Guide, section 7.10). The contributions are computed here; their sum is CatReg's deviance.`);

  drawBar(ctx); if (m.ok) drawPr(ctx); if (hasTime) drawPlane(ctx); if (d.erc && d.erc.length) drawConf(ctx); if (m.ok) drawDev(ctx);

  if (d.coefficients && d.coefficients.length) {
    const says = { LG10CONC: 'Dose slope (per log10 dose)', LG10TIME: 'Time slope (per log10 time)', Gamma: 'Background term (gamma)' };
    root.append(el('h3', {}, 'What CatReg estimated'), el('div', { class: 'facts' },
      fact('Deviance', fmt(d.fit.DEVIANCE, 6)), fact('Residual degrees of freedom', fmt(d.fit.RESIDUAL_DF)), fact('AIC', fmt(d.fit.AIC, 6)),
      fact('Generalized R squared', fmt(d.fit.GENERALIZED_R2)), fact('Model p', pfmt(d.fit.MODEL_P))),
    table(['Coefficient', 'Estimate', 'Standard error', 'p'], d.coefficients.map((c) => [
      says[c.name] || `Intercept, ${names[Number(c.name.replace('SEV', ''))] || c.name} or worse`, fmt(c.estimate, 6), fmt(c.se, 4), pfmt(c.p)]), [1, 2, 3]));
  }
  if (d.erc && d.erc.length) {
    root.append(el('h3', {}, 'Extra risk doses (ERC10), as CatReg gave them'),
      table(['Severity', ...(hasTime ? [`Time (${timeName.toLowerCase()})`] : []), `ERC10 (${u.DOSE_UNIT})`, 'Lower bound', 'Upper bound', 'Standard error', 'Within the tested doses, lower bound above zero'],
        d.erc.map((e) => [e.SEVERITY_NAME, ...(hasTime ? [e.TIME] : []), fmt(e.ERC10, 5), fmt(e.ERC10_LOWER, 5), fmt(e.ERC10_UPPER, 5), fmt(e.ERC10_SE, 4), e.IN_RANGE ? 'yes' : 'no']),
        hasTime ? [1, 2, 3, 4, 5] : [1, 2, 3, 4]));
  }
  root.append(el('h3', {}, 'What was given to CatReg'),
    el('p', { class: 'note' }, 'One line per group and severity. SevLo and SevHi are the same unless the finding was present without a grade.'),
    table(Object.keys(rows[0]), rows.map((r) => Object.values(r).map((v) => String(v))), []));
  if (d.report) root.append(el('details', {}, el('summary', {}, 'CatReg\'s own report'), el('pre', { class: 'report' }, d.report)));
}
const fact = (label, value) => el('div', {}, el('b', {}, label), value);
const table = (head, rows, numeric) => el('table', { class: 't', style: 'width:auto;min-width:50%' },
  el('thead', {}, el('tr', {}, head.map((h, i) => el('th', { class: numeric.includes(i) ? 'num' : '', style: 'cursor:default;position:static' }, h)))),
  el('tbody', {}, rows.map((r) => el('tr', {}, r.map((c, i) => el('td', { class: numeric.includes(i) ? 'num' : '' }, c))))));

/* The input lines gathered into groups: who had which grade. */
function groupsOf(rows, timeName, nLevels) {
  const by = new Map();
  for (const r of rows) {
    if (!by.has(r.Group)) by.set(r.Group, { group: r.Group, level: r.DoseLevel, dose: Number(r.Dose), time: timeName ? Number(r[timeName]) : 1, n: Number(r.Nsub), exact: Array(nLevels + 1).fill(0), ranged: 0 });
    const g = by.get(r.Group);
    if (r.SevLo === r.SevHi) g.exact[r.SevLo] += Number(r.Incid); else g.ranged += Number(r.Incid);
  }
  return [...by.values()];
}
const gradeColor = (name) => GRADE_COLOR[name] || '#7b8794';
const groupLabel = (g, ctx) => `${g.level} (${fmt(g.dose)} ${ctx.u.DOSE_UNIT})${ctx.hasTime ? `, ${g.time} ${ctx.timeName.toLowerCase()}` : ''}`;

function drawBar(ctx) {
  const { groups, m, names, levels, hasTime } = ctx;
  const controls = $('#p-bar-controls'); let order = controls.dataset.order || 'time';
  controls.replaceChildren();
  if (hasTime) for (const [k, says] of [['time', 'By time, then dose'], ['dose', 'By dose, then time']]) {
    controls.append(el('button', { class: order === k ? 'on' : '', onclick: () => { controls.dataset.order = k; drawBar(ctx); } }, says));
  }
  const gs = [...groups].sort((a, b) => order === 'time' ? a.time - b.time || a.dose - b.dose : a.dose - b.dose || a.time - b.time);
  const x = gs.map((g) => groupLabel(g, ctx));
  const traces = [];
  for (const s of [...levels].reverse()) {
    traces.push({ type: 'bar', name: names[s], x, y: gs.map((g) => g.exact[s] / g.n), marker: { color: gradeColor(names[s]) }, customdata: gs.map((g) => `${g.exact[s]} of ${g.n} rats`),
      hovertemplate: `%{x}<br>${names[s]}: %{customdata}<extra></extra>` });
  }
  if (gs.some((g) => g.ranged)) traces.push({ type: 'bar', name: 'present, no grade', x, y: gs.map((g) => g.ranged / g.n), marker: { color: GRADE_COLOR.present, pattern: { shape: '/' } },
    customdata: gs.map((g) => `${g.ranged} of ${g.n} rats`), hovertemplate: '%{x}<br>present, no grade: %{customdata}<extra></extra>' });
  if (m.ok) for (const s of levels) {
    traces.push({ type: 'scatter', mode: 'markers', name: `model: ${names[s]} or worse`, x, y: gs.map((g) => m.atLeast(s, g.dose, g.time)),
      marker: { symbol: 'diamond', size: 9, color: gradeColor(names[s]), line: { color: '#1f2933', width: 1.2 } }, hovertemplate: `%{x}<br>model, ${names[s]} or worse: %{y:.3f}<extra></extra>` });
  }
  Plotly.newPlot('p-bar', traces, { ...BASE, barmode: 'stack', height: 430, margin: { l: 60, r: 20, t: 10, b: 130 }, legend: { orientation: 'h', y: 1.12 },
    yaxis: { title: 'share of the group', range: [0, 1.05] }, xaxis: { tickangle: -40, automargin: true } }, PLOT);
}

function drawPr(ctx) {
  const { groups, m, names, levels, hasTime, timeName, u } = ctx;
  const times = [...new Set(groups.map((g) => g.time))].sort((a, b) => a - b);
  const controls = $('#p-pr-controls'); let at = Number(controls.dataset.at || times[times.length - 1]);
  controls.replaceChildren();
  if (hasTime) {
    controls.append(el('span', { class: 'note' }, `Time (${timeName.toLowerCase()}): `));
    for (const t of times) controls.append(el('button', { class: at === t ? 'on' : '', onclick: () => { controls.dataset.at = t; drawPr(ctx); } }, String(t)));
    const lo = Math.log10(times[0] / 2), hi = Math.log10(times[times.length - 1] * 2);
    controls.append(el('span', { class: 'note' }, ' or any time: '), el('input', { type: 'range', min: lo, max: hi, step: (hi - lo) / 200, value: Math.log10(at), style: 'width:220px',
      oninput: (ev) => { controls.dataset.at = Number(Math.pow(10, Number(ev.target.value)).toPrecision(3)); drawPr(ctx); } }), el('b', {}, ` ${fmt(at)}`));
  }
  const doses = [...new Set(groups.map((g) => g.dose))].filter((x) => x > 0).sort((a, b) => a - b);
  const zeroAt = doses[0] / 4, xs = [];
  for (let i = 0; i <= 160; i++) xs.push(Math.pow(10, Math.log10(zeroAt) + (Math.log10(doses[doses.length - 1] * 1.6) - Math.log10(zeroAt)) * i / 160));
  const traces = [];
  for (const s of levels) {
    traces.push({ type: 'scatter', mode: 'lines', name: `${names[s]} or worse`, x: xs, y: xs.map((x) => m.atLeast(s, x, at)), line: { color: gradeColor(names[s]), width: 2.5 },
      hovertemplate: `${names[s]} or worse<br>dose %{x:.3g}: %{y:.3f}<extra></extra>` });
    const here = groups.filter((g) => g.time === at);
    if (here.length) {
      const share = (g) => (g.exact.slice(s).reduce((a, b) => a + b, 0)) / g.n;
      traces.push({ type: 'scatter', mode: 'markers', name: `seen: ${names[s]} or worse`, showlegend: false, x: here.map((g) => g.dose > 0 ? g.dose : zeroAt), y: here.map(share),
        marker: { size: 11, color: gradeColor(names[s]), line: { color: '#1f2933', width: 1 } }, text: here.map((g) => `${g.level}: ${g.exact.slice(s).reduce((a, b) => a + b, 0)} of ${g.n} rats`
          + (g.ranged ? ` (and ${g.ranged} present with no grade)` : '')), hovertemplate: `seen, ${names[s]} or worse<br>%{text}<extra></extra>` });
    }
  }
  Plotly.newPlot('p-pr', traces, { ...BASE, height: 400, legend: { orientation: 'h', y: 1.12 },
    xaxis: { type: 'log', title: `dose (${u.DOSE_UNIT}); the control is drawn at the left edge`, gridcolor: '#e4e7eb',
      tickvals: [zeroAt, ...doses], ticktext: ['0', ...doses.map((x) => fmt(x))] },
    yaxis: { title: 'probability', range: [-0.03, 1.03], gridcolor: '#e4e7eb' } }, PLOT);
}

function drawPlane(ctx) {
  const { groups, m, names, levels, timeName, u, d } = ctx;
  const controls = $('#p-plane-controls');
  const usable = (d.erc || []).filter((r) => r.IN_RANGE).sort((a, b) => a.ERC10 - b.ERC10)[0];
  let sev = Number(controls.dataset.sev || (usable ? usable.SEVERITY : levels[0])), bmr = Number(controls.dataset.bmr || 0.1);
  controls.replaceChildren();
  if (m.ok) {
    controls.append(el('span', { class: 'note' }, 'Line for: '));
    for (const s of levels) controls.append(el('button', { class: sev === s ? 'on' : '', onclick: () => { controls.dataset.sev = s; drawPlane(ctx); } }, `${names[s]} or worse`));
    controls.append(el('span', { class: 'note' }, ' Extra risk: '), el('input', { type: 'range', min: 0.01, max: 0.5, step: 0.01, value: bmr, style: 'width:200px',
      oninput: (ev) => { controls.dataset.bmr = ev.target.value; drawPlane(ctx); } }), el('b', {}, ` ${Math.round(bmr * 100)}%`));
  }
  const doses = [...new Set(groups.map((g) => g.dose))].filter((x) => x > 0).sort((a, b) => a - b), zeroAt = doses[0] / 3;
  const times = [...new Set(groups.map((g) => g.time))].sort((a, b) => a - b);
  const worst = (g) => { for (let s = levels.length; s >= 1; s--) if (g.exact[s]) return names[s]; return g.ranged ? 'present' : null; };
  const affected = (g) => (g.exact.slice(1).reduce((a, b) => a + b, 0) + g.ranged) / g.n;
  const traces = [{ type: 'scatter', mode: 'markers', name: 'groups', showlegend: false, x: groups.map((g) => g.time), y: groups.map((g) => g.dose > 0 ? g.dose : zeroAt),
    marker: { size: groups.map((g) => 9 + 26 * affected(g)), color: groups.map((g) => worst(g) ? gradeColor(worst(g)) : '#ffffff'), line: { color: '#52606d', width: 1 } },
    text: groups.map((g) => `${groupLabel(g, ctx)}<br>${Math.round(affected(g) * g.n)} of ${g.n} rats with the finding${worst(g) ? `; worst grade: ${worst(g)}` : ''}`), hovertemplate: '%{text}<extra></extra>' }];
  if (m.ok) {
    const ts = []; for (let i = 0; i <= 80; i++) ts.push(Math.pow(10, Math.log10(times[0] / 1.5) + (Math.log10(times[times.length - 1] * 1.5) - Math.log10(times[0] / 1.5)) * i / 80));
    const ys = ts.map((t) => { const c = m.erc(sev, bmr, t); return c > 0 && Number.isFinite(c) ? c : null; });
    traces.push({ type: 'scatter', mode: 'lines', name: `dose for ${Math.round(bmr * 100)}% extra risk of ${names[sev]} or worse`, x: ts, y: ys, line: { color: '#0b6e99', width: 2.5 },
      hovertemplate: `${timeName.toLowerCase()} %{x:.3g}: %{y:.4g} ${u.DOSE_UNIT}<extra></extra>` });
    const e = d.erc.filter((r) => r.SEVERITY === sev && r.ERC10 > 0);
    if (e.length && Math.abs(bmr - 0.1) < 1e-9) traces.push({ type: 'scatter', mode: 'markers', name: 'CatReg\'s ERC10 and bounds', x: e.map((r) => Number(r.TIME)), y: e.map((r) => r.ERC10),
      marker: { color: '#0b6e99', size: 7, symbol: 'square' }, error_y: { type: 'data', symmetric: false, array: e.map((r) => r.ERC10_LOWER > 0 ? r.ERC10_UPPER - r.ERC10 : 0),
        arrayminus: e.map((r) => r.ERC10_LOWER > 0 ? r.ERC10 - r.ERC10_LOWER : 0), color: '#0b6e99' },
      text: e.map((r) => `ERC10 ${fmt(r.ERC10)} (${fmt(r.ERC10_LOWER)} to ${fmt(r.ERC10_UPPER)}) ${u.DOSE_UNIT}`), hovertemplate: '%{text}<extra></extra>' });
  }
  Plotly.newPlot('p-plane', traces, { ...BASE, height: 440, legend: { orientation: 'h', y: 1.12 },
    xaxis: { type: 'log', title: `time (${timeName.toLowerCase()})`, tickvals: times, ticktext: times.map(String), gridcolor: '#e4e7eb' },
    yaxis: { type: 'log', title: `dose (${u.DOSE_UNIT}); the control is drawn at the bottom`, tickvals: [zeroAt, ...doses], ticktext: ['0', ...doses.map((x) => fmt(x))], gridcolor: '#e4e7eb',
      range: [Math.log10(zeroAt / 1.6), Math.log10(doses[doses.length - 1] * 2.2)] } }, PLOT);
}

function drawConf(ctx) {
  const { d, u, hasTime, timeName, groups } = ctx;
  const e = d.erc.filter((r) => r.ERC10 > 0 && Number.isFinite(r.ERC10));
  if (!e.length) { $('#p-conf').replaceChildren(el('p', { class: 'note' }, 'CatReg gave no extra risk dose above zero for this fit.')); return; }
  const label = (r) => `${r.SEVERITY_NAME}${hasTime ? `, ${r.TIME} ${timeName.toLowerCase()}` : ''}`;
  const doses = [...new Set(groups.map((g) => g.dose))].filter((x) => x > 0).sort((a, b) => a - b);
  const rows = [...e].reverse();
  Plotly.newPlot('p-conf', [{ type: 'scatter', mode: 'markers', y: rows.map(label), x: rows.map((r) => r.ERC10),
    marker: { size: 9, color: rows.map((r) => r.IN_RANGE ? '#067647' : '#9aa5b1') },
    error_x: { type: 'data', symmetric: false, array: rows.map((r) => r.ERC10_UPPER - r.ERC10), arrayminus: rows.map((r) => r.ERC10_LOWER > 0 ? r.ERC10 - r.ERC10_LOWER : r.ERC10 * 0.999), color: '#52606d' },
    text: rows.map((r) => `ERC10 ${fmt(r.ERC10)} ${u.DOSE_UNIT}<br>lower ${fmt(r.ERC10_LOWER)}, upper ${fmt(r.ERC10_UPPER)}${r.ERC10_LOWER <= 0 ? '<br>the lower bound is at or below zero' : ''}`),
    hovertemplate: '<b>%{y}</b><br>%{text}<extra></extra>' }],
  { ...BASE, height: 150 + rows.length * 24, margin: { l: 230, r: 20, t: 30, b: 50 },
    xaxis: { type: 'log', title: `dose (${u.DOSE_UNIT})`, gridcolor: '#e4e7eb' }, yaxis: { automargin: true },
    shapes: doses.map((x) => ({ type: 'line', x0: x, x1: x, yref: 'paper', y0: 0, y1: 1, line: { color: '#9aa5b1', dash: 'dot', width: 1 } })),
    annotations: doses.map((x) => ({ x: Math.log10(x), yref: 'paper', y: 1.0, yanchor: 'bottom', text: `${fmt(x)}`, showarrow: false, font: { size: 10, color: '#52606d' } })) }, PLOT);
  $('#p-conf-controls').replaceChildren(el('span', { class: 'legend-inline note', html: '<span style="background:#067647"></span>within the tested doses, lower bound above zero <span style="background:#9aa5b1"></span>not' }));
}

function drawDev(ctx) {
  const { rows, m, names, hasTime, timeName, u } = ctx;
  const controls = $('#p-dev-controls'); const by = controls.dataset.by || 'n';
  controls.replaceChildren(el('span', { class: 'note' }, 'Against: '));
  for (const [k, says] of [['n', 'Observation number'], ['dose', 'Dose'], ...(hasTime ? [['time', 'Time']] : [])]) {
    controls.append(el('button', { class: by === k ? 'on' : '', onclick: () => { controls.dataset.by = k; drawDev(ctx); } }, says));
  }
  const items = rows.map((r, i) => {
    const dose = Number(r.Dose), time = hasTime ? Number(r[timeName]) : 1;
    const p = m.atLeast(r.SevLo, dose, time) - m.atLeast(r.SevHi + 1, dose, time);
    return { i: i + 1, dose, time, dev: -2 * r.Incid * Math.log(Math.max(p, 1e-300)), p, r };
  });
  const total = items.reduce((a, b) => a + b.dev, 0);
  const grade = (r) => r.SevLo !== r.SevHi ? 'present, no grade' : (r.SevLo === 0 ? 'without the finding' : names[r.SevLo]);
  const doses = [...new Set(items.map((x) => x.dose))].filter((x) => x > 0).sort((a, b) => a - b), zeroAt = doses[0] / 3;
  const x = items.map((it) => by === 'n' ? it.i : by === 'dose' ? (it.dose > 0 ? it.dose : zeroAt) : it.time);
  Plotly.newPlot('p-dev', [{ type: 'scatter', mode: 'markers', x, y: items.map((it) => it.dev),
    marker: { size: 9, color: items.map((it) => it.r.SevLo !== it.r.SevHi ? GRADE_COLOR.present : it.r.SevLo === 0 ? '#cbd2d9' : gradeColor(names[it.r.SevLo])), line: { color: '#52606d', width: 0.8 } },
    text: items.map((it) => `${it.r.DoseLevel} (${fmt(it.dose)} ${u.DOSE_UNIT})${hasTime ? `, ${it.time} ${timeName.toLowerCase()}` : ''}<br>${it.r.Incid} of ${it.r.Nsub} rats ${grade(it.r)}`
      + `<br>model probability ${it.p.toFixed(3)}<br>contribution ${it.dev.toFixed(2)}`), hovertemplate: '%{text}<extra></extra>' }],
  { ...BASE, height: 360, margin: { l: 60, r: 20, t: 30, b: 50 }, xaxis: by === 'n' ? { title: 'observation number (line of the input)' }
    : by === 'dose' ? { type: 'log', title: `dose (${u.DOSE_UNIT})`, tickvals: [zeroAt, ...doses], ticktext: ['0', ...doses.map((v) => fmt(v))] }
      : { type: 'log', title: `time (${timeName.toLowerCase()})` },
    yaxis: { title: 'contribution to the deviance', rangemode: 'tozero', gridcolor: '#e4e7eb' },
    annotations: [{ xref: 'paper', yref: 'paper', x: 1, y: 1.0, xanchor: 'right', yanchor: 'bottom', showarrow: false, font: { size: 11, color: '#52606d' },
      text: `sum ${total.toFixed(4)}; CatReg's deviance ${ctx.d.fit.DEVIANCE}` }] }, PLOT);
}

/* ---------- start ---------- */

(async function start() {
  try {
    const s = await get('api/sets'); state.sets = s.sets; state.verdicts = s.verdicts;
    const q = new URLSearchParams(location.search).get('q');
    await loadSet('both');
    if (q) { state.filter.q = q; if (!location.hash) location.hash = '#list'; }
    window.addEventListener('hashchange', show);
    show();
  } catch (e) {
    $('main').prepend(el('p', { class: 'alert stop' }, `The results could not be read: ${e.message}`));
  }
})();
