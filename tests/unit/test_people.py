"""People, assignments and the record of acts (workflow.people, ADR-0044)."""

import json

import pytest

from common import actor
from workflow import people

ID = "DTXSID9000001"


@pytest.fixture
def study(sessions_dir):
    folder = sessions_dir / ID
    folder.mkdir()
    return folder


def test_a_person_is_a_name_with_an_id_and_is_never_deleted(sessions_dir):
    assert people.people() == []
    ana = people.add_person("  Ana   Silva ")
    assert ana["name"] == "Ana Silva" and ana["active"] is True
    with pytest.raises(people.PeopleError) as e:
        people.add_person("ana silva")
    assert e.value.code == "person_exists"
    with pytest.raises(people.PeopleError):
        people.add_person("  ")
    people.set_active(ana["id"], False)
    assert people.person(ana["id"])["active"] is False
    assert people.person(ana["id"], active_only=True) is None
    assert [p["id"] for p in people.people()] == [ana["id"]]


def test_a_step_is_assigned_to_a_person_or_to_nobody(study):
    ana = people.add_person("Ana Silva")
    with actor.acting_as(ana):
        held = people.assign(ID, "process", ana["id"])
    assert held["process"]["person"] == ana["id"] and held["process"]["by"]["name"] == "Ana Silva"
    with pytest.raises(people.PeopleError) as e:
        people.assign(ID, "nothing", ana["id"])
    assert e.value.code == "step_unknown"
    with pytest.raises(people.PeopleError) as e:
        people.assign(ID, "process", "p00000000")
    assert e.value.code == "person_unknown"
    assert people.assign(ID, "process", None) == {}


def test_an_act_is_recorded_under_whoever_did_it_and_someone_elses_act_shows(study):
    ana, ben = people.add_person("Ana Silva"), people.add_person("Ben Okafor")
    people.assign(ID, "sections", ana["id"])
    with actor.acting_as(ben):
        people.record_act(ID, step="sections", act="Approve a section", method="POST", path="/x")
    people.record_act(ID, step="process", act="Run the analysis", method="POST", path="/y")
    got = people.standing(ID)
    by_key = {s["key"]: s for s in got["steps"]}
    sections = by_key["sections"]
    assert sections["assigned"]["name"] == "Ana Silva" and sections["kind"] == "approve"
    assert sections["last"]["person"] == {"id": ben["id"], "name": "Ben Okafor"}
    assert sections["by_others"] == 1
    # an act with no name picked is nobody's, and is still recorded
    assert by_key["process"]["last"]["person"] is None and by_key["process"]["by_others"] == 0
    assert got["acts"][0]["act"] == "Run the analysis"            # the latest first
    assert "facts" in got["unassigned"] and "sections" not in got["unassigned"]


def test_each_changing_request_belongs_to_a_step():
    for tail, step in (("/facts", "facts"), ("/pins/definition/sections", "definition"),
                       ("/pins/method", "method"), ("/files/x.txt/remove", "files"),
                       ("/check", "files"), ("/integrate", "dataset"), ("/process", "process"),
                       ("/citations/check", "citations"), ("/citations/placed", "writing"),
                       ("/writing/summary", "writing"), ("/sources", "writing"),
                       ("/report-details", "setup"), ("/references/verdicts", "references"),
                       ("/sections/summary/accept", "sections"), ("/handoff/handouts", "release")):
        assert people.step_of(tail) == step, tail
    assert people.step_of("/something-else") is None


def test_none_of_it_is_report_content(study):
    from rendering.kept_render import content_fingerprint

    (study / "sections.json").write_text("{}")
    before = content_fingerprint(ID)
    ana = people.add_person("Ana Silva")
    people.assign(ID, "facts", ana["id"])
    people.record_act(ID, step="facts", act="State the facts", method="PUT", path="/z")
    assert content_fingerprint(ID) == before


def test_the_switch_is_off_unless_set_and_the_server_then_records_nothing(study, monkeypatch):
    from fastapi.testclient import TestClient

    from web_routes.background_server import app

    monkeypatch.delenv("BMDX_PEOPLE", raising=False)
    assert actor.enabled() is False
    client = TestClient(app)
    client.post(f"/api/nothing/{ID}/here")
    assert not (study / people.ACTS_FILE).exists()
    assert actor.current_person() is None


def test_section_history_names_the_person_acting():
    from workflow.section_writes import event

    ana = {"id": "p1", "name": "Ana Silva"}
    kwargs = dict(key="summary", cause="accept", status="approved", act="accept", actor="person",
                  author="person", prior_version=None, changed=True, chash="h")
    with actor.acting_as(ana):
        assert event(**kwargs)["user"] == "Ana Silva"
    assert event(**kwargs)["user"] is None
