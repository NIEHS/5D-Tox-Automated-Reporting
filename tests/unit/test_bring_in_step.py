"""Bringing a batch of files into a study (workflow.steps.bring_in_step).

The step carries out what pipeline.intake planned: it writes only what was
accepted, writes nothing at all while a row still waits on an answer, and a
file it replaces is kept rather than overwritten.
"""

import pytest

from workflow.store import DiskPoolStore
from workflow.errors import StepError
from workflow.steps import bring_in_step

WIDE = "Dose\tBody Weight\n0\t188.1\n"


@pytest.fixture
def study(sessions_dir, tmp_path):
    (sessions_dir / "DTXSID9000001" / "files").mkdir(parents=True)
    batch = tmp_path / "batch"
    batch.mkdir()
    return sessions_dir / "DTXSID9000001", batch


def run(batch, **kw):
    return bring_in_step("DTXSID9000001", batch, DiskPoolStore(), **kw)


def files_of(session):
    return sorted(p.name for p in (session / "files").iterdir())


def test_the_files_the_plan_accepted_are_brought_in(study):
    session, batch = study
    (batch / "body_weight.txt").write_text(WIDE)
    (batch / "organ_weights.txt").write_text("Dose\tLiver\n0\t9.9\n")

    out = run(batch)
    assert out["applied"] is True
    assert out["brought_in"] == ["body_weight.txt", "organ_weights.txt"]
    assert files_of(session) == ["body_weight.txt", "organ_weights.txt"]
    # Nothing is left behind in the batch.
    assert list(batch.iterdir()) == []


def test_a_refused_file_is_not_written_into_the_study(study):
    session, batch = study
    (batch / "notes.docx").write_bytes(b"PK\x03\x04 a document")
    (batch / "body_weight.txt").write_text(WIDE)

    out = run(batch)
    assert out["brought_in"] == ["body_weight.txt"]
    assert files_of(session) == ["body_weight.txt"]
    assert out["counts"]["refused"] == 1


def test_nothing_is_brought_in_while_a_row_waits_on_an_answer(study):
    session, batch = study
    (session / "files" / "body_weight.txt").write_text(WIDE)
    (batch / "body_weight.txt").write_text("Dose\tBody Weight\n0\t999\n")
    (batch / "organ_weights.txt").write_text("Dose\tLiver\n0\t9.9\n")

    out = run(batch)
    assert out["applied"] is False
    assert out["counts"]["needs_answer"] == 1
    # Not even the file nobody had to answer for: the batch is one act.
    assert (session / "files" / "body_weight.txt").read_text() == WIDE
    assert files_of(session) == ["body_weight.txt"]


def test_a_replaced_file_is_kept_among_the_removed_files(study):
    session, batch = study
    (session / "files" / "body_weight.txt").write_text(WIDE)
    (batch / "body_weight.txt").write_text("Dose\tBody Weight\n0\t999\n")

    out = run(batch, answers={"replace": ["body_weight.txt"]})
    assert out["applied"] is True and out["replaced"] == ["body_weight.txt"]
    assert (session / "files" / "body_weight.txt").read_text().endswith("999\n")

    kept = [p for p in (session / "_removed").rglob("body_weight.txt")]
    assert len(kept) == 1 and kept[0].read_text() == WIDE


def test_what_a_person_said_a_replaced_file_was_goes_with_it(study):
    session, batch = study
    (session / "files" / "hormones.txt").write_text(WIDE)
    from pipeline.classifications import read as read_statements
    from pipeline.classifications import state
    state(session, "hormones.txt", "Hormones", "tox_study", "table")

    (batch / "hormones.txt").write_text("Dose\tT4\n0\t2.2\n")
    run(batch, answers={"replace": ["hormones.txt"]})

    assert "hormones.txt" not in read_statements(session)


def test_a_dry_run_plans_and_carries_nothing_out(study):
    session, batch = study
    (batch / "body_weight.txt").write_text(WIDE)

    out = run(batch, apply=False)
    assert out["applied"] is False
    assert out["counts"]["add"] == 1
    assert out["rows"][0]["verdict"] == "add"
    assert files_of(session) == []
    assert (batch / "body_weight.txt").exists()


def test_a_study_that_does_not_exist_is_refused(sessions_dir, tmp_path):
    with pytest.raises(StepError) as raised:
        bring_in_step("DTXSID9000002", tmp_path, DiskPoolStore())
    assert raised.value.status_code == 404


def test_a_file_brought_into_a_combined_study_says_what_it_clears_and_waits(study):
    """It used to clear the combined data and everything computed from it
    without a word."""
    session, batch = study
    (session / "integrated.json").write_text("{}")
    (session / "validation_report.json").write_text("{}")
    (batch / "body_weight.txt").write_bytes(b"Dose\tBody Weight\n0\t1.0\n")

    out = run(batch)
    assert out["applied"] is False and out["brought_in"] == []
    assert out["clears"]["answered"] is False
    assert "clears the combined data" in out["clears"]["say"]
    assert (session / "integrated.json").exists() and files_of(session) == []

    out = run(batch, answers={"clear_combined": True})
    assert out["applied"] is True and out["brought_in"] == ["body_weight.txt"]
    assert not (session / "integrated.json").exists()


def test_a_study_never_checked_is_asked_nothing(study):
    """Nothing was made from its files yet, so nothing is cleared."""
    session, batch = study
    (batch / "body_weight.txt").write_bytes(b"Dose\tBody Weight\n0\t1.0\n")
    out = run(batch)
    assert out["applied"] is True and "clears" not in out


def test_a_file_brought_into_a_checked_study_says_what_it_clears_and_waits(study):
    """A study that was checked and not yet combined: bringing a file in
    deleted the result of the check and the conflicts settled between the
    files, and the answer had not said so (it spoke only for a combined
    study, while the clearing went by pool_has_progressed)."""
    session, batch = study
    (session / "validation_report.json").write_text("{}")
    (session / "precedence.json").write_text("{}")
    (batch / "body_weight.txt").write_bytes(b"Dose\tBody Weight\n0\t1.0\n")

    out = run(batch)
    assert out["applied"] is False and out["brought_in"] == []
    clears = out["clears"]
    assert clears["answered"] is False and clears["combined"] is False
    assert clears["deleted"] == ["validation_report.json", "precedence.json"]
    assert "clears the result of that check" in clears["say"]
    assert "conflicts settled between the files" in clears["say"]
    assert "combined" not in clears["say"]
    assert (session / "validation_report.json").exists()
    assert (session / "precedence.json").exists() and files_of(session) == []

    out = run(batch, answers={"clear_combined": True})
    assert out["applied"] is True and out["brought_in"] == ["body_weight.txt"]
    assert not (session / "validation_report.json").exists()
    assert not (session / "precedence.json").exists()


def test_a_dry_run_on_a_checked_study_says_what_would_be_cleared(study):
    session, batch = study
    (session / "validation_report.json").write_text("{}")
    (batch / "body_weight.txt").write_bytes(b"Dose\tBody Weight\n0\t1.0\n")
    out = run(batch, apply=False)
    assert out["clears"]["deleted"] == ["validation_report.json"]
    assert "conflicts settled" not in out["clears"]["say"]
    assert (session / "validation_report.json").exists()


@pytest.mark.parametrize("made", [
    [], ["validation_report.json"], ["validation_report.json", "precedence.json"],
    ["integrated.json"],
    ["validation_report.json", "integrated.json", "animal_report.json",
     "_cache_ntp_1.json", "_cache_bmds_1.json", "session.duckdb", "summary.json"],
    ["_cache_ntp_1.json"],        # nothing checked or combined: nothing is cleared
])
def test_what_is_announced_is_exactly_what_is_cleared(study, made):
    """In every state: no `clears`, and nothing gone; or `clears`, and what it
    lists is what is gone and marked once the person agreed."""
    import json

    session, batch = study
    for name in made:
        (session / name).write_text(json.dumps(
            {"approved": True, "paragraphs": ["text"]} if name == "summary.json" else {}))
    (batch / "body_weight.txt").write_bytes(b"Dose\tBody Weight\n0\t1.0\n")
    before = {p.name for p in session.iterdir()}

    out = run(batch)
    if "clears" not in out:
        assert out["applied"] is True
        assert {p.name for p in session.iterdir()} == before
        return
    announced = out["clears"]
    assert out["applied"] is False and {p.name for p in session.iterdir()} == before

    out = run(batch, answers={"clear_combined": True})
    assert out["applied"] is True
    gone = before - {p.name for p in session.iterdir()}
    assert gone == set(announced["deleted"])
    stale = sorted(p.name for p in session.glob("*.json")
                   if p.name in before and json.loads(p.read_text()).get("stale"))
    assert stale == sorted(announced["marked_stale"])
