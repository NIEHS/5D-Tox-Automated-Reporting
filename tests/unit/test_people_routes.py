"""People, assignments and the record of acts through the interface's routes
(ui_api.people, the server's people middleware; ADR-0044)."""

import json

import pytest

ID = "DTXSID9000001"


@pytest.fixture
def client(sessions_dir, monkeypatch):
    from fastapi.testclient import TestClient

    from web_routes.background_server import app

    folder = sessions_dir / ID
    folder.mkdir(parents=True)
    (folder / "identity.json").write_text(json.dumps({"name": "X", "dtxsid": ID}))
    monkeypatch.setenv("BMDX_PEOPLE", "1")
    return TestClient(app)


def test_off_unless_switched_on(client, monkeypatch):
    monkeypatch.delenv("BMDX_PEOPLE")
    assert client.get("/api/v2/people").json()["enabled"] is False
    assert client.get(f"/api/v2/studies/{ID}/responsibilities").json()["enabled"] is False
    refused = client.post("/api/v2/people", json={"name": "Ana Silva"})
    assert refused.status_code == 404 and refused.json()["error"]["code"] == "people_off"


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
