"""
ui_api.calculation — the statistics of a study's results tables, calculated
again and shown.

  row_calculation     one row of a results table: the endpoint its marks were
                      computed on, the calculation written out step by step
                      with its formulas and the experiment's own values, and
                      each printed cell beside what is computed now.
  statistics_check    every row of every results table computed now and held
                      against the table as printed: whether the software, as
                      it is today, gives the statistics the tables print, and
                      each cell that differs.

Both are reads: nothing is written, and the tables are not changed.  The
values are given to the same functions Process uses, under the study's
method, so what is shown is the calculation that runs; the work is in
tables.worked_statistic.
"""

from __future__ import annotations

import threading

from ui_api.dataset import RESULT_PREFIX, _read
from ui_api.read_model import ReadOnlyDiskPoolStore
from ui_api.sessions import data_session
from ui_api.studies import StudyRefusal

_LOCK = threading.Lock()
_MEMO: dict[tuple, tuple] = {}


def _inputs(dtxsid: str):
    """(the endpoints as the statistics take them, the apical dataset, the
    study's statistics method), kept while the dataset and the method are the
    same."""
    from pipeline.method_profile import session_method
    from tables.worked_study import study_inputs

    session = data_session(dtxsid)
    path = session / "integrated.json"
    if not path.is_file():
        raise StudyRefusal("not_integrated", f"{dtxsid} has no combined dataset", 400,
                           {"id": dtxsid})
    method = session_method(dtxsid)
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size, method.signature())
    with _LOCK:
        if key in _MEMO:
            return _MEMO[key]
    integrated = ReadOnlyDiskPoolStore().get_integrated(dtxsid)
    if not isinstance(integrated, dict):
        raise StudyRefusal("not_integrated", f"{dtxsid} has no combined dataset", 400,
                           {"id": dtxsid})
    made = study_inputs(dtxsid, integrated)
    with _LOCK:
        if len(_MEMO) >= 8:
            _MEMO.clear()
        _MEMO[key] = made
    return made


def _concentrations(dtxsid: str) -> dict | None:
    """The study's concentration samples as the table takes them
    (tables.worked_study.study_concentrations)."""
    from tables.worked_study import study_concentrations

    return study_concentrations(data_session(dtxsid), dtxsid)


def _table(dtxsid: str, key: str) -> dict:
    data = _read(data_session(dtxsid) / f"{key}.json") if key.startswith(RESULT_PREFIX) else None
    if not isinstance(data, dict):
        raise StudyRefusal("table_not_found", f"{dtxsid} has no results table {key}", 404,
                           {"id": dtxsid, "key": key})
    return data


def row_calculation(dtxsid: str, key: str, sex: str, label: str,
                    index: int | None = None) -> dict:
    """One row's statistic, computed now and written out.  ``index``: the
    row's place among the sex's rows, for a table with rows of one label."""
    from tables.worked_statistic import work_row

    table = _table(dtxsid, key)
    endpoints, apical, stats = _inputs(dtxsid)
    concentrations = (_concentrations(dtxsid)
                      if table.get("platform") == "Tissue Concentration" else None)
    try:
        worked = work_row(endpoints, apical, stats, table, sex, label, index=index,
                          concentrations=concentrations)
    except KeyError:
        raise StudyRefusal("table_row_not_found",
                           f"{dtxsid}: table {key} has no row {label!r} for {sex}", 404,
                           {"id": dtxsid, "key": key, "row": label, "sex": sex}) from None
    return {"id": dtxsid, "key": key, "title": table.get("title"), **worked}


def statistics_check(dtxsid: str) -> dict:
    """Every row of every results table, computed now, against the tables as
    printed (tables.worked_study.check_study)."""
    from tables.worked_study import check_study

    return {"id": dtxsid, **check_study(data_session(dtxsid), dtxsid, _inputs(dtxsid))}
