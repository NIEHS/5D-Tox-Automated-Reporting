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


def test_roles_come_into_force_with_the_first_one_given_and_a_step_outside_them_is_refused(client):
    ana = client.post("/api/v2/people", json={"name": "Ana Silva"}).json()["person"]
    ben = client.post("/api/v2/people", json={"name": "Ben Okafor"}).json()["person"]
    as_ana, as_ben = {"X-Bmdx-Person": ana["id"]}, {"X-Bmdx-Person": ben["id"]}
    source = {"kind": "website", "title": "A page", "organization": "An agency", "year": "2026",
              "url": "https://example.org/page", "accessed": "2026-12-08"}
    start = client.get("/api/v2/admin/people").json()
    assert start["in_force"] is False and "not in force" in start["force_say"]
    assert [r["name"] for r in start["roles"]][:3] == ["Administrator", "Every step", "Data handling"]
    # not in force: anybody, and nobody in particular, may work on any step
    assert client.post(f"/api/v2/studies/{ID}/sources", json=source).status_code == 200

    # the first role given is one that manages: anything else is refused
    first = client.put(f"/api/v2/people/{ana['id']}/roles", json={"roles": ["toxicology"]})
    assert first.status_code == 409 and first.json()["error"]["code"] == "first_role_is_administrator"
    cy = client.post("/api/v2/people", json={"name": "Cy Tran"}).json()["person"]
    client.put(f"/api/v2/people/{cy['id']}/roles", json={"roles": ["administrator"]})
    as_cy = {"X-Bmdx-Person": cy["id"]}
    # Ana is given Toxicology (the writing): the roles are in force
    given = client.put(f"/api/v2/people/{ana['id']}/roles", json={"roles": ["toxicology"]}, headers=as_cy).json()
    assert given["say"] == "Ana Silva holds: Toxicology."
    assert client.get("/api/v2/admin/people", headers=as_ana).json()["in_force"] is True
    assert client.post(f"/api/v2/studies/{ID}/sources", json={**source, "title": "B"},
                       headers=as_ana).status_code == 200
    refused = client.post(f"/api/v2/studies/{ID}/sources", json={**source, "title": "C"}, headers=as_ben)
    assert refused.status_code == 403
    nobody = client.post(f"/api/v2/studies/{ID}/sources", json={**source, "title": "D"})
    assert nobody.status_code == 403 and nobody.json()["error"]["code"] == "no_name_picked"
    # everybody still sees everything, and each step says whether it is within the roles of whoever asks
    # Ben holds no role: nothing is seen under his name
    assert client.get(f"/api/v2/studies/{ID}/responsibilities", headers=as_ben).status_code == 403
    assert refused.json()["error"]["code"] == "no_role_yet"
    # Cy is set aside: nobody active is an administrator, so anybody who holds a role may manage;
    # then Ana is one, and Ben may not
    client.put(f"/api/v2/people/{cy['id']}", json={"active": False}, headers=as_cy)
    assert client.put(f"/api/v2/people/{ana['id']}/roles",
                      json={"roles": ["toxicology", "administrator"]}, headers=as_ana).status_code == 200
    kept = client.put(f"/api/v2/people/{ben['id']}/roles", json={"roles": ["administrator"]}, headers=as_ben)
    assert kept.status_code == 403
    assert client.put(f"/api/v2/people/{ben['id']}/name", json={"name": "B"}, headers=as_ben).status_code == 403
    # an administrator writes a role, gives it, and takes it away again
    made = client.post("/api/v2/admin/roles", json={"name": "Sources", "steps": ["writing"]}, headers=as_ana).json()["role"]
    assert client.post("/api/v2/admin/roles", json={"name": "sources"}, headers=as_ana).status_code == 409
    assert client.post("/api/v2/admin/roles", json={"name": "X", "steps": ["nothing"]}, headers=as_ana).status_code == 422
    client.put(f"/api/v2/people/{ben['id']}/roles", json={"roles": [made["id"]]}, headers=as_ana)
    assert client.post(f"/api/v2/studies/{ID}/sources", json={**source, "title": "E"}, headers=as_ben).status_code == 200
    client.put(f"/api/v2/admin/roles/{made['id']}", json={"steps": ["facts"]}, headers=as_ana)
    outside = client.post(f"/api/v2/studies/{ID}/sources", json={**source, "title": "F"}, headers=as_ben)
    assert outside.status_code == 403 and outside.json()["error"]["code"] == "not_within_roles"
    say = outside.json()["error"]["say"]
    assert "Write the text and its sources" in say and "Ben Okafor" in say and "Ana Silva" in say
    seen = client.get(f"/api/v2/studies/{ID}/responsibilities", headers=as_ben).json()
    writing = next(s for s in seen["steps"] if s["key"] == "writing")
    assert writing["mine"]["allowed"] is False and writing["within"] == ["Ana Silva"]
    assert "no longer" in client.delete(f"/api/v2/admin/roles/{made['id']}", headers=as_ana).json()["say"]
    assert client.get("/api/v2/people", headers=as_ben).json()["my_roles"] == []
    # with nobody holding a role any more, the roles are no longer in force
    client.put(f"/api/v2/people/{ana['id']}/roles", json={"roles": []}, headers=as_ana)
    assert client.post(f"/api/v2/studies/{ID}/sources", json={**source, "title": "G"}).status_code == 200


def test_the_role_every_step_works_on_any_step_and_does_not_manage(client):
    ana = client.post("/api/v2/people", json={"name": "Ana Silva"}).json()["person"]
    ben = client.post("/api/v2/people", json={"name": "Ben Okafor"}).json()["person"]
    client.put(f"/api/v2/people/{ana['id']}/roles", json={"roles": ["administrator"]})
    as_ana, as_ben = {"X-Bmdx-Person": ana["id"]}, {"X-Bmdx-Person": ben["id"]}
    client.put(f"/api/v2/people/{ben['id']}/roles", json={"roles": ["every-step"]}, headers=as_ana)
    source = {"kind": "website", "title": "A page", "organization": "An agency", "year": "2026",
              "url": "https://example.org/page", "accessed": "2026-12-08"}
    assert client.post(f"/api/v2/studies/{ID}/sources", json=source, headers=as_ben).status_code == 200
    seen = client.get(f"/api/v2/studies/{ID}/responsibilities", headers=as_ben).json()
    assert all(s["mine"]["allowed"] for s in seen["steps"])
    assert client.put(f"/api/v2/people/{ana['id']}/name", json={"name": "A"}, headers=as_ben).status_code == 403


def test_a_person_with_no_role_sees_nothing_and_a_request_is_recorded_and_mailed(client, monkeypatch):
    from workflow import role_requests

    sent = []
    monkeypatch.setattr(role_requests, "_send", lambda to, subject, body: sent.append((to, subject, body)))
    ana = client.post("/api/v2/people", json={"name": "Ana Silva"}).json()["person"]
    ben = client.post("/api/v2/people", json={"name": "Ben Okafor"}).json()["person"]
    as_ana, as_ben = {"X-Bmdx-Person": ana["id"]}, {"X-Bmdx-Person": ben["id"]}
    # not in force: everybody reads
    assert client.get("/api/v2/studies", headers=as_ben).status_code == 200
    client.put(f"/api/v2/people/{ana['id']}/roles", json={"roles": ["administrator"]})
    bad = client.put("/api/v2/admin/role-request-addresses", json={"addresses": ["not an address"]}, headers=as_ana)
    assert bad.status_code == 422
    kept = client.put("/api/v2/admin/role-request-addresses",
                      json={"addresses": ["one@example.org", " two@example.org ", "ONE@example.org"]}, headers=as_ana).json()
    assert kept["addresses"] == ["one@example.org", "two@example.org"]

    # in force: Ben, and nobody in particular, see nothing but the list of names
    assert client.get("/api/v2/studies", headers=as_ben).status_code == 403
    assert client.get(f"/api/v2/studies/{ID}/state", headers=as_ben).json()["error"]["code"] == "no_role_yet"
    assert client.get("/api/v2/studies").json()["error"]["code"] == "no_name_picked"
    state = client.get("/api/v2/people", headers=as_ben).json()
    assert state["reading"]["allowed"] is False and state["reading"]["request"] is None
    assert client.get("/api/v2/people").json()["reading"]["code"] == "no_name_picked"
    # a name can still be added by somebody new
    assert client.post("/api/v2/people", json={"name": "Cy Tran"}).status_code == 200

    # Ben asks: recorded, mailed to both addresses with his name, said to him
    monkeypatch.setenv("BMDX_SMTP_HOST", "mail.example.org")
    asked = client.post("/api/v2/people/role-request", headers=as_ben).json()
    assert asked["request"]["mailed"] is True and "was sent to the administrators" in asked["say"]
    (to, subject, body), = sent
    assert to == ["one@example.org", "two@example.org"] and subject == "A role is asked for: Ben Okafor"
    assert "Ben Okafor" in body and "/app/admin" in body
    client.post("/api/v2/people/role-request", headers=as_ben)            # again at once: nothing new
    assert len(sent) == 1
    assert client.get("/api/v2/people", headers=as_ben).json()["reading"]["request"]["mailed"] is True
    rows = {p["name"]: p for p in client.get("/api/v2/admin/people", headers=as_ana).json()["people"]}
    assert rows["Ben Okafor"]["asked"]["mailed"] is True and rows["Ana Silva"]["asked"] is None
    assert client.post("/api/v2/people/role-request").status_code == 403    # nobody in particular

    # a role is given: Ben sees, and the request no longer waits
    client.put(f"/api/v2/people/{ben['id']}/roles", json={"roles": ["every-step"]}, headers=as_ana)
    assert client.get("/api/v2/studies", headers=as_ben).status_code == 200
    rows = {p["name"]: p for p in client.get("/api/v2/admin/people", headers=as_ana).json()["people"]}
    assert rows["Ben Okafor"]["asked"] is None
    assert client.post("/api/v2/people/role-request", headers=as_ben).status_code == 409


def test_a_request_that_cannot_be_mailed_is_still_recorded_and_says_so(client, monkeypatch):
    monkeypatch.delenv("BMDX_SMTP_HOST", raising=False)
    ana = client.post("/api/v2/people", json={"name": "Ana Silva"}).json()["person"]
    ben = client.post("/api/v2/people", json={"name": "Ben Okafor"}).json()["person"]
    client.put(f"/api/v2/people/{ana['id']}/roles", json={"roles": ["administrator"]})
    asked = client.post("/api/v2/people/role-request", headers={"X-Bmdx-Person": ben["id"]}).json()
    assert asked["request"]["mailed"] is False
    assert "No message could be sent: no address is stated on the Admin page" in asked["say"]
