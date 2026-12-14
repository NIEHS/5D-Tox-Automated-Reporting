"""
tables/blood_tissue_concentration_table.py — the study-day layout of the
internal concentration table (NIEHS-12 Tables 18/19, NIEHS-13 Tables 19/20).

    Table 19. Summary of Blood, Lung, and Liver Concentration Data for Female
    Rats Exposed to 1,4-Dichlorobenzene for Five Days

The 2025 (DTT) studies measure the test article in blood and tissues on two
study days, rather than plasma at hours after dosing (the G2 timepoint layout,
tables.tissue_concentration_table).  Rows, per sex:

    Study Day 4
      n                                  animals sampled
      Blood
        Blood concentration (ng/mL)      mean ± SE, with markers
        Normalized blood concentration [(ng/mL)/ppm]
      Liver
        …
    Study Day 5
      …

Data: the sidecar of a Tissue Concentration truth CSV whose endpoints are
"<Matrix> <analyte> Concentration" with a paired "<Matrix> <analyte> LOD"
(tooling.cebs_lab_concentration).  A value "BLOD" — or an empty value with a
limit beside it — is below the limit of detection; an empty value with no
limit means the matrix was not sampled.  Every animal with a sample counts;
the lab records no cohort.

Rules (the published tables' footnotes):

* Outliers: "values identified by the outlier test of Dixon and Massey" are
  left out (the reports' statistical methods; NIEHS staff examined each).
  Dixon's r10 ratio — gap to the nearest value over the range — is tested at
  both ends of a group of 3 to 7, values below the LOD at one-half of the LOD,
  against the α = 0.01 critical value.  This reproduces every exclusion in
  NIEHS-12 Tables 18/19 and NIEHS-13 Tables 19/20 (a lone detected value
  beside two below the LOD, ratio 1; NIEHS-13's 1,250 ng/g mouse lung, 0.9945)
  and keeps every value they keep (largest ratio 0.9868); α = 0.005 (0.994)
  would fit them too.  Larger groups are not tested.
* A group with no more than 20% of its values above the LOD is "BD"; otherwise
  values below the LOD count as one-half of the LOD.
* Mean ± SE at 3 significant figures.
* Jonckheere (trend) and Shirley or Dunn (pairwise) tests — the nonparametric
  family — on the groups with a mean, only when the control has one.  The
  control cell carries the trend marker, a treated cell its pairwise marker.
* Normalized rows divide each animal's concentration by its group's nominal
  exposure, with no statistics; not applicable to the control.  The published
  tables also normalize by the theoretical inhaled dose (mg/kg/day): a row
  above the other, built when the study has an inhaled dose table among its
  files (pipeline.pdf_data, ADR-0041) with a dose for every exposed group,
  and footnoted with the doses.  Without one those rows are not built.
* n is the animals sampled on the day; a matrix with fewer samples, or an
  outlier left out, is footnoted ("n = 2 for lung").
* Matrices in the order blood, then the tissues alphabetically.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from tables.table_builder_common import (
    add_marker_ref,
    apical_caption,
    definition_footnote,
    finalize_footnotes,
    format_dose_label,
    format_mean_se_sig,
    js_dose_key,
    legend_footnote,
    lettered_footnote,
    mean_se,
)
from tables.units import UNIT_NOT_RECORDED, recorded_units

CAPTION_TEMPLATE = "Summary of {matrices} Concentration Data for {subject} {treatment}"

_CONC = re.compile(r"^(?P<matrix>\w+)\s+(?P<analyte>.+?)\s+Concentration$")
_LIMIT_SUFFIXES = ("LOD", "LOQ")
_HOUR_ENDPOINT = re.compile(r"Plasma\s+\d+\s+Hour", re.I)
_NUMBER = re.compile(r"^-?\d*\.?\d+(?:[eE][-+]?\d+)?$")

BD = "BD"
NOT_APPLICABLE = "−"     # − (minus sign), as published
NOT_SAMPLED = "–"        # –
# Dixon's r10 critical values (Dixon and Massey), one-sided α → {group size: value}.
DIXON_R10_CRITICAL = {
    0.10: {3: 0.886, 4: 0.679, 5: 0.557, 6: 0.482, 7: 0.434},
    0.05: {3: 0.941, 4: 0.765, 5: 0.642, 6: 0.560, 7: 0.507},
    0.01: {3: 0.988, 4: 0.889, 5: 0.780, 6: 0.698, 7: 0.637},
    0.005: {3: 0.994, 4: 0.926, 5: 0.821, 6: 0.740, 7: 0.680},
}


@dataclass(frozen=True)
class Rules:
    """The internal-dose rules of the study's method profile (internal_dose.*,
    ADR-0027): the values the module docstring describes for ntp-5day-2025."""
    sig_figs: int
    bd_share: float | None            # BD unless MORE than this share is detected; None: no BD
    dixon: dict | None                # {group size: critical value}; None: no outlier test
    pairwise: str                     # "shirley_or_dunn" | "williams_or_dunnett" | "none"
    stats: object                     # bmdx_pipe.ntp_stats.StatsMethod (thresholds)

    @classmethod
    def from_method(cls, method) -> "Rules":
        outliers = method.get("internal_dose.outliers")
        dixon = None
        if outliers and outliers.get("test") != "none":
            dixon = DIXON_R10_CRITICAL.get(outliers["alpha"])
            if dixon is None:
                from pipeline.method_profile import MethodProfileError
                raise MethodProfileError(
                    f"internal_dose.outliers.alpha {outliers['alpha']}: Dixon r10 critical "
                    f"values are tabulated for {sorted(DIXON_R10_CRITICAL)}")
        return cls(sig_figs=method.get("internal_dose.sig_figs"),
                   bd_share=method.get("internal_dose.bd_if_detected_share_at_most"),
                   dixon=dixon,
                   pairwise=method.get("internal_dose.pairwise"),
                   stats=method.internal_dose_stats_method())


def is_day_layout(sidecars) -> bool:
    """True when the sidecars hold matrix concentrations with a paired limit
    column and no plasma-hour endpoints (the G2 timepoint layout)."""
    endpoints = {o.get("endpoint", "") for sc in sidecars
                 for a in (sc or {}).get("animals", {}).values() for o in a.get("observations", [])}
    if any(_HOUR_ENDPOINT.search(e) for e in endpoints):
        return False
    return any(_CONC.match(e) and _limit_endpoint(e, endpoints) for e in endpoints)


def concentration_label(matrix: str, unit: str) -> str:
    return f"{matrix} concentration ({unit})"


def normalized_label(matrix: str, unit: str, dose_unit: str) -> str:
    return f"Normalized {matrix.lower()} concentration [({unit})/{dose_unit}]"


def _limit_endpoint(conc_endpoint: str, endpoints) -> str | None:
    stem = conc_endpoint[: -len("Concentration")]
    return next((stem + s for s in _LIMIT_SUFFIXES if stem + s in endpoints), None)


def _matrix_order(matrix: str) -> tuple[int, str]:
    return (0 if matrix.lower() == "blood" else 1, matrix.lower())


def _day_number(day: str) -> int:
    m = re.search(r"(\d+)", day or "")
    return int(m.group(1)) if m else 10**6


def _samples(sidecar: dict) -> tuple[dict, dict, list[str], dict]:
    """({day: {dose: {matrix: [(value, limit)]}}}, {day: {dose: n}}, matrices in
    data order, {matrix: concentration endpoint}).  value is a float, or None
    below the limit; animals not sampled for a matrix are absent."""
    by_day: dict = {}
    n: dict = {}
    matrices: list[str] = []
    endpoint_of: dict[str, str] = {}
    for rec in sidecar.get("animals", {}).values():
        dose = float(rec["dose"])
        obs = rec.get("observations", [])
        endpoints = {o.get("endpoint", "") for o in obs}
        limits = {(o.get("day"), o.get("endpoint")): o.get("value") for o in obs}
        sampled_days = set()
        for o in obs:
            m = _CONC.match(o.get("endpoint", ""))
            limit_ep = _limit_endpoint(o.get("endpoint", ""), endpoints) if m else None
            if not limit_ep:
                continue
            matrix, day = m.group("matrix").title(), o.get("day", "")
            if matrix not in endpoint_of:
                matrices.append(matrix)
                endpoint_of[matrix] = o["endpoint"]
            value = (o.get("value") or "").strip()
            limit = (limits.get((day, limit_ep)) or "").strip()
            if _NUMBER.match(value):
                sample = (float(value), limit)
            elif limit and (not value or value.upper().startswith(("BLOD", "BLOQ"))):
                sample = (None, limit)
            else:
                continue                                  # not sampled
            by_day.setdefault(day, {}).setdefault(dose, {}).setdefault(matrix, []).append(sample)
            sampled_days.add(day)
        for day in sampled_days:
            n.setdefault(day, {})[dose] = n.get(day, {}).get(dose, 0) + 1
    return by_day, n, matrices, endpoint_of


def _dixon_outlier(values: list[float], critical: dict | None,
                   said: dict | None = None) -> int | None:
    """Index of the value Dixon's r10 test flags at either end, or None.
    ``said`` receives what the test computed: whether a group of this size is
    tested, the two ratios and the critical value."""
    crit = (critical or {}).get(len(values))
    order = sorted(range(len(values)), key=values.__getitem__)
    spread = values[order[-1]] - values[order[0]] if values else 0.0
    if said is not None:
        said.update({"n": len(values), "critical": crit, "spread": spread,
                     "tested": crit is not None and spread > 0})
    if crit is None or spread <= 0:
        return None
    high = (values[order[-1]] - values[order[-2]]) / spread
    low = (values[order[1]] - values[order[0]]) / spread
    if said is not None:
        said.update({"high": high, "low": low, "highest": values[order[-1]],
                     "next_highest": values[order[-2]], "lowest": values[order[0]],
                     "next_lowest": values[order[1]]})
    if max(high, low) <= crit:
        return None
    return order[-1] if high >= low else order[0]


@dataclass
class PreparedGroup:
    """One dose group's samples of a matrix on a day, made ready for the mean
    and the tests by the method's internal-dose rules, with everything the
    rules computed on the way: the one account of the preparation, read by
    the table and by the calculation written out for a statistician."""
    samples: list[tuple]              # (value, or None below the limit; the limit as recorded)
    filled: list[float]               # each sample's value, one below the limit at half of it
    detected: list[bool]              # whether each sample is above its limit
    dixon: dict                       # what the outlier test computed (_dixon_outlier's `said`)
    outlier: int | None               # the index of the sample left out, or None
    detected_kept: int                # samples above the limit, the outlier aside
    kept: int                         # samples, the outlier aside
    bd_share: float | None            # the rule: BD unless more than this share is detected
    values: list[float] | None        # what the mean is computed from; None: the group is BD

    @property
    def outliers(self) -> int:
        return int(self.outlier is not None)

    @property
    def below_detection(self) -> bool:
        return self.values is None


def prepare_group(samples: list[tuple], rules: Rules) -> PreparedGroup:
    """A group's samples by the rules: a value below the limit at half the
    limit; at most one outlier left out (Dixon's test); the group BD when no
    more than the rule's share of what is left is above the limit."""
    filled = [(v if v is not None else float(lim) / 2, v is not None) for v, lim in samples]
    said: dict = {}
    out = _dixon_outlier([v for v, _ in filled], rules.dixon, said)
    kept = [x for i, x in enumerate(filled) if i != out]
    detected_kept = sum(det for _, det in kept)
    below = rules.bd_share is not None and detected_kept <= rules.bd_share * len(kept)
    return PreparedGroup(
        samples=list(samples), filled=[v for v, _ in filled], detected=[d for _, d in filled],
        dixon=said, outlier=out, detected_kept=detected_kept, kept=len(kept),
        bd_share=rules.bd_share, values=None if below else [v for v, _ in kept])


def _group_values(samples: list[tuple], rules: Rules) -> tuple[list[float] | None, int]:
    """(the values a group's mean is computed from, or None when it is BD;
    the number of outliers left out)."""
    group = prepare_group(samples, rules)
    return group.values, group.outliers


def concentration_endpoints(sidecar: dict, rules: Rules) -> list[dict]:
    """The concentration endpoints of one sex's sidecar as the table and its
    statistics take them, in the table's order (study day, then blood and the
    tissues alphabetically): per day and matrix

        {"day", "day_number", "matrix", "endpoint", "doses", "control",
         "animals": {dose: animals sampled on the day},
         "groups": {dose: PreparedGroup, or None where the matrix was not sampled},
         "tested": {dose: values} of the groups with a mean, or None when the
                   endpoint is not tested (no test in the method, no control
                   group, or the control without a mean)}

    The one place a sidecar's samples become the groups of the table: the
    table builder and the written-out calculation both read it."""
    from pipeline.method_profile import family_of

    family = family_of(rules.pairwise)
    by_day, n_by_day, matrices, endpoint_of = _samples(sidecar)
    doses = sorted({float(a["dose"]) for a in sidecar["animals"].values()})
    control = doses[0] if doses and doses[0] == 0 else None
    out = []
    for day in sorted(by_day, key=_day_number):
        for matrix in sorted(matrices, key=_matrix_order):
            groups = {}
            for d in doses:
                samples = by_day[day].get(d, {}).get(matrix, [])
                groups[d] = prepare_group(samples, rules) if samples else None
            control_group = groups.get(control) if control is not None else None
            tested = None
            if family and control_group is not None and control_group.values:
                tested = {d: g.values for d, g in groups.items() if g is not None and g.values}
            out.append({
                "day": day, "day_number": _day_number(day), "matrix": matrix,
                "endpoint": endpoint_of[matrix], "doses": doses, "control": control,
                "animals": dict(n_by_day[day]), "groups": groups, "family": family,
                "tested": tested,
            })
    return out


def test_endpoint(endpoint: dict, rules: Rules, trace: dict | None = None):
    """The trend and pairwise tests of a concentration endpoint
    (bmdx_pipe.ntp_stats.PairwiseResult), or None when it is not tested."""
    from bmdx_pipe.ntp_stats import ntp_pairwise

    if endpoint["tested"] is None:
        return None
    return ntp_pairwise(endpoint["tested"], endpoint["family"],
                        control_dose=endpoint["control"], method=rules.stats, trace=trace)


test_endpoint.__test__ = False      # a function of the table, not a test to collect


def _fmt(values: list[float], sig_figs: int) -> str:
    m, s = mean_se(values)
    return format_mean_se_sig(m, s, sig_figs)


_COUNT_WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")


def _count(n: int, noun: str) -> str:
    return f"{_COUNT_WORDS[n] if n < len(_COUNT_WORDS) else n} {noun}{'' if n == 1 else 's'}"


def _short_note(shorts: list[tuple[str, int, int]], n: int, outliers_noted: bool = True) -> str:
    """The note on a group short of samples for some matrices: per (n, reason),
    the matrices joined, as NIEHS-12/13 word it.  ``shorts`` is
    [(matrix, n used, outliers left out)]; ``n`` the animals sampled.
    ``outliers_noted`` False: only the samples not received ("" when none)."""
    sentences = []
    groups: dict[tuple[int, bool], list[str]] = {}
    for matrix, short, outliers in shorts:
        if outliers and not outliers_noted:
            continue
        groups.setdefault((short, bool(outliers)), []).append(matrix)
    for (short, outlier), matrices in groups.items():
        sentences.append(f"n = {short} for {' and '.join(matrices)}.")
        if outlier and len(matrices) == 1:
            sentences.append("One animal was identified as an outlier and thus excluded from "
                             "analysis.")
        elif outlier:
            sentences.append(f"{' and '.join(f'one animal for {m}' for m in matrices).capitalize()} "
                             "were identified as outliers and thus excluded from analysis.")
        else:
            sentences.append(f"No samples were received for {_count(n - short, 'animal')}.")
    return " ".join(sentences)


def build_day_layout_table(sidecar_data: dict[str, dict], compound_name: str,
                           dose_unit: str, design: dict | None, method,
                           inhaled_dose: dict | None = None) -> dict:
    """The study-day concentration table (module docstring) from {sex: sidecar},
    under the study's resolved method (pipeline.method_profile.MethodSettings).

    ``inhaled_dose``: the study's theoretical inhaled dose —
    ``{"unit": "mg/kg/day", "doses": {group: dose}, "printed": {group: "1.64"}}``
    (pipeline.pdf_data) — or None."""
    from pipeline.method_profile import marker_legend, statistics_sentence

    rules = Rules.from_method(method)

    units = recorded_units(sidecar_data.values(), lambda ep: bool(_CONC.match(ep)))
    serialized: dict[str, list[dict]] = {}
    all_matrices: list[str] = []
    limits: dict[str, set[str]] = {}
    n_notes: dict[str, str] = {}      # note text -> footnote id
    without: dict[str, str] = {}      # note text -> its words without the outliers
    # A note on a whole kind of cell is marked where it first applies, as the
    # books mark it: the statistics, the 0-group BD rule, "not applicable".
    first_marked: set[str] = set()
    inhaled = dict((inhaled_dose or {}).get("doses") or {})
    inhaled_unit = (inhaled_dose or {}).get("unit")
    inhaled_groups: list[float] = []
    matrix_units: dict[str, str] = {}

    def mark_first(row: dict, cell: str, fid: str) -> None:
        if fid not in first_marked:
            add_marker_ref(row, cell, fid)
            first_marked.add(fid)
    any_marker = any_bd = control_bd = any_stats = any_normalized = any_outlier = False

    for sex in ("Male", "Female"):
        sc = sidecar_data.get(sex)
        if not sc:
            continue
        endpoints = concentration_endpoints(sc, rules)
        if not endpoints:
            continue
        all_matrices += [m for m in dict.fromkeys(_samples(sc)[2]) if m not in all_matrices]
        doses, control = endpoints[0]["doses"], endpoints[0]["control"]
        days = list(dict.fromkeys(e["day"] for e in endpoints))
        n_by_day = {e["day"]: e["animals"] for e in endpoints}
        rows: list[dict] = []

        def row(label, values=None, **flags):
            rows.append({"label": label, "doses": doses, "values": values or {}, **flags})

        for day in days:
            row(f"Study Day {_day_number(day)}", is_heading=True)
            row("n", {js_dose_key(d): str(n_by_day[day].get(d) or NOT_SAMPLED) for d in doses},
                is_n_row=True)
            n_row = rows[-1]
            short_by_dose: dict[float, list[tuple[str, int, int]]] = {}
            for endpoint in (e for e in endpoints if e["day"] == day):
                matrix = endpoint["matrix"]
                unit = (units.get(endpoint["endpoint"])
                        or UNIT_NOT_RECORDED.format(what="concentration"))
                matrix_units[matrix] = unit
                values_by_dose = {}
                for d in doses:
                    group = endpoint["groups"][d]
                    for _, lim in (group.samples if group else []):
                        limits.setdefault(matrix, set()).add(lim)
                    values_by_dose[d] = group.values if group else []
                    outliers = group.outliers if group else 0
                    short = (len(group.samples) if group else 0) - outliers
                    any_outlier = any_outlier or bool(outliers)
                    if short < n_by_day[day].get(d, 0):
                        short_by_dose.setdefault(d, []).append(
                            (matrix.lower(), short, outliers))

                markers: dict[float, str] = {}
                result = test_endpoint(endpoint, rules)
                if result is not None:
                    any_stats = True
                    markers[control] = rules.stats.marker(result.jonckheere_p)
                    markers.update({d: rules.stats.marker(p) for d, p in result.pairwise_p.items()})
                elif control is not None and values_by_dose.get(control) is None:
                    control_bd = True

                # By the inhaled dose only when every exposed group has one:
                # a row with a gap would state a dose the study does not.
                by_inhaled = bool(inhaled_unit) and all(
                    inhaled.get(d) for d in doses if d != control)
                cells, normalized, per_inhaled = {}, {}, {}
                for d in doses:
                    v = values_by_dose[d]
                    dk = js_dose_key(d)
                    if v is None:
                        cells[dk] = BD
                        any_bd = True
                    elif not v:
                        cells[dk] = NOT_SAMPLED
                    else:
                        cells[dk] = _fmt(v, rules.sig_figs) + markers.get(d, "")
                        any_marker = any_marker or bool(markers.get(d))
                    if d == control:
                        normalized[dk] = per_inhaled[dk] = NOT_APPLICABLE
                    else:
                        normalized[dk] = cells[dk] if not v else _fmt([x / d for x in v],
                                                                      rules.sig_figs)
                        if by_inhaled:
                            per_inhaled[dk] = cells[dk] if not v else _fmt(
                                [x / inhaled[d] for x in v], rules.sig_figs)
                row(matrix, is_heading=True)
                # The animals behind each value, for what compares the table
                # with another's (pipeline.pdf_compare); no surface prints it.
                counted = {js_dose_key(d): len(v) for d, v in values_by_dose.items() if v}
                row(concentration_label(matrix, unit), cells, sig_figs=rules.sig_figs,
                    n=counted)
                # The notes on a row's analysis sit on it (NIEHS-12/13): the
                # statistics on its label, the 0-group BD rule on that BD.
                if markers:
                    mark_first(rows[-1], "label", "stats_method")
                if control is not None and values_by_dose.get(control) is None:
                    mark_first(rows[-1], js_dose_key(control), "control_bd")
                if by_inhaled and any(d != control for d in doses):
                    inhaled_groups += [d for d in doses if d != control and d not in inhaled_groups]
                    row(normalized_label(matrix, unit, f"({inhaled_unit})"),
                        per_inhaled, sig_figs=rules.sig_figs, n=counted)
                    add_marker_ref(rows[-1], "label", "inhaled_dose")
                    add_marker_ref(rows[-1], "label", "normalized")
                    if control is not None:
                        mark_first(rows[-1], js_dose_key(control), "not_applicable")
                if any(d != control for d in doses):
                    any_normalized = True
                    row(normalized_label(matrix, unit, dose_unit),
                        normalized, sig_figs=rules.sig_figs, n=counted)
                    add_marker_ref(rows[-1], "label", "normalized")
                    if control is not None:
                        mark_first(rows[-1], js_dose_key(control), "not_applicable")
            # A group short of samples: one note on its n ("3^h"), its
            # matrices joined ("n = 2 for liver and lung. No samples were
            # received for one animal.").
            # A note naming an outlier also carries its words without them
            # (``without_outliers``, "" when nothing is left), for a book that
            # does not note outlier exclusions (apply_table_notes).
            for d, shorts in short_by_dose.items():
                text = _short_note(shorts, n_by_day[day][d])
                add_marker_ref(n_row, js_dose_key(d), n_notes.setdefault(text, f"n_{len(n_notes)}"))
                if any(o for _, _, o in shorts):
                    without[text] = _short_note(shorts, n_by_day[day][d], outliers_noted=False)
        serialized[sex] = rows

    if not serialized:
        return {}

    footnotes: list[dict] = []
    if any_marker:
        footnotes.append(legend_footnote(
            f"Statistical significance for an exposed group indicates a significant pairwise "
            f"test compared to the 0 {dose_unit} group. Statistical significance for the "
            f"0 {dose_unit} group indicates a significant trend test."))
        footnotes.append(legend_footnote(marker_legend(method)))
    share = f"{rules.bd_share:.0%}" if rules.bd_share is not None else None
    if any_bd:
        footnotes.append(definition_footnote(
            f"BD = below detection; group did not have more than {share} of its values above "
            "the limit of detection (LOD)."))
    # The notes on the whole table are marked on its header ("Endpoint^a,b").
    footnotes.append(lettered_footnote("Data are presented as mean ± standard error.",
                                       "data_format", target="header"))
    lod_text = "; ".join(
        f"LOD for {m.lower()} = {' or '.join(sorted(limits[m]))} "
        f"{units.get(_endpoint_unit_key(sidecar_data, m), '') or ''}".rstrip()
        for m in sorted(limits, key=_matrix_order))
    substitution = ("one-half of the LOD was substituted for values below the LOD"
                    if share is None else
                    f"If over {share} of the animals in a group were above the limit of detection "
                    "(LOD), one-half of the LOD was substituted for values below the LOD")
    footnotes.append(lettered_footnote(
        f"{substitution[0].upper()}{substitution[1:]}. {lod_text}.", "lod_rule", target="header"))
    if any_outlier:
        footnotes.append(lettered_footnote(
            "Values identified by the outlier test of Dixon and Massey were excluded from "
            "analysis.", "outliers"))
    if any_stats:
        footnotes.append(lettered_footnote(statistics_sentence(method, rules.pairwise),
                                           "stats_method", target="cells"))
    if control_bd:
        footnotes.append(lettered_footnote(
            f"When the 0 {dose_unit} group did not have over {share} of its values above the "
            "LOD, no mean or standard error was calculated, and no statistical analysis was "
            "performed.", "control_bd", target="cells"))
    if inhaled_groups:
        printed = (inhaled_dose or {}).get("printed") or {}
        groups = sorted(inhaled_groups)
        footnotes.append(lettered_footnote(
            f"Theoretical inhaled doses estimated for the "
            f"{_series([format_dose_label(d, dose_unit) for d in groups])} {dose_unit} groups are "
            f"{_series([str(printed.get(d) or f'{inhaled[d]:,}') for d in groups])} "
            f"{inhaled_unit}, respectively.", "inhaled_dose", target="cells"))
    if any_normalized:
        # With an inhaled dose, the four published tables' sentence (NIEHS-12
        # Tables 18, 19; NIEHS-13 Tables 19, 20), its units the data's.
        blood = matrix_units.get("Blood")
        tissue = {u for m, u in matrix_units.items() if m != "Blood"}
        measured = (f"in either {blood} for blood or {next(iter(tissue))} for tissues "
                    if blood and len(tissue) == 1 else "")
        by = (f"{measured}by either the theoretical inhaled dose ({inhaled_unit}) or nominal "
              f"exposure concentration ({dose_unit})" if inhaled_groups else
              f"by the nominal exposure ({dose_unit})")
        footnotes.append(lettered_footnote(
            "Normalized concentrations were calculated by dividing the measured concentration "
            f"{by}. No statistical analysis was performed on "
            "normalized endpoints.", "normalized", target="cells"))
        # Marked on the cell, so it says only what the cell means.
        footnotes.append(lettered_footnote("Not applicable.", "not_applicable", target="cells"))
    for text, fid in n_notes.items():
        footnotes.append(lettered_footnote(text, fid, target="cells"))
        if text in without:
            footnotes[-1]["without_outliers"] = without[text]
    finalize_footnotes(footnotes, serialized)

    matrices_phrase = _series([m.title() for m in all_matrices])
    caption = apical_caption(CAPTION_TEMPLATE.replace("{matrices}", matrices_phrase),
                             serialized, compound_name, design)
    days = sorted({r["label"] for rows in serialized.values() for r in rows
                   if r.get("is_heading") and r["label"].startswith("Study Day")}, key=_day_number)
    day_numbers = [str(_day_number(d)) for d in days]
    summary = (f"{_series([m.lower() for m in all_matrices]).capitalize()} concentrations of "
               f"{compound_name} were measured on study day{'s' if len(days) > 1 else ''} "
               f"{_series(day_numbers)}.")
    return {
        "title": "Tissue Concentration",
        "caption": caption,
        "compound": compound_name,
        "dose_unit": dose_unit,
        "first_col_header": "Endpoint",
        "table_data": serialized,
        "footnotes": footnotes,
        "table_type": "pharmacokinetic",
        "summary": summary,
    }


def _endpoint_unit_key(sidecar_data: dict, matrix: str) -> str:
    """The concentration endpoint of `matrix` (the units map's key)."""
    for sc in sidecar_data.values():
        for ep in (sc or {}).get("units") or {}:
            m = _CONC.match(ep)
            if m and m.group("matrix").title() == matrix:
                return ep
    return ""


def _series(items: list[str]) -> str:
    """"Blood", "Blood and Lung", "Blood, Lung, and Liver" (serial comma)."""
    if len(items) <= 2:
        return " and ".join(items)
    return ", ".join(items[:-1]) + ", and " + items[-1]
