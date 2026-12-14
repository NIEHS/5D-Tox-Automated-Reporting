"""Report setup (D5, first version): who wrote the report and how it is
published, as the page reads and saves them (ui_api.setup)."""

import json
import re

import pytest

from safeguards.refusals import StudyRefusal
from ui_api.setup import SETUP_REFUSALS, details_view, save_details

STUDY = "DTXSID0000901"
REPORT = "DTXSID0000902"


def _folder(root, sid, **files):
    d = root / sid
    d.mkdir()
    (d / "meta.json").write_text("{}")
    for name, data in files.items():
        (d / name.replace("__", ".")).write_text(json.dumps(data))
    return d


@pytest.fixture
def store(sessions_dir):
    _folder(sessions_dir, STUDY, identity__json={"name": "X"})
    _folder(sessions_dir, REPORT, identity__json={"name": "Y"},
            studies__json={"rat": f"{REPORT}_rat", "mouse": f"{REPORT}_mouse"})
    _folder(sessions_dir, f"{REPORT}_rat")
    _folder(sessions_dir, f"{REPORT}_mouse")
    _folder(sessions_dir, f"{STUDY}_published", published_clone__json={"twin": STUDY})
    return sessions_dir


PEOPLE = {"authors": [{"name": "A. Author", "role": "Study Scientist", "affiliation": "NIEHS",
                       "contribution": ""}],
          "contributors": [{"name": "C. Contributor", "role": "", "affiliation": "Lab",
                            "contribution": "Conducted studies"}],
          "publication": {"report_number": "12", "doi": "10.22427/NIEHS-12",
                          "report_date": "April 2026"}}


def test_a_study_alone_states_the_people_and_publication_and_says_what_is_missing(store):
    view = details_view(STUDY)
    assert view["role"] == "study" and view["whose_say"] is None
    # The strain designation is a study fact: stated on Study facts, not here.
    assert view["parts"] == ["authors", "contributors", "publication"]
    assert view["details"] == {"authors": [], "contributors": [], "publication": {}}
    assert [m["part"] for m in view["missing"]] == ["authors", "contributors"]
    assert view["stated"] is False and view["earlier_versions"] == 0
    assert view["acts"]["save"] == {"allowed": True, "say": None}
    assert [f["key"] for f in view["person_fields"]] == ["name", "role", "affiliation",
                                                         "contribution"]
    assert [f["key"] for f in view["publication_fields"]] == ["report_number", "doi",
                                                              "report_date"]
    assert not (store / STUDY / "front_matter.json").exists()        # the read writes nothing


def test_saving_records_what_is_stated_and_serves_the_lines_the_report_prints(store):
    out = save_details(STUDY, {**PEOPLE, "strain_designation": "(Hsd:Sprague Dawley SD)"})
    # A strain designation given here is not taken: it is a study fact.
    assert not json.loads((store / STUDY / "front_matter.json").read_text()).get(
        "strain_designation")
    assert out["changed"] is True and out["say"] == "Saved. The report prints these from now on."
    view = out["view"]
    assert view["missing"] == [] and view["say"] == "The report's details are stated."
    assert view["printed"]["authors"] == ["A. Author, Study Scientist, NIEHS"]
    assert {p["label"]: p["value"] for p in view["printed"]["publication"]} == {
        "Report Series Number": "12", "DOI": "10.22427/NIEHS-12",
        "Publication Date": "April 2026"}
    assert "strain_designation" not in view["details"]
    again = save_details(STUDY, PEOPLE)
    assert again["changed"] is False and again["say"].startswith("Nothing was changed")
    save_details(STUDY, {**PEOPLE, "authors": []})
    assert details_view(STUDY)["earlier_versions"] == 1


def test_a_report_states_the_people_and_a_study_of_it_states_nothing_here(store):
    report = details_view(REPORT)
    assert report["role"] == "report"
    assert report["parts"] == ["authors", "contributors", "publication"]
    assert [m["id"] for m in report["members"]] == [f"{REPORT}_rat", f"{REPORT}_mouse"]
    assert "strain" not in report["whose_say"]

    rat = details_view(f"{REPORT}_rat")
    assert rat["role"] == "member" and rat["report"] == REPORT
    assert rat["parts"] == [] and rat["missing"] == []
    assert rat["acts"]["save"]["allowed"] is False
    assert "the report's Report setup page" in rat["whose_say"]
    with pytest.raises(StudyRefusal) as refused:
        save_details(f"{REPORT}_rat", {**PEOPLE, "strain_designation": "(Hsd:Sprague Dawley SD)"})
    assert refused.value.code == "report_details_are_the_reports"
    assert not (store / f"{REPORT}_rat" / "front_matter.json").exists()


def test_what_is_wrong_is_refused_whole_with_where(store):
    with pytest.raises(StudyRefusal) as e:
        save_details(STUDY, {"authors": [{"name": "", "role": "Study Scientist"}],
                             "publication": {"doi": "nope"}})
    assert e.value.code == "report_details_invalid" and e.value.status_code == 422
    assert {(i["part"], i["field"]) for i in e.value.details["items"]} == {
        ("authors", "name"), ("publication", "doi")}
    assert "Row 1 of the authors names no person." in e.value.details["problems"]
    assert not (store / STUDY / "front_matter.json").exists()


def test_a_published_books_content_states_nothing(store):
    view = details_view(f"{STUDY}_published")
    assert view["parts"] == [] and view["acts"]["save"]["allowed"] is False
    assert "the book's" in view["acts"]["save"]["say"]
    with pytest.raises(StudyRefusal) as e:
        save_details(f"{STUDY}_published", PEOPLE)
    assert e.value.code == "read_only_session"
    with pytest.raises(StudyRefusal) as e:
        details_view("DTXSID0000999")
    assert e.value.code == "study_not_found"
    assert not (store / "DTXSID0000999").exists()


def test_the_routes_answer_and_refuse_in_the_envelope(store, client):
    url = f"/api/v2/studies/{STUDY}/report-details"
    assert client.get(url).json()["role"] == "study"
    saved = client.put(url, json=PEOPLE)
    assert saved.status_code == 200 and saved.json()["changed"] is True
    bad = client.put(url, json={"publication": {"doi": "nope"}})
    assert bad.status_code == 422
    error = bad.json()["error"]
    assert error["code"] == "report_details_invalid"
    assert error["say"].startswith('The details were not saved: "nope" is not a DOI.')
    assert client.get("/api/v2/studies/DTXSID0000999/report-details").status_code == 404


def test_the_words_address_nobody(store):
    said = " ".join(r.say for r in SETUP_REFUSALS.values())
    view = details_view(REPORT)
    said += " ".join([view["whose_say"], view["not_built"],
                      *(f["help"] for f in view["person_fields"] + view["publication_fields"])])
    assert not re.search(r"\b(you|your|yours)\b", said, re.I)


def test_the_people_of_other_reports_are_offered_to_pick_from(store):
    """Report setup offers the people stated on the other reports of the
    store, each as the report saved last states them; a study of a report,
    which states no people, is offered nobody."""
    import os

    from ui_api.setup import details_view, save_details

    ana = {"name": "A. Silva", "role": "Study Scientist", "affiliation": "NIEHS",
           "contribution": "Conducted studies and evaluated data"}
    ben = {"name": "B. Okafor", "role": "", "affiliation": "Contractor",
           "contribution": "Provided data management"}
    assert details_view(STUDY)["people_elsewhere"] == []
    save_details(REPORT, {"authors": [ana], "contributors": [ben]})
    offered = details_view(STUDY)["people_elsewhere"]
    assert [(p["roster"], p["name"], p["from"]) for p in offered] == [
        ("authors", "A. Silva", REPORT), ("contributors", "B. Okafor", REPORT)]
    assert offered[0]["affiliation"] == "NIEHS"
    # the report itself is not offered its own people
    assert details_view(REPORT)["people_elsewhere"] == []
    # a later report's statement of the same person is the one offered
    save_details(STUDY, {"authors": [{**ana, "affiliation": "NIEHS/DTT"}], "contributors": []})
    later = (store / STUDY / "front_matter.json")
    os.utime(later, (later.stat().st_atime, later.stat().st_mtime + 60))
    third = "DTXSID0000999"
    _folder(store, third, identity__json={"name": "Z"})
    offered = details_view(third)["people_elsewhere"]
    assert [(p["name"], p["affiliation"], p["from"]) for p in offered if p["roster"] == "authors"] \
        == [("A. Silva", "NIEHS/DTT", STUDY)]
    assert details_view(f"{REPORT}_rat")["people_elsewhere"] == []
