/* explore/overview.js: what is in the data set at a glance. */
"use strict";

const MEASURES = [
  { key: "max_log2_alt", label: "ALT: largest increase (log2 ratio to control)", short: "ALT, max log2" },
  { key: "max_log2_ast", label: "AST: largest increase (log2 ratio to control)", short: "AST, max log2" },
  { key: "max_log2_tbil", label: "Total bilirubin: largest increase (log2 ratio)", short: "TBIL, max log2" },
  { key: "max_log2_bun", label: "BUN: largest increase (log2 ratio)", short: "BUN, max log2" },
  { key: "max_log2_liver_rel", label: "Relative liver weight: largest increase (log2 ratio)", short: "Liver wt, max log2" },
  { key: "min_log2_tg", label: "Triglyceride: largest decrease (log2 ratio)", short: "TG, min log2" },
  { key: "max_changed_rat_liver", label: "Rat liver in vivo: probe sets changed 2-fold or more, most in any condition", short: "Liver probe sets", log: true },
  { key: "max_changed_rat_kidney", label: "Rat kidney in vivo: probe sets changed 2-fold or more, most in any condition", short: "Kidney probe sets", log: true },
  { key: "max_changed_rat_hep", label: "Rat hepatocytes: probe sets changed 2-fold or more, most in any condition", short: "Rat cells probe sets", log: true },
  { key: "max_changed_human_hep", label: "Human hepatocytes: probe sets changed 2-fold or more, most in any condition", short: "Human cells probe sets", log: true },
  { key: "top_finding_liver_severity", label: "Liver histopathology: highest mean severity of a finding in a dosed group (0 to 4)", short: "Liver severity" },
  { key: "top_finding_kidney_severity", label: "Kidney histopathology: highest mean severity of a finding in a dosed group (0 to 4)", short: "Kidney severity" },
];

VIEWS.overview = (root, params) => {
  const m = OV.meta.counts, n = (v) => v.toLocaleString("en-US");
  const state = { x: params.x || "max_changed_rat_liver", y: params.y || "max_log2_alt", q: params.q || "" };
  const card = (number, label) => h("div", { class: "card" }, h("div", { class: "n" }, number), h("div", { class: "l" }, label));
  const landscape = h("div", { class: "plot tall" });
  const list = h("div", {});

  const drawLandscape = () => {
    remember("overview", { x: state.x, y: state.y, q: state.q });
    const mx = MEASURES.find((v) => v.key === state.x), my = MEASURES.find((v) => v.key === state.y);
    const rows = OV.compounds.filter((c) => c[state.x] != null && c[state.y] != null && (!mx.log || c[state.x] > 0) && (!my.log || c[state.y] > 0));
    // name the compounds that stand out: the furthest along either axis
    const rank = (key, sign) => [...rows].sort((a, b) => sign * (b[key] - a[key])).slice(0, 7);
    const named = new Set([...rank(state.x, state.x.startsWith("min") ? -1 : 1), ...rank(state.y, state.y.startsWith("min") ? -1 : 1)].map((c) => c.compound_name));
    const severity = rows.map((c) => c.top_finding_liver_severity ?? 0);
    plot(landscape, [{
      type: "scatter", mode: "markers+text", x: rows.map((c) => c[state.x]), y: rows.map((c) => c[state.y]),
      text: rows.map((c) => (named.has(c.compound_name) ? c.compound_name : "")), textposition: "top center", textfont: { size: 10, color: "#52606d" },
      customdata: rows.map((c) => `<b>${esc(c.compound_name)}</b><br>${mx.short}: ${fmt(c[state.x])}<br>${my.short}: ${fmt(c[state.y])}`
        + (c.top_finding_liver ? `<br>Liver: ${esc(c.top_finding_liver)} (mean severity ${fmt(c.top_finding_liver_severity)})` : "<br>Liver: no finding in a dosed group")),
      hovertemplate: "%{customdata}<extra></extra>",
      marker: { size: 10, color: severity, colorscale: SEQUENTIAL, cmin: 0, cmax: 4, line: { color: "#7b8794", width: 1 },
        colorbar: { title: { text: "Liver histopathology:<br>highest mean severity", font: { size: 11 } }, thickness: 10, len: 0.6, outlinewidth: 0 } },
    }], {
      height: 480, margin: { l: 70, r: 20, t: 20, b: 60 },
      xaxis: { title: { text: mx.label }, type: mx.log ? "log" : "linear" }, yaxis: { title: { text: my.label }, type: my.log ? "log" : "linear" },
    }, (p) => go("compound", { name: rows[p.pointNumber].compound_name }));
  };

  const drawList = () => {
    const q = state.q.trim().toLowerCase();
    const rows = OV.compounds.filter((c) => !q || c.compound_name.toLowerCase().includes(q) || (c.compound_abbreviation || "").toLowerCase().includes(q)
      || (c.top_finding_liver || "").toLowerCase().includes(q));
    const vivo = (c) => c.tests.find((t) => t.kind.includes("in_vivo"));
    put(list, 
      h("div", { class: "small" }, `${rows.length} of ${OV.compounds.length} compounds`),
      h("div", { class: "scroll", style: "max-height: 640px" }, table([
        { key: "compound_name", label: "Compound", class: "name", show: (c) => h("a", { href: href("compound", { name: c.compound_name }) }, c.compound_name) },
        { key: "compound_abbreviation", label: "Abbr." },
        { key: "ntests", label: "Tests", show: (c) => OV.kinds.map((k, i) => {
          const t = c.tests.find((x) => x.kind === k.key);
          return t ? h("a", { class: "pill k" + i, href: href("compound", { name: c.compound_name, exp: t.exp }), title: `${k.label}: test ${t.exp}, ${t.animals} ${k.key.includes("vivo") ? "animals" : "culture samples"}, arrays: ${t.arrays}` }, k.short) : null;
        }).concat(c.tests.some((t) => t.arrays.includes("Kidney")) ? [h("span", { class: "pill kid", title: "Kidney arrays as well as liver" }, "kidney arrays")] : []) },
        { key: "route", label: "Route", show: (c) => (vivo(c) ? vivo(c).route.replace(" injection", "") : "") },
        { key: "doses", label: "Doses in the rat (low, middle, high)", show: (c) => [...new Set(c.tests.filter((t) => t.kind.includes("in_vivo")).map((t) => `${t.doses.join(", ")} ${t.unit}`))].join(" | ") },
        { key: "max_log2_alt", label: "ALT", num: true, title: "Largest ratio of a dosed group's mean ALT to its time-matched control mean", show: (c) => (c.max_log2_alt == null ? "" : "\u00D7" + fmt(2 ** c.max_log2_alt)) },
        { key: "max_log2_liver_rel", label: "Liver wt", num: true, title: "Largest ratio of a dosed group's mean relative liver weight to its control", show: (c) => (c.max_log2_liver_rel == null ? "" : "\u00D7" + fmt(2 ** c.max_log2_liver_rel)) },
        { key: "top_finding_liver", label: "Liver finding of highest mean severity", show: (c) => (c.top_finding_liver
          ? h("span", {}, h("a", { href: href("finding", { organ: "Liver", finding: c.top_finding_liver }) }, c.top_finding_liver), h("span", { class: "small" }, " " + fmt(c.top_finding_liver_severity))) : "") },
        { key: "max_changed_rat_liver", label: "Liver probe sets", num: true, title: "Probe sets changed 2-fold or more against control in the liver, in the condition with the most" },
      ], rows.map((c) => ({ ...c, ntests: c.tests.length })), { sort: null })));
  };

  add(root, 
    h("p", { class: "lead" }, `${m.compounds} compounds, each given to rats once and daily for up to four weeks, and to rat and human liver cells in culture, at three dose levels and a control. `
      + "Every animal has body and organ weights, clinical chemistry, hematology and the histopathology of liver and kidney; three animals of each group of five have the gene expression of the liver, and for 41 compounds of the kidney, on arrays."),
    h("div", { class: "cards" },
      card(n(m.compounds), "compounds"), card(n(m.tests), "tests (a compound in one kind of test)"),
      card(n(OV.counts.animals), `rats (${OV.counts.died} died before sacrifice)`), card(n(OV.counts.cultures), "culture samples"),
      card(n(m.arrays_rat + m.arrays_human), "arrays"), card(n(OV.counts.findings), "histopathology findings recorded")),
    h("div", { class: "cards", style: "margin-top:10px; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));" },
      OV.kinds.map((k) => h("div", { class: "card" }, h("div", { class: "n" }, k.tests), h("div", { class: "l" }, `${k.label}: ${k.times.join(", ")}`)))),

    h("h2", {}, "The compounds against each other", h("span", { class: "sub" }, "a point is a compound; a click opens it")),
    h("div", { class: "controls" },
      labeled("Across", select(MEASURES.map((v) => ({ value: v.key, label: v.label })), state.x, (v) => { state.x = v; drawLandscape(); })),
      labeled("Up", select(MEASURES.map((v) => ({ value: v.key, label: v.label })), state.y, (v) => { state.y = v; drawLandscape(); }))),
    landscape,
    from("Each number is the most extreme of the compound's dosed groups, over both rat tests and all time points, against the time-matched control. A compound without the measure is not drawn."),

    h("h2", {}, "All compounds"),
    h("div", { class: "controls" }, h("input", { type: "search", placeholder: "Filter by name, abbreviation or liver finding", size: 44, value: state.q,
      oninput: (e) => { state.q = e.target.value; remember("overview", { x: state.x, y: state.y, q: state.q }); drawList(); } })),
    list);
  drawLandscape();
  drawList();
};
