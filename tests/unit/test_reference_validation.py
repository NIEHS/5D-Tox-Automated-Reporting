"""Validating the report's references through the interface (ADR-0043):
ui_api.reference_validation and its routes."""

import json

import pytest

ID = "DTXSID9000001"
REFS = [
    {"number": 1, "slug": "smith2020", "origin": "person", "kind": "paper",
     "entry": "Smith J. A paper. J. 2020.", "title": "A paper", "doi": "10.1/x", "cited": 2,
     "sentences": ["The liver was affected.", "The kidney was not."]},
    {"number": 2, "slug": "lee2019", "origin": "boilerplate", "kind": "paper",
     "entry": "Lee K. Another. J. 2019.", "title": "Another", "cited": 1,
     "sentences": ["The dose was low."]},
]


@pytest.fixture
def study(sessions_dir):
    folder = sessions_dir / ID
    folder.mkdir(parents=True)
    # No name of the test article a source could be searched for: these tests
    # are of the two verdicts every reference has (the third question, asked
    # of a source that does not name the chemical, is test_reference_chemical's).
    (folder / "identity.json").write_text(json.dumps({"name": "X"}))
    return folder


def _check(folder, *, holds=True, passed=True):
    from rendering.kept_render import content_fingerprint

    record = {"passed": passed, "references": REFS,
              "content_fingerprint": content_fingerprint(ID) if holds else "another state"}
    (folder / "citations_check.json").write_text(json.dumps(record))


def _sid(ref, n=0):
    from rendering.reference_verdicts import sentence_id
    return sentence_id(REFS[ref]["sentences"][n])


def test_without_a_citation_check_that_holds_there_is_no_work_and_no_verdict(study):
    from ui_api.reference_validation import give_verdict, validation
    from ui_api.studies import StudyRefusal

    got = validation(ID)
    assert (got["state"], got["check_state"], got["references"]) == ("waits", "not_checked", [])
    assert "Check the citations first" in got["say"]
    _check(study, holds=False)
    got = validation(ID)
    assert got["check_state"] == "out_of_date" and "verdicts already given are kept" in got["say"]
    with pytest.raises(StudyRefusal) as refused:
        give_verdict(ID, "smith2020", "validated")
    assert refused.value.code == "references_wait_for_check"


def test_the_work_lists_each_reference_with_its_link_and_its_sentences(study):
    from ui_api.reference_validation import validation

    _check(study)
    got = validation(ID)
    assert got["state"] == "to_give" and got["act"] == {"allowed": True, "say": None}
    assert got["counts"]["verdicts"] == 5 and "0 of 5 verdicts given" in got["say"]
    first = got["references"][0]
    assert (first["n"], first["slug"], first["url"]) == (1, "smith2020", "https://doi.org/10.1/x")
    assert first["identity"] == {"state": "not_given"}
    assert [s["text"] for s in first["sentences"]] == REFS[0]["sentences"]
    assert "cited_in" not in first


def test_verdicts_are_given_taken_back_and_counted(study):
    from ui_api.reference_validation import give_verdict, take_back_verdict, validation
    from ui_api.studies import StudyRefusal

    _check(study)
    with pytest.raises(StudyRefusal) as refused:
        give_verdict(ID, "lee2019", "rejected")
    assert refused.value.code == "verdict_needs_reason"
    with pytest.raises(StudyRefusal) as refused:
        give_verdict(ID, "nobody", "validated")
    assert refused.value.code == "verdict_reference_unknown"

    assert "rejected" in give_verdict(ID, "lee2019", "rejected", note="Not this work.")["say"]
    got = validation(ID)
    assert got["state"] == "rejected" and got["references"][1]["rejected"]
    assert got["references"][1]["identity"]["note"] == "Not this work."

    take_back_verdict(ID, "lee2019")
    with pytest.raises(StudyRefusal) as refused:
        take_back_verdict(ID, "lee2019")
    assert (refused.value.code, refused.value.status_code) == ("verdict_not_given", 404)

    for ref, slug in enumerate(("smith2020", "lee2019")):
        give_verdict(ID, slug, "validated")
        for n in range(len(REFS[ref]["sentences"])):
            give_verdict(ID, slug, "validated", sentence=_sid(ref, n))
    got = validation(ID)
    assert got["state"] == "complete" and got["say"].startswith("Every reference")
    # giving verdicts did not put the check they are read from out of date
    assert got["check_state"] == "passed"


def test_the_routes_answer_and_explain_a_refusal(study):
    from fastapi.testclient import TestClient
    from web_routes.background_server import app

    _check(study)
    client = TestClient(app)
    got = client.get(f"/api/v2/studies/{ID}/references/validation").json()
    assert got["state"] == "to_give"
    done = client.put(f"/api/v2/studies/{ID}/references/verdicts",
                      json={"slug": "smith2020", "verdict": "validated", "sentence": _sid(0)})
    assert done.status_code == 200 and done.json()["ok"]
    refused = client.put(f"/api/v2/studies/{ID}/references/verdicts",
                         json={"slug": "smith2020", "verdict": "rejected"})
    assert refused.status_code == 422
    assert "says what is wrong" in refused.json()["error"]["say"]
    gone = client.delete(f"/api/v2/studies/{ID}/references/verdicts/smith2020",
                         params={"sentence": _sid(0)})
    assert gone.status_code == 200
    assert client.delete(f"/api/v2/studies/{ID}/references/verdicts/smith2020").status_code == 404


def test_the_publish_list_sends_what_is_still_to_validate_to_its_page():
    from ui_api.read_model import _publish_item

    item = _publish_item({"section_key": "references", "reason": "references_not_validated",
                          "count": 3, "of": 5})
    assert (item["id"], item["fix"], item["level"]) == ("references.references_not_validated", "D7", "block")
    assert item["say"].startswith("3 of 5 verdicts")
    rejected = _publish_item({"section_key": "references", "reason": "references_rejected", "count": 1})
    assert rejected["fix"] == "D7" and "rejected 1" in rejected["say"]
