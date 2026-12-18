/* explore/across.js: one endpoint, or one histopathology finding, across all compounds. */
"use strict";

/* Compounds down, (kind of test, time point, dose level) across: the chart the endpoint, finding and
   gene views share.  data: the server's grid {cols, rows, values: {name: matrix}, text}.
   opts: value (which matrix), diverging, limit, bar, what (the name of the thing, for the hover),
         mask(i, j) -> false to blank a cell, state {sort, show, q} (kept by the caller), sorts [{value, label}] */
function crossChart(box, data, opts) {
  const state = opts.state;
  const chart = h("div", { class: "plot" }), count = h("span", { class: "small" });
  const z = data.values[opts.value];
  const score = (i) => {
    const row = z[i].filter((v, j) => v != null && (!opts.mask || opts.mask(i, j)));
    if (!row.length) return -Infinity;
    if (state.sort === "up") return Math.max(...row);
    if (state.sort === "down") return -Math.min(...row);
    if (state.sort === "sum") return row.reduce((a, b) => a + b, 0);
    return Math.max(...row.map(Math.abs));
  };
  const draw = () => {
    let order = data.rows.map((_, i) => i);
    const q = (state.q || "").trim().toLowerCase();
    if (q) order = order.filter((i) => data.rows[i].toLowerCase().includes(q));
    if (state.sort !== "name") { const s = order.map(score); order = order.map((i, k) => [i, s[k]]).sort((a, b) => b[1] - a[1]).map((p) => p[0]); }
    const total = order.length;
    if (state.show !== "all") order = order.slice(0, +state.show);
    count.textContent = `${order.length} of ${total} compounds shown`;
    gridChart(chart, {
      rows: order.map((i) => clip(data.rows[i], 34)), cols: data.cols, left: 230, rowHeight: 16, nameKinds: true,
      diverging: opts.diverging, limit: opts.limit, bar: opts.bar, empty: "No compound matches.",
      z: order.map((i) => z[i].map((v, j) => (opts.mask && !opts.mask(i, j) ? null : v))),
      hover: order.map((i) => data.cols.map((c, j) => (data.text[i][j] == null ? `<b>${esc(data.rows[i])}</b><br>no such group` :
        `<b>${esc(data.rows[i])}</b><br>${OV.kind[c.kind].label}, ${c.time}, ${c.level}<br>${esc(data.text[i][j])}`
        + (opts.line ? "<br>" + opts.line(z[i][j]) : "") + "<br><i>a click opens the compound</i>"))),
      onClick: (r, j) => { const name = data.rows[order[r]], t = testOf(name, data.cols[j].kind); go("compound", { name, exp: t.exp, ...(opts.open || {}) }); },
    });
  };
  put(box, 
    h("div", { class: "controls" },
      labeled("Order by", select(opts.sorts, state.sort, (v) => { state.sort = v; draw(); })),
      labeled("Show", select([{ value: 40, label: "the first 40" }, { value: 80, label: "the first 80" }, { value: "all", label: "all" }], state.show, (v) => { state.show = v; draw(); })),
      h("input", { type: "search", placeholder: "Filter compounds", value: state.q || "", oninput: (e) => { state.q = e.target.value; draw(); } }), count),
    chart);
  draw();
}

VIEWS.endpoint = async (root, params, current) => {
  const state = { key: OV.endpoint[params.key] ? params.key : "ALT(IU/L)", stat: params.stat || "log2", sig: params.sig === "1", sort: params.sort || "up", show: params.show || 40, q: "" };
  const box = h("div", {}), head = h("div", {});
  const draw = async () => {
    remember("endpoint", { key: state.key, stat: state.stat, sig: state.sig ? 1 : "", sort: state.sort });
    const d = await api("endpoint", { key: state.key });
    if (!current()) return;
    const e = d.endpoint, p = d.values.P_WELCH;
    put(head, h("h2", {}, e.name === e.full_name ? e.name : `${e.name}: ${e.full_name}`, h("span", { class: "sub" }, `${e.unit || "no unit"} \u00B7 ${e.kind} \u00B7 ${d.rows.length} compounds`)));
    crossChart(box, d, {
      value: state.stat === "log2" ? "LOG2_RATIO" : "PERCENT_CHANGE", diverging: true, limit: state.stat === "log2" ? (e.kind === "Clinical chemistry" ? 2 : 1) : (e.kind === "Clinical chemistry" ? 300 : 100),
      bar: state.stat === "log2" ? "log2 ratio to control" : "percent change", state, open: { endpoint: state.key },
      mask: state.sig ? (i, j) => p[i][j] != null && p[i][j] < 0.05 : null,
      sorts: [{ value: "up", label: "largest increase" }, { value: "down", label: "largest decrease" }, { value: "abs", label: "largest change either way" }, { value: "name", label: "name" }],
    });
  };
  add(root, 
    h("div", { class: "controls" },
      labeled("Endpoint", endpointSelect(state.key, (v) => { state.key = v; draw(); })),
      segmented([{ value: "log2", label: "log2 ratio" }, { value: "pct", label: "percent change" }], state.stat, (v) => { state.stat = v; draw(); }),
      h("label", {}, h("input", { type: "checkbox", checked: state.sig, onchange: (e) => { state.sig = e.target.checked; draw(); } }), "only changes with p < 0.05"),
      h("a", { href: href("link", { kind: "endpoint", key: state.key }), id: "endpoint-genes" }, "Genes that follow it \u2192")),
    head, box,
    from("Color: the mean of the dosed group against the mean of the control group of the same test and time point (log2 ratio: 1 = doubled, &minus;1 = halved). "
      + "L, M, H: low, middle and high dose. p: Welch's t test between the two groups, not adjusted for the number of comparisons. Blank: no such group, or not measured. A click opens the compound with every animal's value."));
  root.querySelector("#endpoint-genes").addEventListener("click", (e) => { e.preventDefault(); go("link", { kind: "endpoint", key: state.key }); });
  await draw();
};

VIEWS.finding = async (root, params, current) => {
  const F = (await api("findings")).findings;
  if (!current()) return;
  const state = { organ: params.organ || "Liver", finding: params.finding || "Necrosis", topography: params.topography || "", stat: params.stat || "INCIDENCE",
    sort: params.sort || "sum", show: params.show || 40, q: "" };
  if (!F.some((f) => f.organ === state.organ && f.finding === state.finding)) { state.organ = F[0].organ; state.finding = F[0].finding; }
  const box = h("div", {}), head = h("div", {}), pick = h("span", {}), sites = h("span", {}), listBox = h("div", {});
  const drawPick = () => put(pick, select(F.filter((f) => f.organ === state.organ).map((f) => ({ value: f.finding, label: `${f.finding} (${f.animals_dosed} dosed animals, ${f.compounds} compounds)` })),
    state.finding, (v) => { state.finding = v; state.topography = ""; draw(); }));
  const draw = async () => {
    remember("finding", { organ: state.organ, finding: state.finding, topography: state.topography, stat: state.stat });
    const d = await api("finding", { organ: state.organ, finding: state.finding, topography: state.topography });
    if (!current()) return;
    const f = F.find((x) => x.organ === state.organ && x.finding === state.finding);
    put(sites, d.finding.topographies.length > 1 || d.finding.topographies[0].name
      ? labeled("Site", select([{ value: "", label: "any site" }].concat(d.finding.topographies.filter((t) => t.name).map((t) => ({ value: t.name, label: `${t.name} (${t.animals} animals)` }))), state.topography, (v) => { state.topography = v; draw(); })) : "");
    put(head, h("h2", {}, `${state.finding}, ${state.organ.toLowerCase()}${state.topography ? ", " + state.topography.toLowerCase() : ""}`,
      h("span", { class: "sub" }, `${f.animals_dosed} dosed and ${f.animals_control} control animals \u00B7 ${d.rows.length} compounds with it in any group \u00B7 worst grade ${f.worst === "P" ? "present" : f.worst} \u00B7 ${f.spontaneous} animals judged spontaneous`)));
    crossChart(box, d, {
      value: state.stat, diverging: false, limit: state.stat === "INCIDENCE" ? 1 : 4, bar: state.stat === "INCIDENCE" ? "fraction of animals" : "mean severity", state,
      sorts: [{ value: "sum", label: "most groups and animals affected" }, { value: "up", label: "highest in any group" }, { value: "name", label: "name" }],
    });
  };
  add(root, 
    h("div", { class: "controls" },
      segmented(["Liver", "Kidney"], state.organ, (v) => { state.organ = v; state.finding = F.find((f) => f.organ === v).finding; state.topography = ""; drawPick(); draw(); drawList(); }),
      labeled("Finding", pick), sites,
      segmented([{ value: "INCIDENCE", label: "incidence" }, { value: "SEVERITY", label: "mean severity" }], state.stat, (v) => { state.stat = v; draw(); }),
      h("a", { href: "#link", onclick: (e) => { e.preventDefault(); go("link", { kind: "finding", organ: state.organ, finding: state.finding, system: state.organ === "Liver" ? "rat_liver" : "rat_kidney" }); } }, "Genes that follow it \u2192"),
      h("a", { href: "../catreg/" }, "Categorical regression \u2192")),
    head, box,
    from("Color: the fraction of the group's examined animals with the finding (incidence), or their mean severity (none 0, minimal 1, slight 2, moderate 3, severe 4; present without a grade 1). "
      + "C, L, M, H: control, low, middle and high dose; the control groups are shown because a finding can be spontaneous. Only compounds with the finding in at least one group are listed. An animal with no record is taken not to have had the finding; animals that died were not examined."),
    h("h2", {}, "All findings"), listBox);
  const drawList = () => put(listBox, h("div", { class: "scroll" }, table([
    { key: "finding", label: "Finding", class: "name" }, { key: "animals_dosed", label: "Dosed animals", num: true }, { key: "animals_control", label: "Control animals", num: true },
    { key: "compounds", label: "Compounds", num: true, title: "Compounds with the finding in a dosed animal" }, { key: "spontaneous", label: "Judged spontaneous", num: true, title: "Animals in which the finding was judged spontaneous" },
    { key: "worst", label: "Worst grade", show: (r) => (r.worst === "P" ? "present" : r.worst) }, { key: "sites", label: "Sites", show: (r) => r.topographies.join(", ") },
  ], F.filter((f) => f.organ === state.organ), { sort: "animals_dosed", onRow: (r) => { state.finding = r.finding; state.topography = ""; drawPick(); draw(); window.scrollTo({ top: 0, behavior: "smooth" }); } })));
  drawPick();
  drawList();
  await draw();
};
