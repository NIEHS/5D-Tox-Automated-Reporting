"""The report definition workbook (pipeline.report_definition_file,
bmdx_pipe.report_definition): which sections a report has, stated in a file a
study team brings in with the study's files (2026-12-03)."""

import json

import openpyxl
import pytest

from bmdx_pipe.file_integrator import fingerprint_file
from bmdx_pipe.report_definition import DATA_TYPE, SHEET, is_report_definition_file
from document_model import session_definition as sd
from pipeline import report_definition_file as rdf
from workflow.store import DiskPoolStore

DTX = "DTXSID9000077"


@pytest.fixture
def study(sessions_dir):
    d = sessions_dir / DTX
    (d / "files").mkdir(parents=True)
    return d


def handed_out(study, name="report definition.xlsx", chosen=None, report=DTX):
    return rdf.template(study / "files" / name, report=report, chosen=chosen)


def answer(path, key, value):
    wb = openpyxl.load_workbook(path)
    for row in wb[SHEET].iter_rows():
        if row[3].value == key:
            row[1].value = value
    wb.save(path)


def fps_of(study):
    return {p.name: fingerprint_file(p.name, p.name, str(p), "xlsx", "t")
            for p in sorted((study / "files").glob("*.xlsx"))}


# -- the workbook -------------------------------------------------------------

def test_the_workbook_handed_out_answers_every_section_and_reads_back(study):
    path = handed_out(study)
    assert is_report_definition_file(path)
    assert rdf.read(path) == (sd.basic_sections(), [])
    chosen = sd.basic_sections() + ["appendix-a", "foreword"]
    assert rdf.read(handed_out(study, "b.xlsx", chosen)) == (sd.check(chosen), [])
    rows = [r for r in openpyxl.load_workbook(path)[SHEET].iter_rows(values_only=True)
            if r[3] in {s["id"] for s in sd.catalog()}]
    assert len(rows) == len(sd.catalog()) and {r[1] for r in rows} == {"yes", "no"}


def test_the_file_check_recognizes_it_by_its_sheet_and_combines_nothing_from_it(study):
    handed_out(study, name="anything at all.xlsx")
    (fp,) = fps_of(study).values()
    assert (fp.data_type, fp.platform) == (DATA_TYPE, None)
    assert not fp.endpoint_names


@pytest.mark.parametrize("key, value, said", [
    ("appendix-a", "maybe", "'maybe' is not yes or no"),
    ("appendix-a", None, "is not answered; enter yes or no"),
    ("apical-analysis", "no", "is answered yes, and the section it is within"),
])
def test_what_cannot_be_followed_is_said_and_nothing_is_taken(study, key, value, said):
    path = handed_out(study)
    answer(path, key, value)
    sections, problems = rdf.read(path)
    assert sections == [] and any(said in p for p in problems), problems


def test_a_section_the_application_does_not_know_and_a_missing_row_are_refused(study):
    path = handed_out(study)
    wb = openpyxl.load_workbook(path)
    wb[SHEET].append(["Poems", "yes", "Appendices", "appendix-poems"])
    wb.save(path)
    assert "'appendix-poems' is not a section a report can have" in rdf.read(path)[1]

    path = handed_out(study, "short.xlsx")
    wb = openpyxl.load_workbook(path)
    sheet = wb[SHEET]
    sheet.delete_rows(sheet.max_row)
    wb.save(path)
    assert "does not answer for" in rdf.read(path)[1][0]


# -- the file check takes it as the report's statement ------------------------

def test_a_readable_workbook_becomes_the_statement_with_its_source(study):
    chosen = sd.basic_sections() + ["appendix-b"]
    handed_out(study, chosen=chosen)
    (issue,) = rdf.check(fps_of(study), DTX, study)
    assert (issue["severity"], issue["issue_type"]) == ("info", "report_definition_stated")
    assert rdf.apply(DTX, fps_of(study), DiskPoolStore()) == sd.check(chosen)
    stated = json.loads((study / sd.FILE).read_text())
    assert stated["sections"] == sd.check(chosen) and stated["by"] == "file"
    assert stated["source"] == {"file": "report definition.xlsx", "study": DTX}
    assert sd.from_workbook(DTX) == stated["source"]
    # Checked again unchanged, nothing is written again.
    assert rdf.apply(DTX, fps_of(study), DiskPoolStore()) is None


def test_an_unreadable_workbook_and_two_workbooks_block_and_change_nothing(study):
    sd.record(DTX, sd.basic_sections())
    path = handed_out(study, chosen=sd.basic_sections() + ["appendix-b"])
    answer(path, "appendix-b", "perhaps")
    (issue,) = rdf.check(fps_of(study), DTX, study)
    assert (issue["severity"], issue["issue_type"]) == ("error", "report_definition_unreadable")
    assert rdf.apply(DTX, fps_of(study), DiskPoolStore()) is None
    assert sd.stated(DTX)["sections"] == sd.basic_sections()

    answer(path, "appendix-b", "yes")
    handed_out(study, name="second.xlsx")
    types = [i["issue_type"] for i in rdf.check(fps_of(study), DTX, study)]
    assert "several_report_definition_files" in types
    assert rdf.apply(DTX, fps_of(study), DiskPoolStore()) is None


def test_removing_the_workbook_withdraws_the_statement_that_came_from_it(study):
    handed_out(study)
    rdf.apply(DTX, fps_of(study), DiskPoolStore())
    (study / "files" / "report definition.xlsx").unlink()
    rdf.apply(DTX, fps_of(study), DiskPoolStore())
    assert not (study / sd.FILE).exists()
    # A statement a person ticked is not withdrawn by a check with no workbook.
    sd.record(DTX, sd.basic_sections())
    rdf.apply(DTX, fps_of(study), DiskPoolStore())
    assert (study / sd.FILE).exists()


def test_a_study_of_a_report_states_the_reports_definition(study, sessions_dir):
    rat, mouse = f"{DTX}_rat", f"{DTX}_mouse"
    for member in (rat, mouse):
        (sessions_dir / member / "files").mkdir(parents=True)
    (study / "studies.json").write_text(json.dumps({"rat": rat, "mouse": mouse}))
    chosen = sd.basic_sections() + ["appendix-b"]
    handed_out(sessions_dir / rat, chosen=chosen, report=DTX)

    (issue,) = rdf.check(fps_of(sessions_dir / rat), rat, sessions_dir / rat)
    assert issue["issue_type"] == "report_definition_stated" and f"the report {DTX}" in issue["message"]
    rdf.apply(rat, fps_of(sessions_dir / rat), DiskPoolStore())
    assert sd.stated(DTX)["source"] == {"file": "report definition.xlsx", "study": rat}
    assert not (sessions_dir / rat / sd.FILE).exists()

    # The other study brings one that says the same: taken as agreeing.
    handed_out(sessions_dir / mouse, chosen=chosen, report=DTX)
    (same,) = rdf.check(fps_of(sessions_dir / mouse), mouse, sessions_dir / mouse)
    assert same["issue_type"] == "report_definition_stated"
    # One that says otherwise blocks, and the report's statement stays.
    handed_out(sessions_dir / mouse, chosen=sd.basic_sections(), report=DTX)
    (conflict,) = rdf.check(fps_of(sessions_dir / mouse), mouse, sessions_dir / mouse)
    assert (conflict["severity"], conflict["issue_type"]) == ("error", "report_definition_conflicts")
    assert rat in conflict["message"]
    assert rdf.apply(mouse, fps_of(sessions_dir / mouse), DiskPoolStore()) is None
    assert sd.stated(DTX)["sections"] == sd.check(chosen)


def test_sections_stated_by_a_workbook_are_not_changed_by_ticking(study):
    from safeguards import guarded
    from safeguards.refusals import StudyRefusal

    handed_out(study)
    rdf.apply(DTX, fps_of(study), DiskPoolStore())
    with pytest.raises(StudyRefusal) as refused:
        guarded.state_report_definition(DTX, sd.basic_sections() + ["foreword"])
    assert refused.value.code == "definition_from_workbook"
    assert refused.value.details["file"] == "report definition.xlsx"
    assert sd.stated(DTX)["sections"] == sd.basic_sections()
