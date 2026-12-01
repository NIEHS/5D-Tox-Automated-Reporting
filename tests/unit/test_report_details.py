"""Who wrote the report and how it is published, as a person states them
(pipeline.report_details): one place that reads, checks and records
``front_matter.json``, which every render prints from."""

import json

import pytest

from pipeline import report_details as rd
from safeguards import guarded
from safeguards.refusals import StudyRefusal
from workflow.store import DiskPoolStore

ID = "DTXSID0000888"
ALL = rd.PARTS_OF["study"]


@pytest.fixture
def session(sessions_dir):
    d = sessions_dir / ID
    d.mkdir()
    (d / "meta.json").write_text("{}")
    return d


def _given(**more):
    return {"authors": [{"name": "  A. Author ", "role": "Study Scientist",
                         "affiliation": "NIEHS", "contribution": ""},
                        {"name": "", "role": "", "affiliation": "", "contribution": ""}],
            "contributors": [{"name": "C. Contributor", "role": "", "affiliation": "Lab",
                              "contribution": "Conducted the study"}],
            "publication": {"report_number": "12", "doi": "https://doi.org/10.22427/NIEHS-12",
                            "report_date": "April 2026"},
            "strain_designation": "(Hsd:Sprague Dawley SD)", **more}


def test_what_is_stated_is_recorded_cleaned_and_printed(session):
    out = guarded.record_report_details(ID, _given(), DiskPoolStore(), parts=ALL)
    assert out["changed"] is True and out["version"] is None        # nothing was on record
    saved = json.loads((session / "front_matter.json").read_text())
    assert [a["name"] for a in saved["authors"]] == ["A. Author"]    # the empty row is dropped
    assert saved["publication"]["doi"] == "10.22427/NIEHS-12"        # the address form is reduced
    assert saved["strain_designation"] == "(Hsd:Sprague Dawley SD)"
    details = rd.load(session)
    lines = rd.printed(details)
    assert lines["authors"] == ["A. Author, Study Scientist, NIEHS"]
    assert lines["contributors"] == ["C. Contributor"]
    assert {p["label"]: p["value"] for p in lines["publication"]} == {
        "Report Series Number": "12", "DOI": "10.22427/NIEHS-12", "Publication Date": "April 2026"}


def test_a_save_that_changes_nothing_writes_nothing_and_a_change_keeps_what_was(session):
    store = DiskPoolStore()
    guarded.record_report_details(ID, _given(), store, parts=ALL)
    before = (session / "front_matter.json").stat().st_mtime_ns
    again = guarded.record_report_details(ID, _given(), store, parts=ALL)
    assert again["changed"] is False
    assert (session / "front_matter.json").stat().st_mtime_ns == before
    changed = guarded.record_report_details(
        ID, _given(publication={"report_number": "13"}), store, parts=ALL)
    assert changed["changed"] is True and changed["version"] == 1
    kept = list((session / "history" / "_report_details").glob("*.json"))
    assert len(kept) == 1 and json.loads(kept[0].read_text())["publication"]["report_number"] == "12"
    assert rd.load(session)["publication"] == {"report_number": "13"}  # a field left empty is cleared


def test_only_the_parts_that_are_the_sessions_are_taken(session):
    """A report over several studies states the people and the publication;
    each of its studies its own strain designation. What a tool recorded
    beside them stays."""
    (session / "front_matter.json").write_text(json.dumps({
        "strain_designation": "(kept)", "collaborators": [{"name": "K. Kept"}]}))
    guarded.record_report_details(ID, _given(strain_designation="(not taken)"), DiskPoolStore(),
                                  parts=rd.PARTS_OF["report"])
    saved = json.loads((session / "front_matter.json").read_text())
    assert saved["strain_designation"] == "(kept)"
    assert saved["collaborators"][0]["name"] == "K. Kept"
    assert saved["authors"][0]["name"] == "A. Author"

    guarded.record_report_details(ID, {"strain_designation": "(B6C3F1/N)", "authors": []},
                                  DiskPoolStore(), parts=rd.PARTS_OF["member"])
    saved = json.loads((session / "front_matter.json").read_text())
    assert saved["strain_designation"] == "(B6C3F1/N)" and saved["authors"][0]["name"] == "A. Author"


def test_what_is_wrong_is_said_and_nothing_is_written(session):
    given = _given(authors=[{"name": "", "role": "Study Scientist"},
                            {"name": "A. Author"}, {"name": "a. author"}],
                   publication={"doi": "not a doi"})
    with pytest.raises(rd.InvalidDetails) as e:
        guarded.record_report_details(ID, given, DiskPoolStore(), parts=ALL)
    says = [p["say"] for p in e.value.problems]
    assert "Row 1 of the authors names no person." in says
    assert "A. Author is listed twice among the authors." in says
    assert any(s.startswith('"not a doi" is not a DOI.') for s in says)
    assert {(p["part"], p["field"]) for p in e.value.problems} == {
        ("authors", "name"), ("publication", "doi")}
    assert not (session / "front_matter.json").exists()


def test_a_published_books_content_states_nothing(session):
    (session / "published_clone.json").write_text(json.dumps({"twin": "DTXSID1"}))
    with pytest.raises(StudyRefusal) as e:
        guarded.record_report_details(ID, _given(), DiskPoolStore(), parts=ALL)
    assert e.value.code == "read_only_session"
    assert not (session / "front_matter.json").exists()
