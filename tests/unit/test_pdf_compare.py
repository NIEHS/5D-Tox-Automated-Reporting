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
