"""The Method and report definition page (ui_api.pins, module M5), through
its routes: the application proposes a method and never applies it; a person
chooses; the report definition is fixed or followed."""

import json

import pytest

from pipeline import method_profile as mp

DTX = "DTXSID9000066"
BASE = f"/api/v2/studies/{DTX}"


@pytest.fixture
def study(sessions_dir):
    d = sessions_dir / DTX
    (d / "files").mkdir(parents=True)
    (d / "identity.json").write_text(json.dumps({"name": "Test chemical", "dtxsid": DTX}))
    return d


def test_a_new_study_has_no_method_and_the_page_proposes_one(client, study):
    body = client.get(f"{BASE}/pins").json()
    method = body["method"]
    assert body["complete"] is False and method["chosen"] is False and method["name"] is None
    assert method["suggestion"]["name"] == mp.newest_profile()
    assert "never applies it" in method["say"]
    assert body["next"] == {"say": "Choose the analysis method", "fix": "M5"}
    names = [c["name"] for c in method["choices"]]
    assert names[0] == mp.newest_profile() and "ntp-5day-2021" in names
    assert all(c["describes"] for c in method["choices"])
    assert [c["name"] for c in method["choices"] if c["suggested"]] == [mp.newest_profile()]
    # Asking wrote no pin: a proposal is not a choice.
    assert mp.read_pin(DTX) is None


def test_choosing_a_method_fixes_the_study_on_it(client, study):
    r = client.post(f"{BASE}/pins/method", json={"name": "ntp-5day-2021"})
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "fixed"
    body = client.get(f"{BASE}/pins").json()
    assert body["complete"] is True
    assert body["method"]["name"] == "ntp-5day-2021" and body["method"]["suggestion"] is None
    assert [c["name"] for c in body["method"]["choices"] if c["current"]] == ["ntp-5day-2021"]
    assert body["method"]["follow"]["current"] is False
    assert mp.chosen_by_person(mp.read_pin(DTX))


def test_following_the_newest_is_a_persons_choice_too(client, study):
    r = client.post(f"{BASE}/pins/method", json={"name": "newest"})
    assert r.status_code == 200, r.text
    body = client.get(f"{BASE}/pins").json()
    assert body["method"]["mode"] == "track" and body["method"]["follow"]["current"] is True
    assert body["method"]["name"] == mp.newest_profile()
    assert not [c for c in body["method"]["choices"] if c["current"]]


def test_a_name_that_is_no_method_is_refused_in_words_and_pins_nothing(client, study):
    r = client.post(f"{BASE}/pins/method", json={"name": "ntp-5day-1999"})
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "method_unknown" and "ntp-5day-1999" in error["say"]
    assert mp.read_pin(DTX) is None


def test_the_report_definition_is_followed_until_a_person_fixes_it(client, study):
    body = client.get(f"{BASE}/pins").json()
    assert body["definition"]["mode"] == "track" and body["definition"]["name"]
    r = client.post(f"{BASE}/pins/definition", json={"mode": "fixed"})
    assert r.status_code == 200, r.text
    definition = client.get(f"{BASE}/pins").json()["definition"]
    assert definition["mode"] == "fixed" and definition["chosen"] is True
    assert [m["mode"] for m in definition["modes"] if m["current"]] == ["fixed"]
    assert client.post(f"{BASE}/pins/definition", json={"mode": "sometimes"}).status_code == 400


def test_a_report_over_several_studies_has_no_method_of_its_own(client, study):
    (study / "studies.json").write_text(json.dumps({"rat": DTX + "_rat"}))
    body = client.get(f"{BASE}/pins").json()
    assert body["method"] is None and body["acts"]["choose_method"]["allowed"] is False
    assert "each of its studies has" in body["say"]
    r = client.post(f"{BASE}/pins/method", json={"name": "newest"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "report_has_no_data"


def test_a_study_that_does_not_exist_is_not_conjured(client, sessions_dir):
    assert client.get(f"{BASE}/pins").status_code == 404
    assert client.post(f"{BASE}/pins/method", json={"name": "newest"}).status_code == 404
    assert not (sessions_dir / DTX).exists()


def test_the_page_reads_and_changes_nothing(client, study):
    before = {p.name: p.stat().st_mtime_ns for p in study.rglob("*") if p.is_file()}
    client.get(f"{BASE}/pins")
    assert {p.name: p.stat().st_mtime_ns for p in study.rglob("*") if p.is_file()} == before
