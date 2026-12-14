"""The steps of a study taken one after another (ui_api.run_through): the
plan is derived from where the study stands, and the run stops at the first
refusal."""

from __future__ import annotations

import json

import pytest

STUDY = "DTXSID0000777"


@pytest.fixture
def study(sessions_dir):
    folder = sessions_dir / STUDY
    (folder / "files").mkdir(parents=True)
    (folder / "identity.json").write_text(json.dumps({"name": "Testane"}))
    return folder


def _states(plan):
    return {s["step"]: s["state"] for s in plan["steps"]}


def test_a_study_with_no_files_has_nothing_to_run(study):
    from ui_api.run_through import plan

    out = plan(STUDY)
    assert _states(out)["check"] == "waits"
    assert out["act"]["allowed"] is False
    assert out["steps"][0]["fix"] == "M2"


def test_files_not_yet_checked_are_checked_first_and_the_rest_follows(study, monkeypatch):
    from ui_api import run_through

    (study / "files" / "weights.xlsx").write_bytes(b"x")
    monkeypatch.setattr(run_through, "_stands", lambda dtxsid: {
        "phase": "UPLOADED", "processed": False, "method_chosen": True,
        "changed_since_process": False})
    out = run_through.plan(STUDY)
    assert _states(out) == {"check": "will_run", "confirm": "not_run", "combine": "will_run",
                            "process": "will_run"}
    assert out["act"] == {"allowed": True, "say": None}
    assert "Nothing the run makes is approved by it." in out["after_say"]


def test_a_method_no_person_chose_is_said_before_the_run(study, monkeypatch):
    from ui_api import run_through

    monkeypatch.setattr(run_through, "_stands", lambda dtxsid: {
        "phase": "UPLOADED", "processed": False, "method_chosen": False,
        "changed_since_process": False})
    out = run_through.plan(STUDY)
    process = out["steps"][-1]
    assert process["state"] == "waits" and process["fix"] == "M5"
    # the steps before it can still be run
    assert out["act"]["allowed"] is True


def test_problems_the_check_found_stop_the_plan(study, monkeypatch):
    from ui_api import run_through

    monkeypatch.setattr(run_through, "_stands", lambda dtxsid: {
        "phase": "VALIDATION_ERRORS", "processed": False, "method_chosen": True,
        "changed_since_process": False})
    out = run_through.plan(STUDY)
    assert _states(out) == {"check": "waits", "confirm": "not_run", "combine": "after",
                            "process": "after"}
    assert out["act"]["allowed"] is False and "problems" in out["act"]["say"]


def test_the_run_gives_no_persons_word_on_what_a_file_is(study, monkeypatch):
    from ui_api import run_through

    monkeypatch.setattr(run_through, "_stands", lambda dtxsid: {
        "phase": "VALIDATED", "processed": False, "method_chosen": True,
        "changed_since_process": False})
    monkeypatch.setattr(run_through, "_unconfirmed", lambda dtxsid: 3)
    out = run_through.plan(STUDY)
    confirm = out["steps"][1]
    assert confirm["state"] == "not_run" and confirm["fix"] == "M2"
    assert "3 files are not confirmed as the check read them" in confirm["say"]
    # combining does not wait for it
    assert _states(out)["combine"] == "will_run" and out["act"]["allowed"] is True


def test_a_processed_study_with_nothing_changed_has_nothing_to_run(study, monkeypatch):
    from ui_api import run_through

    monkeypatch.setattr(run_through, "_stands", lambda dtxsid: {
        "phase": "APPROVED", "processed": True, "method_chosen": True,
        "changed_since_process": False})
    monkeypatch.setattr(run_through, "_unconfirmed", lambda dtxsid: 0)
    out = run_through.plan(STUDY)
    assert set(_states(out).values()) == {"done"}
    assert out["act"] == {"allowed": False,
                          "say": "Every step is done: there is nothing to run."}

    monkeypatch.setattr(run_through, "_stands", lambda dtxsid: {
        "phase": "APPROVED", "processed": True, "method_chosen": True,
        "changed_since_process": True})
    assert _states(run_through.plan(STUDY))["process"] == "will_run"


def test_a_run_with_nothing_to_run_is_refused_in_the_plans_words(study):
    from ui_api.refusals import explain
    from ui_api.run_through import start_run_through
    from ui_api.studies import StudyRefusal

    with pytest.raises(StudyRefusal) as refused:
        start_run_through(STUDY)
    said = explain(refused.value)["error"]
    assert said["code"] == "run_through_nothing_to_run"
    assert "The study has no files." in said["say"]


def test_the_run_stops_at_the_checks_problems_and_keeps_what_ran(study, monkeypatch):
    """The check runs; it finds problems; the run ends as that refusal and
    nothing after the check is called."""
    from safeguards import guarded
    from ui_api import files_acts, long_acts, run_through

    (study / "files" / "weights.xlsx").write_bytes(b"x")
    phases = iter(["UPLOADED"])
    called: list[str] = []

    class Engine:
        def __init__(self, dtxsid, store=None):
            pass

        def state(self):
            class S:
                phase = type("P", (), {"value": next(phases, "VALIDATION_ERRORS")})
            return S()

        def publish_readiness(self):
            return {"blocking": []}

    import workflow.engine
    monkeypatch.setattr(workflow.engine, "WorkflowEngine", Engine)
    monkeypatch.setattr(run_through, "_stands", lambda dtxsid: {
        "phase": "UPLOADED", "processed": False, "method_chosen": True,
        "changed_since_process": False})
    monkeypatch.setattr(guarded, "validate_step", lambda d, s: called.append("check") or {})
    monkeypatch.setattr(guarded, "integrate_step", lambda *a: called.append("combine"))
    monkeypatch.setattr(files_acts, "_guess_with_the_check",
                        lambda d, s, r: called.append("guess") or {})

    events = [json.loads(line) for line in run_through.start_run_through(STUDY)]
    assert called == ["check", "guess"]
    assert events[-1]["event"] == "error"
    assert events[-1]["error"]["code"] == "run_through_files_have_problems"
    assert events[-1]["error"]["fix"] == "M2"
    assert any(e.get("unit") == "check" and e.get("status") == "done" for e in events)
    assert long_acts  # the stream is long_acts' own


def test_the_runs_words_address_nobody(study):
    from ui_api import run_through
    from ui_api.refusals import STUDY_REFUSALS

    words = [run_through.AFTER_SAY] + [
        STUDY_REFUSALS[c].say for c in STUDY_REFUSALS if c.startswith("run_through_")]
    for step in run_through.plan(STUDY)["steps"]:
        words.append(step["say"])
    for text in words:
        low = f" {text.lower()} "
        assert " you " not in low and " your " not in low, text
