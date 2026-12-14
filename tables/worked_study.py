"""
tables.worked_study — the statistics check of a whole study: every row of
every results table computed now and held against the table as printed.

``tables.worked_statistic`` works a row and checks the tables it is given;
this module gathers what it needs from a study's folder, the way Process
does: the dataset as the statistics take it, the method, the concentration
samples, the stored tables.  The interface (ui_api.calculation) and the
reproducibility run (tooling.reproducibility) both ask here, so the check is
one.
"""

from __future__ import annotations

from pathlib import Path

from common.session_files import read_dict_or

RESULT_PREFIX = "bm2_"


def study_inputs(dtxsid: str, integrated: dict):
    """(the endpoints as the statistics take them, the apical dataset, the
    study's statistics method), from the combined dataset as Process gives
    it to the statistics."""
    from bmdx_pipe.apical_report import collect_endpoints
    from pipeline.method_profile import session_method
    from pipeline.processing_helpers import _drop_internal_dose, _filter_gene_expression

    method = session_method(dtxsid)
    apical = _drop_internal_dose(_filter_gene_expression(integrated))
    stats = method.stats_method()
    endpoints = collect_endpoints(apical, None, stats, method.get("apical.derived_endpoints"))
    return endpoints, apical, stats


def study_concentrations(session: Path, dtxsid: str) -> dict | None:
    """The study's concentration samples as the table takes them, per sex:
    ``{sex: {"endpoints", "rules"}}``; None when the study has none in the
    study-day layout.  Read where Process reads them: the sidecars of the
    converted concentration tables, under the study's method."""
    from pipeline.method_profile import session_method
    from tables.blood_tissue_concentration_table import (
        Rules, concentration_endpoints, is_day_layout,
    )
    from tables.table_builder_common import find_sidecar_paths, load_sidecar

    paths = find_sidecar_paths(str(session), platform="Tissue Concentration")
    sidecars = {sex: load_sidecar(path) for sex, path in (paths or {}).items()}
    sidecars = {sex: sc for sex, sc in sidecars.items() if sc}
    if not sidecars or not is_day_layout(sidecars.values()):
        return None
    rules = Rules.from_method(session_method(dtxsid))
    return {sex: {"endpoints": concentration_endpoints(sc, rules), "rules": rules}
            for sex, sc in sidecars.items()}


def stored_tables(session: Path) -> dict[str, dict]:
    """The study's results tables as stored: {section key: the section}."""
    tables = {}
    for path in sorted(Path(session).glob(f"{RESULT_PREFIX}*.json")):
        data = read_dict_or(path, None)
        if isinstance(data, dict) and isinstance(data.get("tables_json"), dict):
            tables[path.stem] = data
    return tables


def check_study(session: Path, dtxsid: str, inputs) -> dict:
    """``{tables, say, **tables.worked_statistic.check_tables(...)}``:
    ``inputs`` is ``study_inputs``'s answer (a caller may keep it)."""
    from tables.worked_statistic import check_tables

    tables = stored_tables(session)
    endpoints, apical, stats = inputs
    concentrations = (study_concentrations(session, dtxsid)
                      if any(t.get("platform") == "Tissue Concentration" for t in tables.values())
                      else None)
    result = check_tables(endpoints, apical, stats, tables, concentrations)
    n = len(result["differing"])
    if not tables:
        say = "The study has no results tables yet: they are written when the analysis is run."
    elif result["agrees"]:
        say = (f"The statistics computed now are the ones the tables print: "
               f"{result['cells_checked']} cells of {result['rows_checked']} rows, every mark "
               f"and every mean.")
    else:
        say = (f"{n} cell{'s' if n != 1 else ''} of the tables as printed "
               f"{'differ' if n != 1 else 'differs'} from what the software computes now. "
               f"Either the data or the method changed after the tables were written, or the "
               f"software computes differently than it did: each cell is listed.")
    return {"tables": len(tables), "say": say, **result}
