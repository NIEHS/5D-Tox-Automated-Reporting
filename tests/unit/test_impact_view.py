"""What a change affects (P2): for the study as it stands, what each kind of
change would redo or undo (ui_api.impact). Every statement is read from the
derivation the act itself uses; the read writes nothing."""

import json
import re

import pytest

from safeguards.refusals import StudyRefusal
from tests.unit.test_demo_data_dataset import INTEGRATED
from ui_api.impact import impact_view, would_clear, would_mark_out_of_date

STUDY = "DTXSID0000911"
EMPTY = "DTXSID0000912"
REPORT = "DTXSID0000913"
RAT, MOUSE = f"{REPORT}_rat", f"{REPORT}_mouse"
BOOK = f"{STUDY}_published"


def _folder(root, sid, **files):
    d = root / sid
    d.mkdir()
    (d / "meta.json").write_text("{}")
    (d / "identity.json").write_text(json.dumps({"name": "X"}))
    for name, data in files.items():
        (d / name.replace("__", ".")).write_text(json.dumps(data))
    return d


def _progress(d):
    """A study checked, combined, accounted for and processed, with an
    approved results section, an approved Summary and an approved Background."""
    (d / "files").mkdir()
    (d / "files" / "body_weight.txt").write_text("x")
    (d / "validation_report.json").write_text(json.dumps(
        {"fingerprints": {}, "issues": [], "coverage_matrix": {}}))
    (d / "integrated.json").write_text(json.dumps(INTEGRATED))
    for name in ("precedence.json", "_category_lookup.json",
                 "genomics.sidecar.json", "animal_report.json", "integration_basis.json",
                 "_cache_ntp_aa.json", "_cache_sections_bb.json", "_cache_bmds_cc.json",
                 ".session_db.fingerprint", ".prepare_content.fingerprint",
                 ".prepare_content.outputs.json", "session.duckdb"):
        (d / name).write_text("{}")
    (d / "session_parquet").mkdir()
    (d / "session_parquet" / "t.parquet").write_text("x")
    (d / "bm2_body-weight.json").write_text(json.dumps(
        {"approved": True, "title": "Body Weight", "narrative": ["text"], "source": "generated"}))
    (d / "summary.json").write_text(json.dumps(
        {"approved": True, "paragraphs": ["text"], "source": "generated",
         "facts": ["final", "protected"]}))
    (d / "background.json").write_text(json.dumps(
        {"approved": True, "paragraphs": ["text"], "facts": ["final", "protected"]}))
    return d


@pytest.fixture
def store(sessions_dir):
    _progress(_folder(sessions_dir, STUDY))
    (_folder(sessions_dir, EMPTY) / "files").mkdir()
    _folder(sessions_dir, REPORT, studies__json={"rat": RAT, "mouse": MOUSE},
            background__json={"approved": True, "paragraphs": ["text"]})
    _progress(_folder(sessions_dir, RAT))
    (_folder(sessions_dir, MOUSE) / "files").mkdir()
    _folder(sessions_dir, BOOK, published_clone__json={"twin": STUDY})
    return sessions_dir


def _snapshot(root):
    return {str(p.relative_to(root)): (p.stat().st_mtime_ns, p.stat().st_size)
            for p in root.rglob("*")}


def _refusal_say(sid, action):
    """The words the act itself is refused in."""
    from safeguards.acts import require
    from ui_api.refusals import explain
    from workflow.errors import StepError
    with pytest.raises(StepError) as e:
        require(sid, action)
    return explain(e.value)["error"]["say"]


def _by_id(view):
    return {c["id"]: c for c in view["changes"]}


def test_every_kind_of_change_is_listed_with_the_page_it_is_made_on(store):
    view = impact_view(STUDY)
    assert view["kind"] == "study" and view["applies"] == {"allowed": True, "say": None}
    assert [(c["id"], c["where"]) for c in view["changes"]] == [
        ("bring_in", "M2"), ("remove_file", "M2"), ("start_over", "M2"), ("fact", "M4"),
        ("method", "M5"), ("definition", "M5"), ("process", "P1"), ("delete", "M1")]
    for c in view["changes"]:
        assert c["say"] and c["undo"]["say"] and c["undo"]["possible"] in ("yes", "no", "partly")
    assert [s["id"] for s in view["standing"] if s["there"]] == [
        "checked", "combined", "accounted", "processed", "sections"]


def test_the_read_writes_nothing(store):
    before = _snapshot(store)
    for sid in (STUDY, EMPTY, REPORT, RAT, MOUSE, BOOK):
        impact_view(sid)
    assert _snapshot(store) == before


def test_a_file_change_on_a_processed_study_says_what_is_cleared_and_marked(store):
    c = _by_id(impact_view(STUDY))["bring_in"]
    assert c["affects"] is True and c["can"]["allowed"] is True
    assert [r["what"] for r in c["cleared"]] == ["check", "dataset", "animals", "results"]
    assert [r["fix"] for r in c["run_again"]] == ["M2", "M3", "P1"]
    # The Summary is written from the data: marked out of date, its approval
    # to be given again. The Background (from the chemical's identity) and the
    # results section (its numbers are computed again) are not.
    assert [s["key"] for s in c["out_of_date"]] == ["summary"]
    assert [s["title"] for s in c["approvals"]] == ["Summary"]
    assert any("benchmark dose computations" in k for k in c["kept"])
    assert any("removed files" in k for k in c["kept"])
    assert c["undo"]["possible"] == "partly"
    # Removing a file and changing a fact (which arrives in a file) do the same.
    for other in ("remove_file", "fact"):
        o = _by_id(impact_view(STUDY))[other]
        assert (o["cleared"], o["run_again"], o["out_of_date"]) == (
            c["cleared"], c["run_again"], c["out_of_date"])


def test_what_is_said_is_what_the_act_does(store):
    """The one list this page keeps is held to the core: the real invalidation
    deletes and marks exactly what the page said it would."""
    from pipeline.pool_state import invalidate_pool_artifacts

    session = store / STUDY
    said_cleared = would_clear(session)
    said_marked = would_mark_out_of_date(session)
    assert "_cache_bmds_cc.json" not in said_cleared and said_marked == ["summary"]
    done = invalidate_pool_artifacts(STUDY)
    assert sorted(n.rstrip("/") for n in done["deleted"]) == sorted(said_cleared)
    assert sorted(n[:-5] for n in done["marked_stale"]) == said_marked
    assert (session / "_cache_bmds_cc.json").exists()
    # And after it, nothing is left for a second change to clear or mark.
    after = _by_id(impact_view(STUDY))["bring_in"]
    assert after["affects"] is False and after["cleared"] == [] and after["out_of_date"] == []


def test_a_study_with_nothing_made_yet_says_a_change_affects_nothing(store):
    view = impact_view(EMPTY)
    assert view["say"].startswith("Nothing has been made from this study's files yet")
    changes = _by_id(view)
    for key in ("bring_in", "remove_file", "fact", "method", "process"):
        assert changes[key]["affects"] is False, key
        assert changes[key]["cleared"] == [] and changes[key]["out_of_date"] == []
    assert "affects nothing now" in changes["bring_in"]["say"]
    assert changes["bring_in"]["can"]["allowed"] is True
    # What cannot be done now is said in the act's own refusal, never offered.
    assert changes["start_over"]["can"]["allowed"] is False
    assert changes["start_over"]["can"]["say"] == _refusal_say(EMPTY, "RESET")
    assert changes["process"]["can"] == {"allowed": False, "say": _refusal_say(EMPTY, "PROCESS")}
    assert "has not been run" in changes["process"]["say"]


def test_starting_over_is_the_dry_run_of_the_act(store):
    from ui_api.files_acts import reset_dry_run

    c = _by_id(impact_view(STUDY))["start_over"]
    dry = reset_dry_run(STUDY)
    assert c["say"] == dry["say"] and c["undo"] == {"possible": "no", "say": dry["deleted_say"]}
    assert c["kept"] == [dry["kept_say"]]
    assert sorted(s["key"] for s in c["sections_removed"]) == dry["sections"]
    assert sorted(s["title"] for s in c["approvals"]) == ["Body Weight", "Summary"]


def test_another_method_is_the_method_pages_consequence(store):
    from ui_api.pins import pins_view

    c = _by_id(impact_view(STUDY))["method"]
    assert c["say"] == pins_view(STUDY)["consequence"]
    assert c["affects"] is True and [r["fix"] for r in c["run_again"]] == ["P1"]
    assert c["cleared"] == [] and c["cannot_say"]


def test_process_again_names_the_approvals_a_changed_number_would_withdraw(store):
    c = _by_id(impact_view(STUDY))["process"]
    assert [s["title"] for s in c["approvals_at_risk"]] == ["Body Weight"]
    assert "only when the run changes its numbers or its wording" in c["say"]
    assert any(k.startswith("The Summary: a person owns its text") for k in c["kept"])
    assert c["cannot_say"] == ["Whether a run changes any number cannot be said before it is made."]


def test_deleting_a_study_of_a_report_says_the_report_covers_one_fewer(store):
    from ui_api.study_steps import delete_study_dry_run

    view = impact_view(RAT)
    assert view["kind"] == "member" and view["report"] == REPORT
    c = _by_id(view)["delete"]
    dry = delete_study_dry_run(RAT)["confirm"]
    assert [r["say"] for r in c["cleared"]] == [d["say"] for d in dry["deletes"]]
    membership = c["cleared"][0]
    assert membership["what"] == "membership"
    assert "the report then covers the mouse study only" in membership["say"]
    assert "(Background) is marked out of date" in membership["say"]
    assert [a["title"] for a in c["approvals"]] == dry["approvals_lost"]
    assert c["undo"]["possible"] == "no"
    # A data change in a study of a report: what is not done to the report is said.
    assert any(REPORT in s for s in _by_id(view)["bring_in"]["cannot_say"])


def test_a_report_offers_its_studies_and_says_what_deleting_each_part_affects(store):
    view = impact_view(REPORT)
    assert view["kind"] == "report" and view["standing"] == []
    assert [(m["key"], m["id"], m["exists"]) for m in view["studies"]] == [
        ("rat", RAT, True), ("mouse", MOUSE, True)]
    assert [c["id"] for c in view["changes"]] == ["definition", "delete"]
    parts = _by_id(view)["delete"]["parts"]
    assert [(p["role"], p["id"]) for p in parts] == [
        ("umbrella", REPORT), ("sub_study", RAT), ("sub_study", MOUSE)]
    assert "covers the remaining studies only" in parts[0]["kept_say"]
    assert parts[0]["approvals"] == ["Background"]


def test_a_published_books_content_cannot_be_changed(store):
    view = impact_view(BOOK)
    assert view["applies"]["allowed"] is False and view["changes"] == []
    assert "published book's own content" in view["say"]


def test_refused_for_no_such_study_and_served_by_the_route(store, client):
    with pytest.raises(StudyRefusal) as e:
        impact_view("DTXSID0000999")
    assert e.value.code == "study_not_found"
    assert client.get("/api/v2/studies/DTXSID0000999/impact").status_code == 404
    got = client.get(f"/api/v2/studies/{STUDY}/impact")
    assert got.status_code == 200
    assert got.json()["id"] == STUDY and len(got.json()["changes"]) == 8


def test_the_words_are_plain(store):
    for sid in (STUDY, EMPTY, REPORT, RAT, BOOK):
        text = json.dumps(impact_view(sid))
        assert not re.search(r"\b(you|your|wizard)\b", text, re.I), sid
