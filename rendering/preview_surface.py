"""
rendering.preview_surface — surface dispatch + a materialized, history-retaining preview.

The four report emitters (`generate_html`, `generate_latex`, `generate_docx`,
`generate_bits`/`generate_jats`) all project the SAME marshalled data dict + DocNode
tree onto different output formats (see project_render_surfaces). This module adds:

  1. `render_surface` — one dispatch over the emitters, keyed by surface name.
     `docx` (default deliverable), `html` (always-viewable proxy), `jats` (the BITS
     <book> XML we submit) and `bookshelf` (that BITS rendered to a Bookshelf
     reader-view lookalike, rendering.bookshelf_preview) are implemented; `latex`
     is named but raises NotImplementedError (adding it later is a one-line wire).
  2. `materialize_preview` — build the data on-disk (no request body), render, and
     write a preview ARTIFACT under the session dir instead of the old pull-based
     ephemeral srcdoc (project_integrated_wizard_versioned_preview Decision 5).

Docx-by-default with an always-emitted HTML view: docx is the canonical download,
but docx cannot render in an iframe and docx→pdf is host-fix-pending
(feedback_onlyoffice_not_libreoffice), so `preview.html` is ALWAYS written as the
on-screen view regardless of the chosen deliverable surface.

Each preview belongs to a report VIEW (a saved structure+filters lens, view_config).
Preview files retain HISTORY: each rebuild archives the prior set into
`preview/<view>/history/<ts>/` before overwriting, mirroring
session_store.save_section's archive-before-overwrite. A restyle re-materializes the
SAME view (archive + rewrite, no new content revision) — styling is a pure
re-projection and never bumps a content revision (Decision 1).
"""

from __future__ import annotations

import shutil
from pathlib import Path

from document_model.view_config import DEFAULT_VIEW, build_view_tree
from pipeline.session_store import now_iso, session_dir
from rendering.latex_export import load_session_data

# Surfaces the dispatch knows about. IMPLEMENTED_SURFACES render today; the rest
# are provisioned (named so the UI can list them) but raise on use.
#   jats      — the BITS <book> XML we submit to Bookshelf.
#   bookshelf — that same BITS, rendered to a Bookshelf reader-view lookalike
#               HTML (rendering.bookshelf_preview): a faithful preview of the
#               ultimate deliverable's on-Bookshelf appearance.
#   bits      — that same BITS as the chunked Bookshelf bundle (ADR-0028 §7):
#               a zip of TOC.nxml + one file per part + the figure files.
IMPLEMENTED_SURFACES: frozenset[str] = frozenset({"docx", "html", "jats", "bookshelf", "bits"})
KNOWN_SURFACES: frozenset[str] = frozenset({"docx", "html", "latex", "jats", "bookshelf", "bits"})

DEFAULT_SURFACE = "docx"

# Filename the deliverable/view files take, per surface.  The bookshelf view is a
# distinct HTML file so it never clobbers the always-emitted `preview.html`.
_SURFACE_FILENAME: dict[str, str] = {
    "docx": "preview.docx",
    "html": "preview.html",
    "latex": "preview.tex",
    "jats": "preview.xml",
    "bookshelf": "preview.bookshelf.html",
    "bits": "preview-bits.zip",
}


def render_surface(
    data: dict,
    tree: "list | None",
    surface: str = DEFAULT_SURFACE,
    section_filter: str | None = None,
    downloads: list[dict] | None = None,
    shelf: str | None = None,
) -> bytes | str:
    """Render `data` to one output surface.

    docx → bytes (generate_docx); html/bookshelf → str; jats → str (BITS XML);
    bits → bytes (the chunked BITS bundle, zipped).
    `latex` is a known surface name but NOT implemented — it raises
    NotImplementedError so the caller (and the UI) can offer it as a disabled
    option without a silent wrong render.  An unknown surface raises ValueError.

    `downloads` (a list of {label, href}) is honored only by the `bookshelf`
    surface, which renders it as the page's right-rail Download panel; every other
    surface ignores it.  So is `shelf`, the address of the list of reports the
    page belongs to (the app's /Bookshelf), which the page links back to.
    """
    from document_model.document_tree import rendering_tree
    with rendering_tree(tree):          # cross-references number from the study's tree
        return _render_surface(data, tree, surface, section_filter, downloads, shelf)


def _render_surface(data, tree, surface, section_filter, downloads, shelf=None):
    if surface == "docx":
        from rendering.docx_generator import generate_docx
        return generate_docx(data, tree)
    if surface == "html":
        from rendering.html_generator import generate_html
        return generate_html(data, section_filter=section_filter, tree=tree)
    if surface == "jats":
        from rendering.jats_generator import generate_bits
        return generate_bits(data, tree)
    if surface == "bookshelf":
        from rendering.jats_generator import generate_bits
        from rendering.bookshelf_preview import render_book_xml, chart_images
        # Inline chart PNGs (base64 in the data) so the preview is self-contained;
        # the BITS <graphic> only carries a filename.
        # A published report's own content (a companion) says so (published_from).
        return render_book_xml(
            generate_bits(data, tree), images=chart_images(data, tree), downloads=downloads,
            published=data.get("published_from"),
            generated_of=data.get("generated_of_published"), shelf=shelf,
        )
    if surface == "bits":
        from rendering.jats_generator import generate_bits
        from rendering.bits_bundle import bundle_zip
        from rendering.bookshelf_preview import chart_images
        return bundle_zip(generate_bits(data, tree), images=chart_images(data, tree))
    if surface == "latex":
        raise NotImplementedError(
            f"Preview surface {surface!r} is provisioned but not implemented yet"
        )
    raise ValueError(f"Unknown preview surface: {surface!r}")


def _preview_dir(dtxsid: str, view: str) -> Path:
    return session_dir(dtxsid) / "preview" / view


def _identity(dtxsid: str) -> tuple[str, str]:
    """Resolve (chemical_name, casrn) from the session's identity/meta, mirroring
    how integrate_step (workflow/steps.py) reads the test article. Falls back to the
    scaffold defaults so an un-integrated session still previews."""
    from rendering.latex_export import _load_json
    sess = session_dir(dtxsid)
    for name in ("identity.json", "meta.json"):
        data = _load_json(sess / name)
        if isinstance(data, dict):
            chem = (data.get("name") or "").strip()
            casrn = (data.get("casrn") or "").strip()
            if chem or casrn:
                return chem or "Test Article", casrn or "000-00-0"
    return "Test Article", "000-00-0"


def _archive_prior(preview_dir: Path, ts: str) -> None:
    """Move the current preview files into history/<ts>/ before a rebuild.

    Mirrors session_store.save_section's archive-before-overwrite: prior renders are
    retained (preview history) rather than clobbered. Only the deliverable files
    are archived — the history/ subtree itself is skipped.
    """
    existing = [
        p for p in preview_dir.glob("*")
        if p.is_file() and p.name != "manifest.json"
    ]
    if not existing:
        return
    hist = preview_dir / "history" / ts.replace(":", "-")
    hist.mkdir(parents=True, exist_ok=True)
    for p in existing:
        shutil.move(str(p), str(hist / p.name))


def materialize_preview(
    dtxsid: str,
    surface: str = DEFAULT_SURFACE,
    view: str | None = None,
) -> dict:
    """Render and persist the preview artifact set for a session.

    Builds the report data from disk (`load_session_data` — scaffold-only when the
    session has no content), resolves the DocNode tree for the view, then writes:

      * `preview.<ext>` for the chosen deliverable `surface` (default docx), AND
      * `preview.html` — always, as the guaranteed on-screen view (docx can't render
        in an iframe). When surface == "html" the two coincide.

    Files land under `sessions/<dtxsid>/preview/<view>/`; the prior set is archived
    into `history/<ts>/` first so every rebuild is retained. Returns a manifest
    `{view, ts, deliverable, files: {surface: rel_path}}` (also written as
    manifest.json alongside the files).
    """
    if surface not in KNOWN_SURFACES:
        raise ValueError(f"Unknown preview surface: {surface!r}")

    view = view or DEFAULT_VIEW
    ts = now_iso()

    data, tree = preview_inputs(dtxsid, view)

    preview_dir = _preview_dir(dtxsid, view)
    preview_dir.mkdir(parents=True, exist_ok=True)
    _archive_prior(preview_dir, ts)

    files: dict[str, str] = {}

    # Deliverable surface (default docx). str→text, bytes→binary.
    deliverable_out = render_surface(data, tree, surface=surface)
    deliverable_name = _SURFACE_FILENAME[surface]
    deliverable_path = preview_dir / deliverable_name
    if isinstance(deliverable_out, bytes):
        deliverable_path.write_bytes(deliverable_out)
    else:
        deliverable_path.write_text(deliverable_out, encoding="utf-8")
    files[surface] = f"preview/{view}/{deliverable_name}"

    # HTML view — always, unless the deliverable already IS html.
    if surface != "html":
        html_out = render_surface(data, tree, surface="html")
        assert isinstance(html_out, str)  # generate_html always returns str
        (preview_dir / "preview.html").write_text(html_out, encoding="utf-8")
        files["html"] = f"preview/{view}/preview.html"

    manifest = {
        "view": view,
        "ts": ts,
        "deliverable": surface,
        "files": files,
    }
    import json
    (preview_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return manifest


def preview_file_path(
    dtxsid: str, surface: str, view: str | None = None
) -> Path:
    """Absolute path to a materialized preview file for a surface, or the html view
    when surface == 'html'. Does not check existence — callers (the download/view
    routes) 404 on a missing file."""
    view = view or DEFAULT_VIEW
    name = _SURFACE_FILENAME.get(surface, "preview.html")
    return _preview_dir(dtxsid, view) / name


def preview_inputs(dtxsid: str, view: str) -> tuple[dict, "list | None"]:
    """The (data, tree) a preview renders from: the session data loaded for the
    view, plus the view's DocNode tree.  Shared by materialize_preview (which
    persists) and render_preview (on-demand, no persist) so the two cannot
    diverge on how a report is built.

    Loaded once for every form of an unchanged report
    (rendering.kept_render.kept_inputs): the load is most of a render.  The
    caller's copy is its own to render from."""
    from rendering.kept_render import kept_inputs
    return kept_inputs(dtxsid, view, lambda: _load_preview_inputs(dtxsid, view))


def _load_preview_inputs(dtxsid: str, view: str) -> tuple[dict, "list | None"]:
    """The report's inputs, read from its sessions now."""
    chemical_name, casrn = _identity(dtxsid)
    data = load_session_data(dtxsid, chemical_name=chemical_name, casrn=casrn, view=view)
    tree = build_view_tree(dtxsid, view)
    # The study's series facts, packaging and object placement come from its
    # document definition (ADR-0029), like its tree.
    from document_model.view_config import study_document_facts
    for key, value in study_document_facts(dtxsid).items():
        data.setdefault(key, value)
    return data, tree


def render_preview(
    dtxsid: str, surface: str = DEFAULT_SURFACE, view: str | None = None,
    downloads: list[dict] | None = None, shelf: str | None = None,
) -> bytes | str:
    """Render a session's report to `surface` and RETURN it, WITHOUT persisting —
    the no-archive twin of materialize_preview, for on-demand views like the
    Bookshelf facsimile page (web_routes.bookshelf_routes).  Uses the same data
    loading + tree resolution, so an on-demand render matches the materialized one.
    `downloads` and `shelf` are forwarded to render_surface (honored only by
    `bookshelf`).
    Raises ValueError on an unknown surface, NotImplementedError on a provisioned-
    but-unimplemented one (e.g. latex)."""
    if surface not in KNOWN_SURFACES:
        raise ValueError(f"Unknown preview surface: {surface!r}")
    data, tree = preview_inputs(dtxsid, view or DEFAULT_VIEW)
    if surface == "bookshelf" and not data.get("published_from"):
        # Our version of a report already published says so (bookshelf_preview).
        from narrative.prompt_workshop import report_of
        report = report_of(dtxsid)[0]
        if report:
            data = dict(data, generated_of_published=report)
    return render_surface(data, tree, surface=surface, downloads=downloads, shelf=shelf)


# The name this had before it was public: callers not moved over yet use it.
_preview_inputs = preview_inputs
