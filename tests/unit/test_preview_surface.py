"""Tests for rendering.preview_surface — the materialized, history-retaining, docx-default
preview (Phase 5). Uses the conftest `sessions_dir` fixture so SESSIONS_DIR points at
a tmp dir; an empty session exercises load_session_data's scaffold fallback."""

from __future__ import annotations

import pytest

from rendering.preview_surface import (
    materialize_preview,
    preview_file_path,
    render_surface,
)

DTXSID = "DTXSIDTEST01"


# ---------------------------------------------------------------------------
# render_surface dispatch
# ---------------------------------------------------------------------------

def test_render_surface_docx_returns_bytes():
    data = _scaffold()
    out = render_surface(data, None, surface="docx")
    assert isinstance(out, bytes) and len(out) > 0
    # A .docx is a zip — starts with PK.
    assert out[:2] == b"PK"


def test_render_surface_html_returns_str():
    data = _scaffold()
    out = render_surface(data, None, surface="html")
    assert isinstance(out, str) and "<" in out


def test_render_surface_jats_returns_bits_xml():
    out = render_surface(_scaffold(), None, surface="jats")
    assert isinstance(out, str) and "<book" in out


def test_render_surface_bookshelf_returns_html():
    out = render_surface(_scaffold(), None, surface="bookshelf")
    assert isinstance(out, str)
    assert "<!doctype html>" in out.lower()
    # The Bookshelf skin is a page-by-page reader: the section navigator, the
    # per-page articles and the Prev/Next pager are all present.
    assert "Bookshelf" in out
    assert 'class="bk-secnav"' in out and 'class="bk-page"' in out
    assert 'id="bk-pager-top"' in out


@pytest.mark.parametrize("surface", ["latex"])
def test_render_surface_unimplemented_raises(surface):
    with pytest.raises(NotImplementedError):
        render_surface(_scaffold(), None, surface=surface)


def test_render_surface_unknown_raises_value_error():
    with pytest.raises(ValueError):
        render_surface(_scaffold(), None, surface="pdf")


# ---------------------------------------------------------------------------
# materialize_preview — file materialization + history retention
# ---------------------------------------------------------------------------

def test_materialize_docx_writes_deliverable_and_html_view(sessions_dir):
    manifest = materialize_preview(DTXSID, surface="docx")

    assert manifest["deliverable"] == "docx"
    assert manifest["view"] == "default"
    assert set(manifest["files"]) == {"docx", "html"}

    docx_path = preview_file_path(DTXSID, "docx")
    html_path = preview_file_path(DTXSID, "html")
    assert docx_path.exists() and docx_path.read_bytes()[:2] == b"PK"
    # The HTML view is always emitted, even when docx is the deliverable.
    assert html_path.exists() and "<" in html_path.read_text(encoding="utf-8")


def test_materialize_html_surface_only_writes_html(sessions_dir):
    manifest = materialize_preview(DTXSID, surface="html")
    # When the deliverable IS html, the view and deliverable coincide — one file.
    assert set(manifest["files"]) == {"html"}
    assert preview_file_path(DTXSID, "html").exists()


def test_materialize_unimplemented_surface_raises(sessions_dir):
    with pytest.raises(NotImplementedError):
        materialize_preview(DTXSID, surface="latex")


def test_materialize_unknown_surface_raises(sessions_dir):
    with pytest.raises(ValueError):
        materialize_preview(DTXSID, surface="pdf")


def test_second_materialize_archives_prior(sessions_dir):
    materialize_preview(DTXSID, surface="docx")
    first_bytes = preview_file_path(DTXSID, "docx").read_bytes()

    # Re-materialize (e.g. a restyle / report-update). The prior set is archived.
    materialize_preview(DTXSID, surface="docx")

    hist_root = sessions_dir / DTXSID / "preview" / "default" / "history"
    assert hist_root.exists()
    snapshots = list(hist_root.iterdir())
    assert len(snapshots) == 1
    archived = snapshots[0]
    # The archived snapshot holds the prior deliverable + view.
    names = {p.name for p in archived.iterdir()}
    assert "preview.docx" in names and "preview.html" in names
    # Current file still present after the rebuild.
    assert preview_file_path(DTXSID, "docx").exists()
    # Archived bytes equal the first render.
    assert (archived / "preview.docx").read_bytes() == first_bytes


def test_materialize_empty_session_degrades_to_scaffold(sessions_dir):
    # No session content on disk at all — load_session_data returns scaffold-only,
    # so materialization must still succeed (not crash).
    manifest = materialize_preview("DTXSIDNOSESS", surface="docx")
    assert preview_file_path("DTXSIDNOSESS", "docx").exists()
    assert manifest["deliverable"] == "docx"


# ---------------------------------------------------------------------------
# One load for every form of an unchanged report (rendering.kept_render.kept_inputs)
# ---------------------------------------------------------------------------

@pytest.fixture
def counted_loads(sessions_dir, monkeypatch):
    """A session whose files were written a while ago, and the number of times
    its data is loaded — a counting stand-in around the real load."""
    import os
    import threading

    from rendering import kept_render, preview_surface

    session = sessions_dir / DTXSID
    session.mkdir()
    (session / "identity.json").write_text('{"name": "Test Article", "casrn": "000-00-0"}')
    os.utime(session / "identity.json", ns=(10**18, 10**18))
    loads, real, gate = [], preview_surface.load_session_data, threading.Event()
    gate.set()

    def load(*args, **kwargs):
        loads.append(1)
        gate.wait(10)
        return real(*args, **kwargs)
    monkeypatch.setattr(preview_surface, "load_session_data", load)
    kept_render.forget_inputs()
    yield loads, session, gate
    kept_render.forget_inputs()


def test_every_form_of_an_unchanged_report_renders_from_one_load(counted_loads):
    from rendering.preview_surface import render_preview
    loads, _session, _gate = counted_loads
    page = render_preview(DTXSID, surface="html")
    assert "<book" in render_preview(DTXSID, surface="jats")
    assert render_preview(DTXSID, surface="docx")[:2] == b"PK"
    assert len(loads) == 1
    # The same page from the held inputs as from the load.
    assert render_preview(DTXSID, surface="html") == page and len(loads) == 1


def test_a_changed_session_file_is_loaded_again(counted_loads):
    from rendering.preview_surface import render_preview
    loads, session, _gate = counted_loads
    render_preview(DTXSID, surface="html")
    (session / "identity.json").write_text('{"name": "Another Name", "casrn": "000-00-0"}')
    assert "Another Name" in render_preview(DTXSID, surface="html")
    assert len(loads) == 2


def test_two_forms_requested_together_load_once(counted_loads):
    import threading
    import time

    from rendering.preview_surface import render_preview
    loads, _session, gate = counted_loads
    gate.clear()                                  # the first load waits
    out = {}
    threads = [threading.Thread(target=lambda s=s: out.__setitem__(s, render_preview(DTXSID, surface=s)))
               for s in ("html", "jats")]
    threads[0].start()
    while not loads:
        time.sleep(0.01)
    threads[1].start()                            # asks while the first is loading
    time.sleep(0.2)
    gate.set()
    for t in threads:
        t.join(60)
    assert len(loads) == 1
    assert "<book" in out["jats"] and "<" in out["html"]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _scaffold() -> dict:
    from rendering.report_data import scaffold_report_data
    return scaffold_report_data(
        chemical_name="Test Article", casrn="000-00-0", dtxsid=DTXSID
    )
