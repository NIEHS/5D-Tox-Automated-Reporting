"""A language model's guess of what each study file is (pipeline.classification_guess).

A guess is a reading offered to a person, never a classification: nothing but
the page reads it, and only an answer the kind of file can hold is kept as one.
"""

import json

import pytest

from pipeline import classification_guess as cg


def fp(name, file_type="txt", **kw):
    return {"filename": name, "file_type": file_type, **kw}


@pytest.fixture
def session(tmp_path):
    (tmp_path / "files").mkdir()
    return tmp_path


def answering(monkeypatch, rows, seen=None):
    def ask(dtxsid, prompt):
        if seen is not None:
            seen.append(prompt)
        return {"files": rows}
    monkeypatch.setattr(cg, "_ask", ask)


def test_an_answer_the_kind_of_file_can_hold_is_kept_with_its_source(session, monkeypatch):
    (session / "files" / "hormones_truth_male.txt").write_text("x")
    answering(monkeypatch, [{"name": "hormones_truth_male.txt", "platform": "Hormones",
                             "data_type": "tox_study", "why": "Thyroid hormones."}])

    out = cg.guess("DTXSID1", session, {"a": fp("hormones_truth_male.txt",
                                                endpoint_names=["T3", "T4", "TSH"])})
    assert out == {"asked": 1, "guessed": 1, "no_guess": 0, "model": cg.MODEL}
    kept = cg.read(session)["hormones_truth_male.txt"]
    assert (kept["platform"], kept["data_type"]) == ("Hormones", "tox_study")
    assert kept["why"] == "Thyroid hormones." and kept["model"] == cg.MODEL
    assert kept["seen"]["size"] == 1          # the file as it was when guessed


def test_an_answer_the_kind_of_file_cannot_hold_is_no_guess(session, monkeypatch):
    answering(monkeypatch, [{"name": "body_weight.xlsx", "platform": None,
                             "data_type": "gene_expression", "why": "?"},
                            {"name": "a.txt", "platform": "Liver Enzymes",
                             "data_type": "tox_study", "why": "?"}])
    out = cg.guess("DTXSID1", session, {"a": fp("body_weight.xlsx", "xlsx"),
                                        "b": fp("a.txt")})
    assert out["guessed"] == 0 and out["no_guess"] == 2
    kept = cg.read(session)
    assert kept["body_weight.xlsx"]["data_type"] is None
    assert "not gene expression" in kept["body_weight.xlsx"]["refused"]
    assert "not an assay" in kept["a.txt"]["refused"]


def test_the_model_saying_it_cannot_tell_is_kept_as_that(session, monkeypatch):
    answering(monkeypatch, [{"name": "notes.txt", "platform": None, "data_type": None,
                             "why": "The name and the measurements say nothing."}])
    cg.guess("DTXSID1", session, {"a": fp("notes.txt")})
    kept = cg.read(session)["notes.txt"]
    assert kept["data_type"] is None and kept["refused"] is None
    assert kept["why"].startswith("The name")


def test_only_names_are_sent_never_a_value_or_an_animal(session, monkeypatch):
    prompts = []
    answering(monkeypatch, [], prompts)
    cg.guess("DTXSID1", session, {"a": fp(
        "hematology_truth_male.txt", endpoint_names=["Hematocrit", "Hemoglobin"],
        animal_ids=["ANIMAL-777"], dose_groups=[0.0, 123.456], sexes=["Male"],
        n_animals_by_dose={"123.456": 5}, content_hash="sha256:abc")})

    sent = prompts[0]
    assert "Hematocrit" in sent and "hematology_truth_male.txt" in sent
    assert "ANIMAL-777" not in sent and "123.456" not in sent and "sha256" not in sent


def test_files_the_application_reads_for_itself_are_not_asked_about(session, monkeypatch):
    prompts = []
    answering(monkeypatch, [], prompts)
    out = cg.guess("DTXSID1", session, {
        "a": fp("Removal_Reasons.xlsx", "xlsx", data_type="removal_reasons")})
    assert out["asked"] == 0 and prompts == []


def test_an_answer_about_a_file_that_was_not_asked_about_is_dropped(session, monkeypatch):
    answering(monkeypatch, [{"name": "invented.txt", "platform": "Hormones",
                             "data_type": "tox_study", "why": "?"}])
    cg.guess("DTXSID1", session, {"a": fp("real.txt")})
    assert "invented.txt" not in cg.read(session)


def test_a_model_that_cannot_be_asked_loses_nothing_already_kept(session, monkeypatch):
    cg._write(session, {"old.txt": {"platform": "Hormones", "data_type": "tox_study"}})

    def broken(dtxsid, prompt):
        raise ConnectionError("gateway unreachable")
    monkeypatch.setattr(cg, "_ask", broken)

    with pytest.raises(cg.GuessUnavailable, match="gateway unreachable"):
        cg.guess("DTXSID1", session, {"a": fp("new.txt")})
    assert cg.read(session) == {"old.txt": {"platform": "Hormones", "data_type": "tox_study"}}


def test_a_guess_goes_with_its_file(session):
    cg._write(session, {"a.txt": {"platform": "Hormones"}})
    assert cg.clear(session, "a.txt") is True
    assert cg.read(session) == {} and cg.clear(session, "a.txt") is False


def test_no_test_reaches_a_real_model(session):
    """The suite-wide guard: an unpatched ask refuses."""
    with pytest.raises(cg.GuessUnavailable, match="no language model in tests"):
        cg.guess("DTXSID1", session, {"a": fp("a.txt")})
    assert not (session / cg.FILE_NAME).exists()
    assert json.dumps({})  # nothing written


def test_a_pdf_is_never_guessed(tmp_path):
    """A PDF the check could not place has no vocabulary to be guessed in: the
    model is not asked about it (it used to fail on the kind's label)."""
    from pipeline import classification_guess as guess

    fps = {"f1": {"filename": "report.pdf", "file_type": "pdf", "data_type": None}}
    assert guess.guess("DTXSID9000001", tmp_path, fps)["asked"] == 0
