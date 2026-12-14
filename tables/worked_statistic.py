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

``check_tables`` does the second for every row of every table: after a
change to the software, it says whether the statistics the software computes
now are the ones the tables print, and names each cell that differs.

Pure functions over the combined dataset, the study's method and the stored
tables (CONTEXT.md invariant 1); nothing is written.  A row whose endpoint
cannot be named by a rule of the builders (tables.row_sources) is returned
as not followed, with the reason: nothing is guessed.
"""

from __future__ import annotations

import re

from tables.worked_steps import TEST_NAMES, written_steps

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
    "own_statistics": "This table computes its statistics from each sample and its limit of "
                      "detection, in the table itself; that calculation is not written out here.",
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
    if platform == "Tissue Concentration":
        return None, "own_statistics"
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


def work_row(endpoints: list[dict], integrated: dict, stats_method, table: dict, sex: str,
             label: str, *, steps: bool = True) -> dict:
    """The statistic of the row `label` of `table` for `sex`, computed now.

    ``endpoints``: bmdx_pipe.apical_report.collect_endpoints of the dataset
    as Process gives it to the statistics; ``stats_method``: the study's
    bmdx_pipe.ntp_stats.StatsMethod."""
    from bmdx_pipe.ntp_stats import ntp_pairwise

    platform = table.get("platform")
    rows = (table.get("tables_json") or {}).get(sex)
    row = next((r for r in rows or [] if isinstance(r, dict) and r.get("label") == label
                and not r.get("is_heading") and not r.get("is_n_row")), None)
    if row is None:
        raise KeyError(label)
    endpoint, why = find_endpoint(endpoints, integrated, platform, sex, row)
    out = {"label": label, "sex": sex, "assay": platform}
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
                 tables: dict[str, dict]) -> dict:
    """Every row of every results table, computed now and held against the
    table as printed.  ``tables``: {section key: the stored section}."""
    checked = cells = 0
    differing, not_followed = [], []
    for key, table in tables.items():
        by_sex = table.get("tables_json") if isinstance(table.get("tables_json"), dict) else {}
        for sex, rows in by_sex.items():
            for row in rows if isinstance(rows, list) else []:
                if not isinstance(row, dict) or row.get("is_heading") or row.get("is_n_row"):
                    continue
                worked = work_row(endpoints, integrated, stats_method, table, sex,
                                  row.get("label"), steps=False)
                where = {"key": key, "title": table.get("title"), "sex": sex,
                         "label": row.get("label")}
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


