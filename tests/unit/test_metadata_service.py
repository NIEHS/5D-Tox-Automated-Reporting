"""The metadata service (metadata_service, ADR-0048): this project's vocabularies
and authority order, served with no study behind them."""

from fastapi.testclient import TestClient

from metadata_service.app import PREFIX, app

client = TestClient(app)


def _apply(**body):
    return client.post(f"{PREFIX}/apply", json=body)


def test_it_serves_the_vocabularies_the_interface_serves_and_the_authority_of_each_source():
    from ui_api.vocabularies import vocabularies_payload

    body = client.get(f"{PREFIX}/vocabularies").json()
    served = vocabularies_payload()
    assert body["vocabularies"] == served["vocabularies"] and body["patterns"] == served["patterns"]
    assert body["sources"]["file"] == "recorded" and body["sources"]["stated"] == "stated"
    assert body["authority_order"] == ["recorded", "stated", "inferred", "unknown"]
    assert "cellLine" in body["free_fields"]


def test_a_statement_is_applied_with_its_source():
    r = _apply(description={"species": "rat"}, provenance={"species": "file"},
               fields={"sex": "Male", "strain": "wistar"}, source="stated")
    assert r.status_code == 200
    body = r.json()
    assert body["description"] == {"species": "rat", "sex": "male", "strain": "Wistar"}
    assert body["provenance"] == {"species": "file", "sex": "stated", "strain": "stated"}
    assert sorted(body["changed"]) == ["sex", "strain"] and body["applied"] is True


def test_a_value_outside_its_vocabulary_is_refused_with_every_problem_listed():
    r = _apply(description={}, fields={"organ": "livr", "sex": "boy"}, source="stated")
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "facts_invalid" and len(body["errors"]) == 2


def test_a_statement_against_the_record_is_refused():
    r = _apply(description={"species": "rat"}, provenance={"species": "file"},
               fields={"species": "mouse"}, source="stated")
    assert r.status_code == 422 and r.json()["code"] == "facts_contradict_record"
    assert "the data file's header states 'rat'" in r.json()["errors"][0]


def test_a_test_articles_identifiers_are_checked_as_the_interface_checks_them():
    ok = _apply(description={}, fields={"testArticle": {"name": "PFHxSAm", "casrn": "41997-13-1",
                                                        "dsstox": "DTXSID50469320"}}, source="stated")
    assert ok.status_code == 200 and ok.json()["provenance"] == {"testArticle": "stated"}
    bad = _apply(description={}, fields={"testArticle": {"casrn": "41997131", "dsstox": "50469320"}},
                 source="stated")
    assert bad.status_code == 422 and len(bad.json()["errors"]) == 2


def test_an_unknown_source_is_refused_and_a_dry_run_says_so():
    assert _apply(description={}, fields={"sex": "male"}, source="hearsay").status_code == 422
    dry = _apply(description={}, fields={"sex": "male"}, source="stated", dry_run=True)
    assert dry.status_code == 200 and dry.json()["applied"] is False


def test_no_refusal_addresses_a_person():
    for body in (_apply(description={}, fields={"organ": "livr"}, source="stated").json(),
                 _apply(description={"sex": "male"}, provenance={"sex": "file"},
                        fields={"sex": "female"}, source="stated").json()):
        assert " you" not in body["message"].lower()
