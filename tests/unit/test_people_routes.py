"""People, assignments and the record of acts through the interface's routes
(ui_api.people, the server's people middleware; ADR-0044)."""

import json

import pytest

ID = "DTXSID9000001"


@pytest.fixture
def client(sessions_dir):
    from fastapi.testclient import TestClient

    from web_routes.background_server import app

    folder = sessions_dir / ID
    folder.mkdir(parents=True)
    (folder / "identity.json").write_text(json.dumps({"name": "X", "dtxsid": ID}))
    return TestClient(app)


def test_people_are_added_named_once_and_set_aside(client):
    made = client.post("/api/v2/people", json={"name": "Ana Silva"}).json()["person"]
    again = client.post("/api/v2/people", json={"name": "ana silva"})
    assert again.status_code == 409 and "already on the list" in again.json()["error"]["say"]
    got = client.get("/api/v2/people", headers={"X-Bmdx-Person": made["id"]}).json()
    assert got["enabled"] and got["me"] == {"id": made["id"], "name": "Ana Silva"}
    aside = client.put(f"/api/v2/people/{made['id']}", json={"active": False}).json()
    assert "stays recorded" in aside["say"]
    # a person set aside is nobody when a request names them
    assert client.get("/api/v2/people", headers={"X-Bmdx-Person": made["id"]}).json()["me"] is None


def test_a_step_is_assigned_and_an_act_is_recorded_under_whoever_did_it(client, sessions_dir):
    ana = client.post("/api/v2/people", json={"name": "Ana Silva"}).json()["person"]
    ben = client.post("/api/v2/people", json={"name": "Ben Okafor"}).json()["person"]
    assert client.put(f"/api/v2/studies/{ID}/responsibilities/writing",
                      json={"person": ana["id"]}).json()["say"] == "Assigned to Ana Silva."
    assert client.put(f"/api/v2/studies/{ID}/responsibilities/nothing",
                      json={"person": ana["id"]}).status_code == 422

    # Ben adds a source by hand: an act of the writing step, which is Ana's
    source = {"kind": "website", "title": "A page", "organization": "An agency", "year": "2026",
              "url": "https://example.org/page", "accessed": "2026-12-08"}
    done = client.post(f"/api/v2/studies/{ID}/sources", json=source,
                       headers={"X-Bmdx-Person": ben["id"]})
    assert done.status_code == 200, done.text
    # a refused act is not an act
    client.post(f"/api/v2/studies/{ID}/sources", json={"kind": "paper", "title": "t"},
                headers={"X-Bmdx-Person": ben["id"]})

    got = client.get(f"/api/v2/studies/{ID}/responsibilities").json()
    writing = next(s for s in got["steps"] if s["key"] == "writing")
    assert writing["assigned"]["name"] == "Ana Silva" and writing["acts"] == 1
    assert writing["last"]["person"]["name"] == "Ben Okafor"
    assert writing["by_others"] == 1
    assert "1 act by someone other than Ana Silva" in writing["state_say"]
    assert got["acts"][0]["act"].startswith("Record a source a person adds")
    # assigning is not itself listed as an act of a step
    assert got["acts_total"] == 1
    assert got["say"] == f"{len(got['steps']) - 1} of {len(got['steps'])} steps are assigned to nobody."

    assert client.put(f"/api/v2/studies/{ID}/responsibilities/writing",
                      json={"person": None}).json()["say"] == "The step is assigned to nobody."


def test_every_step_names_the_page_it_is_done_on():
    """The line under a page's header shows the steps of that page: which page
    a step is done on is served, not kept by the front end."""
    from ui_api.people import PAGE_OF_STEP
    from workflow.people import STEP_KEYS

    assert set(PAGE_OF_STEP) == set(STEP_KEYS)


def test_the_people_are_managed_a_name_corrected_and_a_name_nothing_names_removed(client):
    ana = client.post("/api/v2/people", json={"name": "Ana Silva"}).json()["person"]
    ben = client.post("/api/v2/people", json={"name": "Ben Okafr"}).json()["person"]
    # a name is corrected; another person's name is refused
    fixed = client.put(f"/api/v2/people/{ben['id']}/name", json={"name": " Ben  Okafor "}).json()
    assert fixed["person"]["name"] == "Ben Okafor" and fixed["person"]["id"] == ben["id"]
    assert client.put(f"/api/v2/people/{ben['id']}/name", json={"name": "ana silva"}).status_code == 409
    assert client.put(f"/api/v2/people/{ben['id']}/name", json={"name": "ben okafor"}).status_code == 200
    assert client.put("/api/v2/people/nobody/name", json={"name": "X Y"}).status_code == 404
    # Ana is assigned a step and acts; Ben is named by nothing
    client.put(f"/api/v2/studies/{ID}/responsibilities/writing", json={"person": ana["id"]},
               headers={"X-Bmdx-Person": ana["id"]})
    source = {"kind": "website", "title": "A page", "organization": "An agency", "year": "2026",
              "url": "https://example.org/page", "accessed": "2026-12-08"}
    assert client.post(f"/api/v2/studies/{ID}/sources", json=source,
                       headers={"X-Bmdx-Person": ana["id"]}).status_code == 200
    rows = {p["name"]: p for p in client.get("/api/v2/admin/people").json()["people"]}
    assert rows["Ana Silva"]["assigned"] == 1 and rows["Ana Silva"]["assigned_in"] == [ID]
    assert rows["Ana Silva"]["acts"] == 1 and rows["Ana Silva"]["last_at"]
    assert rows["Ana Silva"]["removable"] is False and rows["ben okafor"]["removable"] is True
    # a name a record names stays; one nothing names is removed
    kept = client.delete(f"/api/v2/people/{ana['id']}")
    assert kept.status_code == 409 and "set" in kept.json()["error"]["say"] and "aside" in kept.json()["error"]["say"]
    gone = client.delete(f"/api/v2/people/{ben['id']}").json()
    assert gone["say"] == "ben okafor is no longer on the list."
    assert [p["name"] for p in client.get("/api/v2/people").json()["people"]] == ["Ana Silva"]
    assert client.delete(f"/api/v2/people/{ben['id']}").status_code == 404
