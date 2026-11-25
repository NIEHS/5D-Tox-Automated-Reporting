"""The study facts workbook (pipeline.study_facts, bmdx_pipe.study_facts).

What no data file records is stated in a file: the application hands the
workbook out, a person fills it in and brings it back, and the file check
takes it as the study's statement. It is never typed into the application.
"""

import json

import openpyxl
import pytest

from bmdx_pipe.file_integrator import fingerprint_file
from bmdx_pipe.study_facts import DATA_TYPE, SHEET, is_study_facts_file
from pipeline import study_facts as sf
from workflow.store import DiskPoolStore

DTX = "DTXSID9000066"
STATED = {"articleRoute": "inhaled", "administrationMeans": "whole-body",
          "studyDuration": "5d", "dosingDays": 5,
          "dosingSchedule": "6 hours plus T90 per day"}


@pytest.fixture
def study(sessions_dir):
    d = sessions_dir / DTX
    (d / "files").mkdir(parents=True)
    return d


def handed_out(study, name="study facts.xlsx", **kw):
    kw.setdefault("stated", STATED)
    return sf.template(study / "files" / name, study=DTX, **kw)


def set_value(path, key, value):
    wb = openpyxl.load_workbook(path)
    sheet = wb[SHEET]
    for row in sheet.iter_rows():
        if row[3].value == key:
            row[1].value = value
    wb.save(path)


def fps_of(study):
    return {p.name: fingerprint_file(p.name, p.name, str(p), "xlsx", "t")
            for p in sorted((study / "files").glob("*.xlsx"))}


# ---------------------------------------------------------------------------
# The workbook
# ---------------------------------------------------------------------------

def test_the_workbook_handed_out_reads_back_as_what_was_stated(study):
    path = handed_out(study)
    assert sf.read(path) == (STATED, [])


def test_a_fact_the_studys_files_record_is_left_empty_and_says_so(study):
    path = handed_out(study, stated={**STATED, "species": "mouse"},
                      recorded={"species": "rat"})
    fields, problems = sf.read(path)
    assert "species" not in fields and problems == []
    sheet = openpyxl.load_workbook(path)[SHEET]
    said = next(r[2].value for r in sheet.iter_rows() if r[3].value == "species")
    assert "The study's own files record this: rat" in said


def test_every_listed_fact_carries_its_allowed_values_as_a_drop_down(study):
    path = handed_out(study)
    wb = openpyxl.load_workbook(path)
    assert len(wb[SHEET].data_validations.dataValidation) == len(sf.allowed_values())
    listed = [c.value for c in wb["Allowed values"][1]]
    assert "Species" in listed and "Dosing schedule" in listed
    assert "Number of dosing days" not in listed          # a number, not a list


def test_it_is_recognized_by_its_sheet_whatever_it_is_called(study):
    path = handed_out(study, name="anything at all.xlsx")
    assert is_study_facts_file(path)
    fp = fingerprint_file("a", path.name, str(path), "xlsx", "t")
    assert (fp.platform, fp.data_type) == (None, DATA_TYPE)
    assert "dosingDays=5" in fp.endpoint_names


def test_a_value_outside_its_list_is_said_in_words_and_nothing_is_taken(study):
    path = handed_out(study)
    set_value(path, "articleRoute", "by mouth")
    fields, problems = sf.read(path)
    assert fields == {}                       # half a statement is not taken
    assert problems == ["Route of administration: 'by mouth' is not one of the allowed "
                        "values (gavage, oral, inhaled, transdermal)"]


def test_dosing_days_must_be_a_whole_number_of_days(study):
    path = handed_out(study)
    set_value(path, "dosingDays", "five")
    _, problems = sf.read(path)
    assert problems == ["Number of dosing days: 'five' is not a whole number of days "
                        "between 1 and 365"]


def test_a_fact_the_application_does_not_know_is_refused(study):
    path = handed_out(study)
    sheet_wb = openpyxl.load_workbook(path)
    sheet_wb[SHEET].append(["Favorite color", "blue", "", "favoriteColor"])
    sheet_wb.save(path)
    _, problems = sf.read(path)
    assert "'favoriteColor' is not a study fact this application knows" in problems


# ---------------------------------------------------------------------------
# The file check takes it as the study's statement
# ---------------------------------------------------------------------------

def test_the_check_says_what_the_workbook_states(study):
    handed_out(study)
    (issue,) = sf.check(fps_of(study), study)
    assert (issue["severity"], issue["issue_type"]) == ("info", "study_facts_stated")
    assert "states 5 study fact(s)" in issue["message"]
    assert "Number of dosing days: 5" in issue["message"]


def test_an_unreadable_workbook_blocks(study):
    path = handed_out(study)
    set_value(path, "studyDuration", "a week")
    (issue,) = sf.check(fps_of(study), study)
    assert (issue["severity"], issue["issue_type"]) == ("error", "study_facts_unreadable")


def test_two_facts_workbooks_block(study):
    handed_out(study, name="facts a.xlsx")
    handed_out(study, name="facts b.xlsx")
    types = [i["issue_type"] for i in sf.check(fps_of(study), study)]
    assert "several_study_facts_files" in types


def test_a_readable_workbook_becomes_the_statement_with_its_source(study):
    handed_out(study)
    assert sf.apply(DTX, fps_of(study), DiskPoolStore()) == STATED
    doc = json.loads((study / "study_design.json").read_text())
    assert doc["fields"] == STATED and doc["source"] == {"file": "study facts.xlsx"}


def test_an_unreadable_workbook_leaves_the_statement_as_it_was(study):
    (study / "study_design.json").write_text(json.dumps({"fields": {"dosingDays": 3}}))
    path = handed_out(study)
    set_value(path, "studyDuration", "a week")
    assert sf.apply(DTX, fps_of(study), DiskPoolStore()) is None
    assert json.loads((study / "study_design.json").read_text())["fields"] == {"dosingDays": 3}


def test_removing_the_workbook_withdraws_the_statement_that_came_from_it(study):
    handed_out(study)
    sf.apply(DTX, fps_of(study), DiskPoolStore())
    (study / "files" / "study facts.xlsx").unlink()
    sf.apply(DTX, fps_of(study), DiskPoolStore())
    assert not (study / "study_design.json").exists()


def test_a_statement_made_the_older_way_stays_when_there_is_no_workbook(study):
    (study / "study_design.json").write_text(json.dumps({"fields": {"dosingDays": 3}}))
    sf.apply(DTX, fps_of(study), DiskPoolStore())
    assert json.loads((study / "study_design.json").read_text())["fields"] == {"dosingDays": 3}
