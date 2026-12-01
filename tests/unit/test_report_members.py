"""A study taken out of the report that covers it (pipeline.report_members).

A report over several studies lists its member studies in ``studies.json``.
Taking one out leaves a report over the rest, and the report's own written
text, which was written over all of them, is marked out of date so a person
reads it again before the report is published.
"""

import json

import pytest

import common.paths
import pipeline.session_store as session_store
from pipeline import report_members
from safeguards.acts import require_deletable
from safeguards.refusals import StudyRefusal


@pytest.fixture
def umbrella(tmp_path, monkeypatch):
    """A report DTXSID1 over a rat and a mouse study, with an approved Background."""
    monkeypatch.setattr(session_store, "SESSIONS_DIR", tmp_path)
    monkeypatch.setattr(common.paths, "SESSIONS_DIR", tmp_path)
    for sid in ("DTXSID1", "DTXSID1_rat", "DTXSID1_mouse"):
        (tmp_path / sid).mkdir()
        (tmp_path / sid / "meta.json").write_text("{}")
    report = tmp_path / "DTXSID1"
    (report / "studies.json").write_text(json.dumps(
        {"rat": "DTXSID1_rat", "mouse": "DTXSID1_mouse"}))
    (report / "background.json").write_text(json.dumps(
        {"approved": True, "paragraphs": ["Written over both studies."],
         "facts": ["final", "protected"]}))
    return report


def _read(folder, name):
    return json.loads((folder / name).read_text())


def test_the_report_covers_one_study_fewer_and_its_text_is_out_of_date(umbrella):
    assert report_members.written_over_the_studies("DTXSID1") == ["background"]
    out = report_members.release_member("DTXSID1", "DTXSID1_mouse")
    assert (out["key"], out["remaining"]) == ("mouse", [("rat", "DTXSID1_rat")])
    assert _read(umbrella, "studies.json") == {"rat": "DTXSID1_rat"}
    background = _read(umbrella, "background.json")
    assert background["stale"] is True
    assert background["regenerated"] == {"reason": "studies_changed"}
    assert background["paragraphs"] == ["Written over both studies."]   # the text is kept
    assert "final" not in background.get("facts", [])
    assert out["marked"] == ["background.json"]
    # The member's own folder is the caller's to remove.
    assert (umbrella.parent / "DTXSID1_mouse").is_dir()


def test_the_last_study_out_leaves_a_report_over_none(umbrella):
    report_members.release_member("DTXSID1", "DTXSID1_mouse")
    out = report_members.release_member("DTXSID1", "DTXSID1_rat")
    assert out["remaining"] == [] and _read(umbrella, "studies.json") == {}


def test_a_study_the_report_does_not_list_is_refused(umbrella):
    with pytest.raises(ValueError, match="does not list"):
        report_members.release_member("DTXSID1", "DTXSID9_rat")
    assert _read(umbrella, "studies.json") == {"rat": "DTXSID1_rat", "mouse": "DTXSID1_mouse"}


def test_a_member_may_be_deleted_only_by_an_act_that_takes_it_out_of_its_report(umbrella):
    with pytest.raises(StudyRefusal) as refused:
        require_deletable("DTXSID1_mouse")
    assert refused.value.code == "member_of_report"
    require_deletable("DTXSID1_mouse", releasing=True)
