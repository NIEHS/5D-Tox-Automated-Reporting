"""Bringing a study's data files in, over HTTP (module M2).

The batch is one act. These tests go through the route, because the shape the
page reads — the plan, the counts, the refusal envelope — is what matters, and
the browser sends a multipart body, not a dict.
"""

import io
import json

import pytest

DTX = "DTXSID9000077"
WIDE = b"Dose\tBody Weight\n0\t188.1\n"
PER_ANIMAL = b"Animal ID\tDose\tSD0\n1\t0\t188.1\n"

FILES = f"/api/v2/studies/{DTX}/files"


@pytest.fixture
def study(sessions_dir):
    d = sessions_dir / DTX
    (d / "files").mkdir(parents=True)
    (d / "identity.json").write_text(json.dumps({"name": "Test chemical", "dtxsid": DTX}))
    return d


def send(client, *files, **form):
    """A multipart batch, as a browser sends it."""
    parts = [("files", (name, io.BytesIO(content), "application/octet-stream"))
             for name, content in files]
    if "answers" in form:
        form["answers"] = json.dumps(form["answers"])
    return client.post(FILES, files=parts, data={k: str(v) for k, v in form.items()})


def row(body, name):
    return next(r for r in body["rows"] if r["name"] == name)


# ---------------------------------------------------------------------------
# The working path
# ---------------------------------------------------------------------------

def test_the_files_are_brought_in_and_the_page_is_told_what_happened(client, study):
    r = send(client, ("body_weight.txt", WIDE), ("organ_weights.txt", b"Dose\tLiver\n0\t9.9\n"))
    assert r.status_code == 200, r.text
    body = r.json()

    assert body["applied"] is True
    assert sorted(body["brought_in"]) == ["body_weight.txt", "organ_weights.txt"]
    assert body["counts"]["add"] == 2
    assert sorted(p.name for p in (study / "files").iterdir()) == [
        "body_weight.txt", "organ_weights.txt"]
    # The page's next read is against the files as they are now.
    assert body["files_token"].startswith("sha256:")


def test_a_file_that_is_not_study_data_is_refused_in_words(client, study):
    r = send(client, ("notes.docx", b"PK\x03\x04 a document"), ("body_weight.txt", WIDE))
    body = r.json()

    refused = row(body, "notes.docx")
    assert refused["verdict"] == "refused" and refused["code"] == "file_type_refused"
    assert "not a data file" in refused["say"]
    # The rest of the batch still came in: a refusal is per file.
    assert body["brought_in"] == ["body_weight.txt"]


def test_a_batch_of_nothing_usable_brings_nothing_in(client, study):
    r = send(client, ("notes.docx", b"PK\x03\x04 a document"))
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "batch_refused"
    assert list((study / "files").iterdir()) == []


def test_no_files_sent_is_said_rather_than_crashing(client, study):
    r = client.post(FILES, data={})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "no_files_sent"


# ---------------------------------------------------------------------------
# What waits on a person
# ---------------------------------------------------------------------------

def test_nothing_is_brought_in_while_one_file_waits_on_an_answer(client, study):
    (study / "files" / "body_weight.txt").write_bytes(WIDE)

    r = send(client, ("body_weight.txt", b"Dose\tBody Weight\n0\t999\n"),
             ("organ_weights.txt", b"Dose\tLiver\n0\t9.9\n"))
    assert r.status_code == 409
    error = r.json()["error"]
    assert error["code"] == "answer_required"
    assert "the batch is one act" in error["say"]
    # The plan comes back, so the answer is given against what was found.
    waiting = next(one for one in error["details"]["rows"] if one["needs_answer"])
    assert waiting["name"] == "body_weight.txt" and waiting["verdict"] == "replace"
    assert (study / "files" / "body_weight.txt").read_bytes() == WIDE
    assert not (study / "files" / "organ_weights.txt").exists()


def test_the_answer_brings_the_whole_batch_in(client, study):
    (study / "files" / "body_weight.txt").write_bytes(WIDE)

    r = send(client, ("body_weight.txt", b"Dose\tBody Weight\n0\t999\n"),
             answers={"replace": ["body_weight.txt"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["replaced"] == ["body_weight.txt"]
    assert (study / "files" / "body_weight.txt").read_bytes().endswith(b"999\n")
    # The old one is kept, not overwritten.
    assert [p for p in (study / "_removed").rglob("body_weight.txt")]


def test_a_per_animal_table_without_units_waits_on_an_answer(client, study):
    r = send(client, ("hormones.csv", PER_ANIMAL))
    assert r.status_code == 409
    rows = r.json()["error"]["details"]["rows"]
    assert rows[0]["needs_answer"] == "without_units"
    assert "[units pending]" in rows[0]["say"]


def test_a_units_file_comes_in_with_its_table(client, study):
    units = json.dumps({"Body Weight": "grams"}).encode()
    r = send(client, ("hormones.csv", PER_ANIMAL), ("hormones.units.json", units))
    assert r.status_code == 200, r.text
    assert sorted(r.json()["brought_in"]) == ["hormones.csv", "hormones.units.json"]


# ---------------------------------------------------------------------------
# Nothing is written by a plan
# ---------------------------------------------------------------------------

def test_a_file_brought_into_a_combined_study_waits_on_what_it_clears(client, study):
    """It used to clear the combined data and all computed from it silently."""
    (study / "integrated.json").write_text("{}")
    r = send(client, ("body_weight.txt", WIDE))
    assert r.status_code == 409
    error = r.json()["error"]
    assert error["code"] == "clears_combined_data"
    assert "clears the combined data" in error["details"]["clears"]["say"]
    assert (study / "integrated.json").exists() and not (study / "files" / "body_weight.txt").exists()

    r = send(client, ("body_weight.txt", WIDE), answers={"clear_combined": True})
    assert r.status_code == 200, r.text
    assert r.json()["applied"] is True and r.json()["clears"]["answered"] is True
    assert not (study / "integrated.json").exists()


def test_a_dry_run_says_what_would_happen_and_writes_nothing(client, study):
    r = send(client, ("body_weight.txt", WIDE), dry_run=True)
    body = r.json()

    assert body["applied"] is False and body["dry_run"] is True
    assert body["counts"]["add"] == 1
    assert row(body, "body_weight.txt")["verdict"] == "add"
    assert list((study / "files").iterdir()) == []
    # a plan is not an act: nothing is recorded of it (ADR-0044)
    assert not (study / "acts.jsonl").exists()


def test_bringing_files_in_is_recorded_with_the_files_it_was_about(client, study):
    r = send(client, ("body_weight.txt", WIDE))
    assert r.status_code == 200 and r.json()["applied"] is True
    lines = [json.loads(x) for x in (study / "acts.jsonl").read_text().splitlines()]
    assert [(a["step"], a["about"]) for a in lines] == [
        ("files", [{"kind": "file", "name": "body_weight.txt"}])]


def test_a_batch_sent_against_files_that_changed_is_refused(client, study):
    r = send(client, ("body_weight.txt", WIDE), files_token="sha256:not-the-one")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "files_changed"
    assert list((study / "files").iterdir()) == []


def test_the_scratch_folder_does_not_stay_behind(client, study):
    send(client, ("body_weight.txt", WIDE))
    assert [p.name for p in study.iterdir() if p.name.startswith("_intake_")] == []


def test_a_name_with_a_path_in_it_cannot_write_outside_the_study(client, study):
    send(client, ("../../escaped.txt", WIDE))
    assert not (study.parent.parent / "escaped.txt").exists()
    assert [p.name for p in (study / "files").iterdir()] == ["escaped.txt"]


def test_a_study_that_does_not_exist_is_refused(client, sessions_dir):
    r = client.post("/api/v2/studies/DTXSID9000088/files",
                    files=[("files", ("a.txt", io.BytesIO(WIDE), "text/plain"))])
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "study_not_found"


# ---------------------------------------------------------------------------
# The check
# ---------------------------------------------------------------------------

def _events(lines):
    return [json.loads(line) for line in lines if line.strip()]


def test_the_check_runs_as_one_told_act(client, study, monkeypatch):
    import safeguards.guarded as guarded

    (study / "files" / "body_weight.txt").write_bytes(WIDE)
    report = {"dtxsid": DTX, "fingerprints": {}, "issues": [
        {"severity": "warning", "issue_type": "redundant_files",
         "message": "two files hold the same data", "files_involved": []}]}
    monkeypatch.setattr(guarded, "validate_step", lambda dtxsid, store: report)

    with client.stream("POST", f"/api/v2/studies/{DTX}/check") as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/x-ndjson")
        events = _events(r.iter_lines())

    assert events[0] == {"event": "step", "unit": "check", "status": "computing",
                         "say": "Checking the study's files"}
    assert events[-1]["event"] == "result" and events[-1]["ok"] is True
    assert events[-1]["summary"]["look"] == 1


def test_the_check_is_refused_on_a_study_with_no_files(client, study):
    with client.stream("POST", f"/api/v2/studies/{DTX}/check") as r:
        r.read()
        assert r.status_code == 404
        assert json.loads(r.text)["error"]["code"] == "no_files"


# ---------------------------------------------------------------------------
# Taking a file out: the way out of a check that blocks
# ---------------------------------------------------------------------------

def test_the_dry_run_says_what_would_go_and_takes_nothing(client, study):
    (study / "files" / "body_weight.txt").write_bytes(WIDE)
    (study / "files" / "body_weight.units.json").write_text('{"Body Weight": "grams"}')

    r = client.get(f"{FILES}/body_weight.txt/removal-preview")
    assert r.status_code == 200, r.text
    said = r.json()

    assert said["file"] == "body_weight.txt"
    assert [c["name"] for c in said["companions"]] == ["body_weight.units.json"]
    assert "the units of its measurements" in said["companions"][0]["say"]
    assert said["kept"] is True and "kept among" in said["kept_say"]
    # Nothing moved.
    assert (study / "files" / "body_weight.txt").exists()


def test_a_file_is_taken_out_with_what_rides_on_it(client, study):
    (study / "files" / "body_weight.txt").write_bytes(WIDE)
    (study / "files" / "body_weight.units.json").write_text('{"Body Weight": "grams"}')

    r = client.post(f"{FILES}/body_weight.txt/remove")
    assert r.status_code == 200, r.text
    done = r.json()

    assert sorted(done["removed"]) == ["body_weight.txt", "body_weight.units.json"]
    assert list((study / "files").iterdir()) == []
    # Kept, not deleted.
    assert [p for p in (study / "_removed").rglob("body_weight.txt")]


def test_a_companion_is_not_removed_on_its_own(client, study):
    (study / "files" / "body_weight.txt").write_bytes(WIDE)
    (study / "files" / "body_weight.sidecar.json").write_text("{}")

    r = client.post(f"{FILES}/body_weight.sidecar.json/remove")
    assert r.status_code == 400
    error = r.json()["error"]
    assert error["code"] == "companion_not_removable"
    assert "Remove the data file instead" in error["say"]
    assert (study / "files" / "body_weight.sidecar.json").exists()


def test_a_file_the_study_does_not_have_is_said_not_crashed(client, study):
    (study / "files" / "body_weight.txt").write_bytes(WIDE)   # the study has files
    r = client.post(f"{FILES}/gone.txt/remove")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "file_not_in_pool"


def test_a_study_with_no_files_says_there_is_nothing_to_remove(client, study):
    r = client.post(f"{FILES}/anything.txt/remove")
    assert r.status_code == 409
    assert r.json()["error"]["say"] == "This study has no files to remove."


def test_a_removal_sent_against_files_that_changed_is_refused(client, study):
    (study / "files" / "body_weight.txt").write_bytes(WIDE)

    r = client.post(f"{FILES}/body_weight.txt/remove",
                    data={"files_token": "sha256:not-the-one"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "files_changed"
    assert (study / "files" / "body_weight.txt").exists()


# ---------------------------------------------------------------------------
# Saying what a file is
# ---------------------------------------------------------------------------

CLASSIFIED = f"/api/v2/studies/{DTX}/files"


def checked(study, client):
    """A study whose files have been checked, so what each one is can be said."""
    (study / "files" / "body_weight_truth_male.txt").write_bytes(WIDE)
    (study / "files" / "hormones_truth_male.txt").write_bytes(
        b"Dose\tT4\n0\t2.2\n")
    with client.stream("POST", f"/api/v2/studies/{DTX}/check") as r:
        r.read()
    return study


def view(client):
    return client.get(FILES).json()


def row_of(body, name):
    return next(r for r in body["files"] if r["name"] == name)


def test_a_person_says_what_a_file_is_and_it_stands(client, study):
    checked(study, client)

    r = client.put(f"{CLASSIFIED}/hormones_truth_male.txt/classification",
                   json={"platform": "Hormones", "data_type": "tox_study"})
    assert r.status_code == 200, r.text
    assert "a person says it is" in r.json()["say"]

    said = row_of(view(client), "hormones_truth_male.txt")["classification"]
    assert (said["platform"], said["data_type"]) == ("Hormones", "tox_study")
    assert said["status"] in ("confirmed", "changed")
    # It is kept with the study, so the next check cannot revert it.
    import json as _json
    kept = _json.loads((study / "classifications.json").read_text())
    assert kept["hormones_truth_male.txt"]["platform"] == "Hormones"


def test_what_a_kind_of_file_cannot_hold_is_refused_with_the_reason(client, study):
    checked(study, client)

    r = client.put(f"{CLASSIFIED}/body_weight_truth_male.txt/classification",
                   json={"platform": "Body Weight", "data_type": "gene_expression"})
    assert r.status_code == 400
    error = r.json()["error"]
    assert error["code"] == "classification_not_allowed"
    # The reason is the kind of file's, not a generic refusal.
    assert error["say"] == ("A study table holds the study's own measurements, or "
                            "gap-filled for benchmark dose modeling — not gene expression.")


def test_gene_expression_is_refused_an_assay_of_its_own(client, study):
    """A .bm2 CAN hold gene expression, and then the assay must be left empty."""
    checked(study, client)
    (study / "files" / "genomic.bm2").write_bytes(b"\xac\xed\x00\x05 a project")
    with client.stream("POST", f"/api/v2/studies/{DTX}/check") as r:
        r.read()

    r = client.put(f"{CLASSIFIED}/genomic.bm2/classification",
                   json={"platform": "Body Weight", "data_type": "gene_expression"})
    assert r.status_code == 400
    assert "Gene expression has no assay of its own" in r.json()["error"]["say"]


def test_a_file_the_study_does_not_have_cannot_be_spoken_for(client, study):
    checked(study, client)
    r = client.put(f"{CLASSIFIED}/gone.txt/classification",
                   json={"platform": "Hormones", "data_type": "tox_study"})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "classification_unknown_file"


def test_a_statement_can_be_taken_back(client, study):
    checked(study, client)
    client.put(f"{CLASSIFIED}/hormones_truth_male.txt/classification",
               json={"platform": "Hormones", "data_type": "tox_study"})

    r = client.delete(f"{CLASSIFIED}/hormones_truth_male.txt/classification")
    assert r.status_code == 200, r.text
    assert "until the files are checked again" in r.json()["say"]
    import json as _json
    kept = _json.loads((study / "classifications.json").read_text())
    assert "hormones_truth_male.txt" not in kept


def test_confirming_records_what_the_check_read_and_changes_nothing_else(client, study):
    checked(study, client)
    before = view(client)
    waiting = [r["name"] for r in before["files"]
               if r["classification"]["status"] == "unconfirmed"]
    assert waiting, "the fixture should leave something to confirm"

    r = client.post(f"{FILES}/classification/confirm", json={})
    assert r.status_code == 200, r.text
    assert "confirmed as the check read" in r.json()["say"]

    after = view(client)
    for name in waiting:
        said = row_of(after, name)["classification"]
        assert said["status"] == "confirmed"
        # Only whose word it is changed.
        assert said["say"] == row_of(before, name)["classification"]["say"]


def test_confirming_twice_is_said_rather_than_failing(client, study):
    checked(study, client)
    client.post(f"{FILES}/classification/confirm", json={})

    r = client.post(f"{FILES}/classification/confirm", json={})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "nothing_to_confirm"


def test_nothing_can_be_confirmed_before_the_check_runs(client, study):
    (study / "files" / "body_weight_truth_male.txt").write_bytes(WIDE)
    r = client.post(f"{FILES}/classification/confirm", json={})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "not_checked_yet"


def test_a_file_written_beside_a_data_file_has_nothing_to_say(client, study):
    """A units file or the check's own note carries no classification: a
    statement about one would be written and never read."""
    checked(study, client)
    (study / "files" / "body_weight_truth_male.units.json").write_text('{"x": "g"}')

    r = client.put(f"{CLASSIFIED}/body_weight_truth_male.units.json/classification",
                   json={"platform": "Body Weight", "data_type": "tox_study"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "classification_not_a_data_file"
    assert not (study / "classifications.json").exists()


def test_a_statement_after_a_restart_does_not_wipe_what_the_check_found(client, study):
    """The act rewrites `_fingerprints.json` from the pool it holds. Run with
    an empty in-memory pool — any time the server restarted since the check —
    it used to write an empty cache over everything the check had found."""
    import json as _json
    from pipeline.pool_globals import get_pool_fingerprints

    checked(study, client)
    found = len(_json.loads((study / "_fingerprints.json").read_text()))
    assert found, "the check should have written fingerprints"

    get_pool_fingerprints().pop(DTX, None)        # as after a restart

    r = client.put(f"{CLASSIFIED}/hormones_truth_male.txt/classification",
                   json={"platform": "Hormones", "data_type": "tox_study"})
    assert r.status_code == 200, r.text
    assert len(_json.loads((study / "_fingerprints.json").read_text())) == found
    assert row_of(view(client), "hormones_truth_male.txt")["classification"]["status"] != "not_checked"


def test_a_correction_still_says_what_the_check_had_read(client, study):
    """The page's whole point is saying on whose word a file is what it is.
    A statement overwrites the fingerprint, so what the check read is kept
    beside it — otherwise a correction erases the thing it corrects."""
    checked(study, client)
    before = row_of(view(client), "hormones_truth_male.txt")["classification"]

    client.put(f"{CLASSIFIED}/hormones_truth_male.txt/classification",
               json={"platform": "Clinical Chemistry", "data_type": "tox_study"})

    after = row_of(view(client), "hormones_truth_male.txt")["classification"]
    assert after["platform"] == "Clinical Chemistry"
    assert after["detected"]["platform"] == before["detected"]["platform"]
    assert after["status"] == "changed"        # corrected, not merely confirmed


# ---------------------------------------------------------------------------
# Starting the files over
# ---------------------------------------------------------------------------

RESET = f"{FILES}/reset"


def test_the_dry_run_says_what_goes_what_stays_and_what_cannot_come_back(client, study):
    checked(study, client)
    (study / "identity.json").write_text('{"name": "Test", "dtxsid": "%s"}' % DTX)

    r = client.get(f"{FILES}/reset-preview")
    assert r.status_code == 200, r.text
    said = r.json()

    assert "body_weight_truth_male.txt" in said["data_files"]
    assert said["data_files_are_deleted"] is True
    assert "DELETED, not kept" in said["deleted_say"]
    assert "cannot get them back" in said["deleted_say"]
    assert "what people stated" in said["kept_say"]
    assert said["type_to_confirm"] == DTX
    # Nothing moved.
    assert (study / "files" / "body_weight_truth_male.txt").exists()


def test_starting_over_needs_the_study_id_typed_back(client, study):
    checked(study, client)

    r = client.post(RESET, json={"confirm_id": "DTXSID0000000"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "confirm_mismatch"
    assert (study / "files" / "body_weight_truth_male.txt").exists()

    r = client.post(RESET, json={})
    assert r.status_code == 400
    assert (study / "files" / "body_weight_truth_male.txt").exists()


def test_starting_over_takes_the_files_and_what_was_made_from_them(client, study):
    checked(study, client)
    assert (study / "validation_report.json").exists()

    r = client.post(RESET, json={"confirm_id": DTX})
    assert r.status_code == 200, r.text
    assert "Every data file was taken out" in r.json()["say"]

    assert not (study / "files").exists() or list((study / "files").iterdir()) == []
    assert not (study / "validation_report.json").exists()
    # What a person stated about the study is not data, and stays.
    assert (study / "identity.json").exists()
    # And the study is back where it started.
    assert view(client)["phase"] == "EMPTY"


def test_a_file_removed_earlier_survives_starting_over(client, study):
    """It is the only copy left of itself; a reset must not take it."""
    checked(study, client)
    client.post(f"{FILES}/body_weight_truth_male.txt/remove")
    kept = list((study / "_removed").rglob("body_weight_truth_male.txt"))
    assert kept

    client.post(RESET, json={"confirm_id": DTX})
    assert list((study / "_removed").rglob("body_weight_truth_male.txt")) == kept


# ---------------------------------------------------------------------------
# A language model's guess of what each file is
# ---------------------------------------------------------------------------

GUESS = f"{FILES}/classification/guess"


def model_says(monkeypatch, rows):
    from pipeline import classification_guess
    monkeypatch.setattr(classification_guess, "_ask", lambda dtxsid, prompt: {"files": rows})


def test_the_check_asks_for_the_guess_and_stands_without_one(client, study):
    """No model answers in tests: the check must still finish, and say so."""
    (study / "files" / "body_weight_truth_male.txt").write_bytes(WIDE)
    with client.stream("POST", f"/api/v2/studies/{DTX}/check") as r:
        events = _events(r.iter_lines())

    assert [e["unit"] for e in events if e["event"] == "step"] == [
        "check", "check", "guess", "guess"]
    result = events[-1]
    assert result["event"] == "result" and result["ok"] is True
    assert result["summary"]["guess"]["made"] is False
    assert "could not be asked" in result["summary"]["guess"]["say"]
    assert view(client)["guesses"] is None


def test_a_guess_is_shown_beside_what_the_check_read_and_changes_nothing(
        client, study, monkeypatch):
    checked(study, client)
    before = row_of(view(client), "hormones_truth_male.txt")["classification"]
    model_says(monkeypatch, [
        {"name": "hormones_truth_male.txt", "platform": "Hormones",
         "data_type": "tox_study", "why": "T4 is a thyroid hormone."},
        {"name": "body_weight_truth_male.txt", "platform": "Organ Weight",
         "data_type": "tox_study", "why": "It measures a weight."}])

    r = client.post(GUESS)
    assert r.status_code == 200, r.text
    assert "stands for nothing until a person confirms" in r.json()["say"]

    body = view(client)
    said = row_of(body, "hormones_truth_male.txt")["classification"]
    guess = said["guess"]
    assert guess["say"] == "Hormones · the study's own measurements"
    assert guess["why"] == "T4 is a thyroid hormone."
    assert "A reading by a language model (claude-haiku-4-5)" in guess["from"]
    assert guess["agrees_with_check"] is True
    # The file is still what the check read, on nobody's word yet.
    assert (said["platform"], said["data_type"], said["status"]) == (
        before["platform"], before["data_type"], "unconfirmed")

    other = row_of(body, "body_weight_truth_male.txt")["classification"]["guess"]
    assert other["agrees_with_check"] is False
    assert "Differs from what the file check read" in other["agrees_say"]
    assert body["guesses"]["count"] == 2 and body["guesses"]["differ"] == 1


def test_confirming_all_leaves_the_files_where_the_guess_differs(client, study, monkeypatch):
    checked(study, client)
    model_says(monkeypatch, [
        {"name": "hormones_truth_male.txt", "platform": "Hormones",
         "data_type": "tox_study", "why": "."},
        {"name": "body_weight_truth_male.txt", "platform": "Organ Weight",
         "data_type": "tox_study", "why": "."}])
    client.post(GUESS)

    r = client.post(f"{FILES}/classification/confirm", json={})
    assert r.status_code == 200, r.text
    assert "1 file left to be looked at" in r.json()["say"]
    body = view(client)
    assert row_of(body, "hormones_truth_male.txt")["classification"]["status"] == "confirmed"
    assert row_of(body, "body_weight_truth_male.txt")["classification"]["status"] == "unconfirmed"

    # Only the differing one waits now: not confirmed in bulk, in words.
    r = client.post(f"{FILES}/classification/confirm", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "guess_differs"
    # Naming it is looking at it, and confirms it.
    r = client.post(f"{FILES}/classification/confirm",
                    json={"names": ["body_weight_truth_male.txt"]})
    assert r.status_code == 200, r.text


def test_the_guess_survives_being_confirmed(client, study, monkeypatch):
    """Saying what a table is rewrites its headers; the guess is about the
    same file and must not vanish the moment a person acts on it."""
    checked(study, client)
    model_says(monkeypatch, [{"name": "hormones_truth_male.txt", "platform": "Hormones",
                              "data_type": "tox_study", "why": "."}])
    client.post(GUESS)
    client.put(f"{CLASSIFIED}/hormones_truth_male.txt/classification",
               json={"platform": "Hormones", "data_type": "tox_study"})
    assert row_of(view(client), "hormones_truth_male.txt")["classification"]["guess"]


def test_a_model_that_cannot_be_asked_is_said_and_changes_nothing(client, study):
    checked(study, client)
    r = client.post(GUESS)
    assert r.status_code == 502
    error = r.json()["error"]
    assert error["code"] == "classification_guess_failed"
    assert "what the file check read still stands" in error["say"]


def test_no_guess_before_the_files_are_checked(client, study):
    (study / "files" / "body_weight_truth_male.txt").write_bytes(WIDE)
    r = client.post(GUESS)
    assert r.status_code == 409
    assert view(client)["acts"]["guess"]["allowed"] is False


# ---------------------------------------------------------------------------
# A project of the study team's benchmark dose analyses (2026-12-03)
# ---------------------------------------------------------------------------

PROJECT = "x_NonGenomic.bm2"


def _with_project(study, client, own_number=None):
    """A checked study holding a project of several studies' analyses, as the
    file check records one (bmdx_pipe.bm2_contents)."""
    checked(study, client)
    (study / "files" / PROJECT).write_bytes(b"a project")
    path = study / "_fingerprints.json"
    doc = json.loads(path.read_text())
    fps = doc["fingerprints"] if "fingerprints" in doc else doc
    model = dict(next(iter(fps.values())))
    def analysis(number, endpoints):
        return {"name": f"{number}_Input_BMD", "experiment": f"{number}_Input",
                "study_number": number, "unnamed": 0,
                "kinds": sorted({k for _, k in endpoints}),
                "endpoints": [{"name": n, "kind": k, "category": f"{k} 1"} for n, k in endpoints]}
    fps[PROJECT] = {**{k: (type(v)() if isinstance(v, (list, dict)) else None)
                       for k, v in model.items()},
                    "file_id": PROJECT, "filename": PROJECT, "file_type": "bm2", "tier": 3,
                    "ts_added": "t", "data_type": "bmd_analyses",
                    "bm2_analyses": [
                        analysis("108020004", [("Cholesterol", "Clinical Chemistry"),
                                               ("Liver Weight Relative", "Organ Weight")]),
                        analysis("108020005", [("Body Weight Gain", "Body Weight")])]}
    if own_number:
        for fp in fps.values():
            if fp.get("filename") == "body_weight_truth_male.txt":
                fp["study_number"], fp["file_type"] = own_number, "xlsx"
    path.write_text(json.dumps(doc))
    # The record on disk is what is read: not the copy this process holds.
    from pipeline import pool_fingerprints
    pool_fingerprints._pool_fingerprints.pop(DTX, None)
    return study


def test_a_project_of_several_studies_is_shown_analysis_by_analysis(client, study):
    _with_project(study, client)
    shown = row_of(view(client), PROJECT)
    assert shown["classification"]["status"] == "read_for_itself"
    assert shown["pending"] == []                       # nothing has to be said about it
    held = shown["bm2_analyses"]
    assert held["needs_choice"] is True and held["chosen"] is None
    assert [c["study_number"] for c in held["choices"]] == ["108020004", "108020005"]
    assert [a["belongs"] for a in held["analyses"]] == [None, None]
    assert held["analyses"][0]["endpoints"][0] == {"name": "Cholesterol",
                                                   "kind": "Clinical Chemistry"}
    assert "combined with the study's data" in held["kept_say"]
    assert "cannot be combined" in held["say"]
    assert held["check_again_say"] is None              # nothing chosen, nothing recorded


def test_a_person_chooses_which_studys_analyses_are_this_studys(client, study):
    _with_project(study, client)
    r = client.put(f"{CLASSIFIED}/{PROJECT}/analyses-study", json={"study_number": "108020005"})
    assert r.status_code == 200, r.text
    held = row_of(view(client), PROJECT)["bm2_analyses"]
    assert (held["chosen"], held["basis"], held["needs_choice"]) == ("108020005", "stated", False)
    assert [a["belongs"] for a in held["analyses"]] == [False, True]
    assert "1 of its 2 analyses are of this study (108020005)" in held["say"]
    # The file check records the choice; one made after it waits for the next check.
    assert "Check the files again" in held["check_again_say"]
    assert "Check the files again" in r.json()["say"]
    assert json.loads((study / "bmd_analyses.json").read_text())["files"] == {
        PROJECT: "108020005"}

    refused = client.put(f"{CLASSIFIED}/{PROJECT}/analyses-study",
                         json={"study_number": "999999999"})
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "bmd_analyses_choice_invalid"
    assert "has no analysis under 999999999" in refused.json()["error"]["say"]

    assert client.put(f"{CLASSIFIED}/{PROJECT}/analyses-study",
                      json={"study_number": None}).status_code == 200
    assert row_of(view(client), PROJECT)["bm2_analyses"]["needs_choice"] is True


def test_the_studys_own_workbooks_decide_without_anyone_choosing(client, study):
    _with_project(study, client, own_number="108020004")
    held = row_of(view(client), PROJECT)["bm2_analyses"]
    assert (held["chosen"], held["basis"], held["needs_choice"]) == ("108020004", "workbooks", False)
    assert held["kinds"] == ["Organ Weight", "Clinical Chemistry"]


def test_what_was_combined_from_the_teams_project_is_told_in_words():
    from ui_api.dataset import _as_printed, _team_record

    told = _team_record({
        "file": PROJECT, "study_number": "108020004", "basis": "workbooks",
        "analyses": [{"name": "a", "notes": [], "assays": [["Clinical Chemistry", "Female"]]}],
        "results": [
            {"analysis": "a", "experiment": "clin_chem_truth_female",
             "platform": "Clinical Chemistry", "sex": "Female", "endpoint": "Cholesterol",
             "team_endpoint": "Cholesterol", "bmd": 259.4, "bmdl": 126.2, "bmdu": None,
             "best": None, "imputed": {"50.0": 1, "10.0": 2}, "differing": 0},
            {"analysis": "a", "experiment": "organ_weights_truth_female",
             "platform": "Organ Weight", "sex": "Female", "endpoint": "Liver",
             "team_endpoint": "Liver Weight Absolute", "bmd": None, "bmdl": None,
             "bmdu": None, "best": None, "imputed": {}, "differing": 1}],
        "unmatched": [{"analysis": "a", "endpoint": "Glucose", "why": "no such endpoint"}]})
    assert (told["imputed"], told["differing"], told["analyses"]) == (3, 1, 1)
    assert told["results"][0]["imputed_doses"] == ["10.0", "50.0"]
    assert "2 benchmark doses of the study team's analysis are in the dataset" in told["say"]
    assert "3 values the analysis ran on were filled in" in told["say"]
    assert "1 value differs" in told["say"] and "1 analyzed endpoint could not" in told["say"]
    nothing = _team_record({"file": PROJECT, "results": [
        {"platform": "Organ Weight", "sex": "Female", "endpoint": "Liver",
         "team_endpoint": "Liver", "bmd": 1.0, "bmdl": 0.5, "imputed": {}, "differing": 0}]})
    assert "None of the values the analysis ran on was filled in" in nothing["say"]
    assert nothing["results"][0]["compared"] is True       # an older record says nothing
    unknown = _team_record({"file": PROJECT, "results": [
        {"platform": "Clinical Chemistry", "sex": "Female", "endpoint": "A/G Ratio",
         "team_endpoint": "A/G ratio", "bmd": 6.0, "bmdl": 3.0, "imputed": {},
         "differing": 0, "compared": False}]})
    assert unknown["results"][0]["not_compared_say"].startswith("Not compared")
    assert "1 benchmark dose could not be compared" in unknown["say"]
    assert "every one is a value" not in unknown["say"]

    # How each prints: its class under the study's acceptance rules.
    raw = {"platform": "Organ Weight", "sex": "Female", "experiment": "ow",
           "team_endpoint": "x", "imputed": {}, "differing": 0,
           "best": {"success": "true", "rSquared": 0.9}}
    ranged = _team_record({"file": PROJECT, "results": [
        raw | {"endpoint": "Liver", "bmd": 245.5, "bmdl": 163.4},
        raw | {"endpoint": "Kidney Relative", "bmd": 340.0, "bmdl": 7.0},    # BMD/BMDL > 20
        raw | {"endpoint": "Heart", "bmd": None, "bmdl": None, "best": None}]},
        {"ow": (1.0, 800.0)})
    (shown,) = _as_printed(DTX, [ranged])
    assert [r["prints"] for r in shown["results"]] == ["viable", "NVM", "failure"]
    assert shown["results"][0]["prints_say"] == "As a benchmark dose"
    assert "_range" not in shown["results"][0] and "_best" not in shown["results"][0]
    assert "2 of them do not print as a benchmark dose" in shown["say"]
