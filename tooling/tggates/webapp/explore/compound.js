/* explore/compound.js: one compound in one kind of test, from its design to its genes. */
"use strict";

VIEWS.compound = async (root, params, current) => {
  const name = OV.byName[params.name] ? params.name : "acetaminophen";
  const compound = OV.byName[name];
  const chosen = compound.tests.find((t) => t.exp === params.exp) || compound.tests.find((t) => t.kind === "Rat.in_vivo.Single") || compound.tests[0];
  const state = { name, exp: chosen.exp, endpoint: params.endpoint || "", stat: params.stat || "log2", organ: params.organ || "",
    probe: params.probe || "", by: "max", direction: "both", clear: 1, versus: params.versus || "ALT(IU/L)" };
  const keep = () => remember("compound", { name: state.name, exp: state.exp, endpoint: state.endpoint, organ: state.organ, probe: state.probe });

  add(root, h("div", { class: "controls" },
    labeled("Compound", compoundSelect(name, (v) => go("compound", { name: v }))),
    segmented(OV.kinds.filter((k) => compound.tests.some((t) => t.kind === k.key)).map((k) => ({ value: k.key, label: k.label })), chosen.kind,
      (kind) => go("compound", { name, exp: compound.tests.find((t) => t.kind === kind).exp })),
    h("a", { href: "../catreg/?q=" + encodeURIComponent(name) }, "Categorical regression of its histopathology \u2192")));

  const T = await api("test", { exp: chosen.exp });
  if (!current()) return;
  const groupAt = {};
  for (const g of T.design) groupAt[g.time + "|" + g.level] = g;
  const levels = LEVELS.filter((l) => T.design.some((g) => g.level === l));
  const times = T.times.filter((t) => T.design.some((g) => g.time === t));
  const dosedCols = [], allCols = [];
  for (const time of times) for (const level of levels) {
    if (!groupAt[time + "|" + level]) continue;
    allCols.push({ kind: T.kind, time, level });
    if (level !== "Control") dosedCols.push({ kind: T.kind, time, level });
  }
  const doseOf = (level) => (T.design.find((g) => g.level === level) || {}).dose;
  const unit = T.in_vivo ? "animals" : "culture samples";

  // ── the design ──
  add(root, 
    h("h2", {}, T.compound, h("span", { class: "sub" }, `${T.abbreviation} \u00B7 ${T.kind_label}${T.route ? ", " + T.route.toLowerCase() : ""} \u00B7 test ${T.exp}`)),
    h("table", { class: "t design", style: "max-width: 900px" },
      h("thead", {}, h("tr", {}, h("th", {}, "Dose level"), times.map((t) => h("th", {}, (T.in_vivo ? (T.kind.endsWith("Single") ? "sacrifice at " : "sacrifice on ") : "exposed ") + t)))),
      h("tbody", {}, levels.map((level) => h("tr", {},
        h("td", {}, h("span", { class: "dot", style: `background:${LEVEL_COLOR[level]}` }), `${level}: ${doseOf(level)} ${T.unit}`),
        times.map((time) => {
          const g = groupAt[time + "|" + level];
          if (!g) return h("td", { class: "small" }, "no group");
          const arrays = [g.liver_arrays ? `${g.liver_arrays} liver` : "", g.kidney_arrays ? `${g.kidney_arrays} kidney` : ""].filter(Boolean).join(", ");
          return h("td", { title: "Group " + g.group }, `${g.n} ${unit}`, g.died ? h("span", { class: "tag bad", style: "margin-left:6px" }, `${g.died} died`) : null,
            h("span", { class: "small" }, arrays ? "arrays: " + arrays : "no arrays"));
        }))))),
    from(T.in_vivo ? "A group is five animals as a rule; three of them have arrays. An animal that died was not examined and has no terminal data."
      : "A group is two culture samples (wells), each with an array."));

  // ── body weight and food ──
  const weightDays = new Set(T.body_weight.map((w) => w.day));
  if (weightDays.size > 1) {
    const draw = (el, series, title) => plot(el, levels.map((level) => {
      const mine = series.filter((w) => w.level === level).sort((a, b) => a.day - b.day);
      return { type: "scatter", mode: "lines+markers", name: `${level} (${doseOf(level)} ${T.unit})`, x: mine.map((w) => w.day), y: mine.map((w) => w.mean),
        error_y: { type: "data", array: mine.map((w) => w.sd ?? 0), width: 0, thickness: 1 }, line: { color: LEVEL_COLOR[level], width: 2 }, marker: { size: 7 },
        customdata: mine.map((w) => `${level}, day ${w.day}: mean ${fmt(w.mean, 4)} (SD ${fmt(w.sd)}, n ${w.n})`), hovertemplate: "%{customdata}<extra></extra>" };
    }), { height: 320, xaxis: { title: { text: "Study day" } }, yaxis: { title: { text: title } }, legend: { orientation: "h", y: 1.02, yanchor: "bottom", x: 0 }, margin: { t: 40 } });
    const bw = h("div", { class: "plot" }), food = h("div", { class: "plot" });
    add(root, h("h2", {}, "Body weight" + (T.food.length ? " and food consumption" : ""), h("span", { class: "sub" }, "mean and SD by study day")),
      h("div", { class: "twocol" }, h("div", {}, bw), T.food.length ? h("div", {}, food) : null),
      from("All animals of a dose level still on study on that day, whatever their day of sacrifice; the number of animals falls after each sacrifice (hover for n). Body weight in g"
        + (T.food.length ? "; food consumption in g per animal per day, as the archive has it." : ".")));
    draw(bw, T.body_weight, "Body weight (g)");
    if (T.food.length) draw(food, T.food, "Food consumption (g/day)");
  }

  // ── weights, chemistry, hematology (or viability) ──
  if (T.apical.length) {
    const heat = h("div", { class: "plot" }), animals = h("div", { class: "plot" }), animalsNote = h("div", {});
    const drawHeat = () => {
      const k = state.stat === "log2" ? 3 : 4;
      const cell = (e, c) => { const g = groupAt[c.time + "|" + c.level]; return g && e.cells[g.group]; };
      const breaks = T.apical.map((e, i) => (i && e.kind !== T.apical[i - 1].kind ? i : -1)).filter((i) => i > 0);
      gridChart(heat, {
        rows: T.apical.map((e) => e.name), cols: dosedCols, left: 170, breaks, diverging: true, limit: state.stat === "log2" ? 1 : 100,
        bar: state.stat === "log2" ? "log2 ratio to control" : "percent change",
        z: T.apical.map((e) => dosedCols.map((c) => { const v = cell(e, c); return v ? v[k] : null; })),
        cells: T.apical.map((e) => dosedCols.map((c) => { const v = cell(e, c); return !v || v[5] == null ? "" : v[5] < 0.01 ? "\u2217\u2217" : v[5] < 0.05 ? "\u2217" : ""; })),
        hover: T.apical.map((e) => dosedCols.map((c) => {
          const v = cell(e, c), control = e.cells[(groupAt[c.time + "|Control"] || {}).group];
          if (!v) return `${e.name}: not measured`;
          return `<b>${esc(e.name)}</b>${e.full_name !== e.name ? " (" + esc(e.full_name) + ")" : ""}<br>${c.time}, ${c.level} (${doseOf(c.level)} ${T.unit})<br>`
            + `mean ${fmt(v[1], 4)} ${esc(e.unit)} (SD ${fmt(v[2])}, n ${v[0]})` + (control ? `<br>control ${fmt(control[1], 4)} (SD ${fmt(control[2])}, n ${control[0]})` : "")
            + (v[3] != null ? `<br>log2 ratio ${signed(v[3])} = ${signed(v[4], 0)}%` : "") + (v[5] != null ? `<br>Welch t test p ${fmt(v[5], 2)}` : "") + "<br><i>a click shows each animal</i>";
        })),
        onClick: (i) => { state.endpoint = T.apical[i].key; keep(); drawAnimals(true); },
      });
    };
    const drawAnimals = async (scroll) => {
      if (!state.endpoint || !T.apical.some((e) => e.key === state.endpoint)) { put(animals, h("div", { class: "empty" }, "A click on a row above shows each " + (T.in_vivo ? "animal" : "culture sample") + " for that endpoint.")); return; }
      const d = await api("test/animals", { exp: T.exp, endpoint: state.endpoint });
      if (!current()) return;
      const e = d.endpoint, values = d.rows.filter((r) => r.value != null).map((r) => r.value);
      const log = values.length && Math.min(...values) > 0 && Math.max(...values) / Math.min(...values) > 8;
      stripChart(animals, d.rows.map((r) => ({ ...r, open: T.in_vivo && !r.arrays,
        hover: `<b>${T.in_vivo ? "Animal" : "Sample"} ${r.sample}</b><br>${r.time}, ${r.level} (${r.dose} ${T.unit})<br>${esc(e.name)}: ${fmt(r.value, 5)} ${esc(e.unit)}`
          + (T.in_vivo ? (r.arrays ? `<br>arrays: ${r.arrays.replace("+", ", ")}` : "<br>no array") : "") + "<br><i>a click shows everything about it</i>" })),
      { times: T.times, yTitle: `${e.name}${e.unit ? " (" + e.unit + ")" : ""}`, log, onClick: (r) => showAnimal(r.sample) });
      const missing = d.rows.filter((r) => r.value == null).length;
      put(animalsNote, from(`<b>${esc(e.name)}</b>${e.full_name !== e.name ? ", " + esc(e.full_name) : ""}: one point per ${T.in_vivo ? "animal" : "culture sample"}; the bar is the group mean.`
        + (T.in_vivo ? " Filled points are the animals with arrays." : "") + (log ? " The scale is logarithmic." : "") + (missing ? ` ${missing} without a value (${d.rows.filter((r) => r.died).length} died).` : "")
        + ` Source: ${esc(e.source)}. <a href="${href("endpoint", { key: e.key })}">${esc(e.name)} across all compounds \u2192</a>`));
      if (scroll) animals.scrollIntoView({ behavior: "smooth", block: "nearest" });
    };
    add(root, 
      h("h2", {}, T.in_vivo ? "Body and organ weights, clinical chemistry, hematology" : "Cell viability", h("span", { class: "sub" }, "change against the time-matched control")),
      h("div", { class: "controls" }, segmented([{ value: "log2", label: "log2 ratio" }, { value: "pct", label: "percent change" }], state.stat, (v) => { state.stat = v; drawHeat(); })),
      h("div", { class: "twocol" }, h("div", {}, heat,
        from("Color: " + "the group mean against the mean of the control group of the same time point (log2 ratio: 1 = doubled; full color at a 2-fold or 100% change). "
          + "\u2217 p &lt; 0.05, \u2217\u2217 p &lt; 0.01 by Welch's t test, not adjusted for the number of comparisons. L, M, H: low, middle and high dose.")),
      h("div", {}, animals, animalsNote)));
    drawHeat();
    if (!state.endpoint && T.in_vivo) state.endpoint = "ALT(IU/L)";
    if (!state.endpoint && !T.in_vivo) state.endpoint = T.apical[0].key;
    drawAnimals(false);
  }

  // ── histopathology ──
  if (T.in_vivo) {
    const heat = h("div", { class: "plot" });
    add(root, h("h2", {}, "Histopathology", h("span", { class: "sub" }, "animals with the finding, of those examined")), heat,
      from("In a cell: animals with the finding / animals examined. Color: mean severity over the examined animals (none 0, minimal 1, slight 2, moderate 3, severe 4; present without a grade 1). "
        + "An animal with no record of a finding is taken not to have had it. C, L, M, H: control, low, middle and high dose. A click on a row opens the finding across all compounds."));
    const P = T.pathology;
    const label = (f) => clip(`${f.organ}: ${f.finding}${f.topography ? ", " + f.topography.toLowerCase() : ""}`, 52);
    const words = ["present, no grade", "minimal", "slight", "moderate", "severe"];
    gridChart(heat, {
      rows: P.map(label), cols: allCols, left: 330, rowHeight: 19, diverging: false, limit: 4, bar: "mean severity",
      breaks: P.map((f, i) => (i && f.organ !== P[i - 1].organ ? i : -1)).filter((i) => i > 0),
      empty: "No finding was recorded in liver or kidney in this test.",
      z: P.map((f) => allCols.map((c) => { const g = groupAt[c.time + "|" + c.level]; const v = f.cells[g.group]; return v ? v.severity : (g.n - g.died > 0 ? 0 : null); })),
      cells: P.map((f) => allCols.map((c) => { const g = groupAt[c.time + "|" + c.level]; const v = f.cells[g.group]; return v ? `${v.with}/${v.examined}` : ""; })),
      hover: P.map((f) => allCols.map((c) => {
        const g = groupAt[c.time + "|" + c.level], v = f.cells[g.group];
        const head = `<b>${esc(f.finding)}</b>${f.topography ? ", " + esc(f.topography.toLowerCase()) : ""} (${f.organ.toLowerCase()})<br>${c.time}, ${c.level} (${g.dose} ${T.unit})<br>`;
        if (!v) return head + `0 of ${g.n - g.died} examined` + (g.died ? `<br>${g.died} died, not examined` : "");
        return head + `${v.with} of ${v.examined} examined: ` + v.grades.map((n, i) => (n ? `${words[i]} ${n}` : "")).filter(Boolean).join(", ")
          + (v.spontaneous ? `<br>${v.spontaneous} judged spontaneous` : "") + (g.died ? `<br>${g.died} died, not examined` : "");
      })),
      onClick: (i) => go("finding", { organ: P[i].organ, finding: P[i].finding }),
    });
  }

  // ── gene expression ──
  if (T.organs.length) {
    if (!T.organs.includes(state.organ)) state.organ = T.organs[0];
    const heat = h("div", { class: "plot" }), profile = h("div", {});
    const byOptions = () => [{ value: "max", label: "any time point and dose level" }];
    const bySelect = h("span", {});
    let G = null;
    const drawGenes = async () => {
      G = await api("test/genes", { exp: T.exp, organ: state.organ, n: 40, by: state.by, direction: state.direction, clear: state.clear });
      if (!current()) return;
      put(bySelect, select(byOptions().concat(G.conds.map((c) => ({ value: c.col, label: `${c.time}, ${c.level} (${c.dose} ${c.unit})` }))), state.by,
        (v) => { state.by = v; drawGenes(); }));
      const cols = G.conds.map((c) => ({ kind: T.kind, time: c.time, level: c.level }));
      gridChart(heat, {
        rows: G.genes.map((g) => clip(g.symbol || "no gene", 18) + "  " + g.probe), cols, left: 190, diverging: true, limit: 2, bar: "log2 ratio to control",
        empty: "No probe set changes in this way.",
        z: G.genes.map((g) => g.values),
        hover: G.genes.map((g) => G.conds.map((c, j) => `<b>${esc(g.symbol || "no gene symbol")}</b> ${g.probe}<br>${esc(clip(g.name || "", 60))}<br>${c.time}, ${c.level} (${c.dose} ${c.unit})`
          + `<br>log2 ratio ${signed(g.values[j])} (${fold(g.values[j])})<br>${c.n} arrays against ${c.n_control} control arrays<br><i>a click shows each array</i>`)),
        onClick: (i) => { state.probe = G.genes[i].probe; keep(); drawProfile(true); },
      });
      if (!state.probe && G.genes.length) state.probe = G.genes[0].probe;
      drawProfile(false);
    };
    const drawProfile = async (scroll) => {
      if (!state.probe) { put(profile, ); return; }
      let d;
      try { d = await api("test/gene", { exp: T.exp, organ: state.organ, probe: state.probe, endpoint: T.in_vivo ? state.versus : (T.apical[0] || {}).key }); }
      catch (e) { state.probe = ""; put(profile, ); return; }
      if (!current()) return;
      const g = d.gene, strip = h("div", { class: "plot" }), scatter = h("div", { class: "plot" });
      const symbol = g.symbol || g.probe;
      put(profile, 
        h("h3", {}, `${symbol}`, h("span", { class: "sub" }, `${g.name || "no gene name"} \u00B7 probe set ${g.probe} \u00B7 ${state.organ.toLowerCase()}`)),
        h("div", { class: "controls" },
          h("a", { href: href("gene", { chip: g.chip, probe: g.probe }) }, `${symbol} across all compounds \u2192`),
          T.in_vivo ? labeled("Beside it, for the same animals:", endpointSelect(state.versus, (v) => { state.versus = v; drawProfile(false); }, (e) => e.kind !== "Cell viability")) : null),
        h("div", { class: "twocol" },
          h("div", {}, strip, from("One point per array: RMA log2 expression; the bar is the group mean. The log2 ratio shown elsewhere is the difference between a dosed group's bar and the control's at the same time point.")),
          h("div", {}, scatter, d.endpoint ? from(`The same ${T.in_vivo ? "animals" : "culture samples"}: the array's log2 difference from the mean of the control arrays of its time point, against the ${T.in_vivo ? "animal's" : "sample's"} own ${esc(d.endpoint.name)}. A click on a point shows everything about that ${T.in_vivo ? "animal" : "sample"}.`) : null)));
      const hover = (r) => `<b>${T.in_vivo ? "Animal" : "Sample"} ${r.sample}</b><br>${r.time}, ${r.level} (${r.dose} ${d.unit})<br>log2 expression ${fmt(r.value, 4)}`
        + (r.log2_ratio != null ? `<br>against control mean: ${signed(r.log2_ratio)}` : "") + (d.endpoint && r.endpoint != null ? `<br>${esc(d.endpoint.name)}: ${fmt(r.endpoint, 5)} ${esc(d.endpoint.unit)}` : "");
      stripChart(strip, d.rows.map((r) => ({ ...r, hover: hover(r) })), { times: d.times, yTitle: `${symbol}: log2 expression (RMA)`, onClick: (r) => showAnimal(r.sample) });
      if (d.endpoint) {
        const rows = d.rows.filter((r) => r.endpoint != null && r.log2_ratio != null);
        const values = rows.map((r) => r.endpoint), log = values.length && Math.min(...values) > 0 && Math.max(...values) / Math.min(...values) > 8;
        const symbols = { 0: "circle", 1: "square", 2: "diamond", 3: "triangle-up" };
        const traces = LEVELS.filter((l) => rows.some((r) => r.level === l)).map((level) => {
          const mine = rows.filter((r) => r.level === level);
          return { type: "scatter", mode: "markers", name: level, x: mine.map((r) => r.endpoint), y: mine.map((r) => r.log2_ratio), rows: mine,
            customdata: mine.map(hover), hovertemplate: "%{customdata}<extra></extra>",
            marker: { color: LEVEL_COLOR[level], size: 9, symbol: mine.map((r) => symbols[d.times.indexOf(r.time)]), line: { color: "#fff", width: 1 } } };
        });
        plot(scatter, traces, { height: 330, margin: { t: 40, l: 70 }, legend: { orientation: "h", y: 1.02, yanchor: "bottom", x: 0 },
          xaxis: { title: { text: `${d.endpoint.name}${d.endpoint.unit ? " (" + d.endpoint.unit + ")" : ""}` + "  \u00B7  shape: " + d.times.map((t, i) => `${["\u25CF", "\u25A0", "\u25C6", "\u25B2"][i]} ${t}`).join("  ") }, type: log ? "log" : "linear" },
          yaxis: { title: { text: `${symbol}: log2 difference from control mean` } } }, (p) => showAnimal(p.data.rows[p.pointNumber].sample));
      }
      if (scroll) profile.scrollIntoView({ behavior: "smooth", block: "nearest" });
    };
    add(root, 
      h("h2", {}, "Gene expression", h("span", { class: "sub" }, "the 40 probe sets that change most")),
      h("div", { class: "controls" },
        T.organs.length > 1 ? segmented(T.organs, state.organ, (v) => { state.organ = v; state.by = "max"; state.probe = ""; keep(); drawGenes(); }) : h("span", { class: "tag" }, T.organs[0]),
        labeled("Largest change at", bySelect),
        segmented([{ value: "both", label: "up or down" }, { value: "up", label: "up" }, { value: "down", label: "down" }], state.direction, (v) => { state.direction = v; drawGenes(); }),
        h("label", { title: "Counts a change only where every dosed array lies beyond every control array of the same time point (all above or all below); over all time points and dose levels, a probe set is ranked by its second largest such change. Without it, one animal can carry a large ratio, and a gene that differs between individual rats whatever the dose comes first." },
          h("input", { type: "checkbox", checked: !!state.clear, onchange: (e) => { state.clear = e.target.checked ? 1 : 0; drawGenes(); } }), "only clear changes: every dosed array beyond every control array"),
        h("a", { href: href("similar", { system: T.systems[state.organ] || T.systems[T.organs[0]], exp: T.exp }) }, "Compounds with a similar response \u2192")),
      heat,
      from("Color: log2 ratio of the mean of the group's arrays to the mean of the control arrays of the same time point (RMA; 1 = doubled; full color at 4-fold). L, M, H: low, middle and high dose. The box &quot;only clear changes&quot; counts a change where every dosed array lies beyond every control array of that time point, and ranks a probe set by its second largest such change when all time points and dose levels are looked at; a few genes differ between individual rats whatever the dose and can still appear. A click on a row shows each array below."),
      profile);
    await drawGenes();
  }
};
