"""tables/worked_statistic.py — the statistic of one row of a results table,
calculated again and written out, and held against the table as printed.

For a row of a results table (a ``bm2_<slug>`` section) this finds the
endpoint the row's marks were computed on, gives its values to the same
function Process uses (bmdx_pipe.ntp_stats.ntp_pairwise, on the endpoints
bmdx_pipe.apical_report.collect_endpoints makes), asks it for the trace of
the calculation, and returns:

  * the calculation as steps with formulas and the experiment's values
    (tables.worked_steps), for a statistician to read;
  * each cell of the row as printed beside the mark and the mean computed
    now, and whether they agree.

The internal concentration table is computed from each sample and its limit
of detection, not from the dataset's endpoints.  Its rows are followed
through tables.blood_tissue_concentration_table.concentration_endpoints, the
one account of how its groups are prepared, and the written-out calculation
starts with that preparation: the values below the limit, the outlier test,
the groups below detection.

``check_tables`` does the second for every row of every table: after a
change to the software, it says whether the statistics the software computes
now are the ones the tables print, and names each cell that differs.

Pure functions over the combined dataset, the study's method and the stored
tables (CONTEXT.md invariant 1); nothing is written.  A row whose endpoint
cannot be named by a rule of the builders (tables.row_sources) is returned
as not followed, with the reason: nothing is guessed.
"""

from __future__ import annotations

import math
import re

from tables.worked_steps import TEST_NAMES, not_tested_step, preparation_steps, written_steps

# Why a row's statistic is not written out, in words.
NOT_FOLLOWED = {
    "heading": "The row is a heading or a count of animals: it has no statistic.",
    "no_rule": "No rule of the table's builder names the endpoint of the dataset this row "
               "is built from, so its calculation cannot be shown.",
    "no_experiment": "The dataset holds no experiment of this assay and sex: the table is "
                     "not computed from an endpoint, so it has no statistic of this kind.",
    "no_endpoint": "The endpoint this row is built from is not among the endpoints the "
                   "statistics ran on (an endpoint without a control group is not tested).",
    "several": "More than one experiment of this assay and sex holds an endpoint of this "
               "name, so the one the row was computed from cannot be told.",
    "no_concentrations": "The study's concentration samples could not be read, so the "
                         "calculation of this row cannot be shown.",
    "no_test_in_table": "This table prints means only: no test is run on its rows.",
    "normalized": "A normalized row is each animal's concentration divided by its group's "
                  "exposure. It carries no statistic of its own; the row above it does.",
}

_MARK = re.compile(r"(\*{1,2})\s*$")
_NUMBER = re.compile(r"^\s*([-−]?[\d,]*\.?\d+)")


def _dose_key(d: float) -> str:
    from tables.table_builder_common import js_dose_key
    return js_dose_key(d)


def experiments_of(integrated: dict, platform: str | None, sex: str) -> list[dict]:
    """The dataset's experiments of an assay and sex (as the experiment's
    description records them)."""
    out = []
    for exp in integrated.get("doseResponseExperiments") or []:
        desc = exp.get("experimentDescription") or {}
        if not isinstance(desc, dict):
            continue
        if desc.get("platform") == platform and str(desc.get("sex") or "").lower() == sex.lower():
            out.append(exp)
    return out


def tested_name(platform: str | None, label: str, endpoint_names: list[str]) -> str | None:
    """The name the statistics know the row's endpoint by: the recorded
    endpoint, or the derived one (a relative organ weight, a derived protein
    endpoint).  None when no rule of the builders names it."""
    from bmdx_pipe.apical_report import relative_endpoint_name
    from tables.row_sources import row_sources

    source = row_sources(platform, label, endpoint_names)
    if source is None:
        return None
    if not source["how"] or platform == "Body Weight":
        return source["endpoints"][0]
    if platform == "Organ Weight":
        return relative_endpoint_name(source["endpoints"][0])
    return label        # a derived clinical chemistry endpoint is named as its row


def _printed(cell) -> dict:
    """A printed cell: its text, its mark, and its leading number if it has one."""
    text = "" if cell is None else str(cell).replace(" ", " ")
    mark = _MARK.search(text)
    number = _NUMBER.match(text)
    value = None
    if number:
        try:
            value = float(number.group(1).replace(",", "").replace("−", "-"))
        except ValueError:
            value = None
    return {"text": text, "mark": mark.group(1) if mark else "", "mean": value}


def _decimals(text: str) -> int:
    number = _NUMBER.match(text)
    if not number or "." not in number.group(1):
        return 0
    return len(number.group(1).split(".")[1])


def _cells(row: dict, trace: dict, result, marker) -> list[dict]:
    """Each dose of the row: what is printed, what is computed now, and
    whether they agree (the mark exactly; the mean to the printed precision)."""
    values = row.get("values") if isinstance(row.get("values"), dict) else {}
    computed_means = {d: (sum(v) / len(v) if v else None)
                      for d, v in zip(trace["doses"], trace["values"])}
    computed_means.update({d: None for d, _ in trace["left_out"]})
    control = trace["doses"][0] if trace.get("tested") else None
    cells = []
    for d in row.get("doses") or sorted(computed_means):
        d = float(d)
        printed = _printed(values.get(_dose_key(d)))
        if not trace.get("tested"):
            mark = ""
        elif d == control:
            mark = marker(result.jonckheere_p)
        else:
            mark = marker(result.pairwise_p.get(d))
        mean = computed_means.get(d)
        differs = []
        if printed["mark"] != mark:
            differs.append("mark")
        if printed["mean"] is not None and mean is not None:
            # equal to the precision the cell prints, with room for the rounding of a half
            if abs(printed["mean"] - mean) > 0.5 * 10 ** -_decimals(printed["text"]) + 1e-9:
                differs.append("mean")
        elif printed["mean"] is not None and mean is None and d not in dict(trace["left_out"]):
            differs.append("mean")
        cells.append({
            "dose": d, "printed": printed["text"], "printed_mark": printed["mark"],
            "computed_mark": mark, "computed_mean": mean,
            "p": (None if not trace.get("tested") else result.jonckheere_p if d == control
                  else result.pairwise_p.get(d)),
            "test": (None if not trace.get("tested") else "Jonckheere's test" if d == control
                     else TEST_NAMES.get(result.method) if d in result.pairwise_p else None),
            "differs": differs,
        })
    return cells


def find_endpoint(endpoints: list[dict], integrated: dict, platform: str | None, sex: str,
                  row: dict) -> tuple[dict | None, str | None]:
    """(the tested endpoint of the row, None) or (None, why it is not followed)."""
    if row.get("is_heading") or row.get("is_n_row"):
        return None, "heading"
    experiments = experiments_of(integrated, platform, sex)
    if not experiments:
        return None, "no_experiment"
    names = [str((pr.get("probe") or {}).get("id")) for e in experiments
             for pr in e.get("probeResponses") or []]
    name = tested_name(platform, str(row.get("label") or ""), names)
    if name is None:
        return None, "no_rule"
    of = {e.get("name") for e in experiments}
    found = [e for e in endpoints if e["exp_name"] in of and e["probe_name"] == name]
    if not found:
        return None, "no_endpoint"
    if len(found) > 1:
        return None, "several"
    return found[0], None


def _row_at(table: dict, sex: str, label: str, index: int | None) -> tuple[list, int]:
    """(the rows of the sex, the place of the row): the row at `index` when it
    carries `label`, else the first row of that label.  KeyError when the
    table has no such row (it was written again since the page was read)."""
    rows = (table.get("tables_json") or {}).get(sex)
    rows = rows if isinstance(rows, list) else []

    def is_it(r) -> bool:
        return (isinstance(r, dict) and r.get("label") == label
                and not r.get("is_heading") and not r.get("is_n_row"))
    if index is not None:
        if 0 <= index < len(rows) and is_it(rows[index]):
            return rows, index
        raise KeyError(label)
    place = next((i for i, r in enumerate(rows) if is_it(r)), None)
    if place is None:
        raise KeyError(label)
    return rows, place


def _concentration_endpoint(concentrations: dict | None, sex: str, rows: list,
                            place: int) -> tuple[dict | None, str | None]:
    """(the concentration endpoint of the row at `place`, None) or (None, why
    not).  The row's study day and matrix are the headings above it, as the
    table builder lays them out."""
    from tables.blood_tissue_concentration_table import _day_number

    label = str(rows[place].get("label") or "")
    if label.startswith("Normalized"):
        return None, "normalized"
    headings = [str(r.get("label") or "") for r in rows[:place]
                if isinstance(r, dict) and r.get("is_heading")]
    day = next((h for h in reversed(headings) if h.startswith("Study Day")), None)
    if day is None:
        return None, "no_test_in_table"          # the layout by hours: means only
    if not concentrations or sex not in concentrations:
        return None, "no_concentrations"
    matrix = headings[-1]
    found = [e for e in concentrations[sex]["endpoints"]
             if e["day_number"] == _day_number(day) and e["matrix"] == matrix]
    return (found[0], None) if len(found) == 1 else (None, "no_endpoint")


def _printed_value(text: str) -> float | None:
    return _printed(text)["mean"]


def _work_concentration(out: dict, concentrations: dict | None, sex: str, rows: list,
                        place: int, steps: bool) -> dict:
    """A row of the internal concentration table: its samples prepared by the
    method's rules, tested, and held against the row as printed."""
    from tables.blood_tissue_concentration_table import BD, NOT_SAMPLED, test_endpoint

    endpoint, why = _concentration_endpoint(concentrations, sex, rows, place)
    if endpoint is None:
        return {**out, "followed": False, "why": why, "why_words": NOT_FOLLOWED[why]}
    rules = concentrations[sex]["rules"]
    row = rows[place]
    trace: dict = {}
    result = test_endpoint(endpoint, rules, trace)
    values = row.get("values") if isinstance(row.get("values"), dict) else {}
    sig = row.get("sig_figs") or rules.sig_figs
    cells = []
    for d in endpoint["doses"]:
        group = endpoint["groups"][d]
        printed = _printed(values.get(_dose_key(d)))
        text = printed["text"].strip()
        mark = ""
        if result is not None:
            mark = rules.stats.marker(result.jonckheere_p if d == endpoint["control"]
                                      else result.pairwise_p.get(d))
        differs = []
        if group is None or group.below_detection:
            mean, expected = None, (NOT_SAMPLED if group is None else BD)
            if text != expected:
                differs.append("mean")
            if printed["mark"]:
                differs.append("mark")
        else:
            mean = sum(group.values) / len(group.values)
            if printed["mark"] != mark:
                differs.append("mark")
            # equal to the significant figures the table prints
            unit = 10 ** (math.floor(math.log10(abs(mean))) - sig + 1) if mean else 0.0
            if printed["mean"] is None or abs(printed["mean"] - mean) > 0.5 * unit + 1e-12:
                differs.append("mean")
        tested = result is not None and group is not None and not group.below_detection
        cells.append({
            "dose": d, "printed": printed["text"], "printed_mark": printed["mark"],
            "computed_mark": mark, "computed_mean": mean,
            "computed_text": None if mean is not None else expected,
            "p": (None if not tested else result.jonckheere_p if d == endpoint["control"]
                  else result.pairwise_p.get(d)),
            "test": (None if not tested else "Jonckheere's test" if d == endpoint["control"]
                     else TEST_NAMES.get(result.method)),
            "differs": differs,
        })
    out.update({
        "followed": True,
        "experiment": f"Study day {endpoint['day_number']}", "endpoint": endpoint["endpoint"],
        "tested": result is not None,
        "trend_p": result.jonckheere_p if result is not None else None,
        "direction": (result.direction or None) if result is not None else None,
        "test": TEST_NAMES.get(result.method) if result is not None else None,
        "cells": cells, "agrees": not any(c["differs"] for c in cells),
    })
    if steps:
        written = preparation_steps(endpoint)
        if result is None:
            control = endpoint["groups"].get(endpoint["control"]) if endpoint["control"] is not None else None
            written.append(not_tested_step(
                "The method names no test for the internal concentrations." if not endpoint["family"]
                else "The study has no control group for this matrix on this day."
                if control is None
                else "The control group is below detection, so it has no mean: neither the "
                     "trend nor a pairwise test is run, and the row carries no marks."))
        else:
            written += written_steps(trace)
        out["steps"] = written
    return out


def work_row(endpoints: list[dict], integrated: dict, stats_method, table: dict, sex: str,
             label: str, *, index: int | None = None, concentrations: dict | None = None,
             steps: bool = True) -> dict:
    """The statistic of the row `label` of `table` for `sex`, computed now.

    ``endpoints``: bmdx_pipe.apical_report.collect_endpoints of the dataset
    as Process gives it to the statistics; ``stats_method``: the study's
    bmdx_pipe.ntp_stats.StatsMethod.  ``index``: the row's place among the
    sex's rows, where a label is not enough to tell it (the concentration
    table has a row of the same label under each study day).
    ``concentrations``: for the internal concentration table,
    ``{sex: {"endpoints": concentration_endpoints(...), "rules": Rules}}``."""
    from bmdx_pipe.ntp_stats import ntp_pairwise

    platform = table.get("platform")
    rows, place = _row_at(table, sex, label, index)
    row = rows[place]
    out = {"label": label, "sex": sex, "assay": platform, "index": place}
    if platform == "Tissue Concentration":
        return _work_concentration(out, concentrations, sex, rows, place, steps)
    endpoint, why = find_endpoint(endpoints, integrated, platform, sex, row)
    if endpoint is None:
        return {**out, "followed": False, "why": why, "why_words": NOT_FOLLOWED[why]}
    trace: dict = {}
    result = ntp_pairwise(endpoint["groups_by_dose"], endpoint["family"], control_dose=0.0,
                          method=stats_method, trace=trace)
    cells = _cells(row, trace, result, stats_method.marker)
    out.update({
        "followed": True,
        "experiment": endpoint["exp_name"], "endpoint": endpoint["probe_name"],
        "tested": bool(trace.get("tested")),
        "trend_p": result.jonckheere_p if trace.get("tested") else None,
        "direction": result.direction or None,
        "test": TEST_NAMES.get(result.method),
        "cells": cells,
        "agrees": not any(c["differs"] for c in cells),
    })
    if steps:
        out["steps"] = written_steps(trace)
    return out


def check_tables(endpoints: list[dict], integrated: dict, stats_method,
                 tables: dict[str, dict], concentrations: dict | None = None) -> dict:
    """Every row of every results table, computed now and held against the
    table as printed.  ``tables``: {section key: the stored section}."""
    checked = cells = 0
    differing, not_followed = [], []
    for key, table in tables.items():
        by_sex = table.get("tables_json") if isinstance(table.get("tables_json"), dict) else {}
        for sex, rows in by_sex.items():
            for place, row in enumerate(rows if isinstance(rows, list) else []):
                if not isinstance(row, dict) or row.get("is_heading") or row.get("is_n_row"):
                    continue
                worked = work_row(endpoints, integrated, stats_method, table, sex,
                                  row.get("label"), index=place,
                                  concentrations=concentrations, steps=False)
                where = {"key": key, "title": table.get("title"), "sex": sex,
                         "label": row.get("label")}
                if not worked["followed"] and worked["why"] == "normalized":
                    continue        # no statistic of its own: the row above carries it
                if not worked["followed"]:
                    not_followed.append({**where, "why": worked["why"],
                                         "why_words": worked["why_words"]})
                    continue
                checked += 1
                cells += len(worked["cells"])
                for cell in worked["cells"]:
                    if cell["differs"]:
                        differing.append({**where, **{k: cell[k] for k in (
                            "dose", "printed", "printed_mark", "computed_mark",
                            "computed_mean", "differs")}})
    return {"rows_checked": checked, "cells_checked": cells, "differing": differing,
            "not_followed": not_followed, "agrees": not differing}


