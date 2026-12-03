"""
pipeline.bmd_imputed — which benchmark doses rest on filled-in values.

The study team's benchmark dose analysis runs on the *modeling input*: the
study's data, in which a missing value of an animal is replaced with its dose
group's mean so that a curve can be fitted (ADR-0017, ADR-0042).  The report's
means, standard errors and statistical tests are of the measured values only;
a benchmark dose taken from the team's analysis may rest on filled-in ones.

``apply`` puts on each table row what the dataset records of that
(``integrated["_meta"]["team_analyses"]``, bmdx_pipe.team_analyses):

    row._imputed = {"count": n, "doses": [dose, …]}

for a row whose benchmark dose is the team's and whose analysis ran on at
least one filled-in value.  A row the application's own fit filled is not
marked: that fit is of the measured values.  The table builders keep it on
the row as data (tables.table_builder_common.mark_imputed_bmd), for the pages
that follow a table back.  What the report PRINTS is the customer's
imputation footnote, written per table from ``_meta["imputed_cells"]``
(tables.table_builder_common.imputation_footnote); this module adds nothing
to the printed report.
"""

from __future__ import annotations


def imputed_by_endpoint(integrated: dict | None) -> dict[tuple[str, str, str], dict]:
    """{(platform, sex, endpoint): {"count", "doses"}} for every combined
    result of the study team's analyses that ran on a filled-in value."""
    from bmdx_pipe.team_analyses import lookup_entries

    out = {}
    for r in lookup_entries(integrated):
        imputed = r.get("imputed") or {}
        if not imputed:
            continue
        doses = sorted((float(d) for d in imputed if _is_number(d)))
        out[(r.get("platform"), str(r.get("sex") or "").title(), r.get("endpoint"))] = {
            "count": sum(imputed.values()), "doses": doses}
    return out


def _is_number(value) -> bool:
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def apply(platform_tables: dict[str, dict[str, list]], integrated: dict | None) -> int:
    """Mark the rows (see the module docstring).  Returns the rows marked."""
    found = imputed_by_endpoint(integrated)
    n = 0
    for platform, sex_rows in (platform_tables or {}).items():
        for sex, rows in sex_rows.items():
            for row in rows:
                row._imputed = None
                hit = found.get((platform, str(sex).title(), row.label))
                if hit and not getattr(row, "_bmd_fill", None):
                    row._imputed = hit
                    n += 1
    return n
