/* BMD Express UI Layout: one run as BMDExpress itself would show it.
 *
 * BMDExpress's window has a project tree on the left (the analyses of the project, grouped by
 * kind), and on the right the visualizations of the analysis chosen above its data table. This
 * view is laid out the same way and offers the same things: every column of every table comes
 * from the engine's own table code (api/bmdexpress), and the visualizations are the ones its
 * viewer lists for that kind of analysis, by the names it gives them (read from its
 * DataVisualizationView classes). They are drawn here, with this page's charting library, from
 * the engine's columns: they are not images made by BMDExpress.
 *
 * Loaded after app.js, which owns `state`, `el`, `get`, `fmt` and the chart defaults.
 */
'use strict';

const BX_LAST = 'tggates.clinpath.bmdx.run';
const BX_FIRST = ['0209', '15day', 'hematology'];
const bx = { run: null, d: null, table: 0, set: 'Default', sort: null, row: null };
const NEEDS_SEVERAL = 'This compares two or more analyses of a project. A project here holds one of each, so there is nothing to compare.';
const NEEDS_ARRAY = 'This is drawn from the annotation of a gene expression array. These are clinical measurements, loaded on the "generic" platform, so it does not apply.';

/* The visualizations BMDExpress lists for each kind of analysis: [name in its menu, the charts of that entry]. */
const BX_SETS = {
  'Expression Data': [
    ['Default', [['pca', 0, 1], ['pca', 0, 2], ['pca', 0, 3], ['pca', 1, 2], ['pca', 1, 3], ['pca', 2, 3]]],
    ['Density Chart', [['density']]],
    ['Tissue Contamination Chart', [['na', NEEDS_ARRAY]]],
    ['QC Bar', [['na', NEEDS_ARRAY]]],
  ],
  'Williams Trend Test': [
    ['Default', [['scatter', 'Max Fold Change', 'Adjusted P-Value', { neglog: true }], ['scatter', 'Max Fold Change', 'Unadjusted P-Value', { neglog: true }]]],
    ['Unadjusted P-Value Histogram', [['hist', 'Unadjusted P-Value']]],
    ['Adjusted P-Value Histogram', [['hist', 'Adjusted P-Value']]],
    ['Max Fold Change Histogram', [['hist', 'Max Fold Change']]],
    ['Max Fold Change (Unsigned) Histogram', [['hist', 'Max Fold Change Unsigned']]],
    ['Venn Diagram', [['na', NEEDS_SEVERAL]]],
  ],
  'Benchmark Dose Analyses': [
    ['Default', [['scatter', 'Best BMD', 'Best BMDL', { log: true }], ['hist', 'Best BMD'], ['pie', 'Best Model', 'BMDS Model Counts']]],
    ['BMDL Histogram', [['hist', 'Best BMDL']]],
    ['BMDU Histogram', [['hist', 'Best BMDU']]],
    ['Fit P-Value Histogram', [['hist', 'Best fitPValue']]],
    ['Log Likelihood Histogram', [['hist', 'Best fitLogLikelihood']]],
    ['Accumulation Charts', [['accumulation', 'Best BMDL'], ['accumulation', 'Best BMD'], ['accumulation', 'Best BMDU']]],
    ['Range Plot', [['range', 'Best BMDL', 'Best BMD', 'Best BMDU']]],
    ['Violin Plot', [['violin', 'Best BMD']]],
    ['Curve Viewer', [['curves']]],
    ['Venn Diagram', [['na', NEEDS_SEVERAL]]],
  ],
  'Functional Classifications': [
    ['Default', [['accumulation', 'BMD Median'], ['scatter', 'BMD Median', 'BMDL Median', { log: true }]]],
    ['Range Plot', [['range', 'BMDL Median', 'BMD Median', 'BMDU Median']]],
    ['Accumulation Charts', ['BMD Median', 'BMD Mean', 'BMDL Median', 'BMDL Mean', 'BMDU Median', 'BMDU Mean'].map((c) => ['accumulation', c])],
    ['Mean Histograms', ['BMD Mean', 'BMDL Mean', 'BMDU Mean', 'BMD at 5th Percentile of Total Genes', 'BMD at 10th Percentile of Total Genes'].map((c) => ['hist', c])],
    ['Median Histograms', ['BMD Median', 'BMDL Median', 'BMDU Median'].map((c) => ['hist', c])],
    ['BMD and BMDL Bar Charts', ['BMD Median', 'BMDL Median', 'BMDU Median', 'BMD Mean', 'BMDL Mean', 'BMDU Mean'].map((c) => ['bar', c])],
    ['BMD vs BMDL Scatter Plots', [['scatter', 'BMD Median', 'BMDL Median', { log: true }], ['scatter', 'BMD Mean', 'BMDL Mean', { log: true }],
      ['scatter', 'BMDU Mean', 'BMD Mean', { log: true }], ['scatter', 'BMDU Mean', 'BMDL Mean', { log: true }]]],
    ['Bubble Chart', [['bubble', 'BMD Median', "Fisher's Exact Two Tail", 'Percentage']]],
    ['Curve Overlay', [['curves']]],
    ['Best Models Pie Chart', [['modelpie']]],
    ['Violin Plot Per Category', [['violinlist', 'BMD List']]],
    ['Global Violin Plot', [['violin', 'BMD Median']]],
    ['Venn Diagram', [['na', NEEDS_SEVERAL]]],
  ],
};
const BX_GROUPS = ['Expression Data', 'One-way ANOVA', 'Williams Trend Test', 'Curve Fit Prefilter', 'Oriogen', 'Benchmark Dose Analyses', 'Functional Classifications'];

const bxNumber = (v) => (typeof v === 'number' && Number.isFinite(v)) ? v : null;
const bxTable = () => bx.d.tables[bx.table];
const bxColumn = (name) => { const t = bxTable(), i = t.header.indexOf(name); return i < 0 ? null : t.rows.map((r) => bxNumber(r[i])); };
const bxLabels = () => { const t = bxTable(); return t.rows.map((r) => String(t.group === 'Functional Classifications' ? `${r[0]}: ${r[1]}` : r[0])); };

async function drawBmdx(exp, time, kind) {
  const root = $('#bmdx');
  if (!exp) {
    let last = null; try { last = JSON.parse(localStorage.getItem(BX_LAST)); } catch (e) { /* the first run stands */ }
    const [e, t, k] = Array.isArray(last) && last.length === 3 ? last : BX_FIRST;
    history.replaceState(null, '', `#bmdx/${e}/${t}/${k}`);
    return drawBmdx(e, t, k);
  }
  const key = `${exp}/${time}/${kind}`;
  if (bx.run !== key) {
    root.replaceChildren(el('h2', {}, 'BMD Express UI Layout'), el('p', { class: 'note' }, 'BMDExpress is opening the project of this run\u2026'));
    try { bx.d = await get(`api/bmdexpress?exp=${exp}&time_point=${encodeURIComponent(time)}&kind_of_data=${kind}`); }
    catch (e) { root.append(el('p', { class: 'alert stop' }, e.message)); return; }
    bx.run = key; bx.set = 'Default'; bx.sort = null; bx.row = null;
    bx.table = Math.max(0, bx.d.tables.findIndex((t) => t.group === 'Benchmark Dose Analyses'));
    try { localStorage.setItem(BX_LAST, JSON.stringify([exp, time, kind])); } catch (e) { /* not kept */ }
  }
  const a = bx.d.about;
  root.replaceChildren(el('h2', {}, 'BMD Express UI Layout'),
    el('p', { class: 'note' }, 'One run, laid out as BMDExpress lays out a project: its analyses in a tree on the left, and for the one chosen, '
      + 'the visualizations BMDExpress offers for that kind of analysis above its data table. Every column is the engine\u2019s own. '
      + 'The charts are drawn here from those columns, under the names BMDExpress gives them; they are not images made by BMDExpress.'),
    el('div', { class: 'controls', id: 'bx-pick' }),
    el('div', { class: 'bx' }, el('div', { class: 'bx-tree', id: 'bx-tree' }), el('div', { class: 'bx-main', id: 'bx-main' })));
  bxPicker(a); bxTree(); bxMain();
}

/* The project opened: a chemical, then one of its runs. */
function bxPicker(a) {
  const runs = state.summary.runs_list || [];
  const names = [...new Set(runs.map((r) => r.COMPOUND_NAME))].sort((x, y) => x.localeCompare(y));
  const mine = runs.filter((r) => r.COMPOUND_NAME === a.COMPOUND_NAME);
  const says = (r) => `${kindSays(r.KIND)}, ${timeSays(r.TIME_POINT)}, ${(state.summary.kinds_of_data[r.KIND_OF_DATA] || r.KIND_OF_DATA).toLowerCase()} (experiment ${r.EXP_ID})`;
  const go = (r) => { location.hash = `#bmdx/${r.EXP_ID}/${r.TIME_POINT}/${r.KIND_OF_DATA}`; };
  $('#bx-pick').replaceChildren(el('span', { class: 'note' }, 'Project: '),
    el('select', { 'aria-label': 'Chemical', onchange: (ev) => go(runs.find((r) => r.COMPOUND_NAME === ev.target.value)) },
      names.map((n) => { const o = el('option', { value: n }, n); if (n === a.COMPOUND_NAME) o.selected = true; return o; })),
    el('select', { 'aria-label': 'Run', onchange: (ev) => go(mine[Number(ev.target.value)]) },
      mine.map((r, i) => { const o = el('option', { value: String(i) }, says(r)); if (`${r.EXP_ID}/${r.TIME_POINT}/${r.KIND_OF_DATA}` === bx.run) o.selected = true; return o; })),
    el('a', { href: `#run/${bx.run}` }, 'This run in depth'));
}

function bxTree() {
  const root = $('#bx-tree'); root.replaceChildren(el('div', { class: 'bx-project', title: bx.d.project }, bx.d.project));
  for (const group of BX_GROUPS) {
    const mine = bx.d.tables.map((t, i) => [t, i]).filter(([t]) => t.group === group);
    root.append(el('div', { class: `bx-group${mine.length ? '' : ' none'}` }, `${group} (${mine.length})`));
    for (const [t, i] of mine) {
      root.append(el('button', { class: `bx-leaf${i === bx.table ? ' on' : ''}`, title: t.name,
        onclick: () => { bx.table = i; bx.set = 'Default'; bx.sort = null; bx.row = null; bxTree(); bxMain(); } }, t.name));
    }
  }
}

function bxMain() {
  const t = bxTable(), sets = BX_SETS[t.group] || [], root = $('#bx-main');
  root.replaceChildren(
    el('div', { class: 'controls' }, el('span', { class: 'note' }, 'Select Graph View: '),
      el('select', { 'aria-label': 'Select Graph View', onchange: (ev) => { bx.set = ev.target.value; bxCharts(); } },
        sets.map(([name]) => { const o = el('option', { value: name }, name); if (name === bx.set) o.selected = true; return o; })),
      el('span', { class: 'note' }, sets.length ? '' : 'BMDExpress offers no visualization for this kind of analysis here.')),
    el('div', { class: 'bx-charts', id: 'bx-charts' }),
    el('details', { class: 'bx-info' }, el('summary', {}, 'Analysis information'), el('ul', {}, t.notes.map((n) => el('li', {}, n)))),
    t.group === 'Williams Trend Test' || t.group === 'Benchmark Dose Analyses'
      ? el('p', { class: 'note' }, 'NOTEL and LOTEL are as the saved project holds them. The projects were run with BMDExpress\u2019s fold gate for these levels at its default of 2, '
        + 'so most are empty here; the other pages give the engine\u2019s levels with that gate at 0 (see "How this was done").') : null,
    el('p', { class: 'count', id: 'bx-count' }), el('div', { class: 'bx-table', id: 'bx-table' }));
  bxCharts(); bxRows();
}

function bxRows() {
  const t = bxTable();
  const order = t.rows.map((r, i) => i);
  if (bx.sort) order.sort((x, y) => { const p = t.rows[x][bx.sort.col], q = t.rows[y][bx.sort.col];
    if (p == null || p === 'NaN') return 1; if (q == null || q === 'NaN') return -1; return (p > q ? 1 : p < q ? -1 : 0) * bx.sort.dir; });
  $('#bx-count').textContent = `Total Items: ${t.rows.length}. ${t.header.length} columns.`
    + (['Benchmark Dose Analyses', 'Functional Classifications'].includes(t.group) ? ' A click on a row draws its curves (Curve Viewer, Curve Overlay).' : '');
  const cell = (v) => v == null ? '' : typeof v === 'number' ? (Number.isInteger(v) ? String(v) : String(Number(v.toPrecision(6)))) : String(v);
  $('#bx-table').replaceChildren(el('table', { class: 't' },
    el('thead', {}, el('tr', {}, t.header.map((h, c) => el('th', { onclick: () => { bx.sort = { col: c, dir: bx.sort && bx.sort.col === c ? -bx.sort.dir : 1 }; bxRows(); } },
      (h || 'Probe') + (bx.sort && bx.sort.col === c ? (bx.sort.dir > 0 ? ' \u25B2' : ' \u25BC') : ''))))),
    el('tbody', {}, order.map((i) => el('tr', { class: `pick${bx.row === i ? ' picked' : ''}`, onclick: () => {
      bx.row = i;
      if (t.group === 'Benchmark Dose Analyses') bx.set = 'Curve Viewer';
      if (t.group === 'Functional Classifications') bx.set = 'Curve Overlay';
      bxMain();
    } }, t.rows[i].map((v) => el('td', { class: typeof v === 'number' ? 'num' : '', title: typeof v === 'string' && v.length > 40 ? v : '' },
      typeof v === 'string' && v.length > 40 ? `${v.slice(0, 40)}\u2026` : cell(v))))))));
}

/* ---------- the visualizations ---------- */

function bxCharts() {
  const t = bxTable(), root = $('#bx-charts'); root.replaceChildren();
  const set = (BX_SETS[t.group] || []).find(([name]) => name === bx.set);
  if (!set) return;
  set[1].forEach((spec, n) => {
    const box = el('div', { class: 'bx-chart', id: `bx-chart-${n}` }); root.append(box);
    const drawn = BX_DRAW[spec[0]](box, ...spec.slice(1));
    if (drawn) box.replaceChildren(el('p', { class: 'note' }, drawn));
  });
}
const bxLayout = (title, more) => ({ ...BASE, height: 330, margin: { l: 60, r: 16, t: 34, b: 48 }, title: { text: title, font: { size: 13 } }, showlegend: false, ...more });
const bxNothing = (what) => `${what}: no row of this analysis has a number to draw.`;

const BX_DRAW = {
  na: (box, why) => why,
  hist(box, column) {
    const v = (bxColumn(column) || []).filter((x) => x != null);
    if (!v.length) return bxNothing(column);
    Plotly.newPlot(box, [{ type: 'histogram', x: v, marker: { color: '#0b6e99' } }], bxLayout(`${column} Histogram`, { xaxis: { title: column }, yaxis: { title: 'Count' } }), PLOT);
  },
  scatter(box, xc, yc, how = {}) {
    const x = bxColumn(xc), y = bxColumn(yc), labels = bxLabels();
    if (!x || !y) return bxNothing(`${xc} Vs. ${yc}`);
    const keep = x.map((v, i) => i).filter((i) => x[i] != null && y[i] != null && (!how.neglog || y[i] > 0) && (!how.log || (x[i] > 0 && y[i] > 0)));
    if (!keep.length) return bxNothing(`${xc} Vs. ${yc}`);
    Plotly.newPlot(box, [{ type: 'scatter', mode: 'markers', x: keep.map((i) => x[i]), y: keep.map((i) => how.neglog ? -Math.log10(y[i]) : y[i]),
      text: keep.map((i) => labels[i]), hovertemplate: '%{text}<br>%{x:.4g}, %{y:.4g}<extra></extra>', marker: { color: '#0b6e99', size: 8 } }],
    bxLayout(`${xc} Vs. ${yc}`, { xaxis: { title: xc, type: how.log ? 'log' : 'linear' }, yaxis: { title: how.neglog ? `Negative Log of ${yc}` : yc, type: how.log ? 'log' : 'linear' } }), PLOT);
  },
  accumulation(box, column) {
    const v = (bxColumn(column) || []).filter((x) => x != null && x > 0).sort((p, q) => p - q);
    if (!v.length) return bxNothing(`${column} Accumulation`);
    Plotly.newPlot(box, [{ type: 'scatter', mode: 'lines+markers', x: v, y: v.map((_, i) => i + 1), line: { shape: 'hv', color: '#0b6e99' }, marker: { size: 5 } }],
      bxLayout(`${column} Accumulation Plot`, { xaxis: { title: column, type: 'log' }, yaxis: { title: 'Accumulation' } }), PLOT);
  },
  range(box, lowc, midc, highc) {
    const low = bxColumn(lowc), mid = bxColumn(midc), high = bxColumn(highc), labels = bxLabels();
    const keep = (mid || []).map((v, i) => i).filter((i) => mid[i] != null && mid[i] > 0).sort((p, q) => mid[q] - mid[p]);
    if (!keep.length) return bxNothing('Range Plot');
    Plotly.newPlot(box, [{ type: 'scatter', mode: 'markers', y: keep.map((i) => labels[i]), x: keep.map((i) => mid[i]), marker: { color: '#0b6e99', size: 8 },
      error_x: { type: 'data', symmetric: false, array: keep.map((i) => high[i] != null ? Math.max(0, high[i] - mid[i]) : 0),
        arrayminus: keep.map((i) => low[i] != null ? Math.max(0, mid[i] - low[i]) : 0), color: '#52606d' },
      hovertemplate: '%{y}<br>%{x:.4g}<extra></extra>' }],
    bxLayout(`Range Plot: ${lowc}, ${midc}, ${highc}`, { height: Math.max(330, 90 + keep.length * 22), margin: { l: 210, r: 16, t: 34, b: 48 }, xaxis: { title: midc, type: 'log' } }), PLOT);
  },
  bar(box, column) {
    const v = bxColumn(column), labels = bxLabels();
    const keep = (v || []).map((x, i) => i).filter((i) => v[i] != null);
    if (!keep.length) return bxNothing(column);
    Plotly.newPlot(box, [{ type: 'bar', x: keep.map((i) => labels[i]), y: keep.map((i) => v[i]), marker: { color: '#0b6e99' } }],
      bxLayout(column, { margin: { l: 60, r: 16, t: 34, b: 130 }, height: 400, xaxis: { tickangle: -45 }, yaxis: { title: column } }), PLOT);
  },
  pie(box, column, title) {
    const t = bxTable(), i = t.header.indexOf(column), counts = new Map();
    t.rows.forEach((r) => { if (r[i] != null && r[i] !== '') counts.set(String(r[i]), (counts.get(String(r[i])) || 0) + 1); });
    if (!counts.size) return bxNothing(title);
    Plotly.newPlot(box, [{ type: 'pie', labels: [...counts.keys()], values: [...counts.values()], textinfo: 'label+value' }], bxLayout(title), PLOT);
  },
  modelpie(box) {
    // the best models of the endpoints that are in the categories: the benchmark dose analysis the categories were made from
    const bmd = bx.d.tables.find((t) => t.group === 'Benchmark Dose Analyses');
    if (!bmd) return bxNothing('BMDS Model Counts (unique)');
    const i = bmd.header.indexOf('Best Model'), counts = new Map();
    bmd.rows.forEach((r) => { if (r[i]) counts.set(String(r[i]), (counts.get(String(r[i])) || 0) + 1); });
    if (!counts.size) return bxNothing('BMDS Model Counts (unique)');
    Plotly.newPlot(box, [{ type: 'pie', labels: [...counts.keys()], values: [...counts.values()], textinfo: 'label+value' }], bxLayout('BMDS Model Counts (unique)'), PLOT);
  },
  violin(box, column) {
    const v = (bxColumn(column) || []).filter((x) => x != null);
    if (!v.length) return bxNothing(`${column} Violin Plot`);
    Plotly.newPlot(box, [{ type: 'violin', y: v, points: 'all', box: { visible: true }, meanline: { visible: true }, line: { color: '#0b6e99' }, name: column }],
      bxLayout(`${column} Violin Plot`, { yaxis: { title: column } }), PLOT);
  },
  violinlist(box, column) {
    const t = bxTable(), i = t.header.indexOf(column);
    const traces = t.rows.map((r) => ({ type: 'violin', name: String(r[0]), points: 'all', box: { visible: true },
      y: String(r[i] == null ? '' : r[i]).split(/[;,]/).map(Number).filter((x) => Number.isFinite(x)) })).filter((tr) => tr.y.length);
    if (!traces.length) return bxNothing('Violin Plot Per Category');
    Plotly.newPlot(box, traces, bxLayout(`Violin Plot Per Category: ${column}`, { height: 400, margin: { l: 60, r: 16, t: 34, b: 110 }, xaxis: { tickangle: -45 }, yaxis: { title: 'BMD' } }), PLOT);
  },
  bubble(box, xc, pc, sizec) {
    const x = bxColumn(xc), p = bxColumn(pc), size = bxColumn(sizec), labels = bxLabels();
    const keep = (x || []).map((v, i) => i).filter((i) => x[i] != null && x[i] > 0 && p[i] != null && p[i] > 0);
    if (!keep.length) return bxNothing('Bubble Chart');
    Plotly.newPlot(box, [{ type: 'scatter', mode: 'markers', x: keep.map((i) => x[i]), y: keep.map((i) => -Math.log10(p[i])), text: keep.map((i) => labels[i]),
      marker: { size: keep.map((i) => 8 + 0.3 * (size[i] || 0)), color: '#0b6e99', opacity: 0.6 }, hovertemplate: '%{text}<br>%{x:.4g}, %{y:.3g}<extra></extra>' }],
    bxLayout(`Bubble Chart: ${xc} Vs. Negative Log of ${pc}`, { xaxis: { title: xc, type: 'log' }, yaxis: { title: `Negative Log of ${pc}` } }), PLOT);
  },
  pca(box, p, q) {
    const pca = bx.d.pca;
    if (!pca || pca.components.length <= Math.max(p, q)) return `PC${p + 1} Vs. PC${q + 1}: this run has too few endpoints or animals for that component.`;
    const doses = bx.d.doses, levels = [...new Set(doses)].sort((x, y) => x - y);
    const shades = ['#9aa5b1', '#7fb8d1', '#2f8fb5', '#0b4f6c', '#062c3d', '#000'];
    Plotly.newPlot(box, levels.map((dose, n) => ({ type: 'scatter', mode: 'markers', name: `${fmt(dose)}`,
      x: pca.components[p].filter((_, i) => doses[i] === dose), y: pca.components[q].filter((_, i) => doses[i] === dose),
      text: pca.samples.filter((_, i) => doses[i] === dose), hovertemplate: '%{text}<extra></extra>', marker: { size: 9, color: shades[Math.min(n, shades.length - 1)] } })),
    bxLayout(`PC${p + 1} Vs. PC${q + 1}`, { showlegend: true, legend: { title: { text: 'Dosage' }, font: { size: 10 } },
      xaxis: { title: `PC${p + 1} (${(pca.explained[p] * 100).toFixed(0)}%)` }, yaxis: { title: `PC${q + 1} (${(pca.explained[q] * 100).toFixed(0)}%)` } }), PLOT);
  },
  density(box) {
    // one line for each animal: how its endpoints are spread, as log 2 of the response, which is what BMDExpress draws
    const t = bxTable(), traces = [];
    for (let c = 1; c < t.header.length; c += 1) {
      const v = t.rows.map((r) => bxNumber(r[c])).filter((x) => x != null && x > 0).map(Math.log2);
      if (v.length < 3) continue;
      const lo = Math.min(...v), hi = Math.max(...v), width = Math.max((hi - lo) / 6, 1e-6), xs = [], ys = [];
      for (let k = 0; k <= 60; k += 1) { const at = lo - width + (hi - lo + 2 * width) * k / 60; xs.push(at);
        ys.push(v.reduce((s, x) => s + Math.exp(-0.5 * ((at - x) / width) ** 2), 0) / (v.length * width * Math.sqrt(2 * Math.PI))); }
      traces.push({ type: 'scatter', mode: 'lines', x: xs, y: ys, name: t.header[c], line: { width: 1 }, hovertemplate: `${t.header[c]}<extra></extra>` });
    }
    if (!traces.length) return bxNothing('Density Chart');
    box.classList.add('wide');
    Plotly.newPlot(box, traces, bxLayout('Density Chart', { xaxis: { title: 'Log 2 Response' }, yaxis: { title: 'Density' } }), PLOT);
    return 0;
  },
  curves(box) {
    const t = bxTable(), bmd = bx.d.tables.find((x) => x.group === 'Benchmark Dose Analyses');
    if (bx.row == null) return 'A click on a row of the table below draws its dose-response: the animals, the curve BMDExpress fitted, and the BMDL, BMD and BMDU.';
    const probes = t.group === 'Functional Classifications'
      ? String(t.rows[bx.row][t.header.indexOf('Probe IDs')] || '').split(/[;,]/).map((s) => s.trim()).filter(Boolean) : [String(t.rows[bx.row][0])];
    const traces = [], shapes = [], notes = [], doses = bx.d.doses;
    const of = (name) => bmd ? bmd.header.indexOf(name) : -1;
    probes.forEach((probe, n) => {
      const curve = bx.d.curves[probe]; if (!curve) return;
      const color = ['#0b6e99', '#b54708', '#067647', '#6f3fb5'][n % 4];
      traces.push({ type: 'scatter', mode: 'markers', name: `${probe}: animals`, x: doses, y: curve.responses, marker: { color, size: 7, opacity: 0.7 } });
      if (curve.x && curve.x.length) traces.push({ type: 'scatter', mode: 'lines', name: `${probe}: ${curve.model}`, x: curve.x, y: curve.y, line: { color, width: 2 } });
      const row = bmd && bmd.rows.find((r) => String(r[0]) === probe);
      if (row && probes.length === 1) [['Best BMDL', '#b54708'], ['Best BMD', '#067647'], ['Best BMDU', '#b54708']].forEach(([name, c]) => {
        const v = bxNumber(row[of(name)]); if (v == null) return;
        shapes.push({ type: 'line', x0: v, x1: v, yref: 'paper', y0: 0, y1: 1, line: { color: c, width: 1.5, dash: name === 'Best BMD' ? 'solid' : 'dot' } });
        notes.push({ x: v, yref: 'paper', y: 1, yanchor: 'bottom', text: name.replace('Best ', ''), showarrow: false, font: { size: 10, color: c } });
      });
    });
    if (!traces.length) return 'This row has no endpoint with a fitted curve.';
    box.classList.add('wide');
    Plotly.newPlot(box, traces, bxLayout(t.group === 'Functional Classifications' ? `Curve Overlay: ${t.rows[bx.row][0]}` : `${probes[0]}: ${(bx.d.curves[probes[0]] || {}).model || ''}`,
      { showlegend: true, legend: { orientation: 'h', y: -0.25, font: { size: 10 } }, height: 400, shapes, annotations: notes,
        xaxis: { title: `Dose (${bx.d.about.DOSE_UNIT || ''})` }, yaxis: { title: 'Response' } }), PLOT);
    return 0;
  },
};
