"""Word and Overleaf (D4, first version): what is handed out, the record of the
hand-outs, and a returned report body compared with the one handed out
(ui_api.handoff). The renders are stood in for: a hand-out's file is whatever
``_made`` gives."""

import io
import json
import re
import zipfile

import pytest

from safeguards.refusals import StudyRefusal
from ui_api import handoff
from ui_api.handoff import (HANDOFF_REFUSALS, HISTORY_KEY, compare_returned, hand_out,
                            handoff_view, handout_file)

STUDY = "DTXSID0000911"
REPORT = "DTXSID0000912"
EMPTY = "DTXSID0000913"

BODY = "\n".join([
    "%% rlm:begin node background",
    r"\section{Background}",
    "",
    "The chemical is a solvent. It is used widely.",
    "",
    "It was nominated for study.",
    "%% rlm:end node background",
    "%% rlm:begin node results",
    r"\section{Results}",
    "%% rlm:begin node apical",
    r"\subsection{Apical Endpoint Analysis \& Summary}",
    "",
    "Body weights were lower at the top concentration.",
    "%% rlm:begin node table-body-weight",
    r"\begin{niehstable}{table-body-weight}{Table 2. Summary of Body Weights}",
    r"n & 10 & 5 \\",
    r"\end{niehstable}",
    "%% rlm:end node table-body-weight",
    "%% rlm:end node apical",
    "%% rlm:begin node genes",
    r"\subsection{Gene Set Analysis}",
    "%% rlm:begin item genes::liver-text",
    "Liver gene sets were perturbed.",
    "%% rlm:end item genes::liver-text",
    "%% rlm:end node genes",
    "%% rlm:end node results",
    "",
])


def _project(body: str = BODY, under: str = "") -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr(f"{under}main.tex", r"\input{report}")
        zf.writestr(f"{under}report.tex", body)
    return out.getvalue()


def _folder(root, sid, **files):
    d = root / sid
    d.mkdir()
    (d / "meta.json").write_text("{}")
    for name, data in files.items():
        (d / name.replace("__", ".")).write_text(json.dumps(data))
    return d


@pytest.fixture
def made():
    """The file each kind of hand-out is made as (the renders' stand-in)."""
    return {handoff.WORD: b"PK\x03\x04 a word document", handoff.LATEX: _project()}


@pytest.fixture
def store(sessions_dir, monkeypatch, made):
    _folder(sessions_dir, STUDY, identity__json={"name": "X"})
    _folder(sessions_dir, EMPTY, identity__json={"name": "Z"})
    _folder(sessions_dir, REPORT, identity__json={"name": "Y"},
            studies__json={"rat": f"{REPORT}_rat", "mouse": f"{REPORT}_mouse"})
    _folder(sessions_dir, f"{REPORT}_rat", _cache_ntp_1__json={})
    _folder(sessions_dir, f"{REPORT}_mouse", _cache_ntp_1__json={})
    _folder(sessions_dir, f"{STUDY}_published", published_clone__json={"twin": STUDY})
    monkeypatch.setattr(handoff, "_has_report", lambda sid: sid in (STUDY, REPORT))
    monkeypatch.setattr(handoff, "_made", lambda sid, kind: made[kind])
    monkeypatch.setattr(handoff, "_signed_in", lambda gh: False)
    return sessions_dir


def _files(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


def test_the_read_says_what_can_be_handed_out_and_writes_nothing(store):
    before = _files(store)
    view = handoff_view(STUDY)
    assert view["role"] == "study" and view["hands_out"] is True
    assert view["say"] == "The report has not been handed out yet."
    assert [k["kind"] for k in view["kinds"]] == ["word", "latex"]
    assert view["acts"]["hand_out"] == {"allowed": True, "say": None}
    assert view["handouts"] == []
    assert view["draft"]["is_draft"] is True and view["draft"]["say"].startswith("DRAFT.")
    assert view["publish"]["complete"] is False
    # Nothing to compare a returned version with yet, and a Word document is never read.
    assert view["returned"]["latex"]["allowed"] is False
    assert "once the LaTeX source has been handed out" in view["returned"]["latex"]["say"]
    assert view["returned"]["word"]["allowed"] is False
    assert len(view["not_built"]) == 4 and "Word document" in view["not_built"][0]
    assert _files(store) == before


def test_overleaf_is_said_unavailable_with_what_it_needs(store):
    overleaf = handoff_view(STUDY)["overleaf"]
    assert overleaf["available"] is False
    assert overleaf["say"].startswith(
        "The automatic exchange with Overleaf is not available in this installation:")
    needs = {n["id"]: n["met"] for n in overleaf["needs"]}
    assert needs["repository"] is False and needs["github_sign_in"] is False
    assert needs["working_copy"] is False
    assert len(overleaf["by_file"]) == 4 and overleaf["earlier_edits"] is None
    # A bound repository is read from the session, and still nothing is offered.
    (store / STUDY / "_repo_binding.json").write_text(
        json.dumps({"git_remote": "https://github.com/someone/a-report"}))
    (store / STUDY / "_document_overrides.json").write_text(
        json.dumps({"overrides": {"background": {"latex_region": "x"}}}))
    overleaf = handoff_view(STUDY)["overleaf"]
    assert {n["id"]: n["met"] for n in overleaf["needs"]}["repository"] is True
    assert overleaf["available"] is False
    assert overleaf["earlier_edits"]["count"] == 1


def test_a_hand_out_is_recorded_without_the_report_reading_as_changed(store, made):
    from rendering.kept_render import content_fingerprint

    mark = content_fingerprint(STUDY)
    out = hand_out(STUDY, "word")
    row = out["handout"]
    assert row["n"] == 1 and row["kind"] == "word" and row["title"] == "Word document"
    assert row["draft"] is True and row["current"] is True
    assert row["report_mark"] == mark[:8] and row["compares"] is False
    assert row["file"] == {"href": f"/api/v2/studies/{STUDY}/handoff/handouts/1/file",
                           "name": f"{STUDY}-report-DRAFT.docx"}
    assert out["say"] == "Recorded as hand-out 1. The file is ready to download."
    assert content_fingerprint(STUDY) == mark          # history/ is no part of the report
    kept = list((store / STUDY / "history" / HISTORY_KEY).glob("*.json"))
    assert len(kept) == 1
    record = json.loads(kept[0].read_text())
    assert record["kind"] == "word" and record["content_fingerprint"] == mark
    assert record["bytes"] == len(made["word"]) and "report_tex" not in record
    # Nothing else was written into the session.
    assert [f for f in _files(store / STUDY) if not f.startswith("history/")] == [
        "identity.json", "meta.json"]

    content, name, media = handout_file(STUDY, 1)
    assert content == made["word"] and name == f"{STUDY}-report-DRAFT.docx"
    assert media.endswith("wordprocessingml.document")

    second = hand_out(STUDY, "latex")
    assert second["handout"]["n"] == 2 and second["handout"]["compares"] is True
    view = second["view"]
    assert [h["n"] for h in view["handouts"]] == [2, 1]             # newest first
    assert view["say"].startswith("The report was last handed out as a LaTeX source")
    assert view["returned"]["latex"] == {**view["returned"]["latex"], "allowed": True,
                                         "against": 2}


def test_a_hand_out_of_a_report_that_changed_since_can_no_longer_be_downloaded(store):
    hand_out(STUDY, "word")
    hand_out(STUDY, "latex")
    (store / STUDY / "background.json").write_text(json.dumps({"text": "new"}))
    rows = {h["n"]: h for h in handoff_view(STUDY)["handouts"]}
    assert rows[1]["current"] is False and rows[1]["file"] is None
    assert "can no longer be downloaded here" in rows[1]["say"]
    assert "still compared with the report as it was handed out" in rows[2]["say"]
    with pytest.raises(StudyRefusal) as e:
        handout_file(STUDY, 1)
    assert e.value.code == "handout_superseded"
    with pytest.raises(StudyRefusal) as e:
        handout_file(STUDY, 7)
    assert e.value.code == "handout_not_found"
    # The body as handed out is still what a returned version is compared with.
    assert compare_returned(STUDY, "report.tex", BODY.encode())["identical"] is True


def test_a_file_that_is_not_the_one_recorded_is_not_served_as_the_hand_out(store, made):
    hand_out(STUDY, "word")
    made["word"] = b"PK\x03\x04 another render"
    with pytest.raises(StudyRefusal) as e:
        handout_file(STUDY, 1)
    assert e.value.code == "handout_superseded"


def test_nothing_is_recorded_when_the_report_changes_while_the_file_is_made(store, monkeypatch):
    def changing(sid, kind):
        (store / sid / "background.json").write_text("{}")
        return b"PK\x03\x04 x"
    monkeypatch.setattr(handoff, "_made", changing)
    with pytest.raises(StudyRefusal) as e:
        hand_out(STUDY, "word")
    assert e.value.code == "handoff_report_changed"
    assert not (store / STUDY / "history").exists()
    with pytest.raises(StudyRefusal) as e:
        hand_out(STUDY, "pdf")
    assert e.value.code == "handoff_kind_unknown"


def test_each_kind_of_session_is_told_what_the_page_does_for_it(store):
    report = handoff_view(REPORT)
    assert report["role"] == "report" and report["hands_out"] is True
    assert [m["id"] for m in report["members"]] == [f"{REPORT}_rat", f"{REPORT}_mouse"]
    assert hand_out(REPORT, "word")["handout"]["n"] == 1

    member = handoff_view(f"{REPORT}_rat")
    assert member["role"] == "member" and member["report"] == REPORT
    assert member["hands_out"] is False and member["kinds"] == [] and member["overleaf"] is None
    assert member["acts"]["hand_out"]["allowed"] is False
    assert "handed out with that report" in member["say"]
    with pytest.raises(StudyRefusal) as e:
        hand_out(f"{REPORT}_rat", "word")
    assert e.value.code == "handoff_from_report" and e.value.details["parent"] == REPORT

    book = handoff_view(f"{STUDY}_published")
    assert book["role"] == "companion" and book["hands_out"] is False
    assert "nothing is handed out" in book["say"]
    with pytest.raises(StudyRefusal) as e:
        hand_out(f"{STUDY}_published", "word")
    assert e.value.code == "read_only_session"

    empty = handoff_view(EMPTY)
    assert empty["hands_out"] is False and empty["waits_on"] == [EMPTY]
    assert "analysis has not been run" in empty["say"]
    with pytest.raises(StudyRefusal) as e:
        hand_out(EMPTY, "latex")
    assert e.value.code == "handoff_no_report"

    with pytest.raises(StudyRefusal) as e:
        handoff_view("DTXSID0000999")
    assert e.value.code == "study_not_found"


def test_a_report_waits_on_the_studies_that_are_not_processed(store):
    (store / f"{REPORT}_mouse" / "_cache_ntp_1.json").unlink()
    view = handoff_view(REPORT)
    assert view["hands_out"] is False and view["waits_on"] == [f"{REPORT}_mouse"]
    assert "has not been run for every one of them" in view["say"]


def test_a_returned_body_is_compared_part_by_part_and_nothing_is_written(store):
    hand_out(STUDY, "latex")
    before = _files(store)
    edited = (BODY
              .replace("It is used widely.", "It is used widely in industry.")
              .replace("It was nominated for study.",
                       "It was nominated for study.\n\nA new paragraph.")
              .replace("Liver gene sets were perturbed.", "Liver gene sets were not perturbed."))
    out = compare_returned(STUDY, "report.tex", edited.encode())
    assert out["against"]["n"] == 1 and out["identical"] is False
    assert out["parts_compared"] == 6
    assert [c["id"] for c in out["changes"]] == ["background", "genes::liver-text"]
    background, liver = out["changes"]
    assert background["title"] == "Background" and background["within"] == []
    assert background["counts"] == {"changed": 1, "removed": 0, "added": 1}
    assert background["say"] == "1 line changed, 1 line added"
    changed = next(ln for ln in background["lines"] if ln["op"] == "changed")
    assert {"op": "added", "text": " in industry."} in changed["parts"] or any(
        p["op"] == "added" and "industry" in p["text"] for p in changed["parts"])
    assert "".join(p["text"] for p in changed["parts"] if p["op"] != "added") == (
        "The chemical is a solvent. It is used widely.")
    # A part without a heading is named by the part it is in.
    assert liver["title"] == "A part of Gene Set Analysis"
    assert liver["within"] == ["Results", "Gene Set Analysis"]
    assert out["structure"] == []
    assert out["say"] == "The text of 2 parts of the report was changed."
    assert "not kept" in out["kept_say"]
    assert _files(store) == before


def test_what_cannot_be_compared_part_by_part_is_said_not_absorbed(store):
    hand_out(STUDY, "latex")
    edited = BODY.replace("%% rlm:begin node table-body-weight\n", "").replace(
        "%% rlm:end node table-body-weight\n", "")
    out = compare_returned(STUDY, "report.tex", edited.encode())
    kinds = {s["kind"] for s in out["structure"]}
    assert "missing" in kinds and "rearranged" in kinds
    missing = next(s for s in out["structure"] if s["kind"] == "missing")
    assert missing["say"].startswith("Table 2. Summary of Body Weights: its section marks are gone")
    assert "could not be compared part by part" in out["say"]


def test_the_source_archive_from_overleaf_is_read_and_other_files_are_refused(store):
    with pytest.raises(StudyRefusal) as e:
        compare_returned(STUDY, "report.tex", BODY.encode())
    assert e.value.code == "returned_nothing_handed_out"

    hand_out(STUDY, "word")
    hand_out(STUDY, "latex")
    same = compare_returned(STUDY, "project.zip", _project(under="my-report/"))
    assert same["identical"] is True and same["changes"] == []
    assert same["say"] == ("The returned version reads the same as the report as it was "
                           "handed out.")
    assert compare_returned(STUDY, "x.zip", _project(), handout=2)["against"]["n"] == 2

    for name, raw, code in [
        ("edited.docx", b"PK\x03\x04 word", "returned_word_not_read"),
        ("report.tex", b"", "returned_unreadable"),
        ("report.tex", b"\xff\xfe\x00 not text", "returned_unreadable"),
        ("project.zip", b"PK\x03\x04 broken", "returned_unreadable"),
        ("notes.tex", b"Some notes of my own.", "returned_other_document"),
    ]:
        with pytest.raises(StudyRefusal) as e:
            compare_returned(STUDY, name, raw)
        assert e.value.code == code, name
    with pytest.raises(StudyRefusal) as e:
        compare_returned(STUDY, "report.tex", BODY.encode(), handout=1)   # the Word hand-out
    assert e.value.code == "handout_not_found"


def test_the_routes_answer_and_refuse_in_the_envelope(store, client, made):
    base = f"/api/v2/studies/{STUDY}/handoff"
    assert client.get(base).json()["role"] == "study"
    posted = client.post(f"{base}/handouts", json={"kind": "latex"})
    assert posted.status_code == 200 and posted.json()["handout"]["n"] == 1
    got = client.get(f"{base}/handouts/1/file")
    assert got.status_code == 200 and got.content == made["latex"]
    assert f'filename="{STUDY}-overleaf-project-DRAFT.zip"' in got.headers["content-disposition"]
    edited = BODY.replace("solvent", "liquid").encode()
    back = client.post(f"{base}/returned", files={"file": ("report.tex", edited, "text/plain")})
    assert back.status_code == 200 and [c["id"] for c in back.json()["changes"]] == ["background"]
    word = client.post(f"{base}/returned", files={"file": ("edited.docx", b"PK\x03\x04", "x/y")})
    assert word.status_code == 422
    error = word.json()["error"]
    assert error["code"] == "returned_word_not_read"
    assert error["say"].startswith("A returned Word document cannot be read yet")
    assert client.post(f"{base}/handouts", json={"kind": "pdf"}).status_code == 422
    assert client.get(f"{base}/handouts/9/file").status_code == 404
    refused = client.post(f"/api/v2/studies/{EMPTY}/handoff/handouts", json={"kind": "word"})
    assert refused.status_code == 409 and refused.json()["error"]["fix"] == "P1"
    assert client.get("/api/v2/studies/DTXSID0000999/handoff").status_code == 404


def test_the_words_address_nobody(store):
    said = " ".join(r.say for r in HANDOFF_REFUSALS.values())
    hand_out(STUDY, "latex")
    for sid in (STUDY, REPORT, f"{REPORT}_rat", f"{STUDY}_published", EMPTY):
        view = handoff_view(sid)
        said += " ".join(filter(None, [
            view["say"], view["whose_say"], view["takes"], *view["not_built"],
            (view["draft"] or {}).get("say"), view["returned"]["latex"]["say"],
            *(k["describes"] for k in view["kinds"]), *(h["say"] for h in view["handouts"]),
            (view["overleaf"] or {}).get("say"), *((view["overleaf"] or {}).get("by_file", [])),
            *(n["say"] for n in (view["overleaf"] or {}).get("needs", []))]))
    out = compare_returned(STUDY, "report.tex", BODY.replace("solvent", "liquid").encode())
    said += " ".join([out["say"], out["kept_say"], out["source_say"]])
    assert not re.search(r"\b(you|your|yours)\b", said, re.I)
    assert "wizard" not in said.lower()
