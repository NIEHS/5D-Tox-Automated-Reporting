"""tables/worked_steps.py — a statistic written out: the trace of one
endpoint's NTP statistics (bmdx_pipe.ntp_stats, ``trace=``) as the steps a
statistician reads, each with its formula and the experiment's own values.

The numbers are the trace's: the values the tests computed with, not a second
calculation.  The only arithmetic here is the display of a formula's parts
(a sum written out term by term), and every such part is checked in the tests
to combine into the traced value.

The formulas are the ones of docs/code-guide/09-the-formulas.md, in plain
characters so that a page needs no mathematics renderer.  The words address
nobody and are in American spelling.
"""

from __future__ import annotations

import math

TEST_NAMES = {"williams": "Williams' test", "dunnett": "Dunnett's test",
              "shirley": "Shirley's test", "dunn": "Dunn's test"}
FAMILY_WORDS = {
    "parametric": "parametric (Williams or Dunnett): body and organ weights",
    "nonparametric": "nonparametric (Shirley or Dunn): clinical pathology",
}


def num(x: float | None, digits: int = 6) -> str:
    """A number as written in a step: up to `digits` significant figures."""
    if x is None:
        return "not computed"
    if isinstance(x, float) and not math.isfinite(x):
        return "infinite"
    if float(x) == int(x) and abs(x) < 1e15:
        return str(int(x))
    return f"{x:.{digits}g}"


def pval(p: float | None) -> str:
    if p is None:
        return "not computed"
    return "1" if p >= 1 else f"{p:.4g}"


def dose(d: float) -> str:
    return num(d)


def _line(label: str, formula: str | None = None, values: str | None = None,
          result: str | None = None) -> dict:
    """One line of a step: what is computed, its formula, the formula with
    the experiment's values, and the result."""
    return {"label": label, "formula": formula, "values": values, "result": result}


def _sum(terms: list[str]) -> str:
    return " + ".join(terms) if terms else "0"


def _marker_words(trace: dict) -> str:
    return (f"* marks p ≤ {num(trace['alpha'])} and ** marks p ≤ {num(trace['alpha_strong'])}")


# ---------------------------------------------------------------------------
# Jonckheere
# ---------------------------------------------------------------------------

def jonckheere_parts(j: dict) -> dict:
    """The sums inside the variance's three terms, from the group sizes and
    the sizes of the tied sets, as the formulas write them."""
    ns, ties, n = j["ns"], j["ties"], j["n"]
    return {
        "n_term": n * (n - 1) * (2 * n + 5),
        "group_term": sum(x * (x - 1) * (2 * x + 5) for x in ns),
        "tie_term": sum(t * (t - 1) * (2 * t + 5) for t in ties),
        "group_3": sum(x * (x - 1) * (x - 2) for x in ns),
        "tie_3": sum(t * (t - 1) * (t - 2) for t in ties),
        "group_2": sum(x * (x - 1) for x in ns),
        "tie_2": sum(t * (t - 1) for t in ties),
    }


def _jonckheere(trace: dict) -> dict:
    j, doses = trace["jonckheere"], trace["doses"]
    n = j["n"]
    parts = jonckheere_parts(j)
    lines = [
        _line("For each pair of groups, lower dose first: the number of pairs of animals in "
              "which the animal of the higher dose has the larger value; a tie counts one half",
              None,
              "; ".join(f"{dose(doses[a])} and {dose(doses[b])}: {num(c)}" for a, b, c in j["pairs"])),
        _line("The statistic: the sum of those counts", "J = Σ counts",
              _sum([num(c) for _, _, c in j["pairs"]]), num(j["j"])),
        _line("Its mean when there is no trend", "E[J] = (N² − Σ nᵢ²) / 4",
              f"({n}² − ({_sum([f'{x}²' for x in j['ns']])})) / 4", num(j["mean"])),
        _line("Values shared by more than one animal (ties)", None,
              ("sets of " + ", ".join(str(t) for t in j["ties"]) + " animals") if j["ties"]
              else "none: no two animals have the same value"),
        _line("First term of the variance",
              "A = [N(N−1)(2N+5) − Σ nᵢ(nᵢ−1)(2nᵢ+5) − Σ t(t−1)(2t+5)] / 72",
              f"[{parts['n_term']} − {parts['group_term']} − {parts['tie_term']}] / 72",
              num(j["term_a"])),
        _line("Second term (zero when N ≤ 2)",
              "B = [Σ nᵢ(nᵢ−1)(nᵢ−2)] · [Σ t(t−1)(t−2)] / [36 N(N−1)(N−2)]",
              (f"[{parts['group_3']}] · [{parts['tie_3']}] / [36 · {n} · {n - 1} · {n - 2}]"
               if n > 2 else "N ≤ 2"), num(j["term_b"])),
        _line("Third term", "C = [Σ nᵢ(nᵢ−1)] · [Σ t(t−1)] / [8 N(N−1)]",
              f"[{parts['group_2']}] · [{parts['tie_2']}] / [8 · {n} · {n - 1}]", num(j["term_c"])),
        _line("The variance, corrected for ties", "Var[J] = A + B + C",
              f"{num(j['term_a'])} + {num(j['term_b'])} + {num(j['term_c'])}", num(j["variance"])),
    ]
    if j["z"] is None:
        lines.append(_line("The variance is zero: there is no trend to test", None, None, "p = 1"))
    else:
        lines += [
            _line("The standardized statistic", "z = (J − E[J]) / √Var[J]",
                  f"({num(j['j'])} − {num(j['mean'])}) / √{num(j['variance'])}", num(j["z"])),
            _line("Its two-sided p-value", "p = 2 · (1 − Φ(|z|))",
                  f"2 · (1 − Φ({num(abs(j['z']))}))", pval(j["p"])),
            _line("The direction of the trend", "UP when z > 0, DOWN when z < 0", None,
                  j["direction"] or "none (z = 0)"),
        ]
    return {"heading": "The trend: Jonckheere's test",
            "words": "Every tested endpoint gets this test. Its p-value marks the control "
                     "cell of the table and decides which pairwise test is used.",
            "lines": lines}


# ---------------------------------------------------------------------------
# The pairwise tests
# ---------------------------------------------------------------------------

_HOW = {
    "simulation": "from {draws} simulated experiments of this exact design with no effect "
                  "(the group sizes {ns}{df}); the seed is derived from the design, so the "
                  "value is the same on every run",
    "student_t": "from Student's t distribution with {nu} degrees of freedom (one treatment "
                 "group in the step: exact)",
    "normal": "from the standard normal distribution (one treatment group in the step: exact)",
}


def _probability_words(step: dict, ns: list[int], df: float, draws: int) -> str:
    return _HOW[step["how"]].format(
        draws=f"{draws:,}", ns=", ".join(str(x) for x in ns),
        df="" if math.isinf(df) else f"; {num(df)} degrees of freedom", nu=num(df))


def _direction_words(sign: float, what: str) -> str:
    if sign < 0:
        return (f"The trend is DOWN, so every value is multiplied by −1 first and the test looks "
                f"for an increase; the {what} below are of the values so changed.")
    return "The trend is UP: the test looks for an increase."


def _step_down(doses: list[float], steps: list[dict], alpha: float) -> dict:
    last = steps[-1]
    if last["significant"]:
        words = "Every step was significant: the test reached the lowest dose."
    else:
        below = [dose(d) for d in doses[1:last["group"]]]
        words = (f"The step at {dose(doses[last['group']])} is not significant "
                 f"(p > {num(alpha)}): the test stops there"
                 + (f", and the lower doses ({', '.join(below)}) get p = 1." if below else "."))
    return _line("Stepping down from the highest dose", None, None, words)


def _williams(trace: dict) -> dict:
    w, doses = trace["pairwise"], trace["doses"]
    ns = w["ns"]
    lines = [
        _line("The mean of each group", "x̄ᵢ", "; ".join(
            f"{dose(d)}: {num(m)}" for d, m in zip(doses, w["means"]))),
        _line("The pooled variance within groups, over all groups that entered",
              "s² = Σᵢ Σₐ (xᵢₐ − x̄ᵢ)² / ν,   ν = N − (number of groups)",
              f"({_sum([num(s) for s in w['sums_of_squares']])}) / {num(w['df'])}", num(w["s2"])),
    ]
    for step in w["steps"]:
        i = step["group"]
        at = f"at {dose(doses[i])}"
        lines += [
            _line(f"Step {at}: the weighted average of the means from each group u up to "
                  f"this one", "Σᵥ nᵥ x̄ᵥ / Σᵥ nᵥ,  v = u … i",
                  "; ".join(f"from {dose(doses[u])}: {num(avg)}" for u, avg in step["candidates"])),
            _line(f"Step {at}: the estimate of the group's mean under an ordered response",
                  "Mᵢ = the largest of those averages", None, num(step["estimate"])),
        ]
        if step["t"] is None:
            lines.append(_line(f"Step {at}: the variance within groups is zero", None, None,
                               f"p = {pval(step['p'])}"))
            continue
        lines += [
            _line(f"Step {at}: the statistic", "tᵢ = (Mᵢ − x̄₀) / √(s² (1/nᵢ + 1/n₀))",
                  f"({num(step['estimate'])} − {num(step['control'])}) / "
                  f"√({num(w['s2'])} · (1/{ns[i]} + 1/{ns[0]}))", num(step["t"])),
            _line(f"Step {at}: the probability of a statistic at least this large when there "
                  f"is no effect", "P(Tᵢ ≥ tᵢ)",
                  _probability_words(step, ns[: i + 1], w["df"], w["draws"]),
                  pval(step["one_sided"])),
            _line(f"Step {at}: the p-value, one-sided and then doubled (the scale NTP reports on)",
                  "pᵢ = min(1, 2 · P(Tᵢ ≥ tᵢ))", f"min(1, 2 · {pval(step['one_sided'])})",
                  pval(step["p"])),
        ]
    lines.append(_step_down(doses, w["steps"], w["alpha"]))
    return {"heading": "Each dose against the control: Williams' test",
            "words": _direction_words(w["sign"], "means"), "lines": lines}


def _shirley(trace: dict) -> dict:
    s, doses = trace["pairwise"], trace["doses"]
    lines = []
    for step in s["steps"]:
        i, ns, n = step["group"], step["ns"], step["n"]
        at = f"at {dose(doses[i])}"
        lines += [
            _line(f"Step {at}: the values of the groups up to this dose are ranked together "
                  f"({n} animals; animals with the same value share the average of their ranks). "
                  f"The mean rank of each group", "R̄ᵥ",
                  "; ".join(f"{dose(d)}: {num(r)}" for d, r in zip(doses, step["mean_ranks"]))),
            _line(f"Step {at}: the variance of a rank, corrected for ties",
                  "Vᵢ = Nᵢ(Nᵢ+1)/12 − Σ(t³ − t) / (12 (Nᵢ − 1))",
                  f"{n} · {n + 1} / 12 − {num(step['tie_term'])} / (12 · {n - 1})",
                  num(step["variance"])),
            _line(f"Step {at}: the weighted average of the mean ranks from each group u up to "
                  f"this one", "Σᵥ nᵥ R̄ᵥ / Σᵥ nᵥ,  v = u … i",
                  "; ".join(f"from {dose(doses[u])}: {num(avg)}" for u, avg in step["candidates"])),
            _line(f"Step {at}: the estimate under an ordered response",
                  "Mᵢ = the largest of those averages", None, num(step["estimate"])),
        ]
        if step["t"] is None:
            lines.append(_line(f"Step {at}: the variance is zero", None, None,
                               f"p = {pval(step['p'])}"))
            continue
        lines += [
            _line(f"Step {at}: the statistic", "tᵢ = (Mᵢ − R̄₀) / √(Vᵢ (1/nᵢ + 1/n₀))",
                  f"({num(step['estimate'])} − {num(step['control'])}) / "
                  f"√({num(step['variance'])} · (1/{ns[i]} + 1/{ns[0]}))", num(step["t"])),
            _line(f"Step {at}: the probability of a statistic at least this large when there "
                  f"is no effect (Williams' distribution, the variance known)", "P(Tᵢ ≥ tᵢ)",
                  _probability_words(step, ns, math.inf, s["draws"]), pval(step["one_sided"])),
            _line(f"Step {at}: the p-value, one-sided and then doubled",
                  "pᵢ = min(1, 2 · P(Tᵢ ≥ tᵢ))", f"min(1, 2 · {pval(step['one_sided'])})",
                  pval(step["p"])),
        ]
    lines.append(_step_down(doses, s["steps"], s["alpha"]))
    return {"heading": "Each dose against the control: Shirley's test "
                       "(with Williams' 1986 modification)",
            "words": _direction_words(s["sign"], "ranks") + " The ranks are computed again at "
                     "every step, over the groups still in the test.",
            "lines": lines}


def _dunnett(trace: dict) -> dict:
    d, doses = trace["pairwise"], trace["doses"]
    if d.get("identical"):
        return {"heading": "Each dose against the control: Dunnett's test",
                "words": "Every value of the endpoint is the same: every p-value is 1.",
                "lines": []}
    ns = d["ns"]
    lines = [
        _line("The mean of each group", "x̄ᵢ", "; ".join(
            f"{dose(x)}: {num(m)}" for x, m in zip(doses, d["means"]))),
        _line("The pooled variance within groups",
              "s² = Σᵢ Σₐ (xᵢₐ − x̄ᵢ)² / ν,   ν = N − (number of groups)",
              f"({_sum([num(s) for s in d['sums_of_squares']])}) / {num(d['df'])}", num(d["s2"])),
    ]
    for c in d["comparisons"]:
        i = c["group"]
        lines += [
            _line(f"{dose(doses[i])} against the control: the statistic",
                  "tᵢ = (x̄ᵢ − x̄₀) / √(s² (1/nᵢ + 1/n₀))",
                  f"({num(d['means'][i])} − {num(d['means'][0])}) / "
                  f"√({num(d['s2'])} · (1/{ns[i]} + 1/{ns[0]}))", num(c["t"])),
            _line(f"{dose(doses[i])} against the control: the two-sided p-value",
                  f"the probability, with no effect, that the largest |t| among the "
                  f"{len(d['comparisons'])} comparisons is at least |tᵢ|",
                  f"the {len(d['comparisons'])}-variate Student t with {num(d['df'])} degrees of "
                  f"freedom and the correlations the shared control gives (SciPy, fixed seed)",
                  pval(c["p"])),
        ]
    return {"heading": "Each dose against the control: Dunnett's test",
            "words": "Two-sided, each treatment group against the control.", "lines": lines}


def _dunn(trace: dict) -> dict:
    d, doses = trace["pairwise"], trace["doses"]
    ns, n, k = d["ns"], d["n"], d["k"]
    lines = [
        _line(f"All groups are ranked together once ({n} animals; animals with the same value "
              f"share the average of their ranks). The mean rank of each group", "R̄ᵢ",
              "; ".join(f"{dose(x)}: {num(r)}" for x, r in zip(doses, d["mean_ranks"]))),
        _line("The variance of a rank, corrected for ties",
              "V = N(N+1)/12 − Σ(t³ − t) / (12 (N − 1))",
              f"{n} · {n + 1} / 12 − {num(d['tie_term'])} / (12 · {n - 1})", num(d["variance"])),
    ]
    if not d["comparisons"]:
        lines.append(_line("The variance is zero", None, None, "every p-value is 1"))
    for c in d["comparisons"]:
        i = c["group"]
        lines += [
            _line(f"{dose(doses[i])} against the control: the statistic",
                  "zᵢ = (R̄ᵢ − R̄₀) / √(V (1/nᵢ + 1/n₀))",
                  f"({num(d['mean_ranks'][i])} − {num(d['mean_ranks'][0])}) / "
                  f"√({num(d['variance'])} · (1/{ns[i]} + 1/{ns[0]}))", num(c["z"])),
            _line(f"{dose(doses[i])} against the control: the p-value, two-sided and multiplied "
                  f"by the number of treatment groups (Bonferroni)",
                  "pᵢ = min(1, k · 2 · (1 − Φ(|zᵢ|)))",
                  f"min(1, {k} · {pval(c['unadjusted'])})", pval(c["p"])),
        ]
    return {"heading": "Each dose against the control: Dunn's test",
            "words": "A rank test of each treatment group against the control.", "lines": lines}


_PAIRWISE = {"williams": _williams, "shirley": _shirley, "dunnett": _dunnett, "dunn": _dunn}


# ---------------------------------------------------------------------------
# The whole calculation
# ---------------------------------------------------------------------------

def _entered(trace: dict) -> dict:
    lines = [_line(f"{dose(d)}: {len(v)} animal{'s' if len(v) != 1 else ''}", None,
                   ", ".join(num(x) for x in v))
             for d, v in zip(trace["doses"], trace["values"])]
    for d, n in trace["left_out"]:
        why = ("no animal has a value" if n == 0 else
               f"{n} animal{'s' if n != 1 else ''}: fewer than the {trace['min_group_n']} "
               f"a treatment group needs to enter the tests")
        lines.append(_line(f"{dose(d)}: left out of the tests", None, why))
    return {"heading": "The values that entered the tests",
            "words": "One value per animal, by dose group. A missing value is not entered. "
                     "A treatment group with too few animals is shown in the table and left "
                     "out of the tests.",
            "lines": lines}


def _selection(trace: dict) -> dict:
    j = trace["jonckheere"]
    limit = num(trace["trend_select_p"])
    family = trace["family"]
    with_trend, without = (("Williams' test", "Dunnett's test") if family == "parametric"
                           else ("Shirley's test", "Dunn's test"))
    chosen = TEST_NAMES[trace["method"]]
    because = (f"p = {pval(j['p'])} ≤ {limit}, with a direction" if trace["trend_selected"]
               else f"p = {pval(j['p'])} > {limit}" if j["direction"]
               else f"p = {pval(j['p'])}: there is no trend")
    return {"heading": "Which pairwise test is used",
            "words": f"The family of tests comes from the kind of endpoint: "
                     f"{FAMILY_WORDS.get(family, family)}. Within the family, the test that "
                     f"is sensitive to a trend ({with_trend}) is used when Jonckheere's "
                     f"p-value is at most {limit}; otherwise {without}.",
            "lines": [_line("The trend test's p-value against the limit", None, because, chosen)]}


def _sample_words(value, limit) -> str:
    return num(value) if value is not None else f"below the limit ({limit})"


def preparation_steps(endpoint: dict) -> list[dict]:
    """How the samples of a concentration endpoint become the groups of the
    table (tables.blood_tissue_concentration_table.concentration_endpoints):
    the values below the limit, the outlier test, and the groups below
    detection.  One step each, a line or more per dose group."""
    groups = [(d, g) for d, g in endpoint["groups"].items()]
    recorded, outliers, detection = [], [], []
    for d, g in groups:
        if g is None:
            recorded.append(_line(f"{dose(d)}: not sampled", None, "no sample of this matrix"))
            continue
        recorded.append(_line(
            f"{dose(d)}: {len(g.samples)} sample{'s' if len(g.samples) != 1 else ''}",
            "x = LOD / 2 for a sample below its limit of detection (LOD)" if not all(g.detected)
            else None,
            ", ".join(_sample_words(v, lim) for v, lim in g.samples),
            None if all(g.detected) else ", ".join(num(v) for v in g.filled)))
        x = g.dixon
        if not x.get("tested"):
            why = ("every value is the same" if x.get("critical") is not None
                   else f"a group of {x.get('n')} is not tested (the test is for 3 to 7 values)")
            outliers.append(_line(f"{dose(d)}: no outlier test", None, why))
        else:
            outliers.append(_line(
                f"{dose(d)}: the gap at each end over the range",
                "r(high) = (x₍ₙ₎ − x₍ₙ₋₁₎) / (x₍ₙ₎ − x₍₁₎),   r(low) = (x₍₂₎ − x₍₁₎) / (x₍ₙ₎ − x₍₁₎)",
                f"r(high) = ({num(x['highest'])} − {num(x['next_highest'])}) / {num(x['spread'])} "
                f"= {num(x['high'], 4)};   r(low) = ({num(x['next_lowest'])} − {num(x['lowest'])}) "
                f"/ {num(x['spread'])} = {num(x['low'], 4)}",
                (f"{num(g.filled[g.outlier])} is left out: its ratio exceeds the critical value "
                 f"{num(x['critical'])} for {x['n']} values" if g.outlier is not None else
                 f"nothing is left out: neither ratio exceeds the critical value "
                 f"{num(x['critical'])} for {x['n']} values")))
        if g.bd_share is None:
            continue
        limit = f"{g.bd_share:.0%}"
        detection.append(_line(
            f"{dose(d)}: the share of the values above the limit, the outlier aside",
            f"below detection (BD) unless more than {limit} are above the limit",
            f"{g.detected_kept} of {g.kept}",
            ("BD: the group has no mean and does not enter the tests" if g.below_detection
             else "enters with its values")))
    steps = [{"heading": "The samples as recorded, and the values below the limit",
              "words": "One sample per animal. A sample below its limit of detection enters "
                       "as half the limit.",
              "lines": recorded},
             {"heading": "Outliers: Dixon's test",
              "words": "In a group of 3 to 7 values, the value at the end with the larger "
                       "ratio is left out when that ratio exceeds the critical value of Dixon "
                       "and Massey. At most one value per group is left out.",
              "lines": outliers}]
    if detection:
        steps.append({"heading": "Groups below detection",
                      "words": "After the outlier test, a group is printed as BD when too few "
                               "of its values are above the limit.",
                      "lines": detection})
    return steps


def not_tested_step(why: str) -> dict:
    return {"heading": "Not tested", "words": why, "lines": []}


def written_steps(trace: dict) -> list[dict]:
    """The calculation of one endpoint's statistics as steps: each a heading,
    a sentence or two, and lines of {label, formula, values, result}."""
    if not trace.get("tested"):
        return [_entered(trace), {
            "heading": "Not tested",
            "words": "The tests need a control group and at least one treatment group with "
                     "enough animals. This endpoint has not both, so it carries no marks.",
            "lines": []}]
    return [_entered(trace), _jonckheere(trace), _selection(trace),
            _PAIRWISE[trace["method"]](trace),
            {"heading": "What the table marks",
             "words": f"The control cell carries the mark of the trend test; each dose cell "
                      f"the mark of its pairwise test: {_marker_words(trace)}.",
             "lines": []}]
