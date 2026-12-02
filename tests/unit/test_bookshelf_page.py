"""The Bookshelf page (D6): a study's own page for its Bookshelf view
(ui_api.bookshelf_page). Derived from what is on disk; it renders nothing and
writes nothing."""

import json

import pytest

from safeguards.refusals import StudyRefusal
from ui_api import bookshelf_page as page_module
from ui_api.bookshelf_page import bookshelf_page

STUDY = "DTXSID0000911"       # processed: a report by itself, with a companion
FRESH = "DTXSID0000912"       # not processed
REPORT = "DTXSID0000913"      # over two studies, both processed
HALF = "DTXSID0000914"        # over two studies, one not processed
LONE = "DTXSID0000915"        # a published book's content whose report is gone


def _folder(root, sid, processed=False, **files):
    d = root / sid
    d.mkdir()
    (d / "meta.json").write_text("{}")
    (d / "identity.json").write_text(json.dumps({"name": "X"}))
    if processed:
        (d / "integrated.json").write_text("{}")
        (d / "_cache_sections_abc.json").write_text("{}")
        (d / "_cache_ntp_abc.json").write_text("{}")
    for name, data in files.items():
        (d / name.replace("__", ".")).write_text(json.dumps(data))
    return d


def _snapshot(root):
    return sorted((str(p.relative_to(root)), p.stat().st_size, p.stat().st_mtime_ns)
                  for p in root.rglob("*"))


@pytest.fixture
def store(sessions_dir):
    _folder(sessions_dir, STUDY, processed=True,
            summary__json={"approved": True, "version": 1, "source": "generated",
                           "title": "Summary"},
            background__json={"approved": False, "version": 1, "source": "generated",
                              "title": "Background"})
    _folder(sessions_dir, f"{STUDY}_published", published_clone__json={"twin": STUDY})
    _folder(sessions_dir, FRESH)
    _folder(sessions_dir, REPORT,
            studies__json={"rat": f"{REPORT}_rat", "mouse": f"{REPORT}_mouse"})
    _folder(sessions_dir, f"{REPORT}_rat", processed=True)
    _folder(sessions_dir, f"{REPORT}_mouse", processed=True)
    _folder(sessions_dir, HALF, studies__json={"rat": f"{HALF}_rat", "mouse": f"{HALF}_mouse"})
    _folder(sessions_dir, f"{HALF}_rat", processed=True)
    _folder(sessions_dir, f"{HALF}_mouse")
    _folder(sessions_dir, f"{LONE}_published", published_clone__json={"twin": LONE})
    return sessions_dir


def test_a_processed_study_shows_its_book_as_a_draft_and_says_why(store):
    view = bookshelf_page(STUDY)
    assert view["role"] == "book" and view["kind"] == "study"
    assert view["book"] == {"shown": True, "id": STUDY, "url": f"/Bookshelf/{STUDY}",
                            "prepare_say": page_module._PREPARE_SAY}
    notice = view["notice"]
    # the publish check is partial, so the view is a draft whatever it found
    assert view["status"] == notice["status"] == "draft"
    assert notice["complete"] is False and notice["title"].startswith("Draft")
    assert notice["not_checked_say"]
    assert [c["id"] for c in notice["checks"]] == ["stale_llm_sections", "citations",
                                                   "comparisons"]
    # the citations of a new report were never checked: that blocks, and says where
    block = next(b for b in notice["blocks"] if b["id"] == "citations.check")
    assert block["fix"] == "D2" and block["study"] == STUDY and block["where"] is None
    assert notice["review"] == {"say": "Review the report", "fix": "D1", "study": STUDY}
    assert view["shelf"]["on_shelf"] is True
    assert view["not_built"] == list(page_module.NOT_BUILT)


def test_the_approvals_are_counted_over_the_sections_approved_one_by_one(store):
    approval = bookshelf_page(STUDY)["notice"]["approval"]
    assert approval["of"] >= 2 and approval["approved"] == 1
    assert approval["say"].startswith(f"1 of the {approval['of']} sections")
    assert " is approved; " in approval["say"]
    assert approval["parts"] == []          # one owner: no breakdown


def test_the_downloads_are_labeled_as_the_view_is_and_none_compares(store):
    view = bookshelf_page(STUDY)
    assert [(d["format"], d["label"], d["url"]) for d in view["downloads"]] == [
        ("docx", "Draft", f"/Bookshelf/{STUDY}/report.docx"),
        ("pdf", "Draft", f"/Bookshelf/{STUDY}/report.pdf")]
    assert all(d["status"] == "draft" for d in view["downloads"])
    assert "compare" not in json.dumps(view).lower()


def test_a_full_check_that_finds_nothing_is_the_only_way_to_final(store, monkeypatch):
    from ui_api import read_model

    def ready(engine, citations=True):
        return {"ready": True, "complete": True, "checks": [], "items": []}
    monkeypatch.setattr(read_model, "publish_readiness_state", ready)
    view = bookshelf_page(STUDY)
    assert view["status"] == "final" and view["notice"]["blocks"] == []
    assert view["notice"]["not_checked_say"] is None
    assert [d["label"] for d in view["downloads"]] == ["Final", "Final"]

    def partial(engine, citations=True):
        return {"ready": True, "complete": False, "checks": [], "items": []}
    monkeypatch.setattr(read_model, "publish_readiness_state", partial)
    view = bookshelf_page(STUDY)
    assert view["status"] == "draft"
    assert "not a full check" in view["notice"]["title"]


def test_the_published_content_beside_a_report_is_linked_and_links_back(store):
    related = bookshelf_page(STUDY)["related"]
    assert [(r["role"], r["id"], r["url"]) for r in related] == [
        ("companion", f"{STUDY}_published", f"/Bookshelf/{STUDY}_published")]
    # the interface has no page on published content yet, so none is offered
    assert related[0]["page_say"] is None
    back = bookshelf_page(f"{STUDY}_published")
    assert [(r["role"], r["id"], r["url"]) for r in back["related"]] == [
        ("twin", STUDY, f"/Bookshelf/{STUDY}")]
    assert back["related"][0]["page_say"]


def test_a_published_books_content_is_the_book_not_a_draft(store):
    view = bookshelf_page(f"{STUDY}_published")
    assert view["role"] == "published" and view["status"] == "published"
    assert view["notice"] is None
    assert view["book"]["shown"] and view["book"]["url"] == f"/Bookshelf/{STUDY}_published"
    assert [d["label"] for d in view["downloads"]] == ["As published", "As published"]
    assert all("not the publisher's own file" in d["say"] for d in view["downloads"])
    assert "not a draft" in view["say"]


def test_published_content_whose_report_is_gone_says_so_and_links_nowhere(store):
    twin = bookshelf_page(f"{LONE}_published")["related"][0]
    assert twin["id"] is None and twin["url"] is None
    assert "is not in the store" in twin["say"]


def test_a_study_not_processed_has_no_book_and_is_sent_to_process(store):
    view = bookshelf_page(FRESH)
    assert view["role"] == "none" and view["book"]["shown"] is False
    assert view["notice"] is None and view["downloads"] == [] and view["status"] is None
    assert "has not been processed" in view["say"]
    assert view["next"] == [{"say": "Go to Process", "fix": "P1", "study": FRESH}]


def test_a_report_over_studies_shows_one_book_and_gathers_its_studies_blocks(store):
    view = bookshelf_page(REPORT)
    assert view["role"] == "book" and view["kind"] == "report"
    assert "several studies" in view["say"]
    notice = view["notice"]
    assert notice["status"] == "draft"
    # each block once, with the session whose page clears it
    marks = [(b["study"], b["id"], b["what"]) for b in notice["blocks"]]
    assert len(marks) == len(set(marks))
    assert all(b["study"] in (REPORT, f"{REPORT}_rat", f"{REPORT}_mouse")
               for b in notice["blocks"])
    assert [p["owner"] for p in notice["approval"]["parts"]] == [
        REPORT, f"{REPORT}_rat", f"{REPORT}_mouse"]
    assert notice["approval"]["of"] == sum(p["of"] for p in notice["approval"]["parts"])


def test_a_report_with_a_study_not_processed_has_no_book_and_names_the_study(store):
    view = bookshelf_page(HALF)
    assert view["role"] == "none" and view["book"]["shown"] is False
    assert view["next"] == [{"say": f"Process the mouse study, {HALF}_mouse", "fix": "P1",
                             "study": f"{HALF}_mouse"}]


def test_a_study_of_a_report_is_part_of_its_reports_book(store):
    view = bookshelf_page(f"{REPORT}_rat")
    assert view["role"] == "part" and view["book"]["shown"] is False
    assert view["notice"] is None and view["downloads"] == []
    assert view["report"]["id"] == REPORT and view["report"]["on_shelf"] is True
    assert view["report"]["url"] == f"/Bookshelf/{REPORT}"
    assert REPORT in view["say"] and "no book of its own" in view["say"]
    half = bookshelf_page(f"{HALF}_mouse")
    assert half["report"]["on_shelf"] is False and half["report"]["url"] is None
    assert half["next"] == [{"say": "Go to Process", "fix": "P1", "study": f"{HALF}_mouse"}]


def test_the_read_renders_nothing_and_writes_nothing(store, monkeypatch, tmp_path):
    import rendering.kept_render
    import rendering.preview_surface

    def never(*_a, **_k):
        raise AssertionError("the page's read must not render the report")
    monkeypatch.setattr(rendering.preview_surface, "render_preview", never)
    monkeypatch.setattr(rendering.kept_render, "kept", never)
    before = _snapshot(store)
    for sid in (STUDY, f"{STUDY}_published", FRESH, REPORT, f"{REPORT}_rat", HALF):
        bookshelf_page(sid)
    assert _snapshot(store) == before


def test_the_sections_unread_leaves_the_notice_standing(store, monkeypatch):
    from ui_api import review as review_module

    def broken(_):
        raise RuntimeError("no tree")
    monkeypatch.setattr(review_module, "review", broken)
    notice = bookshelf_page(STUDY)["notice"]
    assert notice["approval"] is None and notice["approval_unread_say"]
    assert notice["status"] == "draft" and notice["blocks"]


def test_no_wording_addresses_the_reader(store):
    text = " ".join(json.dumps(bookshelf_page(sid)) for sid in
                    (STUDY, f"{STUDY}_published", FRESH, REPORT, f"{REPORT}_rat", HALF))
    lowered = f" {text.lower()} "
    for word in (" you ", " your ", "wizard"):
        assert word not in lowered


def test_a_session_that_does_not_exist_is_refused(store):
    with pytest.raises(StudyRefusal) as e:
        bookshelf_page("DTXSID0000999")
    assert e.value.code == "study_not_found" and e.value.status_code == 404


def test_the_route_answers_and_refuses_in_the_envelope(store, client):
    r = client.get(f"/api/v2/studies/{STUDY}/bookshelf-page")
    assert r.status_code == 200 and r.json()["role"] == "book"
    missing = client.get("/api/v2/studies/DTXSID0000999/bookshelf-page")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "study_not_found"
    bad = client.get("/api/v2/studies/not-an-id!/bookshelf-page")
    assert bad.status_code in (400, 422) and "error" in bad.json()
