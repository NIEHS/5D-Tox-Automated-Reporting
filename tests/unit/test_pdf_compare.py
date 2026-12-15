"""What the application computed is held against what a package's PDF states
of the same thing, cell by cell (pipeline.pdf_compare)."""

import json

from pipeline import pdf_compare
from pipeline.pdf_compare import compare_concentration


def _summary(**change):
    cell = lambda text, n=3, sig="": {  # noqa: E731
        "mean": float(text.split(" ± ")[0]), "sem": float(text.split(" ± ")[1]),
        "n": n, "sig": sig, "text": text}
    rows = [
        {"label": "Blood Concentration (ng/mL)", "matrix": "Blood", "unit": "ng/mL",
         "basis": "measured", "cells": [{"code": "BD"}, cell("152 ± 11.0", sig="*"),
                                        cell("1400 ± 70.2", n=2, sig="**")]},
        {"label": "Normalized Blood Concentration ((ng/mL)/(mg/kg))", "matrix": "Blood",
         "unit": "(ng/mL)/(mg/kg)", "basis": "per_dose",
         "cells": [{"code": "NA"}, cell("92.8 ± 6.70"), cell("85.6 ± 4.29", n=2)]},
        {"label": "Normalized Blood Concentration ((ng/mL)/ppm)", "matrix": "Blood",
         "unit": "(ng/mL)/ppm", "basis": "per_concentration",
         "cells": [{"code": "NA"}, cell("152 ± 11.0"), cell("140 ± 7.02", n=2)]},
    ]
    return {"tables": [{"sex": "Female", "study_day": 4, "dose_groups": [0.0, 1.0, 10.0],
                        "rows": rows}], **change}


def _table(**cells):
    """The computed table, as the builder gives it ({sex: rows})."""
    n = {"1": 3, "10": 2}
    rows = [
        {"label": "Study Day 4", "values": {}, "is_heading": True},
        {"label": "n", "values": {"0": "3", "1": "3", "10": "3"}, "is_n_row": True},
        {"label": "Blood", "values": {}, "is_heading": True},
        {"label": "Blood concentration (ng/mL)", "n": n,
         "values": {"0": "BD", "1": "152 ± 11.0*", "10": "1,400 ± 70.2**"}},
        {"label": "Normalized blood concentration [(ng/mL)/(mg/kg/day)]", "n": n,
         "values": {"0": "−", "1": "92.8 ± 6.70", "10": "85.6 ± 4.29"}},
        {"label": "Normalized blood concentration [(ng/mL)/ppm]", "n": n,
         "values": {"0": "−", "1": "152 ± 11.0", "10": "140 ± 7.02"}},
    ]
    for (row, group), value in cells.items():
        rows[row]["values"][group] = value
    return {"Female": rows}


def _at(table, row, group, value):
    return _table(**{}) if value is None else _change(table, row, group, value)


def _change(table, row, group, value):
    table["Female"][row]["values"][group] = value
    return table


def test_a_table_that_is_the_summarys_agrees_in_every_cell():
    got = compare_concentration(_table(), _summary())
    assert got == {"cells": 9, "same": 9, "printed_otherwise": [], "differences": []}


def test_another_value_a_mark_or_a_count_is_each_named():
    table = _change(_table(), 3, "1", "153 ± 11.0*")       # another mean
    table = _change(table, 3, "10", "1,400 ± 70.2*")        # another mark
    table["Female"][5]["n"] = {"1": 3, "10": 3}                        # another count
    got = compare_concentration(table, _summary())
    kinds = [(d["kind"], d["basis"], d["group"], d["computed"], d["stated"])
             for d in got["differences"]]
    assert kinds == [("value", "measured", 1.0, "153 ± 11.0", "152 ± 11.0"),
                     ("mark", "measured", 10.0, "*", "**"),
                     ("n", "per_concentration", 10.0, 3, 2)]
    assert (got["cells"], got["same"]) == (9, 6)


def test_the_same_numbers_printed_with_other_figures_are_listed_apart():
    got = compare_concentration(_change(_table(), 4, "1", "92.8 ± 6.7"), _summary())
    assert got["differences"] == [] and got["same"] == 8
    [one] = got["printed_otherwise"]
    assert (one["computed"], one["stated"], one["basis"]) == ("92.8 ± 6.7", "92.8 ± 6.70", "per_dose")


def test_a_value_where_the_other_has_none_is_a_difference_of_state():
    got = compare_concentration(_change(_table(), 3, "0", "0.4 ± 0.1"), _summary())
    [one] = got["differences"]
    assert (one["kind"], one["computed"], one["stated"]) == ("state", "0.4 ± 0.1", "BD")
    got = compare_concentration(_change(_table(), 3, "1", "BD"), _summary())
    assert [(d["kind"], d["stated"]) for d in got["differences"]] == [("state", "152 ± 11.0")]


def test_a_row_or_a_group_one_of_the_two_lacks_is_missing():
    table = _table()
    del table["Female"][4]                                   # no mg/kg/day row computed
    del table["Female"][3]["values"]["10"]                    # a group not computed
    table["Female"] += [{"label": "Liver", "values": {}, "is_heading": True},
                        {"label": "Liver concentration (ng/g)", "values": {"0": "BD"}}]
    got = compare_concentration(table, _summary())
    said = [(d["matrix"], d["basis"], d.get("group"), d["say"]) for d in got["differences"]]
    assert said == [("Blood", "measured", 10.0, "the application has no such group"),
                    ("Blood", "per_dose", None, "the application computed no such row"),
                    ("Liver", "measured", None, "the summary has no such row")]


def test_process_keeps_the_comparison_and_withdraws_it_with_the_summary(tmp_path):
    (tmp_path / "pdf_data.json").write_text(json.dumps({"files": {"PA48.pdf": {
        "kind": "tissue_concentration", "content_hash": "h", "header": {}, "data": _summary()}}}))
    got = pdf_compare.record_concentration_comparison(tmp_path, _table())
    assert (got["cells"], got["same"]) == (9, 9)
    kept = pdf_compare.load(tmp_path)["tissue_concentration"]
    assert (kept["against"], kept["content_hash"], kept["differences"]) == ("PA48.pdf", "h", [])

    (tmp_path / "pdf_data.json").unlink()
    assert pdf_compare.record_concentration_comparison(tmp_path, _table()) is None
    assert pdf_compare.load(tmp_path) is None


# --- what a person reads of it, and what holds publishing ----------------------

def _kept(content_hash="h"):
    return {"files": {"PA48.pdf": {"kind": "tissue_concentration", "content_hash": content_hash,
                                   "header": {}, "data": _summary()}}}


def _record(table, content_hash="h"):
    return {"tissue_concentration": {"against": "PA48.pdf", "content_hash": content_hash,
                                     **compare_concentration(table, _summary())}}


def test_a_study_without_the_summary_has_no_comparison():
    assert pdf_compare.status_of(None, None) is None
    assert pdf_compare.status_of({"files": {}}, _record(_table())) is None
    assert pdf_compare.blocking(None, None) == []


def test_a_comparison_not_made_or_made_against_a_replaced_file_says_so_and_does_not_block():
    for records in (None, _record(_table(), content_hash="an earlier file")):
        got = pdf_compare.status_of(_kept(), records)
        assert got["state"] == "not_made" and "Process makes the comparison" in got["say"]
        assert pdf_compare.blocking(_kept(), records) == []


def test_agreement_is_said_with_what_was_compared():
    got = pdf_compare.status_of(_kept(), _record(_table()))
    assert got["state"] == "agrees" and got["cells"] == 9
    assert got["say"] == ("The computed concentration table agrees with PA48.pdf in all 9 "
                          "cells: the value, the significance mark and the number of animals "
                          "of each.")
    assert pdf_compare.blocking(_kept(), _record(_table())) == []


def test_the_same_numbers_with_other_figures_do_not_block_and_are_said():
    records = _record(_change(_table(), 4, "1", "92.8 ± 6.7"))
    got = pdf_compare.status_of(_kept(), records)
    assert got["state"] == "agrees"
    assert "1 of them print the same numbers with other figures (for example 92.8 ± 6.7 and " \
           "92.8 ± 6.70)" in got["say"]
    assert got["printed_otherwise"] == [
        "Blood concentration normalized by the inhaled dose, study day 4, group 1: "
        "computed 92.8 ± 6.7, the summary states 92.8 ± 6.70."]
    assert pdf_compare.blocking(_kept(), records) == []


def test_a_real_difference_is_said_in_words_and_holds_publishing():
    records = _record(_change(_table(), 3, "1", "153 ± 11.0*"))
    got = pdf_compare.status_of(_kept(), records)
    assert got["state"] == "differs" and "This holds publishing." in got["say"]
    assert got["differences"] == [
        "Blood concentration, study day 4, group 1: the value differs — computed 153 ± 11.0, "
        "the summary states 152 ± 11.0."]
    assert pdf_compare.blocking(_kept(), records) == [{
        "section_key": "comparison:tissue_concentration", "reason": "comparison_differs",
        "count": 1, "against": "PA48.pdf"}]


class _Store:
    """The reads the publish verdict makes, from a dict of sessions' files."""

    def __init__(self, sessions, root):
        self.sessions = sessions
        self.root = root

    def read_json(self, dtxsid, name):
        return self.sessions.get(dtxsid, {}).get(name)

    def read_section_dicts(self, dtxsid):
        from tests.unit.publishable import publishable_sections
        return publishable_sections() if dtxsid in self.sessions else {}

    def session_dir(self, dtxsid):
        # The session's folder, holding the Process results the gate looks for.
        import json
        from tests.unit.publishable import process_results
        d = self.root / dtxsid
        if dtxsid in self.sessions and not d.is_dir():
            d.mkdir()
            for name, content in process_results().items():
                (d / name).write_text(json.dumps(content))
        return d


def test_the_publish_verdict_is_held_by_a_difference_in_a_study_of_the_report(monkeypatch, tmp_path):
    from rendering import citations_validate
    from safeguards.publish import require_publishable
    from safeguards.refusals import Refused
    from workflow.engine import WorkflowEngine

    monkeypatch.setattr(citations_validate, "status", lambda *a, **k: {"state": citations_validate.PASSED})
    from narrative import coherence_check
    monkeypatch.setattr(coherence_check, "status", lambda *a, **k: {"state": coherence_check.AGREES})
    differs = _record(_change(_table(), 3, "1", "153 ± 11.0*"))
    # Everything else the gate waits for is settled (tests/unit/publishable.py):
    # the report's authors and test article, the study's method.
    from tests.unit.publishable import chosen_method, publishable_docs
    store = _Store({
        "DTXSID9000077": {**publishable_docs(), "studies.json": {"rat": "DTXSID9000077_rat"}},
        "DTXSID9000077_rat": {"method_profile.json": chosen_method(),
                              "pdf_data.json": _kept(), "pdf_comparison.json": differs},
    }, tmp_path)
    verdict = WorkflowEngine("DTXSID9000077", store).publish_readiness()
    assert verdict == {"can_publish": False, "blocking": [{
        "section_key": "comparison:DTXSID9000077_rat:tissue_concentration",
        "reason": "comparison_differs", "count": 1, "against": "PA48.pdf",
        "session": "DTXSID9000077_rat"}]}
    try:
        require_publishable("DTXSID9000077", store)
    except Refused as refused:
        assert refused.code == "comparison_differs" and "1 cell(s)" in str(refused)
    else:
        raise AssertionError("published over a difference")

    store.sessions["DTXSID9000077_rat"]["pdf_comparison.json"] = _record(_table())
    assert WorkflowEngine("DTXSID9000077", store).publish_readiness()["can_publish"] is True
