/* The rows a person has chosen in the list: up to six, each with a look of its own.
 *
 * A chosen row is one endpoint of one chemical's run. It is drawn on the chart of the list in
 * its own color and shape, over the other points; it has a tab that opens its run in depth; and
 * it stays chosen when the list is narrowed to something else, so rows of different endpoints
 * or chemicals can be set side by side. Loaded before app.js, which owns `state`.
 */
'use strict';

const MOST_PICKED = 6;
// Six looks told apart by shape as well as color, and none of them a color the outcomes use.
const PICK_LOOKS = [
  { color: '#d55e00', symbol: 'circle', path: '<circle cx="8" cy="8" r="6"/>' },
  { color: '#6f3fb5', symbol: 'square', path: '<rect x="2.5" y="2.5" width="11" height="11"/>' },
  { color: '#e69f00', symbol: 'diamond', path: '<path d="M8 1 15 8 8 15 1 8z"/>' },
  { color: '#111827', symbol: 'triangle-up', path: '<path d="M8 1.5 15 14.5H1z"/>' },
  { color: '#c2317f', symbol: 'triangle-down', path: '<path d="M8 14.5 15 1.5H1z"/>' },
  { color: '#8c510a', symbol: 'star', path: '<path d="M8 .8l2.2 4.6 5 .7-3.6 3.5.9 5L8 12.2 3.5 14.6l.9-5L.8 6.1l5-.7z"/>' },
];
const pickSwatch = (slot, size = 14) => el('span', { class: 'swatch', 'aria-hidden': 'true',
  html: `<svg width="${size}" height="${size}" viewBox="0 0 16 16" fill="${PICK_LOOKS[slot].color}" stroke="#1f2933" stroke-width="0.8">${PICK_LOOKS[slot].path}</svg>` });

const pickKey = (e) => `${e.EXP_ID}|${e.TIME_POINT}|${e.KIND_OF_DATA}|${e.ENDPOINT}`;
const pickSays = (e) => `${e.COMPOUND_NAME}: ${e.ENDPOINT}, ${kindSays(e.KIND).toLowerCase()}, ${timeSays(e.TIME_POINT)}`;
const pickOf = (e) => state.picked.find((p) => p.key === pickKey(e));

/* The chosen rows, as rows of the list, in the order they were chosen. */
function pickedRows() {
  if (!state.byKey) state.byKey = new Map(state.endpoints.map((e) => [pickKey(e), e]));
  state.picked = state.picked.filter((p) => state.byKey.has(p.key));       // a row the data no longer has
  return state.picked.map((p) => ({ ...p, row: state.byKey.get(p.key) }));
}

/* Choose a row, or let it go. False where six are chosen already. */
function togglePick(e) {
  const at = state.picked.findIndex((p) => p.key === pickKey(e));
  if (at >= 0) { state.picked.splice(at, 1); return true; }
  if (state.picked.length >= MOST_PICKED) return false;
  const used = new Set(state.picked.map((p) => p.slot));
  state.picked.push({ key: pickKey(e), slot: PICK_LOOKS.findIndex((_, i) => !used.has(i)) });
  return true;
}

/* The tabs: the chosen rows together (the list), and one for each chosen row (its run in depth). */
function pickTabs(activeKey) {
  const rows = pickedRows();
  const strip = el('div', { class: 'tabs pick-tabs', role: 'tablist' });
  if (!rows.length) return strip;
  strip.append(el('a', { class: `tab${activeKey ? '' : ' on'}`, role: 'tab', href: '#list' },
    `The ${rows.length === 1 ? 'row' : `${rows.length} rows`} chosen, together`));
  for (const { key, slot, row } of rows) {
    strip.append(el('a', { class: `tab${activeKey === key ? ' on' : ''}`, role: 'tab', title: pickSays(row),
      href: `#run/${row.EXP_ID}/${row.TIME_POINT}/${row.KIND_OF_DATA}/${encodeURIComponent(row.ENDPOINT)}` },
    pickSwatch(slot), ` ${row.COMPOUND_NAME} \u00b7 ${row.ENDPOINT} \u00b7 ${timeSays(row.TIME_POINT)}`,
    el('button', { title: `Let ${pickSays(row)} go`, 'aria-label': `Let ${pickSays(row)} go`,
      onclick: (ev) => { ev.preventDefault(); ev.stopPropagation(); togglePick(row); remember();
        if (activeKey === key) location.hash = '#list'; else if (state.view === 'list') drawRows(); else strip.replaceWith(pickTabs(activeKey)); } }, '\u00d7')));
  }
  return strip;
}

/* The chosen rows as traces of the chart: each at the middle of its dose, joined, in its own look. */
function pickedTraces(placeOf, yOf, fits) {
  const traces = [], missing = [];
  for (const { slot, row } of pickedRows()) {
    if (!row.MEANS || !fits(row)) { missing.push(row); continue; }
    const x = [], y = [], text = [];
    row.DOSES.forEach((dose, i) => {
      const at = placeOf(row, i), py = yOf(row, i); if (at == null || py == null) return;
      x.push(at); y.push(py);
      text.push(`<b>${row.COMPOUND_NAME}</b>: ${row.ENDPOINT}<br>${kindSays(row.KIND)}, ${timeSays(row.TIME_POINT)}<br>`
        + `${i === 0 ? 'control group' : `${fmt(dose)} ${row.DOSE_UNIT}`}: mean ${fmt(row.MEANS[i], 4)} (${row.N[i]} rats)`
        + (i && row.MEANS[0] ? `<br>${fmt(row.MEANS[i] / row.MEANS[0], 3)} times the control` : '')
        + (row.BMD != null ? `<br>BMD ${fmt(row.BMD)} ${row.DOSE_UNIT}` : '') + (row.LOEL != null ? `<br>LOEL ${fmt(row.LOEL)} ${row.DOSE_UNIT}` : ''));
    });
    const look = PICK_LOOKS[slot];
    traces.push({ type: 'scatter', mode: 'lines+markers', name: pickSays(row), x, y, text, hovertemplate: '%{text}<extra></extra>',
      line: { color: look.color, width: 2.2 }, marker: { color: look.color, symbol: look.symbol, size: 13, line: { color: '#1f2933', width: 1 } },
      legendgroup: 'picked', legendgrouptitle: { text: 'Chosen rows' } });
  }
  return { traces, missing };
}
