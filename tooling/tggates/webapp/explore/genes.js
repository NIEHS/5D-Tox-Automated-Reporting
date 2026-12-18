/* explore/genes.js: one gene across all compounds; conditions that respond alike; genes that follow
   an endpoint, a finding or another gene. */
"use strict";

/* A box that finds a gene by symbol, name or probe set as it is typed. chip: "rat", "human" or none (both). */
function geneSearch(onPick, chip, placeholder) {
  const list = h("div", { class: "list", hidden: true });
  let asking = 0;
  const input = h("input", { type: "search", size: 34, placeholder: placeholder || "Gene symbol, name or probe set (Cyp1a1, glutathione, 1370269_at)",
    oninput: async (e) => {
      const q = e.target.value.trim(), mine = ++asking;
      if (q.length < 2) { list.hidden = true; return; }
      const d = await api("genes", { q, limit: 60 });
      if (mine !== asking) return;
      const genes = d.genes.filter((g) => !chip || g.chip === chip).slice(0, 30);
      put(list, ...(genes.length ? genes.map((g) => h("div", { onclick: () => { list.hidden = true; input.value = ""; onPick(g); } },
        h("b", {}, g.symbol || "no gene symbol"), h("span", { class: "small" }, `${g.probe} \u00B7 ${g.chip === "rat" ? "rat" : "human"} \u00B7 ${clip(g.name || "", 60)}`)))
        : [h("div", { class: "small" }, "No gene or probe set matches.")]));
      list.hidden = false;
    },
    onkeydown: (e) => { if (e.key === "Enter" && list.firstChild && list.firstChild.onclick !== undefined) list.firstChild.click(); if (e.key === "Escape") list.hidden = true; } });
  document.addEventListener("click", (e) => { if (!list.contains(e.target) && e.target !== input) list.hidden = true; });
  return h("span", { class: "suggest" }, input, list);
}

VIEWS.gene = async (root, params, current) => {
  const state = { chip: params.chip || "rat", probe: params.probe || "1370269_at", system: params.system || "", sort: params.sort || "abs", show: 40, q: "" };
  add(root, h("div", { class: "controls" }, labeled("Find a gene", geneSearch((g) => go("gene", { chip: g.chip, probe: g.probe })))));
  const d = await api("gene", { chip: state.chip, probe: state.probe });
  if (!current()) return;
  const g = d.gene;
  if (!d.systems.some((s) => s.key === state.system)) state.system = d.systems[0].key;
  const box = h("div", {});
  const draw = () => {
    remember("gene", { chip: state.chip, probe: state.probe, system: state.system });
    const s = d.systems.find((x) => x.key === state.system);
    crossChart(box, s, { value: "RATIO", diverging: true, limit: 2, bar: "log2 ratio to control", state, open: { probe: g.probe, organ: OV.system[s.key].organ },
      sorts: [{ value: "abs", label: "largest change either way" }, { value: "up", label: "largest increase" }, { value: "down", label: "largest decrease" }, { value: "name", label: "name" }] });
  };
  const others = (list, label) => (list.length ? h("span", { class: "small" }, label, list.map((o) => [" ", h("a", { href: href("gene", { chip: o.chip, probe: o.probe }) }, `${o.symbol} ${o.probe}`)])) : null);
  add(root, 
    h("div", { class: "gene-head" }, h("span", { class: "sym" }, g.symbol || "No gene symbol"), h("span", {}, g.name || ""),
      h("span", { class: "small" }, `probe set ${g.probe} \u00B7 ${d.chip_name}${g.entrez ? " \u00B7 Entrez " + g.entrez : ""}`)),
    h("div", { class: "controls" }, others(d.same_gene, "Other probe sets of this gene:"), others(d.other_species, state.chip === "rat" ? "In human hepatocytes:" : "In the rat:")),
    h("div", { class: "controls" },
      d.systems.length > 1 ? segmented(d.systems.map((s) => ({ value: s.key, label: s.label })), state.system, (v) => { state.system = v; draw(); }) : h("span", { class: "tag" }, d.systems[0].label),
      h("a", { href: "#link", onclick: (e) => { e.preventDefault(); go("link", { system: state.system, kind: "gene", probe: g.probe }); } }, "Genes that respond like it \u2192")),
    box,
    from("Color: log2 ratio of the mean of the group's arrays to the mean of the control arrays of the same test and time point (RMA; 1 = doubled; full color at 4-fold). "
      + "L, M, H: low, middle and high dose. Three arrays a group in the animals, two in culture. Blank: no arrays for that group. A click opens the compound with each array of this probe set."));
  draw();
};

/* The choice of one condition: compound, set of arrays, time point, dose level. */
function conditionOf(state) {
  const c = OV.byName[state.name];
  const systems = OV.systems.filter((s) => c.tests.some((t) => s.kinds.includes(t.kind) && t.arrays.includes(s.organ)));
  if (!systems.some((s) => s.key === state.system)) state.system = (systems[0] || OV.systems[0]).key;
  const system = OV.system[state.system];
  const tests = c.tests.filter((t) => system.kinds.includes(t.kind) && t.arrays.includes(system.organ));
  if (!tests.some((t) => t.exp === state.exp)) state.exp = tests[0].exp;
  const test = tests.find((t) => t.exp === state.exp);
  const times = OV.kind[test.kind].times;
  if (!times.includes(state.time)) state.time = times[times.length - 1];
  if (!LEVELS.slice(1).includes(state.level)) state.level = "High";
  return { systems, tests, test, times };
}

VIEWS.similar = async (root, params, current) => {
  const state = { name: params.name, system: params.system || "rat_liver", exp: params.exp || "", time: params.time || "", level: params.level || "", probes: params.probes || 500, hit: null };
  if (!OV.byName[state.name]) state.name = state.exp && OV.compounds.find((c) => c.tests.some((t) => t.exp === state.exp)) ? OV.compounds.find((c) => c.tests.some((t) => t.exp === state.exp)).compound_name : "acetaminophen";
  const controls = h("div", { class: "controls" }), out = h("div", {});
  const draw = async () => {
    const { systems, tests, test, times } = conditionOf(state);
    remember("similar", { name: state.name, system: state.system, exp: state.exp, time: state.time, level: state.level, probes: state.probes });
    put(controls, 
      labeled("Compound", compoundSelect(state.name, (v) => { state.name = v; state.exp = ""; draw(); }, (c) => c.tests.some((t) => t.arrays))),
      labeled("Arrays", select(systems.map((s) => ({ value: s.key, label: s.label })), state.system, (v) => { state.system = v; state.exp = ""; state.time = ""; draw(); })),
      tests.length > 1 ? labeled("Test", select(tests.map((t) => ({ value: t.exp, label: OV.kind[t.kind].label })), state.exp, (v) => { state.exp = v; state.time = ""; draw(); })) : null,
      labeled("Time point", select(times, state.time, (v) => { state.time = v; draw(); })),
      labeled("Dose level", select(LEVELS.slice(1).map((l, i) => ({ value: l, label: `${l} (${test.doses[i]} ${test.unit})` })), state.level, (v) => { state.level = v; draw(); })),
      labeled("Compared over", select([{ value: 200, label: "its 200 most changed probe sets" }, { value: 500, label: "its 500 most changed probe sets" }, { value: 2000, label: "its 2,000 most changed probe sets" }, { value: 0, label: "all probe sets" }],
        state.probes, (v) => { state.probes = v; draw(); })));
    let d;
    try { d = await api("similar", { system: state.system, exp: state.exp, time: state.time, level: state.level, probes: state.probes, n: 60 }); }
    catch (e) { put(out, h("p", { class: "error" }, e.message)); return; }
    if (!current()) return;
    const q = d.query, bars = h("div", { class: "plot" }), pairBox = h("div", {});
    const name = (c) => `${c.compound}, ${c.kind_short.toLowerCase()}, ${c.time}, ${c.level.toLowerCase()}`;
    const showPair = async (c) => {
      const p = await api("pair", { system: state.system, a: q.col, b: c.col, probes: 1500 });
      if (!current()) return;
      const chart = h("div", { class: "plot" });
      put(pairBox, h("h3", {}, `${name(q)}  against  ${name(c)}`), chart,
        from(`A point is a probe set: its log2 ratio to control in the one condition against the other. Shown: the 1,500 probe sets that change most in either. Over all probe sets r = ${p.r_all}. A click on a point opens the gene across all compounds.`));
      const lim = Math.max(...p.x.map(Math.abs), ...p.y.map(Math.abs)) * 1.05;
      plot(chart, [{ type: "scattergl", mode: "markers", x: p.x, y: p.y, marker: { size: 5, color: "#338ced", opacity: 0.55 },
        customdata: p.symbol.map((s, i) => `<b>${esc(s || "no gene symbol")}</b> ${p.probe[i]}<br>${signed(p.x[i])} against ${signed(p.y[i])}`), hovertemplate: "%{customdata}<extra></extra>" }],
      { height: 460, xaxis: { title: { text: name(q) + " (log2 ratio)" }, range: [-lim, lim] }, yaxis: { title: { text: name(c) + " (log2 ratio)" }, range: [-lim, lim] },
        shapes: [{ type: "line", x0: -lim, x1: lim, y0: -lim, y1: lim, line: { color: "#c5ced8", width: 1, dash: "dot" } }] },
      (pt) => go("gene", { chip: OV.system[state.system].chip, probe: p.probe[pt.pointNumber], system: state.system }));
      pairBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
    };
    const cols = [
      { key: "compound", label: "Compound", class: "name", show: (c) => h("a", { href: href("compound", { name: c.compound, exp: c.exp }) }, c.compound) },
      { key: "kind_short", label: "Test" }, { key: "time", label: "Time" }, { key: "level", label: "Dose level" }, { key: "dose", label: "Dose", show: (c) => `${c.dose} ${c.unit}` },
      { key: "r", label: "r", num: true, show: (c) => c.r.toFixed(3) }];
    put(out, 
      h("h2", {}, name(q), h("span", { class: "sub" }, `${q.dose} ${q.unit} \u00B7 ${q.changed_2fold} probe sets changed 2-fold or more \u00B7 ${q.n} arrays against ${q.n_control} control arrays`)),
      q.changed_2fold < 30 ? h("p", { class: "note" }, "Few probe sets change in this condition; what looks alike may be noise shared between arrays rather than a response.") : null,
      h("div", { class: "twocol" },
        h("div", {}, h("h3", {}, "Other compounds, each by its most similar condition"), bars),
        h("div", {}, h("h3", {}, "The most similar conditions (the same compound included)"),
          h("div", { class: "scroll", style: "max-height:560px" }, table(cols, d.similar, { sort: "r", onRow: showPair })))),
      from(`r: Pearson correlation between the log2 ratios (to the time-matched control) of the condition above and of another, over ${d.probes.toLocaleString("en-US")} probe sets`
        + (state.probes > 0 ? " (those that change most in the condition above)" : "") + `, among the ${OV.system[state.system].conditions.toLocaleString("en-US")} conditions of "${OV.system[state.system].label}". A click on a bar or a row puts the two side by side.`),
      pairBox);
    const top = d.by_compound.slice().reverse();
    plot(bars, [{ type: "bar", orientation: "h", x: top.map((c) => c.r), y: top.map((c) => clip(c.compound, 30)), marker: { color: "#338ced" },
      customdata: top.map((c) => `<b>${esc(c.compound)}</b><br>${c.kind_short}, ${c.time}, ${c.level} (${c.dose} ${c.unit})<br>r = ${c.r}`), hovertemplate: "%{customdata}<extra></extra>",
      text: top.map((c) => `${c.time}, ${c.level[0]}`), textposition: "inside", insidetextanchor: "end", textfont: { color: "#fff", size: 10 } }],
    { height: 30 + top.length * 21, margin: { l: 210, t: 10, b: 40 }, xaxis: { title: { text: "r" }, range: [0, 1] }, yaxis: { automargin: false, ticks: "" }, bargap: 0.25 },
    (p) => showPair(top[p.pointNumber]));
  };
  add(root, h("p", { class: "note" }, "Which other compounds, time points and dose levels change gene expression in the same way as a chosen condition."), controls, out);
  await draw();
};

VIEWS.link = async (root, params, current) => {
  const state = { system: OV.system[params.system] ? params.system : "rat_liver", kind: params.kind || "endpoint", key: params.key || "ALT(IU/L)", organ: params.organ || "Liver",
    finding: params.finding || "Necrosis", probe: params.probe || "", picked: params.picked || "", unit: params.unit || "groups" };
  const F = (await api("findings")).findings;
  if (!current()) return;
  const controls = h("div", { class: "controls" }), out = h("div", {});
  const query = () => ({ system: state.system, kind: state.kind, key: state.kind === "endpoint" ? state.key : "", organ: state.kind === "finding" ? state.organ : "",
    finding: state.kind === "finding" ? state.finding : "", probe: state.kind === "gene" ? state.probe : "" });
  const draw = async () => {
    const vivo = state.system === "rat_liver" || state.system === "rat_kidney";
    if (!vivo && state.kind === "finding") state.kind = "endpoint";
    const viability = (e) => e.kind === "Cell viability";
    if (state.kind === "endpoint" && (!OV.endpoint[state.key] || viability(OV.endpoint[state.key]) === vivo)) state.key = vivo ? "ALT(IU/L)" : "LDH viability(%)";
    if (state.kind === "finding") { state.organ = state.system === "rat_kidney" ? "Kidney" : "Liver"; if (!F.some((f) => f.organ === state.organ && f.finding === state.finding)) state.finding = F.find((f) => f.organ === state.organ).finding; }
    remember("link", { ...query(), picked: state.picked, unit: state.unit });
    const chip = OV.system[state.system].chip;
    put(controls, 
      labeled("Arrays", select(OV.systems.map((s) => ({ value: s.key, label: s.label })), state.system, (v) => { state.system = v; if (OV.system[v].chip !== chip) { state.probe = ""; } state.picked = ""; draw(); })),
      segmented([{ value: "endpoint", label: "an endpoint" }].concat(vivo ? [{ value: "finding", label: "a histopathology finding" }] : [], [{ value: "gene", label: "a gene" }]), state.kind, (v) => { state.kind = v; state.picked = ""; draw(); }),
      state.kind === "endpoint" ? endpointSelect(state.key, (v) => { state.key = v; state.picked = ""; draw(); }, (e) => viability(e) !== vivo) : null,
      state.kind === "finding" ? select(F.filter((f) => f.organ === state.organ).map((f) => ({ value: f.finding, label: `${f.finding} (${f.animals_dosed} dosed animals)` })), state.finding, (v) => { state.finding = v; state.picked = ""; draw(); }) : null,
      state.kind === "gene" ? geneSearch((g) => { state.probe = g.probe; state.picked = ""; draw(); }, chip, "Find a gene on the " + (chip === "rat" ? "rat" : "human") + " array") : null);
    if (state.kind === "gene" && !state.probe) { put(out, h("div", { class: "empty" }, "A gene is to be chosen in the box above.")); return; }
    let d;
    try { d = await api("track", { ...query(), n: 40 }); } catch (e) { put(out, h("p", { class: "error" }, e.message)); return; }
    if (!current()) return;
    const scatterBox = h("div", {});
    const showGene = async (g) => {
      state.picked = g.probe;
      remember("link", { ...query(), picked: state.picked, unit: state.unit });
      for (const tr of out.querySelectorAll("tr.sel")) tr.classList.remove("sel");
      for (const tr of out.querySelectorAll(`tr[data-probe="${g.probe}"]`)) tr.classList.add("sel");
      const p = await api("track/points", { system: state.system, probe: g.probe, kind: state.kind, key: query().key, organ: query().organ, finding: query().finding, other: query().probe, unit: state.unit });
      if (!current()) return;
      const chart = h("div", { class: "plot tall" });
      put(scatterBox, 
        h("h3", {}, `${p.gene.symbol || p.gene.probe} against ${d.what.label}`, h("span", { class: "sub" }, `${p.gene.name || ""} \u00B7 ${p.gene.probe}`)),
        h("div", { class: "controls" },
          segmented([{ value: "groups", label: "group by group" }, { value: "animals", label: vivo ? "animal by animal" : "sample by sample" }], state.unit, (v) => { state.unit = v; showGene(g); }),
          h("a", { href: href("gene", { chip, probe: p.gene.probe, system: state.system }) }, `${p.gene.symbol || p.gene.probe} across all compounds \u2192`)),
        chart,
        from((state.unit === "groups"
          ? `A point is a dosed group (a compound, a time point, a dose level): ${p.n.toLocaleString("en-US")} of them.`
          : `A point is one array and the ${vivo ? "animal" : "culture sample"} it is of, controls included: ${p.n.toLocaleString("en-US")} of them. Both axes are against the control group of the same test and time point.`)
          + (state.kind === "finding" && state.unit === "animals" ? " The animals of one grade are spread sideways to be seen." : "") + ` r = ${p.r == null ? "not defined" : p.r.toFixed(3)} (Pearson). A click on a point opens ` + (state.unit === "groups" ? "the compound." : `everything about that ${vivo ? "animal" : "sample"}.`)));
      // grades are whole numbers: the animals of one grade are spread sideways, so that each can be seen
      const spread = state.kind === "finding" && state.unit === "animals";
      const side = (i) => (spread ? (((i * 2654435761) % 1000) / 1000 - 0.5) * 0.6 : 0);
      const traces = LEVELS.filter((l) => p.level.includes(l)).map((level) => {
        const at = p.level.map((l, i) => (l === level ? i : -1)).filter((i) => i >= 0);
        return { type: "scattergl", mode: "markers", name: level, x: at.map((i) => p.x[i] + side(i)), y: at.map((i) => p.y[i]), at,
          marker: { color: LEVEL_COLOR[level], size: state.unit === "groups" ? 6 : 4, opacity: 0.7 },
          customdata: at.map((i) => `<b>${esc(p.compound[i])}</b>${p.sample ? "<br>" + (vivo ? "animal " : "sample ") + p.sample[i] : ""}<br>${p.time[i]}, ${level} (${p.dose[i]})<br>${signed(p.x[i])} across, ${signed(p.y[i])} up`),
          hovertemplate: "%{customdata}<extra></extra>" };
      });
      plot(chart, traces, { height: 480, legend: { orientation: "h", y: 1.02, yanchor: "bottom", x: 0 }, margin: { t: 40, l: 70 },
        xaxis: { title: { text: p.x_axis } }, yaxis: { title: { text: p.y_axis } } },
      (pt) => { const i = pt.data.at[pt.pointNumber]; if (p.sample) showAnimal(p.sample[i]); else go("compound", { name: p.compound[i], exp: p.exp[i], probe: p.gene.probe, organ: OV.system[state.system].organ }); });
    };
    const list = (rows) => {
      const t = table([{ key: "symbol", label: "Gene", class: "name", show: (g) => g.symbol || "no gene symbol" }, { key: "name", label: "Name", show: (g) => clip(g.name || "", 46) },
        { key: "probe", label: "Probe set" }, { key: "r", label: "r", num: true, show: (g) => g.r.toFixed(3) }], rows, { onRow: showGene });
      t.querySelectorAll("tbody tr").forEach((tr, i) => tr.setAttribute("data-probe", rows[i].probe));
      return h("div", { class: "scroll", style: "max-height:420px" }, t);
    };
    put(out, 
      h("h2", {}, `Genes that follow ${d.what.label}`, h("span", { class: "sub" }, `${OV.system[state.system].label} \u00B7 ${d.conditions.toLocaleString("en-US")} dosed groups`
        + (state.kind === "finding" ? ` \u00B7 the finding is in ${d.nonzero} of them` : ""))),
      d.conditions < d.conditions_all ? h("p", { class: "small" }, `${d.conditions_all - d.conditions} groups have no value for it and are left out.`) : null,
      h("div", { class: "twocol" }, h("div", {}, h("h3", {}, "Rise with it"), list(d.up)), h("div", {}, h("h3", {}, "Fall as it rises"), list(d.down))),
      from(`r: Pearson correlation, across the dosed groups, between the probe set's log2 ratio to control and ${esc(d.what.axis)}. `
        + "The 40 probe sets at each end are listed. The endpoint or finding is that of all animals of the group; the arrays are of three of them. A click on a gene draws it."),
      scatterBox);
    const first = [...d.up, ...d.down].find((g) => g.probe === state.picked) || d.up[0];
    if (first) await showGene(first);
  };
  add(root, h("p", { class: "note" }, "Which genes rise and fall, across all compounds, with a clinical pathology endpoint, a histopathology finding, or another gene: apical findings and gene expression side by side."), controls, out);
  await draw();
};
