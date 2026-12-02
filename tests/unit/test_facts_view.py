"""The Study facts page (ui_api.facts, module M4), through its routes.

A fact no data file records arrives as a file: the page hands the study facts
workbook out, the Study files step takes it back in, and the file check makes
it the study's statement. Nothing is typed, and the page only reads.
"""

import io
import json

import openpyxl
import pytest

from bmdx_pipe.study_facts import SHEET

DTX = "DTXSID9000044"
BASE = f"/api/v2/studies/{DTX}"
WIDE = b"Dose\tBody Weight\n0\t188.1\n"


@pytest.fixture
def study(sessions_dir):
    d = sessions_dir / DTX
    (d / "files").mkdir(parents=True)
    (d / "identity.json").write_text(json.dumps({"name": "Test chemical", "dtxsid": DTX}))
    (d / "files" / "body_weight_truth_male.txt").write_bytes(WIDE)
    return d


def fact(body, key):
    return next(f for f in body["facts"] if f["key"] == key)


def download(client):
    r = client.get(f"{BASE}/facts/workbook")
    assert r.status_code == 200, r.text
    return r


def filled(content: bytes, values: dict) -> bytes:
    wb = openpyxl.load_workbook(io.BytesIO(content))
    for row in wb[SHEET].iter_rows():
        if row[3].value in values:
            row[1].value = values[row[3].value]
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def bring_in(client, name, content, **form):
    return client.post(f"{BASE}/files", files=[("files", (name, io.BytesIO(content),
                                                          "application/octet-stream"))],
                       data={k: json.dumps(v) if isinstance(v, dict) else str(v)
                             for k, v in form.items()})


def check(client):
    with client.stream("POST", f"{BASE}/check") as r:
        r.read()


def test_a_new_study_says_which_facts_are_not_settled(client, study):
    check(client)
    body = client.get(f"{BASE}/facts").json()
    assert body["complete"] is False and body["workbook"] is None
    assert fact(body, "dosing_days")["status"] == "missing"
    assert "Fill it in below" in fact(body, "dosing_days")["source_say"]
    assert "known once the files are combined" in body["say"]


def test_the_workbook_handed_out_is_an_excel_file_named_for_the_study(client, study):
    r = download(client)
    assert "spreadsheetml" in r.headers["content-type"]
    assert "study%20facts.xlsx" in r.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert SHEET in wb.sheetnames and "Allowed values" in wb.sheetnames
    # Handing it out writes nothing into the study.
    assert sorted(p.name for p in (study / "files").iterdir()) == ["body_weight_truth_male.txt"]


def test_the_whole_path_download_fill_in_bring_back_check(client, study):
    content = filled(download(client).content, {
        "species": "rat", "strain": "Sprague-Dawley", "articleRoute": "inhaled",
        "administrationMeans": "whole-body", "studyDuration": "5d", "doseUnit": "ppm",
        "dosingDays": 5, "dosingSchedule": "6 hours plus T90 per day"})
    r = bring_in(client, "study facts.xlsx", content)
    assert r.status_code == 200, r.text

    # Brought in is not yet taken: the file check takes it.
    body = client.get(f"{BASE}/facts").json()
    assert body["pending"] is True and body["complete"] is False
    assert "taken as the study's statement by the file check" in body["say"]
    assert body["next"] == {"say": "Check the files", "fix": "M2"}

    check(client)
    body = client.get(f"{BASE}/facts").json()
    assert body["pending"] is False
    assert body["workbook"]["name"] == "study facts.xlsx"
    days = fact(body, "dosing_days")
    assert (days["value"], days["value_say"], days["status"]) == (5, "5 days", "stated")
    assert days["source_say"] == "Stated in study facts.xlsx"
    assert fact(body, "route")["value"] == "inhaled"
    assert fact(body, "vehicle")["status"] == "not_applicable"     # an inhalation study
    assert body["complete"] is True and body["say"] == "All 8 facts are settled."
    assert body["next"] == {"say": "Combine the files into one dataset", "fix": "M3"}

    # On the Study files page it is a file the application reads for itself,
    # and the check says what it states.
    files = client.get(f"{BASE}/files").json()
    row = next(f for f in files["files"] if f["name"] == "study facts.xlsx")
    assert row["classification"]["status"] == "read_for_itself"
    assert any("states 8 study fact(s)" in i["say"] for i in files["issues"])
    assert files["check"]["counts"]["fix"] == 0


def test_a_value_outside_its_list_blocks_and_states_nothing(client, study):
    content = filled(download(client).content, {"articleRoute": "by mouth", "dosingDays": 5})
    bring_in(client, "study facts.xlsx", content)
    check(client)

    files = client.get(f"{BASE}/files").json()
    assert files["phase"] == "VALIDATION_ERRORS"
    found = next(i for i in files["issues"] if i["group"] == "fix")
    assert "'by mouth' is not one of the allowed values" in found["say"]
    body = client.get(f"{BASE}/facts").json()
    assert fact(body, "dosing_days")["status"] == "missing"       # half a statement is not taken


def test_removing_the_workbook_withdraws_what_it_stated(client, study):
    bring_in(client, "study facts.xlsx", filled(download(client).content, {"dosingDays": 5}))
    check(client)
    assert fact(client.get(f"{BASE}/facts").json(), "dosing_days")["status"] == "stated"

    client.post(f"{BASE}/files/study facts.xlsx/remove")
    body = client.get(f"{BASE}/facts").json()
    assert fact(body, "dosing_days")["status"] == "missing" and body["workbook"] is None


def test_the_download_is_the_workbook_as_it_stands_once_there_is_one(client, study):
    bring_in(client, "our facts.xlsx", filled(download(client).content, {"dosingDays": 5}))
    check(client)
    r = download(client)
    assert "our%20facts.xlsx" in r.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert 5 in [row[1].value for row in wb[SHEET].iter_rows()]


def test_the_page_reads_and_changes_nothing(client, study):
    before = {p.name: p.stat().st_mtime_ns for p in study.rglob("*") if p.is_file()}
    client.get(f"{BASE}/facts")
    download(client)
    assert {p.name: p.stat().st_mtime_ns for p in study.rglob("*") if p.is_file()} == before


def test_the_details_the_methods_print_are_listed_and_ride_in_the_workbook(sessions_dir):
    """What the Materials and Methods print that no data file records
    (pipeline.study_details) is listed, stated or not, and the workbook
    handed out carries what is stated."""
    import io
    import json

    import openpyxl
    from pipeline import study_details, study_facts
    from ui_api.facts import facts_view, facts_workbook

    sid = "DTXSID7000401"
    session = sessions_dir / sid
    (session / "files").mkdir(parents=True)
    (session / "identity.json").write_text(json.dumps({"dtxsid": sid, "name": "Test article"}))

    view = facts_view(sid)
    assert [d["key"] for d in view["details"]] == list(study_details.KEYS)
    assert not any(d["stated"] for d in view["details"])
    assert all(d["what"] and d["prints_in"] and d["value"] is None for d in view["details"])
    assert f"0 of {len(study_details.KEYS)} details" in view["details_say"]

    # the statement as the file check takes it from a workbook among the files
    study_facts.template(session / "files" / "facts.xlsx", study=sid)
    (session / "study_design.json").write_text(json.dumps({
        "fields": {}, "details": {"quarantine": "Animals were quarantined for 11 days."},
        "source": {"file": "facts.xlsx"}}))
    view = facts_view(sid)
    stated = [d for d in view["details"] if d["stated"]]
    assert [(d["key"], d["value"]) for d in stated] == [
        ("quarantine", "Animals were quarantined for 11 days.")]
    assert "1 of " in view["details_say"]

    content, _ = facts_workbook(sid)
    sheet = openpyxl.load_workbook(io.BytesIO(content))["Study facts"]
    rows = {row[3].value: row[1].value for row in sheet.iter_rows()}
    assert rows["quarantine"] == "Animals were quarantined for 11 days."
    assert rows["animalSource"] is None

    # its workbook taken out: the statement is not shown as though it stood
    (session / "files" / "facts.xlsx").unlink()
    assert not any(d["stated"] for d in facts_view(sid)["details"])


def test_the_facts_are_filled_in_on_the_page_and_saved_whole(sessions_dir):
    """The maintainer, 2026-12-02: the study facts are filled in in the
    application. The form says what can be stated; a save replaces the
    statement, refuses anything wrong in words, and writes nothing then."""
    import json

    import pytest
    from pipeline import study_details
    from ui_api.facts import facts_view, save_facts
    from ui_api.studies import StudyRefusal

    sid = "DTXSID7000402"
    session = sessions_dir / sid
    (session / "files").mkdir(parents=True)
    (session / "identity.json").write_text(json.dumps({"dtxsid": sid, "name": "Test article"}))

    form = facts_view(sid)["form"]
    assert form["editable"] is True and form["locked_say"] is None
    assert form["import"]["allowed"] is False and "Not available yet" in form["import"]["say"]
    by_key = {f["key"]: f for f in form["fields"]}
    assert by_key["dosingSchedule"]["kind"] == "choice" and by_key["dosingSchedule"]["allowed"]
    assert by_key["dosingDays"]["kind"] == "number"
    assert [d["key"] for d in form["details"]] == list(study_details.KEYS)

    # before any file is brought in
    out = save_facts(sid, {"fields": {"dosingDays": 5, "dosingSchedule": "once daily"},
                           "details": {"quarantine": "Animals were quarantined for 11 days."}})
    assert out["changed"] is True and out["say"].startswith("Saved: 3 facts and details")
    view = out["view"]
    assert {r["key"]: r["value"] for r in view["facts"]}["dosing_days"] == 5
    assert "Filled in on this page" in {r["key"]: r["source_say"] for r in view["facts"]}["dosing_days"]
    assert [d["key"] for d in view["details"] if d["stated"]] == ["quarantine"]
    assert save_facts(sid, {"fields": {"dosingDays": 5, "dosingSchedule": "once daily"},
                            "details": {"quarantine": "Animals were quarantined for 11 days."}}
                      )["changed"] is False

    before = (session / "study_design.json").read_text()
    with pytest.raises(StudyRefusal) as bad:
        save_facts(sid, {"fields": {"dosingSchedule": "sometimes"}, "details": {}})
    assert bad.value.code == "study_facts_invalid"
    assert "Dosing schedule: 'sometimes' is not one of the allowed values" in bad.value.details["problems"]
    with pytest.raises(StudyRefusal) as bad:
        save_facts(sid, {"fields": {}, "details": {"quarantine": "[Placeholder: later]"}})
    assert "holds a placeholder" in bad.value.details["problems"]
    assert (session / "study_design.json").read_text() == before

    # a study facts workbook among the files is the statement: the form is locked
    (session / "files" / "facts.xlsx").write_bytes(b"x")
    (session / "study_design.json").write_text(json.dumps(
        {"fields": {"dosingDays": 5}, "source": {"file": "facts.xlsx"}}))
    form = facts_view(sid)["form"]
    assert form["editable"] is False and "facts.xlsx" in form["locked_say"]
    with pytest.raises(StudyRefusal) as locked:
        save_facts(sid, {"fields": {"dosingDays": 4}})
    assert locked.value.code == "study_facts_from_workbook"


def test_the_strain_list_names_each_strain_with_its_designation_and_a_choice_states_both(sessions_dir):
    import json

    import pytest
    from ui_api.facts import facts_view, save_facts
    from ui_api.studies import StudyRefusal

    sid = "DTXSID7000403"
    session = sessions_dir / sid
    (session / "files").mkdir(parents=True)
    (session / "identity.json").write_text(json.dumps({"dtxsid": sid, "name": "Test article"}))

    def strain(view):
        return next(f for f in view["form"]["fields"] if f["key"] == "strain")

    field = strain(facts_view(sid))
    labels = [c["label"] for c in field["choices"]]
    # no species known yet: every strain, the designated ones first and in full
    assert labels[:2] == ["Sprague Dawley (Hsd:Sprague Dawley® SD®)", "B6D2F1/Crl"]
    assert "Sprague Dawley" in labels and "B6D2F1" in labels and field["designation"] is None

    out = save_facts(sid, {"fields": {"species": "mouse", "strain": "B6D2F1"},
                           "details": {}, "designation": "/Crl"})
    assert out["changed"] is True
    field = strain(out["view"])
    assert field["value"] == "B6D2F1" and field["designation"] == "/Crl"
    # the species is known now: its strains only
    assert [c["label"] for c in field["choices"]][0] == "B6D2F1/Crl"
    assert not any("Sprague" in c["label"] for c in field["choices"])
    assert json.loads((session / "front_matter.json").read_text())["strain_designation"] == "/Crl"

    # a save that does not name the designation leaves it; one that empties it clears it
    save_facts(sid, {"fields": {"species": "mouse", "strain": "B6D2F1"}, "details": {}})
    assert strain(facts_view(sid))["designation"] == "/Crl"
    save_facts(sid, {"fields": {"species": "mouse", "strain": "B6D2F1"}, "details": {},
                     "designation": None})
    assert strain(facts_view(sid))["designation"] is None

    with pytest.raises(StudyRefusal) as bad:
        save_facts(sid, {"fields": {"species": "mouse", "strain": "CD-1"}, "details": {},
                         "designation": "/Crl"})
    assert "is not a designation the published reports print for CD-1" in bad.value.details["problems"]
    assert strain(facts_view(sid))["value"] == "B6D2F1"            # nothing was saved
