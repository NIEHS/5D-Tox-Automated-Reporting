/* The visualizations of BMD Express UI Layout: the charts BMDExpress's viewer offers for each
 * kind of analysis, by the names and in the order of its "Select Chart View" menu (the menu is
 * "Default" and then the chart names in the order its DataVisualizationView classes declare
 * them, which was checked against the program itself for a benchmark dose analysis).
 *
 * They are drawn from the engine's own columns, in the program's look: its red series, a bold
 * title, a plain white plot in a black frame. They are not images made by BMDExpress.
 */
'use strict';

const RED = '#ff5555';
const SEVERAL = 'A Venn diagram compares two or more analyses. A project here holds one of each kind, so there is nothing to compare.';
const ARRAY = 'This chart is drawn from the annotation of a gene expression array. These are clinical measurements, loaded on the "generic" platform, so it does not apply.';

/* [name in the menu, the charts of that entry]; a chart is [kind, ...what it is drawn from] */
const CHART_VIEWS = {
  'Expression Data': [
    ['Default', [['pca', 0, 1], ['pca', 0, 2], ['pca', 0, 3], ['pca', 1, 2], ['pca', 1, 3], ['pca', 2, 3]]],
    ['Density Chart', [['density']]],
    ['Tissue Contamination Chart', [['none', 'Tissue Contamination Chart', ARRAY]]],
    ['QC Bar', [['none', 'QC Bar', ARRAY]]],
  ],
  'Williams Trend Test': [
    ['Default', [['scatter', 'Max Fold Change', 'Adjusted P-Value', { neglog: true }], ['scatter', 'Max Fold Change', 'Unadjusted P-Value', { neglog: true }]]],
    ['Unadjusted P-Value Histogram', [['hist', 'Unadjusted P-Value']]],
    ['Adjusted P-Value Histogram', [['hist', 'Adjusted P-Value']]],
    ['Max Fold Change Histogram', [['hist', 'Max Fold Change']]],
    ['Max Fold Change (Unsigned) Histogram', [['hist', 'Max Fold Change Unsigned']]],
    ['Venn Diagaram', [['none', 'Venn Diagaram', SEVERAL]]],
  ],
  'Benchmark Dose Analyses': [
    ['Default', [['pie', 'Best Model', 'BMDS Model Counts'], ['scatter', 'Best BMD', 'Best BMDL', {}], ['hist', 'Best BMD']]],
    ['Accumulation Charts', [['accumulation', 'Best BMDL'], ['accumulation', 'Best BMD'], ['accumulation', 'Best BMDU']]],
    ['BMDL Histogram', [['hist', 'Best BMDL']]],
    ['BMDU Histogram', [['hist', 'Best BMDU']]],
    ['Fit P-Value Histogram', [['hist', 'Best fitPValue']]],
    ['Log Likelihood Histogram', [['hist', 'Best fitLogLikelihood']]],
    ['Range Plot', [['range', 'Best BMDL', 'Best BMD', 'Best BMDU']]],
    ['Violin Plot', [['violin', 'Best BMD']]],
    ['Venn Diagaram', [['none', 'Venn Diagaram', SEVERAL]]],
  ],
  'Functional Classifications': [
    ['Default', [['accumulation', 'BMD Median'], ['scatter', 'BMD Median', 'BMDL Median', {}]]],
    ['Curve Overlay', [['none', 'Curve Overlay', 'A click on a category in the table opens the curves of its probes, one over the other.']]],
    ['Range Plot', [['range', 'BMDL Median', 'BMD Median', 'BMDU Median']]],
    ['Bubble Chart', [['bubble', 'BMD Median', "Fisher's Exact Two Tail", 'Percentage']]],
    ['Accumulation Charts', ['BMD Median', 'BMD Mean', 'BMDL Median', 'BMDL Mean', 'BMDU Median', 'BMDU Mean'].map((c) => ['accumulation', c])],
    ['BMD and BMDL Bar Charts', ['BMD Median', 'BMDL Median', 'BMDU Median', 'BMD Mean', 'BMDL Mean', 'BMDU Mean'].map((c) => ['bar', c])],
    ['Best Models Pie Chart', [['modelpie']]],
    ['Mean Histograms', ['BMD Mean', 'BMDL Mean', 'BMDU Mean', 'BMD at 5th Percentile of Total Genes', 'BMD at 10th Percentile of Total Genes'].map((c) => ['hist', c])],
    ['Median Histograms', ['BMD Median', 'BMDL Median', 'BMDU Median'].map((c) => ['hist', c])],
    ['BMD vs BMDL Scatter Plots', [['scatter', 'BMD Median', 'BMDL Median', {}], ['scatter', 'BMD Mean', 'BMDL Mean', {}],
      ['scatter', 'BMDU Mean', 'BMD Mean', {}], ['scatter', 'BMDU Mean', 'BMDL Mean', {}]]],
    ['Violin Plot Per Category', [['violinlist', 'BMD List']]],
    ['Global Violin Plot', [['violin', 'BMD Median']]],
    ['Venn Diagaram', [['none', 'Venn Diagaram', SEVERAL]]],
  ],
};

const num = (v) => (typeof v === 'number' && Number.isFinite(v)) ? v : null;
const frame = (title, more = {}) => ({
  font: { family: '"Segoe UI", "Noto Sans", sans-serif', size: 11, color: '#111' }, paper_bgcolor: '#fff', plot_bgcolor: '#fff',
  title: { text: `<b>${title}</b>`, font: { size: 19 }, y: 0.96 }, margin: { l: 62, r: 18, t: 46, b: 46 }, showlegend: false,
  ...more,
  xaxis: { showline: true, linecolor: '#222', mirror: true, showgrid: false, zeroline: false, ticks: 'outside', ...(more.xaxis || {}) },
  yaxis: { showline: true, linecolor: '#222', mirror: true, showgrid: false, zeroline: false, ticks: 'outside', ...(more.yaxis || {}) },
});
const CONFIG = { displayModeBar: false, responsive: true };

/* Each drawer is given the plot's box and a context {table, rows, d}; it returns the axes that can
 * be made logarithmic (for the chart's "Log X Axis" and "Log Y Axis"), or words where there is nothing to draw. */
const DRAW = {
  none: (box, c, title, why) => ({ title, nothing: why }),
  hist(box, c, column) {
    const v = c.column(column).filter((x) => x != null);
    if (!v.length) return { title: `${column} Histogram`, nothing: 'No row has a number in this column.' };
    Plotly.newPlot(box, [{ type: 'histogram', x: v, marker: { color: RED }, nbinsx: 20 }],
      frame(`${column} Histogram`, { bargap: 0.25, xaxis: { title: column }, yaxis: { title: 'Count' } }), CONFIG);
    return {};
  },
  scatter(box, c, xc, yc, how) {
    const x = c.column(xc), y = c.column(yc), labels = c.labels();
    const keep = x.map((v, i) => i).filter((i) => x[i] != null && y[i] != null && (!how.neglog || y[i] > 0));
    const title = how.neglog ? `${xc} Vs. Negative Log of ${yc}` : `${xc} Vs. ${yc}`;
    if (!keep.length) return { title, nothing: 'No row has a number in both columns.' };
    Plotly.newPlot(box, [{ type: 'scatter', mode: 'markers', x: keep.map((i) => x[i]), y: keep.map((i) => how.neglog ? -Math.log10(y[i]) : y[i]),
      text: keep.map((i) => labels[i]), hovertemplate: '%{text}<br>%{x:.5g}, %{y:.5g}<extra></extra>', marker: { color: RED, symbol: 'square', size: 7 } }],
    frame(title, { xaxis: { title: xc }, yaxis: { title: how.neglog ? `Negative Log of ${yc}` : yc } }), CONFIG);
    return { logx: false, logy: false };
  },
  accumulation(box, c, column) {
    const v = c.column(column).filter((x) => x != null && x > 0).sort((p, q) => p - q);
    if (!v.length) return { title: `${column} Accumulation Plot`, nothing: 'No row has a number in this column.' };
    Plotly.newPlot(box, [{ type: 'scatter', mode: 'lines+markers', x: v, y: v.map((_, i) => i + 1), line: { color: RED, width: 2.5 },
      marker: { color: '#fff', size: 7, symbol: 'square', line: { color: RED, width: 2 } } }],
    frame(`${column} Accumulation Plot`, { xaxis: { title: column, type: 'log' }, yaxis: { title: 'Accumulation' } }), CONFIG);
    return { logx: true, logy: false };
  },
  range(box, c, lowc, midc, highc) {
    const low = c.column(lowc), mid = c.column(midc), high = c.column(highc), labels = c.labels();
    const keep = mid.map((v, i) => i).filter((i) => mid[i] != null && mid[i] > 0).sort((p, q) => mid[q] - mid[p]);
    if (!keep.length) return { title: 'Range Plot', nothing: 'No row has a number to draw.' };
    Plotly.newPlot(box, [{ type: 'scatter', mode: 'markers', y: keep.map((i) => labels[i]), x: keep.map((i) => mid[i]), marker: { color: RED, size: 8, symbol: 'square' },
      error_x: { type: 'data', symmetric: false, array: keep.map((i) => high[i] != null ? Math.max(0, high[i] - mid[i]) : 0),
        arrayminus: keep.map((i) => low[i] != null ? Math.max(0, mid[i] - low[i]) : 0), color: '#222' },
      hovertemplate: '%{y}<br>%{x:.5g}<extra></extra>' }],
    frame('Range Plot', { margin: { l: 170, r: 18, t: 46, b: 46 }, xaxis: { title: `${lowc}, ${midc}, ${highc}`, type: 'log' } }), CONFIG);
    return { logx: true, big: true };
  },
  bar(box, c, column) {
    const v = c.column(column), labels = c.labels();
    const keep = v.map((x, i) => i).filter((i) => v[i] != null);
    if (!keep.length) return { title: column, nothing: 'No row has a number in this column.' };
    Plotly.newPlot(box, [{ type: 'bar', x: keep.map((i) => labels[i]), y: keep.map((i) => v[i]), marker: { color: RED } }],
      frame(column, { margin: { l: 62, r: 18, t: 46, b: 120 }, xaxis: { tickangle: -60 }, yaxis: { title: column } }), CONFIG);
    return { logy: false };
  },
  pie(box, c, column, title) {
    const i = c.table.header.indexOf(column), counts = new Map();
    c.rows.forEach((r) => { if (r[i] != null && r[i] !== '') counts.set(String(r[i]), (counts.get(String(r[i])) || 0) + 1); });
    if (!counts.size) return { title, nothing: 'No row names a model.' };
    Plotly.newPlot(box, [{ type: 'pie', labels: [...counts.keys()], values: [...counts.values()], textinfo: 'label+value',
      marker: { colors: [RED, '#5555ff', '#55aa55', '#ffaa33', '#aa55aa'] } }], frame(title, { plot_bgcolor: '#c0c0c0' }), CONFIG);
    return {};
  },
  modelpie(box, c) {
    const bmd = c.d.tables.find((t) => t.group === 'Benchmark Dose Analyses');
    const i = bmd ? bmd.header.indexOf('Best Model') : -1, counts = new Map();
    if (bmd) bmd.rows.forEach((r) => { if (r[i]) counts.set(String(r[i]), (counts.get(String(r[i])) || 0) + 1); });
    if (!counts.size) return { title: 'BMDS Model Counts (unique)', nothing: 'No model to count.' };
    Plotly.newPlot(box, [{ type: 'pie', labels: [...counts.keys()], values: [...counts.values()], textinfo: 'label+value', marker: { colors: [RED, '#5555ff', '#55aa55'] } }],
      frame('BMDS Model Counts (unique)'), CONFIG);
    return {};
  },
  violin(box, c, column) {
    const v = c.column(column).filter((x) => x != null);
    if (!v.length) return { title: 'Violin Plot', nothing: 'No row has a number in this column.' };
    Plotly.newPlot(box, [{ type: 'violin', y: v, points: 'all', box: { visible: true }, meanline: { visible: true }, line: { color: RED }, fillcolor: 'rgba(255,85,85,.35)', name: column }],
      frame(`${column} Violin Plot`, { yaxis: { title: column } }), CONFIG);
    return { logy: false };
  },
  violinlist(box, c, column) {
    const i = c.table.header.indexOf(column);
    const traces = c.rows.map((r) => ({ type: 'violin', name: String(r[0]), points: 'all', box: { visible: true }, line: { color: RED }, fillcolor: 'rgba(255,85,85,.35)',
      y: String(r[i] == null ? '' : r[i]).split(/[;,]/).map(Number).filter((x) => Number.isFinite(x)) })).filter((t) => t.y.length);
    if (!traces.length) return { title: 'Violin Plot Per Category', nothing: 'No category lists a benchmark dose.' };
    Plotly.newPlot(box, traces, frame('Violin Plot Per Category', { margin: { l: 62, r: 18, t: 46, b: 110 }, xaxis: { tickangle: -60 }, yaxis: { title: 'BMD' } }), CONFIG);
    return { logy: false, big: true };
  },
  bubble(box, c, xc, pc, sizec) {
    const x = c.column(xc), p = c.column(pc), size = c.column(sizec), labels = c.labels();
    const keep = x.map((v, i) => i).filter((i) => x[i] != null && x[i] > 0 && p[i] != null && p[i] > 0);
    const title = `${xc} Vs. Negative Log of ${pc}`;
    if (!keep.length) return { title, nothing: 'No category has both numbers.' };
    Plotly.newPlot(box, [{ type: 'scatter', mode: 'markers', x: keep.map((i) => x[i]), y: keep.map((i) => -Math.log10(p[i])), text: keep.map((i) => labels[i]),
      marker: { size: keep.map((i) => 8 + 0.3 * (size[i] || 0)), color: RED, opacity: 0.6, line: { color: '#a33', width: 1 } }, hovertemplate: '%{text}<br>%{x:.5g}, %{y:.4g}<extra></extra>' }],
    frame(title, { xaxis: { title: xc }, yaxis: { title: `Negative Log of ${pc}` } }), CONFIG);
    return { logx: false, logy: false };
  },
  pca(box, c, p, q) {
    const pca = c.d.pca, title = `PC${p + 1} Vs. PC${q + 1}`;
    if (!pca || pca.components.length <= Math.max(p, q)) return { title, nothing: 'This project has too few endpoints or animals for that component.' };
    const doses = c.d.doses, levels = [...new Set(doses)].sort((x, y) => x - y);
    const shades = [RED, '#5555ff', '#55aa55', '#ffaa33', '#aa55aa', '#222'];
    Plotly.newPlot(box, levels.map((dose, n) => ({ type: 'scatter', mode: 'markers', name: String(dose),
      x: pca.components[p].filter((_, i) => doses[i] === dose), y: pca.components[q].filter((_, i) => doses[i] === dose),
      text: pca.samples.filter((_, i) => doses[i] === dose), hovertemplate: '%{text}<extra></extra>', marker: { size: 8, symbol: 'square', color: shades[n % shades.length] } })),
    frame(title, { showlegend: true, legend: { title: { text: 'Dosage' }, font: { size: 10 } }, xaxis: { title: `PC${p + 1}` }, yaxis: { title: `PC${q + 1}` } }), CONFIG);
    return {};
  },
  density(box, c) {
    const t = c.table, traces = [];
    for (let col = 1; col < t.header.length; col += 1) {
      const v = c.rows.map((r) => num(r[col])).filter((x) => x != null && x > 0).map(Math.log2);
      if (v.length < 3) continue;
      const lo = Math.min(...v), hi = Math.max(...v), width = Math.max((hi - lo) / 6, 1e-6), xs = [], ys = [];
      for (let k = 0; k <= 60; k += 1) { const at = lo - width + (hi - lo + 2 * width) * k / 60; xs.push(at);
        ys.push(v.reduce((s, x) => s + Math.exp(-0.5 * ((at - x) / width) ** 2), 0) / (v.length * width * Math.sqrt(2 * Math.PI))); }
      traces.push({ type: 'scatter', mode: 'lines', x: xs, y: ys, name: t.header[col], line: { width: 1 }, hovertemplate: `${t.header[col]}<extra></extra>` });
    }
    if (!traces.length) return { title: 'Density Chart', nothing: 'There is nothing to draw.' };
    Plotly.newPlot(box, traces, frame('Density Chart', { xaxis: { title: 'Log 2 Response' }, yaxis: { title: 'Density' } }), CONFIG);
    return { big: true };
  },
};
