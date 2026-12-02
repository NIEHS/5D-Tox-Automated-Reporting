"""Preview and downloads (D3): what the page reads (ui_api.preview) and the
file it fetches.  The renders themselves are replaced: what is tested is
which sessions get deliverables, the draft label, what is said of the kept
copies, and that neither the read nor a render writes into a session."""

import json
import os
import re

import pytest

from safeguards.refusals import StudyRefusal
from ui_api import preview
from ui_api.preview import DELIVERABLES, PREVIEW_REFUSALS, deliverable_file, deliverables_view

STUDY = "DTXSID0000911"          # processed: a report by itself
RAW = "DTXSID0000912"            # not processed
REPORT = "DTXSID0000913"         # over two processed studies
WAITING = "DTXSID0000914"        # over two studies, one not processed
BOOK = f"{STUDY}_published"      # a published book's content


def _folder(root, sid, processed=False, **files):
    d = root / sid
    d.mkdir()
    (d / "meta.json").write_text("{}")
    if processed:
        (d / "integrated.json").write_text("{}")
        (d / "_cache_sections_abc.json").write_text("{}")
    for name, data in files.items():
        (d / name.replace("__", ".")).write_text(json.dumps(data))
    return d


def _tree(root):
    """Every file under ``root`` with its size and time: what a write changes."""
    return sorted((str(p.relative_to(root)), p.stat().st_size, p.stat().st_mtime_ns)
                  for p in root.rglob("*") if p.is_file())


@pytest.fixture
def store(sessions_dir):
    # The kept renders are every test's own (conftest: _kept_renders_in_tmp).
    _folder(sessions_dir, STUDY, processed=True, identity__json={"name": "X"})
    _folder(sessions_dir, RAW, identity__json={"name": "R"})
    _folder(sessions_dir, REPORT, identity__json={"name": "Y"},
            studies__json={"rat": f"{REPORT}_rat", "mouse": f"{REPORT}_mouse"})
    _folder(sessions_dir, f"{REPORT}_rat", processed=True)
    _folder(sessions_dir, f"{REPORT}_mouse", processed=True)
    _folder(sessions_dir, WAITING, studies__json={"rat": f"{WAITING}_rat",
                                                  "mouse": f"{WAITING}_mouse"})
    _folder(sessions_dir, f"{WAITING}_rat", processed=True)
    _folder(sessions_dir, f"{WAITING}_mouse")
    _folder(sessions_dir, BOOK, published_clone__json={"twin": STUDY, "report": "NIEHS-00"})
    return sessions_dir


@pytest.fixture
def renders(monkeypatch):
    """The renders, replaced: each returns its surface's name and is counted.
    Each records an event the way the core's cache lookups do."""
    calls = []

    def render_preview(dtxsid, surface="docx", **_):
        from common import provenance
        provenance.record("cache_hit", dtxsid=dtxsid, unit=surface)
        calls.append((dtxsid, surface))
        return f"<{surface}>" if surface in ("html", "jats", "bookshelf") else surface.encode()

    import rendering.preview_surface
    import web_routes.bookshelf_routes as shelf
    monkeypatch.setattr(rendering.preview_surface, "render_preview", render_preview)
    monkeypatch.setattr(shelf, "render_preview", render_preview)
    monkeypatch.setattr(shelf, "_docx_to_pdf", lambda docx: b"%PDF of " + docx)
    return calls


def _by_key(view):
    return {d["key"]: d for d in view["deliverables"]}


# ── which sessions have deliverables ───────────────────────────────────────

def test_a_processed_study_lists_each_deliverable_and_the_read_writes_nothing(store, tmp_path):
    before = _tree(store)
    view = deliverables_view(STUDY)
    assert view["role"] == "report" and view["report"] == STUDY and view["waits"] == []
    assert [d["key"] for d in view["deliverables"]] == [
        "docx", "pdf", "latex_pdf", "bookshelf", "html", "jats", "bits"]
    d = _by_key(view)
    assert d["docx"]["url"] == f"/api/v2/studies/{STUDY}/deliverables/docx/file"
    assert d["docx"]["opens"] == "file" and d["docx"]["view_url"] is None
    assert d["pdf"]["embed"] is True
    assert d["pdf"]["view_url"] == f"/api/v2/studies/{STUDY}/deliverables/pdf/file?inline=1"
    # the Bookshelf page is opened at the Bookshelf's own address, not downloaded
    assert d["bookshelf"]["opens"] == "page" and d["bookshelf"]["url"] == f"/Bookshelf/{STUDY}"
    assert d["bookshelf"]["filename"] is None
    for one in view["deliverables"]:
        assert one["what"] and one["title"]
        assert one["kept"]["state"] == "none" and one["kept"]["took_seconds"] is None
        assert "rendered when asked for" in one["kept"]["say"]
        assert "has not been timed here yet" in one["kept"]["say"]
    assert _tree(store) == before
    assert not (tmp_path / "_kept_renders").exists()          # nothing rendered, nothing kept


def test_a_study_not_processed_has_no_report_and_is_sent_to_process(store):
    view = deliverables_view(RAW)
    assert view["role"] == "none" and view["report"] is None
    assert view["deliverables"] == [] and view["label"] is None
    assert view["say"] == "There is no report to render yet: the study has not been processed."
    assert view["waits"] == [{"id": RAW, "key": None, "fix": "P1",
                              "say": "The study has not been processed."}]
    with pytest.raises(StudyRefusal) as refused:
        deliverable_file(RAW, "docx")
    assert refused.value.code == "no_report_to_render"


def test_a_report_waits_for_each_study_that_was_not_processed(store):
    view = deliverables_view(WAITING)
    assert view["role"] == "none" and view["deliverables"] == []
    assert view["waits"] == [{"id": f"{WAITING}_mouse", "key": "mouse", "fix": "P1",
                              "say": f"The mouse study ({WAITING}_mouse) has not been processed."}]


def test_a_study_of_a_report_is_sent_to_its_report(store, renders):
    view = deliverables_view(f"{REPORT}_rat")
    assert view["role"] == "member" and view["parent"] == REPORT
    assert view["deliverables"] == [] and view["label"] is None
    assert REPORT in view["say"] and "as a whole" in view["say"]
    with pytest.raises(StudyRefusal) as refused:
        deliverable_file(f"{REPORT}_rat", "docx")
    assert refused.value.code == "deliverables_on_report"
    assert refused.value.details == {"report": REPORT}
    assert renders == []
    assert deliverables_view(REPORT)["role"] == "report"


def test_a_published_books_content_is_shown_as_published_and_names_its_twin(store, renders):
    view = deliverables_view(BOOK)
    assert view["role"] == "published" and view["report"] == BOOK
    assert "read-only" in view["say"]
    assert view["label"]["status"] == "published" and view["label"]["readiness"] is None
    assert view["related"] == [{"id": STUDY, "say": "The report generated from the study's data"}]
    assert _by_key(view)["docx"]["filename"] == f"{BOOK}-report.docx"       # no draft mark
    assert deliverable_file(BOOK, "docx")["filename"] == f"{BOOK}-report.docx"
    # the LaTeX PDF is not offered for a book's content, and the page says so
    assert "latex_pdf" not in _by_key(view) and "LaTeX is not offered" in view["not_built"]
    with pytest.raises(StudyRefusal) as refused:
        deliverable_file(BOOK, "latex_pdf")
    assert refused.value.code == "deliverable_unknown"
    # and the generated report names the book's content
    assert deliverables_view(STUDY)["related"] == [
        {"id": BOOK, "say": "The published book's own content"}]


def test_a_session_that_does_not_exist_and_a_malformed_id_are_refused(store):
    with pytest.raises(StudyRefusal) as refused:
        deliverables_view("DTXSID0000999")
    assert refused.value.code == "study_not_found"
    with pytest.raises(Exception) as bad:
        deliverables_view("../etc")
    assert type(bad.value).__name__ == "InvalidDtxsid"


# ── draft or final ─────────────────────────────────────────────────────────

def test_everything_is_a_draft_while_the_check_is_partial(store):
    label = deliverables_view(STUDY)["label"]
    assert label["status"] == "draft" and label["word"] == "DRAFT"
    assert label["readiness"]["complete"] is False
    # only the citation check, which no one made, stops it
    assert [i["id"] for i in label["readiness"]["items"]] == ["citations.check"]
    assert "1 thing stops" in label["say"]
    assert _by_key(deliverables_view(STUDY))["pdf"]["filename"] == f"{STUDY}-report-DRAFT.pdf"


def test_nothing_found_by_a_partial_check_is_still_a_draft(store, monkeypatch):
    monkeypatch.setattr(preview, "_readiness", lambda report: {
        "ready": True, "complete": False, "checks": [], "items": []})
    label = deliverables_view(STUDY)["label"]
    assert label["status"] == "draft"
    assert "not yet a full check" in label["say"] and "final" in label["say"]
    monkeypatch.setattr(preview, "_readiness", lambda report: {
        "ready": True, "complete": True, "checks": [], "items": []})
    view = deliverables_view(STUDY)
    assert view["label"]["status"] == "final"
    assert _by_key(view)["docx"]["filename"] == f"{STUDY}-report-final.docx"


def test_a_section_out_of_date_in_a_study_makes_the_report_a_draft_and_names_the_study(store):
    rat = store / f"{REPORT}_rat"
    (rat / "summary.json").write_text(json.dumps(
        {"stale": True, "regenerated": {"reason": "data_changed"}, "paragraphs": ["x"]}))
    items = deliverables_view(REPORT)["label"]["readiness"]["items"]
    stale = [i for i in items if i["id"] == "section.stale"]
    assert stale and stale[0]["study"] == f"{REPORT}_rat" and stale[0]["fix"] == "D1"
    assert deliverables_view(REPORT)["label"]["status"] == "draft"


# ── the file, and what is kept ─────────────────────────────────────────────

def test_a_render_is_kept_and_said_current_until_the_report_changes(store, renders, tmp_path):
    before = _tree(store)
    out = deliverable_file(STUDY, "docx")
    assert out["content"] == b"docx" and out["filename"] == f"{STUDY}-report-DRAFT.docx"
    assert out["media"].endswith("wordprocessingml.document") and out["inline"] is False
    # the render wrote nothing into the session: not even the core's events
    assert _tree(store) == before
    assert not (store / STUDY / ".provenance.jsonl").exists()

    kept = _by_key(deliverables_view(STUDY))["docx"]["kept"]
    assert kept["state"] == "current" and "served at once" in kept["say"]
    assert kept["size"] == 4 and kept["rendered_at"] and kept["took_seconds"] is not None
    assert _by_key(deliverables_view(STUDY))["html"]["kept"]["state"] == "none"

    deliverable_file(STUDY, "docx")
    assert renders == [(STUDY, "docx")]                 # the kept copy, not a second render

    changed = store / STUDY / "background.json"
    changed.write_text("{}")
    kept = _by_key(deliverables_view(STUDY))["docx"]["kept"]
    assert kept["state"] == "out_of_date"
    assert "rendered again when asked for" in kept["say"]
    assert "The last render took a few seconds." in kept["say"]
    deliverable_file(STUDY, "docx")
    assert renders == [(STUDY, "docx"), (STUDY, "docx")]


def test_the_pdf_is_made_from_the_kept_word_document_and_shared_with_the_bookshelf(
        store, renders, tmp_path):
    out = deliverable_file(STUDY, "pdf")
    assert out["content"] == b"%PDF of docx" and out["inline"] is True
    assert out["media"] == "application/pdf"
    d = _by_key(deliverables_view(STUDY))
    assert d["pdf"]["kept"]["state"] == "current" and d["docx"]["kept"]["state"] == "current"
    assert renders == [(STUDY, "docx")]
    # the names the Bookshelf's own downloads keep their copies under
    names = set(os.listdir(tmp_path / "_kept_renders" / STUDY))
    assert {"report.docx", "report.pdf"} <= names


def test_a_failed_conversion_is_said_and_nothing_is_kept(store, renders, monkeypatch, tmp_path):
    import web_routes.bookshelf_routes as shelf
    monkeypatch.setattr(shelf, "_docx_to_pdf", lambda docx: None)
    with pytest.raises(StudyRefusal) as refused:
        deliverable_file(STUDY, "pdf")
    assert refused.value.code == "pdf_conversion_failed"
    assert _by_key(deliverables_view(STUDY))["pdf"]["kept"]["state"] == "none"


def test_text_surfaces_are_served_as_bytes_and_unknown_ones_refused(store, renders):
    assert deliverable_file(STUDY, "html")["content"] == b"<html>"
    assert deliverable_file(STUDY, "html")["content"] == b"<html>"          # the kept copy
    assert deliverable_file(STUDY, "jats")["filename"] == f"{STUDY}-book-DRAFT.xml"
    assert deliverable_file(STUDY, "bits")["filename"] == f"{STUDY}-bits-bundle-DRAFT.zip"
    for key in ("latex", "bookshelf", "nope"):
        with pytest.raises(StudyRefusal) as refused:
            deliverable_file(STUDY, key)
        assert refused.value.code == "deliverable_unknown"


def test_the_latex_pdf_is_kept_like_the_others_and_a_failure_is_said(store, renders, monkeypatch):
    monkeypatch.setattr(preview, "_latex_pdf", lambda report: b"%PDF latex")
    out = deliverable_file(STUDY, "latex_pdf")
    assert out["content"] == b"%PDF latex" and out["inline"] is True
    assert out["filename"] == f"{STUDY}-report-latex-DRAFT.pdf"
    assert _by_key(deliverables_view(STUDY))["latex_pdf"]["kept"]["state"] == "current"
    view = _by_key(deliverables_view(STUDY))["latex_pdf"]
    assert view["embed"] is False and view["view_url"].endswith("/latex_pdf/file?inline=1")


def test_latex_without_its_engine_is_refused_and_nothing_is_kept(store, renders, monkeypatch):
    monkeypatch.setattr(preview, "TECT_CMD", "no-such-latex-engine")
    with pytest.raises(StudyRefusal) as refused:
        deliverable_file(STUDY, "latex_pdf")
    assert refused.value.code == "latex_failed"
    assert "not installed" in refused.value.details["why"]
    assert _by_key(deliverables_view(STUDY))["latex_pdf"]["kept"]["state"] == "none"


def test_time_words():
    assert preview._took_words(3) == "a few seconds"
    assert preview._took_words(34) == "about 30 seconds"
    assert preview._took_words(70) == "about a minute"
    assert preview._took_words(130) == "about 2 minutes"


# ── the routes ─────────────────────────────────────────────────────────────

def test_the_routes_answer_the_view_the_file_and_the_envelope(store, renders, client):
    view = client.get(f"/api/v2/studies/{STUDY}/deliverables")
    assert view.status_code == 200 and view.json()["role"] == "report"

    pdf = client.get(f"/api/v2/studies/{STUDY}/deliverables/pdf/file?inline=1")
    assert pdf.status_code == 200 and pdf.content == b"%PDF of docx"
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"] == f'inline; filename="{STUDY}-report-DRAFT.pdf"'
    docx = client.get(f"/api/v2/studies/{STUDY}/deliverables/docx/file?inline=1")
    assert docx.headers["content-disposition"].startswith("attachment;")   # Word is never inline
    # rendered through the route, the session is still as it was
    assert not (store / STUDY / ".provenance.jsonl").exists()

    gone = client.get("/api/v2/studies/DTXSID0000999/deliverables")
    assert gone.status_code == 404 and gone.json()["error"]["code"] == "study_not_found"
    member = client.get(f"/api/v2/studies/{REPORT}_rat/deliverables/docx/file")
    assert member.status_code == 409
    error = member.json()["error"]
    assert error["code"] == "deliverables_on_report" and REPORT in error["say"]
    raw = client.get(f"/api/v2/studies/{RAW}/deliverables/docx/file").json()["error"]
    assert raw["code"] == "no_report_to_render" and raw["fix"] == "P1"
    assert "The study has not been processed." in raw["say"]


# ── the words ──────────────────────────────────────────────────────────────

def test_the_words_are_plain(store):
    said = [r.say for r in PREVIEW_REFUSALS.values()]
    said += [preview.NOT_BUILT, preview.NOT_BUILT_PUBLISHED]
    said += [d["what"] for d in DELIVERABLES] + [d["title"] for d in DELIVERABLES]
    for sid in (STUDY, RAW, REPORT, WAITING, f"{REPORT}_rat", BOOK):
        view = deliverables_view(sid)
        said += [view["say"] or ""] + [w["say"] for w in view["waits"]]
        said += [d["kept"]["say"] for d in view["deliverables"]]
        said += [view["label"]["say"]] if view["label"] else []
    for text in said:
        assert not re.search(r"\b(you|your|wizard)\b", text, re.I), text
        assert not re.search(r"colour|behaviour|labelled|organis", text), text
