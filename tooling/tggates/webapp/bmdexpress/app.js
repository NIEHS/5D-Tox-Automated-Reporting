/* BMD Express UI Layout: a facsimile of the BMDExpress 3 desktop program.
 *
 * The window is laid out as the program lays out its own (mainstage.fxml, and captures of the
 * program run on one of these projects): a menu bar; the project's name and the analysis chosen;
 * on the left the kind of analysis, the analyses of that kind with a box to check, and under
 * them the analysis information; in the middle the tool bar, the charts and the data table; on
 * the right the filters. A probe's name in the table opens its curve in a window of its own.
 *
 * What works is what looks at a project. What makes or changes one (the Tools menu, saving,
 * importing, marking data, making a chart of one's own) is there, as in the program, and is
 * grayed: nothing can be run or changed from this page.
 */
'use strict';

const $ = (sel, root = document) => root.querySelector(sel);
const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') e.className = v; else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, ''); else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const kid of kids.flat(Infinity)) if (kid != null && kid !== false) e.append(kid.nodeType ? kid : document.createTextNode(kid));
  return e;
};
const get = async (path) => { const r = await fetch(path); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); };

const TYPES = ['Expression Data', 'One-way ANOVA', 'Williams Trend Test', 'Curve Fit Prefilter Data', 'Oriogen', 'Benchmark Dose Analyses', 'Functional Classifications'];
const GROUP_OF = { 'Curve Fit Prefilter Data': 'Curve Fit Prefilter' };          // the engine's own name for that group
const LAST = 'tggates.bmdexpress.experiments';
const PROJECT = 'Open TG-GATEs: clinical pathology, organ weights and gene expression';
const PAGE = 100;      // rows of the data table shown at a time: an array's analysis has thousands
/* Everything is ONE project here, and its experiments are opened a few at a time: a departure
 * from the program, where a project is opened whole. An experiment is one run (one .bm2 of the
 * benchmark dose work). `docs` are the experiments open, `at` the one whose analysis is checked;
 * `s.d` is that experiment. */
const s = { projects: [], docs: [], at: 0, get d() { return this.docs[this.at] || null; }, key: null, type: 'Expression Data', table: null, view: 'Default',
  hide: { filter: false, table: false, charts: false }, apply: false, filters: [], hidden: new Set(), sort: null, page: 0 };

const kindSays = (k) => k && k.endsWith('Single') ? 'single dose' : 'repeat dose';
const timeSays = (t) => String(t).replace(/^(\d+)(day|hr)$/, '$1 $2');
const projectSays = (p) => `${p.COMPOUND_NAME}  \u2014  ${kindSays(p.KIND)}, ${timeSays(p.TIME_POINT)}, ${p.DATA.replace('_', ' ')}${p.ORGAN ? `, ${p.ORGAN.toLowerCase()}` : ''}  (experiment ${p.EXP_ID})`;
const cell = (v) => v == null ? '' : typeof v === 'number' ? (Number.isInteger(v) ? String(v) : String(Number(v.toPrecision(7)))) : String(v);

/* ---------- the menu bar ---------- */

function menus() {
  const item = (says, act) => el('button', { disabled: !act, title: act ? '' : 'Not on this page: nothing can be run or changed from here', onclick: () => { closeMenus(); if (act) act(); } }, says);
  const menu = (name, ...items) => el('div', { class: 'menu' }, el('button', { onclick: (ev) => { const m = ev.target.parentNode, was = m.classList.contains('open'); closeMenus(); m.classList.toggle('open', !was); ev.stopPropagation(); } }, name),
    el('div', { class: 'items' }, items));
  $('#menubar').replaceChildren(
    menu('File', item('Open Experiments', experimentsDialog), item('Close Experiment', () => { if (s.d) setOpen(s.docs.filter((d) => d !== s.d).map((d) => d.key)); }),
      item('Close All Experiments', () => setOpen([])), item('Open Project'), item('Add Project'), el('div', { class: 'sub' }, 'Import'), item('   Expression Data'), item('   JSON File'), item('   BMD File'),
      item('Save Project'), item('Save Project As'), item('Export as JSON'), item('Close Project'), item('Update Annotations'), item('Exit', () => { location.href = '../'; })),
    menu('Tools', el('div', { class: 'sub' }, 'Prefilter'), item('   Curve Fit Prefilter'), item('   Williams Trend Test'), item('   One Way ANOVA'), item('   Oriogen'),
      el('div', { class: 'sub' }, 'Benchmark Dose Analysis'), item('   ToxicR Model Averaging'), item('   Sciome GCurveP'), item('   EPA BMDS Models'),
      el('div', { class: 'sub' }, 'Category Analysis'), item('   Defined Category Analysis'), item('   Gene Ontology Analysis'), item('   Signaling Pathway Analysis')),
    menu('Help', item('About', aboutDialog)));
}
const closeMenus = () => document.querySelectorAll('.menu.open').forEach((m) => m.classList.remove('open'));
document.addEventListener('click', closeMenus);

/* ---------- windows of their own ---------- */

function dialog(title, inside, foot = [], cls = '') {
  const close = () => shade.remove();
  const shade = el('div', { class: 'shade', onclick: (ev) => { if (ev.target === shade) close(); } },
    el('div', { class: `dialog ${cls}`, role: 'dialog', 'aria-label': title },
      el('div', { class: 'title' }, el('span', {}, title), el('button', { 'aria-label': 'Close', onclick: close }, '\u00d7')),
      el('div', { class: 'inside' }, inside), el('div', { class: 'foot' }, foot.map((f) => f(close)))));
  $('#dialogs').append(shade);
  return close;
}

/* ---------- tabs over a list of experiments: the ways of grouping them ----------
 * A departure from the program, which has one flat list. The first tab is the plain alphabetical
 * list and cannot be removed. Another tab is made by choosing what to group by, in order (chemical,
 * then duration, ...): its list is a tree with a heading for each value. The tabs are kept between
 * visits, and are the same over the open experiments (left) and in File, Open Experiments. */
const hours = (t) => { const m = /^(\d+)(hr|day)$/.exec(t || ''); return m ? Number(m[1]) * (m[2] === 'day' ? 24 : 1) : 1e9; };
const alpha = (x, y) => x.localeCompare(y, undefined, { numeric: true, sensitivity: 'base' });
const inOrder = (order) => (x, y) => order.indexOf(x) - order.indexOf(y);
const ASSAYS = ['Clinical chemistry', 'Hematology', 'Organ weight', 'Gene expression'];
const FIELDS = {
  chemical: { says: 'Chemical', of: (p) => p.COMPOUND_NAME, sort: alpha },
  assay: { says: 'Assay', of: (p) => ASSAYS.find((x) => x.toLowerCase().replace(' ', '_') === p.DATA) || p.DATA, sort: inOrder(ASSAYS) },
  organ: { says: 'Organ', of: (p) => p.ORGAN || 'No single organ (blood, or all organs weighed)', sort: alpha },
  duration: { says: 'Duration', of: (p) => timeSays(p.TIME_POINT), sort: (x, y) => hours(x.replace(' ', '')) - hours(y.replace(' ', '')) },
  dosing: { says: 'Dosing', of: (p) => /Single$/.test(p.KIND) ? 'Single dose' : /Repeat$/.test(p.KIND) ? 'Repeat dose' : 'In culture', sort: inOrder(['Single dose', 'Repeat dose', 'In culture']) },
  species: { says: 'Species', of: (p) => p.KIND.split('.')[0], sort: alpha },
  system: { says: 'Test system', of: (p) => /in_vitro/.test(p.KIND) ? 'In vitro' : 'In vivo', sort: inOrder(['In vivo', 'In vitro']) },
  unit: { says: 'Dose unit', of: (p) => p.DOSE_UNIT || 'Not stated', sort: alpha },
  categories: { says: 'Category analysis', of: (p) => p.CATEGORIES ? 'With a category analysis' : 'Without a category analysis', sort: alpha },
};
const TABS = 'tggates.bmdexpress.tabs';
const tabs = (() => { let kept = null; try { kept = JSON.parse(localStorage.getItem(TABS)); } catch (e) { /* none */ }
  const made = (kept && Array.isArray(kept.made) ? kept.made : []).map((t) => t.filter((f) => FIELDS[f])).filter((t) => t.length);
  return { made, at: kept && kept.at <= made.length ? kept.at || 0 : 0, shut: new Set(), making: false }; })();   // at 0 is the alphabetical tab
const keepTabs = () => { try { localStorage.setItem(TABS, JSON.stringify({ made: tabs.made, at: tabs.at })); } catch (e) { /* not kept */ } };
const tabFields = () => tabs.at ? tabs.made[tabs.at - 1] : [];
const tabSays = (fields) => fields.map((f) => FIELDS[f].says).join(' \u203a ');

/* The tabs, and the form that makes one. `then` redraws whatever list the tabs are over. */
function tabBar(then) {
  const go = (i) => { tabs.at = i; tabs.making = false; keepTabs(); then(); };
  const tab = (i, says, title) => el('span', { class: `tab${i === tabs.at ? ' on' : ''}`, role: 'tab', title, onclick: () => go(i) }, says,
    i ? el('button', { class: 'shut', title: 'Remove this tab', 'aria-label': `Remove the tab ${says}`, onclick: (e) => { e.stopPropagation(); tabs.made.splice(i - 1, 1);
      tabs.at = tabs.at === i ? 0 : tabs.at > i ? tabs.at - 1 : tabs.at; keepTabs(); then(); } }, '\u00d7') : '');
  const bar = el('div', { class: 'tabs', role: 'tablist' }, tab(0, 'Alphabetical', 'Every experiment in one list, by name'),
    ...tabs.made.map((fields, i) => tab(i + 1, tabSays(fields), `Grouped by ${tabSays(fields).toLowerCase()}`)),
    el('button', { class: 'new-tab', title: 'Make a tab that groups the experiments', onclick: () => { tabs.making = !tabs.making; then(); } }, '+'));
  if (!tabs.making) return el('div', { class: 'tab-bar' }, bar);
  const chosen = [];
  const order = el('div', { class: 'tab-order' }), make = el('button', { disabled: true, onclick: () => {
    const same = tabs.made.findIndex((t) => t.join() === chosen.join());
    if (same < 0) tabs.made.push([...chosen]); go(same < 0 ? tabs.made.length : same + 1); } }, 'Make the tab');
  const boxes = Object.entries(FIELDS).map(([f, field]) => { const c = el('input', { type: 'checkbox', onchange: () => {
    if (c.checked) chosen.push(f); else chosen.splice(chosen.indexOf(f), 1);
    order.textContent = chosen.length ? `Grouped by: ${tabSays(chosen)}` : 'Nothing is checked yet.'; make.disabled = !chosen.length; } });
    return el('label', {}, c, ' ', field.says); });
  order.textContent = 'Nothing is checked yet.';
  return el('div', { class: 'tab-bar' }, bar, el('div', { class: 'tab-form' }, el('div', { class: 'hint' }, 'Group by, in the order checked:'),
    el('div', { class: 'tab-fields' }, ...boxes), order, el('div', {}, make, ' ', el('button', { onclick: () => { tabs.making = false; then(); } }, 'Cancel'))));
}

/* The rows of a list under the open tab: plain on the alphabetical tab, otherwise a heading for each
 * value of each thing grouped by, the next inside it. A heading is closed and opened by a click. */
function underTab(items, projectOf, row) {
  const fields = tabFields();
  const level = (mine, depth, path) => {
    if (depth === fields.length) return mine.map((x) => { const r = row(x); r.style.paddingLeft = `${8 + 14 * depth}px`; return r; });
    const field = FIELDS[fields[depth]], by = new Map();
    mine.forEach((x) => { const v = field.of(projectOf(x)); if (!by.has(v)) by.set(v, []); by.get(v).push(x); });
    return [...by.keys()].sort(field.sort).flatMap((v) => { const here = `${tabs.at}|${path}|${v}`, shut = tabs.shut.has(here);
      const head = el('div', { class: `kind-heading depth-${Math.min(depth, 3)}`, style: `padding-left:${4 + 14 * depth}px`, title: `${field.says}: ${v}`, 'aria-expanded': String(!shut),
        onclick: () => { if (shut) tabs.shut.delete(here); else tabs.shut.add(here); head.dispatchEvent(new CustomEvent('redraw', { bubbles: true })); } },
        `${shut ? '\u25b8' : '\u25be'} ${v} (${by.get(v).length})`);
      return shut ? [head] : [head, ...level(by.get(v), depth + 1, `${path}|${v}`)]; });
  };
  return level(items, 0, '');
}

/* File, Open Experiments: which experiments of the project are open. Checking opens, unchecking closes. */
function experimentsDialog() {
  const want = new Set(s.docs.map((d) => d.key));
  const list = el('div', { class: 'open-list', role: 'listbox' }), count = el('span', {}), bar = el('div', { style: 'width:640px' });
  list.addEventListener('redraw', () => fill());
  const find = el('input', { type: 'text', placeholder: 'The first letters of a chemical', style: 'width:300px', oninput: () => fill() });
  const kind = el('select', { onchange: () => fill() }, [['', 'Every kind of data'], ['clinical_chemistry', 'Clinical chemistry'], ['hematology', 'Hematology'], ['organ_weight', 'Organ weight'], ['gene_expression', 'Gene expression']]
    .map(([v, says]) => el('option', { value: v }, says)));
  const listed = () => { const q = find.value.trim().toLowerCase();
    return s.projects.filter((p) => (!q || p.COMPOUND_NAME.toLowerCase().startsWith(q)) && (!kind.value || p.DATA === kind.value)); };
  const fill = () => {
    count.textContent = `${want.size} checked. An experiment opened for the first time takes a few seconds.`;
    bar.replaceChildren(tabBar(() => { fill(); left(); }));
    list.replaceChildren(...underTab(listed(), (p) => p, (p) => { const c = el('input', { type: 'checkbox', onchange: () => { if (c.checked) want.add(keyOf(p)); else want.delete(keyOf(p)); fill(); } });
      c.checked = want.has(keyOf(p)); return el('div', { title: projectSays(p) }, el('label', {}, c, ' ', projectFile(p).replace(/\.bm2$/, ''))); }));
  };
  dialog('Open Experiments', [el('div', { style: 'display:flex;gap:6px;margin-bottom:6px;width:640px' }, find, kind,
    el('button', { onclick: () => { const all = listed(); if (all.length > 60) { count.textContent = `${all.length} are listed: narrow the list to 60 or fewer to check them all at once.`; return; } all.forEach((p) => want.add(keyOf(p))); fill(); } }, 'Check listed'),
    el('button', { onclick: () => { want.clear(); fill(); } }, 'Uncheck all')), bar, list, el('div', { style: 'margin-top:6px;color:#555' }, count)], [
    (done) => el('button', { onclick: () => done() }, 'Cancel'), (done) => el('button', { onclick: () => { done(); setOpen([...want]); } }, 'Open')]);
  fill(); find.focus();
}
const setOpen = (keys) => { location.hash = keys.length ? `#${keys.join(';')}` : ''; };
const keyOf = (p) => p.KEY;
const projectFile = (p) => `${p.NAME}.bm2`;

function aboutDialog() {
  dialog('About', el('div', { style: 'width:520px;line-height:1.5' },
    el('p', {}, el('b', {}, 'BMD Express UI Layout'), ': a facsimile of the BMDExpress 3 desktop program, for looking at the projects of the Open TG-GATEs clinical pathology and organ weight work.'),
    el('p', {}, 'The tables, the analysis information and the fitted curves are BMDExpress\u2019s own, read from each saved project by the engine. The defined category analysis is run by the engine as a project is opened. '
      + 'The charts are drawn by this page from the engine\u2019s columns, under the names of the program\u2019s chart menu; they are not images made by the program.'),
    el('p', {}, 'One departure from the program: everything here is a single project, and its experiments, one for each run, are opened a few at a time (File, Open Experiments). The program opens a project whole.'),
    el('p', {}, 'Menu entries that make or change a project are grayed. BMDExpress is the work of Sciome, the U.S. National Toxicology Program, the U.S. EPA and Health Canada.')),
  [(done) => el('button', { onclick: done }, 'Okay')]);
}

/* ---------- a project ---------- */

/* The experiments named in the address, in order: those not open yet are read (four at a time), those no longer named are closed. */
async function open(keys) {
  const label = $('#project-name');
  const have = new Map(s.docs.map((d) => [d.key, d])), missing = keys.filter((k) => !have.has(k));
  let read = 0;
  const one = async (key) => {
    try { const doc = await get(`api/experiment?key=${encodeURIComponent(key)}`); doc.key = key; have.set(key, doc); }
    catch (e) { /* an experiment that cannot be read is left closed */ }
    read += 1; label.textContent = `${PROJECT}   (opening experiment ${Math.min(read + 1, missing.length)} of ${missing.length}\u2026)`;
  };
  if (missing.length) label.textContent = `${PROJECT}   (opening experiment 1 of ${missing.length}\u2026)`;
  const queue = [...missing];
  await Promise.all(Array.from({ length: 4 }, async () => { while (queue.length) await one(queue.shift()); }));
  const docs = keys.map((k) => have.get(k)).filter(Boolean);
  const checked = s.table != null && s.d ? s.d.key : null;
  s.docs = docs; s.key = keys.join(';');
  s.at = Math.max(0, docs.findIndex((d) => d.key === checked));
  if (!docs.some((d) => d.key === checked)) { s.at = Math.max(0, docs.length - 1); s.table = null; s.filters = []; s.apply = false; s.hidden = new Set(); s.sort = null; s.view = 'Default'; }
  try { localStorage.setItem(LAST, s.key); } catch (e) { /* not kept */ }
  left(); center();
}
function closeProject() { s.docs = []; s.at = 0; s.key = null; s.table = null; try { localStorage.removeItem(LAST); } catch (e) { /* */ } left(); center(); }

/* An analysis by the name of its experiment, so that the analyses of several open projects can be
 * told apart. BMDExpress lists an analysis by the name it was given, and these projects were all
 * made with the same ones ("data", "williams", "bmd"); the experiment is the project's own name. */
const nameOf = (doc, t) => { const experiment = doc.project.replace(/\.bm2$/, '');
  return t.group === 'Expression Data' ? experiment : `${experiment}_${t.group === 'Functional Classifications' ? 'defined_categories' : t.name}`; };

function left() {
  const type = $('#type');
  type.replaceChildren(...TYPES.map((t) => { const o = el('option', { value: t }, t); if (t === s.type) o.selected = true; return o; }));
  type.onchange = () => { s.type = type.value; s.table = null; left(); center(); };
  const group = GROUP_OF[s.type] || s.type;
  const mine = s.docs.flatMap((doc, at) => doc.tables.map((t, i) => [doc, at, t, i]).filter((x) => x[2].group === group));
  // by name, whatever order the experiments were opened in; numbers inside a name count as numbers, so 4 day comes before 15 day
  mine.sort((x, y) => nameOf(x[0], x[2]).localeCompare(nameOf(y[0], y[2]), undefined, { numeric: true, sensitivity: 'base' }));
  $('#group-by').replaceChildren(tabBar(() => left()));
  if (!$('#analyses').dataset.tree) { $('#analyses').dataset.tree = 'yes'; $('#analyses').addEventListener('redraw', () => left()); }
  const projectOf = (doc) => s.projects.find((p) => p.KEY === doc.key) || {};
  $('#analyses').replaceChildren(...underTab(mine, (x) => projectOf(x[0]), ([doc, at, t, i]) => el('div', { title: `${nameOf(doc, t)}  (named "${t.name}" in the project)` },
    el('label', {}, (() => { const c = el('input', { type: 'checkbox', onchange: async () => { if (c.checked) { await readRows(doc, i); if (t.group === 'Functional Classifications') await readRows(doc, doc.tables.findIndex((x) => x.group === 'Benchmark Dose Analyses')); } s.at = c.checked ? at : s.at; s.table = c.checked ? i : null; s.view = 'Default'; s.filters = []; s.apply = false; s.hidden = new Set(); s.sort = null; s.page = 0; left(); center(); } });
      c.checked = at === s.at && i === s.table; return c; })(), nameOf(doc, t)))), ...Array.from({ length: 14 }, () => el('div', {})));
  const t = s.table == null || !s.d ? null : s.d.tables[s.table];
  $('#project-name').textContent = `${PROJECT}   (${s.docs.length} of ${s.projects.length} experiments open)`;
  $('#selection-name').textContent = t ? nameOf(s.d, t) : '';
  $('#info').replaceChildren(...(t ? t.notes : []).map((n) => el('div', { title: n }, n)), ...Array.from({ length: 4 }, () => el('div', {})));
}

/* ---------- the middle: tool bar, charts, table, filters ---------- */

const table = () => s.d.tables[s.table];
/* The rows of an analysis, read the first time it is looked at; until then `rows` is how many there are. */
async function readRows(doc, i) {
  const t = doc.tables[i];
  if (!t || Array.isArray(t.rows)) return;
  t.count = t.rows;
  t.rows = await get(`api/table?key=${encodeURIComponent(doc.key)}&n=${i}`);
}
function rowsNow() {
  const t = table();
  let rows = t.rows;
  if (s.apply) for (const f of s.filters) {
    const i = t.header.indexOf(f.column);
    rows = rows.filter((r) => { const v = r[i];
      if (f.text != null) return !f.text || String(v == null ? '' : v).toLowerCase().includes(f.text.toLowerCase());
      if (typeof v !== 'number' || !Number.isFinite(v)) return f.low === '' && f.high === '';
      return (f.low === '' || v >= Number(f.low)) && (f.high === '' || v <= Number(f.high)); });
  }
  if (s.sort) rows = [...rows].sort((x, y) => { const p = x[s.sort.col], q = y[s.sort.col];
    if (p == null || p === 'NaN') return 1; if (q == null || q === 'NaN') return -1; return (p > q ? 1 : p < q ? -1 : 0) * s.sort.dir; });
  return rows;
}
const context = () => { const t = table(), rows = rowsNow();
  return { d: s.d, table: t, rows, column: (name) => { const i = t.header.indexOf(name); return i < 0 ? [] : rows.map((r) => num(r[i])); },
    labels: () => rows.map((r) => String(t.group === 'Functional Classifications' ? `${r[0]}: ${r[1]}` : r[0])) }; };

function center() {
  const root = $('#center');
  if (!s.d || s.table == null) { root.replaceChildren(el('div', { class: 'splash' }, el('img', { src: 'splash.png', alt: 'BMDExpress 3' }))); return; }
  const t = table(), toggle = (what, says) => el('button', { onclick: () => { s.hide[what] = !s.hide[what]; center(); } }, `${s.hide[what] ? 'Show' : 'Hide'} ${says}`);
  const views = CHART_VIEWS[t.group] || [];
  root.replaceChildren(
    el('div', { class: 'toolbar' }, el('span', { id: 'total' }),
      el('label', {}, (() => { const c = el('input', { type: 'checkbox', onchange: () => { s.apply = c.checked; refresh(); } }); c.checked = s.apply; return c; })(), 'Apply Filter'),
      el('button', { onclick: exportTable }, 'Export'), el('button', { disabled: true }, 'Mark Data'),
      toggle('filter', 'Filter'), toggle('table', 'Table'), toggle('charts', 'Charts'), el('button', { onclick: columnsDialog }, 'Toggle Columns'),
      t.group === 'Benchmark Dose Analyses' ? el('button', { disabled: true }, 'Export Modeled Responses') : null),
    el('div', { class: 'body' },
      el('div', { class: 'data' },
        el('div', { class: 'chartbar' }, el('button', { disabled: true }, 'Create Your Own Chart'), el('span', { class: 'grow' }), el('span', {}, 'Select Chart View'),
          el('select', { 'aria-label': 'Select Chart View', style: 'width:200px', onchange: (ev) => { s.view = ev.target.value; charts(); } },
            views.map(([name]) => { const o = el('option', { value: name }, name); if (name === s.view) o.selected = true; return o; }))),
        s.hide.charts ? null : el('div', { class: 'charts', id: 'charts' }),
        s.hide.table ? null : el('div', { class: 'table', id: 'table' })),
      s.hide.filter ? null : el('div', { class: 'filters', id: 'filters' })));
  filtersPanel(); refresh();
}
function refresh() { s.page = 0; $('#total').textContent = `Total Items: ${rowsNow().length}`; charts(); rows(); }

function charts() {
  const root = $('#charts'); if (!root) return;
  const t = table(), view = (CHART_VIEWS[t.group] || []).find(([name]) => name === s.view), c = context();
  root.replaceChildren();
  if (!view) return;
  for (const spec of view[1]) {
    const plot = el('div', { class: 'plot' }), axes = el('div', { class: 'axes' });
    const box = el('div', { class: 'chart' },
      el('div', { class: 'icons' }, el('button', { title: 'Save the chart as a picture', onclick: () => Plotly.downloadImage(plot, { format: 'png', filename: 'chart', width: 1000, height: 700 }) }, '\u2913'),
        el('button', { title: 'Not on this page', disabled: true }, '\u2699'),
        el('button', { title: 'Larger or smaller', onclick: () => { box.classList.toggle('big'); Plotly.Plots.resize(plot); } }, '\u2922'),
        el('button', { title: 'Close the chart', onclick: () => box.remove() }, '\u2716')), axes, plot);
    root.append(box);
    const made = DRAW[spec[0]](plot, c, ...spec.slice(1));
    if (made.nothing) { plot.replaceWith(el('div', { class: 'none' }, el('b', {}, made.title), el('br'), made.nothing)); continue; }
    if (made.big) { box.classList.add('big'); Plotly.Plots.resize(plot); }
    for (const [axis, says] of [['logx', 'Log X Axis'], ['logy', 'Log Y Axis']]) {
      if (made[axis] == null) continue;
      const check = el('input', { type: 'checkbox', onchange: () => Plotly.relayout(plot, { [`${axis === 'logx' ? 'xaxis' : 'yaxis'}.type`]: check.checked ? 'log' : 'linear' }) });
      check.checked = made[axis]; axes.append(el('label', {}, check, says));
    }
  }
}

function rows() {
  const root = $('#table'); if (!root) return;
  const t = table(), shown = t.header.map((h, i) => i).filter((i) => !s.hidden.has(i));
  const link = t.group === 'Benchmark Dose Analyses' || t.group === 'Functional Classifications';
  const all = rowsNow(), pages = Math.max(1, Math.ceil(all.length / PAGE));
  s.page = Math.min(s.page, pages - 1);
  const turn = (by) => { s.page = Math.max(0, Math.min(pages - 1, s.page + by)); rows(); };
  // BMDExpress's table scrolls through every row; a page in a browser cannot hold thousands, so they are turned a hundred at a time
  const pager = pages < 2 ? null : el('div', { class: 'pager' }, el('button', { disabled: s.page === 0, onclick: () => turn(-pages) }, '\u21e4'), el('button', { disabled: s.page === 0, onclick: () => turn(-1) }, '\u25c0'),
    `Rows ${s.page * PAGE + 1} to ${Math.min(all.length, (s.page + 1) * PAGE)} of ${all.length}`, el('button', { disabled: s.page >= pages - 1, onclick: () => turn(1) }, '\u25b6'), el('button', { disabled: s.page >= pages - 1, onclick: () => turn(pages) }, '\u21e5'));
  root.replaceChildren(...(pager ? [pager] : []), el('table', {},
    el('thead', {}, el('tr', {}, shown.map((i) => el('th', { title: t.header[i], onclick: () => { s.sort = { col: i, dir: s.sort && s.sort.col === i ? -s.sort.dir : 1 }; rows(); } },
      (t.header[i] || 'Probe') + (s.sort && s.sort.col === i ? (s.sort.dir > 0 ? ' \u25B2' : ' \u25BC') : ''))))),
    el('tbody', {}, all.slice(s.page * PAGE, (s.page + 1) * PAGE).map((r) => el('tr', {}, shown.map((i) => el('td', { title: typeof r[i] === 'string' && r[i].length > 16 ? r[i] : '' },
      i === 0 && link ? el('a', { onclick: () => curveDialog(r) }, cell(r[i])) : cell(r[i])))))),
    el('tbody', {}, Array.from({ length: 3 }, () => el('tr', {}, shown.map(() => el('td', {})))))));
}

function exportTable() {
  const t = table(), shown = t.header.map((h, i) => i).filter((i) => !s.hidden.has(i));
  const text = [shown.map((i) => t.header[i]).join('\t'), ...rowsNow().map((r) => shown.map((i) => cell(r[i])).join('\t'))].join('\n') + '\n';
  const a = el('a', { href: URL.createObjectURL(new Blob([text], { type: 'text/tab-separated-values' })), download: `${nameOf(s.d, t)}.txt` });
  document.body.append(a); a.click(); a.remove();
}

function columnsDialog() {
  const t = table();
  dialog('Toggle Columns', el('div', { class: 'columns' }, t.header.map((h, i) => { const c = el('input', { type: 'checkbox', onchange: () => { if (c.checked) s.hidden.delete(i); else s.hidden.add(i); } });
    c.checked = !s.hidden.has(i); return el('label', { title: h }, c, h || 'Probe'); })),
  [(done) => el('button', { onclick: () => { s.hidden = new Set(); done(); rows(); } }, 'Show All'), (done) => el('button', { onclick: () => { done(); rows(); } }, 'Done')]);
}

function filtersPanel() {
  const root = $('#filters'); if (!root) return;
  const t = table();
  const add = el('select', { 'aria-label': 'Add a filter', onchange: () => { const column = add.value; if (!column) return;
    const i = t.header.indexOf(column), numeric = t.rows.some((r) => typeof r[i] === 'number');
    s.filters.push(numeric ? { column, low: '', high: '' } : { column, text: '' }); filtersPanel(); if (s.apply) refresh(); } },
  el('option', { value: '' }, '--ADD FILTER--'), t.header.filter((h) => h && !s.filters.some((f) => f.column === h)).map((h) => el('option', { value: h }, h)));
  const changed = () => { if (s.apply) refresh(); };
  root.replaceChildren(el('div', {}, el('button', { disabled: true }, 'Save Filter')), add,
    el('div', { class: 'box' }, s.filters.map((f, n) => el('div', { class: 'filter' }, el('div', { class: 'name', title: f.column }, f.column),
      el('div', { class: 'how' }, f.text != null
        ? el('input', { type: 'text', placeholder: 'contains', value: f.text, style: 'width:150px', oninput: (ev) => { f.text = ev.target.value; changed(); } })
        : [el('input', { type: 'number', step: 'any', placeholder: 'at least', value: f.low, oninput: (ev) => { f.low = ev.target.value; changed(); } }),
          el('input', { type: 'number', step: 'any', placeholder: 'at most', value: f.high, oninput: (ev) => { f.high = ev.target.value; changed(); } })]),
      el('button', { title: 'Take the filter away', onclick: () => { s.filters.splice(n, 1); filtersPanel(); changed(); } }, '\u2716')))));
}

/* ---------- the curve window ---------- */

async function curveDialog(row) {
  const t = table(), doc = s.d, bmd = doc.tables.find((x) => x.group === 'Benchmark Dose Analyses');
  await readRows(doc, doc.tables.indexOf(bmd));
  if (!doc.curves) doc.curves = {};        // an array's curves are asked for a probe at a time
  const ids = t.group === 'Functional Classifications'
    ? String(row[t.header.indexOf('Probe IDs')] || '').split(/[;,]/).map((x) => x.trim()).filter(Boolean) : [String(row[0])];
  for (const id of ids) if (!doc.curves[id]) { try { doc.curves[id] = await get(`api/curve?key=${encodeURIComponent(doc.key)}&probe=${encodeURIComponent(id)}`); } catch (e) { /* no curve for this one */ } }
  ids.splice(0, ids.length, ...ids.filter((id) => doc.curves[id]));
  if (!ids.length) { dialog('Curve', el('p', {}, 'No probe of this category has a fitted curve.'), [(done) => el('button', { onclick: done }, 'Close')]); return; }
  const st = { id: ids[0], model: null, mean: true, log: true, overlay: new Set() };
  const plot = el('div', { style: 'height:330px' }), head = el('h3', {}), fields = el('div', { class: 'fields' }), params = el('input', { type: 'text', class: 'params', readonly: true });
  const overlay = el('div', { class: 'row' }), modelPick = el('select', { style: 'width:220px' }), idPick = el('select', { style: 'width:240px' },
    ids.map((id) => el('option', { value: id }, id)));
  const of = (name) => bmd.header.indexOf(name);
  const prefix = (model) => model === 'Model Average' ? 'MA' : model;
  const draw = () => {
    const curve = s.d.curves[st.id], models = curve.models, best = models.find((m) => m.best) || models[0];
    if (!st.model || !models.some((m) => m.model === st.model)) st.model = best ? best.model : null;
    const chosen = models.find((m) => m.model === st.model), row2 = bmd.rows.find((r) => String(r[0]) === st.id) || [];
    head.textContent = st.model || st.id;
    modelPick.replaceChildren(...models.map((m) => { const o = el('option', { value: m.model }, m.model); if (m.model === st.model) o.selected = true; return o; }));
    overlay.replaceChildren('(De)Select Curve(s) to Overlay:', ...models.map((m) => { const c = el('input', { type: 'checkbox', disabled: m.model === st.model, onchange: () => { if (c.checked) st.overlay.add(m.model); else st.overlay.delete(m.model); draw(); } });
      c.checked = m.model === st.model || st.overlay.has(m.model); return el('label', {}, c, m.model); }));
    const value = (name) => { const v = row2[of(`${prefix(st.model)} ${name}`)]; return v == null ? '' : cell(v); };
    fields.replaceChildren(...[['BMDL', 'BMDL'], ['BMD', 'BMD'], ['BMDU', 'BMDU'], ['Fit P', 'fitPValue'], ['R^2', 'RSquared'], ['AIC', 'AIC']]
      .map(([says, name]) => el('label', {}, says, el('input', { type: 'text', readonly: true, value: value(name) }))));
    params.value = bmd.header.map((h, i) => [h, i]).filter(([h]) => h.startsWith(`${prefix(st.model)} Parameter `) || (st.model === 'Model Average' && /^MA .*Posterior/i.test(h)))
      .map(([h, i]) => `${h.replace(`${prefix(st.model)} Parameter `, '').replace('MA ', '')}: ${cell(row2[i])}`).join(',  ');
    // the animals: each one, or the mean of each dose with its standard deviation
    const doses = s.d.doses, levels = [...new Set(doses)].sort((a, b) => a - b), floor = levels[1] ? levels[1] / 100 : 0.01, at = (dose) => st.log && dose === 0 ? floor : dose;
    const input = { type: 'scatter', mode: 'markers', name: 'Input Data', marker: { color: '#ff0000', symbol: 'square', size: 7 } };
    if (st.mean) { const groups = levels.map((dose) => curve.responses.filter((_, i) => doses[i] === dose)), mean = groups.map((g) => g.reduce((a, b) => a + b, 0) / g.length);
      Object.assign(input, { x: levels.map(at), y: mean, error_y: { type: 'data', array: groups.map((g, i) => g.length > 1 ? Math.sqrt(g.reduce((a, b) => a + (b - mean[i]) ** 2, 0) / (g.length - 1)) : 0), color: '#ff0000', thickness: 1.5 } });
    } else Object.assign(input, { x: doses.map(at), y: curve.responses });
    const line = (m, color, width) => ({ type: 'scatter', mode: 'lines', name: m.model === st.model ? 'Model' : m.model, x: m.x.map(at), y: m.y, line: { color, width } });
    const others = ['#f5e400', '#00a651', '#ff8800', '#9933cc'];
    const traces = [input, ...models.filter((m) => st.overlay.has(m.model) && m.model !== st.model).map((m, n) => line(m, others[n % others.length], 1.5)), ...(chosen ? [line(chosen, '#0000ff', 2)] : [])];
    const shapes = [];
    for (const [name, color] of [['BMDL', '#111'], ['BMD', '#111'], ['BMDU', '#00cc00']]) { const v = num(row2[of(`${prefix(st.model)} ${name}`)]);
      if (v != null && v > 0 && chosen) { const j = chosen.x.findIndex((x) => x >= v), y = j < 0 ? null : chosen.y[j];
        if (y != null) shapes.push({ type: 'line', x0: v, x1: v, y0: y, y1: 0, yref: 'y', yanchor: 0, y0ref: 'y', line: { color, width: 1.2 }, yref2: 'paper' }, ); } }
    Plotly.react(plot, traces, { font: { family: '"Segoe UI", sans-serif', size: 11 }, paper_bgcolor: '#fff', plot_bgcolor: '#c0c0c0', margin: { l: 66, r: 16, t: 8, b: 66 },
      showlegend: true, legend: { orientation: 'h', x: 0.5, xanchor: 'center', y: -0.2 },
      shapes: shapes.map((sh) => ({ type: 'line', x0: sh.x0, x1: sh.x1, yref: 'paper', y0: 0, y1: 1, line: sh.line })),
      xaxis: { title: 'Dose', type: st.log ? 'log' : 'linear', showline: true, linecolor: '#222', mirror: true, gridcolor: '#b0b0b0', griddash: 'dot' },
      yaxis: { title: 'Response', showline: true, linecolor: '#222', mirror: true, gridcolor: '#b0b0b0', griddash: 'dot' } }, { displayModeBar: false, responsive: true });
  };
  modelPick.onchange = () => { st.model = modelPick.value; draw(); };
  idPick.onchange = () => { st.id = idPick.value; st.model = null; st.overlay = new Set(); draw(); };
  const check = (key, says) => { const c = el('input', { type: 'checkbox', onchange: () => { st[key] = c.checked; draw(); } }); c.checked = st[key]; return el('label', {}, c, says); };
  dialog(t.group === 'Functional Classifications' ? `${row[0]}: ${row[1]}` : 'Curve', el('div', { class: 'curve' }, head, plot, overlay,
    el('div', { class: 'row' }, check('mean', 'Mean & Std Dev'), check('log', 'Log Dose Axis'), el('label', {}, 'Model', modelPick), el('label', {}, 'ID', idPick)),
    el('div', { class: 'row' }, el('span', {}, 'Model'), params), fields),
  [() => el('button', { disabled: true }, 'Print'), () => el('button', { disabled: true }, 'Properties'),
    () => el('button', { onclick: () => { st.overlay = new Set(); draw(); } }, 'Clear'), (done) => el('button', { onclick: done }, 'Close')]);
  draw();
}

/* ---------- starting ---------- */

function route() {
  const keys = decodeURIComponent(location.hash.replace('#', '')).split(';').filter((k) => k.split('/').length >= 3);
  if (keys.length) { if (keys.join(';') !== s.key) open(keys); }
  else if (s.key) closeProject();
}
(async function start() {
  menus(); left(); center();
  try { s.projects = (await get('api/experiments')).experiments.sort((a, b) => projectFile(a).localeCompare(projectFile(b))); }
  catch (e) { $('#project-name').textContent = `The projects could not be listed: ${e.message}`; return; }
  window.addEventListener('hashchange', route);
  if (!location.hash) { let last = null; try { last = localStorage.getItem(LAST); } catch (e) { /* none */ }
    if (last) history.replaceState(null, '', `#${last}`); else experimentsDialog(); }
  route();
})();


/* ---------- the left-hand panel is resized by dragging ----------
 * Its right edge sets the width; the bar between the list of analyses and the analysis information
 * sets how the height is shared. Both are kept between visits; a double click puts either back. */
(() => {
  const SIZES = 'tggates.bmdexpress.left';
  let kept = {}; try { kept = JSON.parse(localStorage.getItem(SIZES)) || {}; } catch (e) { /* none */ }
  const leftEl = $('#left'), listEl = $('#analyses');
  const settle = () => { try { localStorage.setItem(SIZES, JSON.stringify(kept)); } catch (e) { /* not kept */ }
    document.querySelectorAll('#center .js-plotly-plot').forEach((plot) => Plotly.Plots.resize(plot)); };
  const apply = () => {
    leftEl.style.width = kept.width ? `${kept.width}px` : '';
    listEl.style.flex = kept.height ? `0 0 ${kept.height}px` : '';
  };
  const drag = (grip, start, move, reset) => {
    grip.addEventListener('pointerdown', (e) => { e.preventDefault(); grip.setPointerCapture(e.pointerId); const from = start(), x = e.clientX, y = e.clientY;
      grip.classList.add('dragging'); document.body.classList.add('resizing');
      const on = (ev) => { move(from, ev.clientX - x, ev.clientY - y); apply(); };
      const off = () => { grip.removeEventListener('pointermove', on); grip.classList.remove('dragging'); document.body.classList.remove('resizing'); settle(); };
      grip.addEventListener('pointermove', on); grip.addEventListener('pointerup', off, { once: true }); grip.addEventListener('pointercancel', off, { once: true }); });
    grip.addEventListener('dblclick', () => { reset(); apply(); settle(); });
  };
  drag($('#grip-x'), () => leftEl.getBoundingClientRect().width,
    (from, dx) => { kept.width = Math.round(Math.max(140, Math.min(window.innerWidth - 400, from + dx))); }, () => { delete kept.width; });
  drag($('#grip-y'), () => listEl.getBoundingClientRect().height,
    (from, dx, dy) => { const room = leftEl.getBoundingClientRect().height - 140; kept.height = Math.round(Math.max(48, Math.min(room, from + dy))); }, () => { delete kept.height; });
  apply();
})();
