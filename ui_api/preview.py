"""
ui_api.preview — the new interface's "Preview and downloads" page (module
D3): is this what goes out.

One read, ``deliverables_view(dtxsid)``, and one file, ``deliverable_file``.

The read lists each form the report is delivered in, for the session the page
is opened on:

  a study that is a report alone,   the deliverables of its report
  or a report over several studies
  a study of such a report          none of its own: the report's are on the
                                    report's page, and the answer names it
  a published book's content        the book's own pages and files, read-only
  a study not processed yet         none: there is no report to render, and
                                    the answer says what it waits for

For each deliverable the read says what it is, where it is fetched, and
whether a rendered copy is kept and still matches the report
(rendering.kept_render: a copy is kept beside a fingerprint of everything the
render reads).  **The read renders nothing**: a render of a report over two
studies takes more than a minute, so it happens when a person asks for the
file.  How long the last render took is kept beside the copy (``<name>.took``,
under OUTPUT_DIR/_kept_renders/<id>/, never in the session) and served as the
estimate; where none was timed the answer says the time is not known.

Every deliverable is a DRAFT or final, by the report's publish readiness
(ui_api.read_model.publish_readiness_state, with each covered study's own): a
draft while anything blocks publishing, and while the check itself is partial
(``complete`` is False: "nothing found" is not "ready").  A published book's
content is neither: it is the book as published.

The file is rendered the way the Bookshelf's downloads are
(web_routes.bookshelf_routes), under the same kept names, so the Word document
and the PDF rendered from either place are one copy.  A render writes nothing
into a session; the events the core records while it runs are collected apart
and dropped, so the study's provenance record is not written to either (a
write there would change the fingerprint and no copy would ever stay current).

The PDF typeset with LaTeX is the Overleaf bundle (rendering.latex_export)
compiled with the offline engine ``tect``, as a draft: what is still pending
shows in it.

Not here (said on the page): a draft mark inside the files themselves, and a
render that reports its steps while it runs.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from safeguards.refusals import Refusal, StudyRefusal, register

logger = logging.getLogger(__name__)

#: The refusals of this page's own making; the rest are the shared catalog's.
PREVIEW_REFUSALS: dict[str, Refusal] = {
    "deliverable_unknown": Refusal(404, (
        "The report has no deliverable named {key}. The Preview and downloads page lists "
        "the ones it has."), None),
    "no_report_to_render": Refusal(409, (
        "There is no report to render yet: {why}"), "process"),
    "deliverables_on_report": Refusal(409, (
        "This study is part of the report {report}. The report is rendered as a whole: its "
        "files are on the Preview and downloads page of {report}."), None),
    "pdf_conversion_failed": Refusal(503, (
        "The Word document could not be converted to a PDF on the server. The Word "
        "document itself is not affected and can still be downloaded. Tell the maintainer: "
        "the conversion tool failed."), None),
    "latex_failed": Refusal(503, (
        "The report could not be typeset with LaTeX on the server. The other forms of the "
        "report are not affected. Tell the maintainer: the last lines of the typesetting "
        "log are in the details below."), None),
}
register(PREVIEW_REFUSALS)

DOCX_MEDIA = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

#: The deliverables, in the order the page lists them.  ``name``: the kept
#: copy's file name (the Word document's and the PDF's are the Bookshelf
#: downloads' own); ``surface``: what rendering.preview_surface renders it
#: from; ``inline``: whether a browser can show it in the page.
DELIVERABLES: tuple[dict, ...] = (
    {"key": "docx", "title": "Word document", "name": "report.docx", "surface": "docx",
     "ext": "docx", "media": DOCX_MEDIA, "inline": False,
     "what": ("The report as a Word file, on the styles of the NIEHS report template. It is "
              "the document that is handed on for editing and review.")},
    {"key": "pdf", "title": "PDF of the Word document", "name": "report.pdf", "surface": None,
     "ext": "pdf", "media": "application/pdf", "inline": True,
     "what": ("The Word document converted to a PDF, page for page: how the report reads "
              "when printed. It can be read here without leaving the page.")},
    {"key": "latex_pdf", "title": "PDF typeset with LaTeX", "name": "report-latex.pdf",
     "surface": None, "ext": "pdf", "media": "application/pdf", "inline": True,
     # Not offered for a published book's content: its widest tables do not
     # typeset (seen 2026-12-02 on NIEHS-12's: "Dimension too large").
     "published": False,
     "what": ("The report typeset with LaTeX in the NIEHS report class: the print form that "
              "is edited in Overleaf. Its page breaks and table layout are not the Word "
              "document's; the content and the numbering are the same.")},
    {"key": "bookshelf", "title": "Bookshelf page", "name": "bookshelf.html",
     "surface": "bookshelf", "ext": "html", "media": "text/html", "inline": False,
     "what": ("The report laid out as a page of the NCBI Bookshelf, where the published "
              "reports are read. It opens in a tab of its own.")},
    {"key": "html", "title": "Content view (web page)", "name": "content.html",
     "surface": "html", "ext": "html", "media": "text/html; charset=utf-8", "inline": True,
     "what": ("The report's whole content as one plain web page, without the Word layout: "
              "for reading and searching the text and the tables.")},
    {"key": "jats", "title": "Book file for the Bookshelf (BITS XML)", "name": "book.xml",
     "surface": "jats", "ext": "xml", "media": "application/xml", "inline": False,
     "what": ("The report as one XML book in the format the NCBI Bookshelf takes in. It is "
              "for the people who submit the report, not for reading.")},
    {"key": "bits", "title": "Bookshelf submission bundle (zip)", "name": "bits-bundle.zip",
     "surface": "bits", "ext": "zip", "media": "application/zip", "inline": False,
     "what": ("The same book split into the parts the NCBI Bookshelf ingests, with the "
              "figure files, in one zip file.")},
)
_BY_KEY = {d["key"]: d for d in DELIVERABLES}

NOT_BUILT = ("Not built yet: a draft mark inside the files themselves (the label is on "
             "this page and in each downloaded file's name); and a render that reports its "
             "steps while it runs (the page shows only how long it has waited). The Bookshelf "
             "page carries no draft mark of this page's either.")

NOT_BUILT_PUBLISHED = ("The PDF typeset with LaTeX is not offered for a published book's "
                       "content: its widest tables do not typeset yet.")

#: The offline LaTeX engine (never plain tectonic: its bundle is fetched from the web).
TECT_CMD = "tect"
_LATEX_TIMEOUT_S = 600

_TIME_UNKNOWN = ("How long that takes for this report has not been timed here yet. A report "
                 "over several studies takes a minute or more.")


# ---------------------------------------------------------------------------
# Whose deliverables the page shows
# ---------------------------------------------------------------------------

def _session(dtxsid: str) -> None:
    """Refused when the id is malformed or there is no such session."""
    from common.dtxsid import validate_dtxsid
    from ui_api.studies import session_exists

    validate_dtxsid(dtxsid)
    if not session_exists(dtxsid):
        raise StudyRefusal("study_not_found", f"no session {dtxsid}", 404, {"id": dtxsid})


def _waits(dtxsid: str, kind: str, relations: dict) -> list[dict]:
    """What has to happen before there is a report to render: each study
    whose data was not processed, with the page where that is done."""
    from ui_api.studies import holds_report, session_exists

    if kind == "report":
        out = []
        for m in relations.get("members") or []:
            if not session_exists(m["id"]):
                out.append({"id": m["id"], "key": m["key"], "fix": None,
                            "say": f"The {m['key']} study ({m['id']}) does not exist."})
            elif not holds_report(m["id"]):
                out.append({"id": m["id"], "key": m["key"], "fix": "P1",
                            "say": f"The {m['key']} study ({m['id']}) has not been processed."})
        if not relations.get("members"):
            out.append({"id": dtxsid, "key": None, "fix": None,
                        "say": "The report covers no study."})
        return out
    return [{"id": dtxsid, "key": None, "fix": "P1",
             "say": "The study has not been processed."}]


def _whose(dtxsid: str) -> dict:
    """What the page shows for this session: ``{role, kind, report, say,
    parent, related, waits}``.  ``role``: ``report`` (the deliverables are
    listed), ``published`` (a published book's content: listed, read-only),
    ``member`` (they are the report's) or ``none`` (nothing to render yet)."""
    from ui_api.studies import has_generated_report, session_kind

    info = session_kind(dtxsid)
    kind, relations = info["kind"], info["relations"]
    out = {"kind": kind, "report": None, "parent": None, "related": [], "waits": []}
    if kind == "member" and relations.get("parent"):
        parent = relations["parent"]
        return {**out, "role": "member", "parent": parent,
                "say": (f"This study is part of the report {parent}. The report is rendered "
                        f"as a whole, so its files are on the report's own page.")}
    if kind == "companion":
        twin = relations.get("twin")
        related = [{"id": twin, "say": "The report generated from the study's data"}] \
            if twin else []
        if not has_generated_report(dtxsid):
            return {**out, "role": "none", "related": related,
                    "say": "The published book's content could not be found in this session."}
        return {**out, "role": "published", "report": dtxsid, "related": related,
                "say": ("This is the content of the published book, as it was published. It "
                        "is read-only: its pages and files are shown, and nothing here "
                        "changes it.")}
    companion = relations.get("companion")
    related = [{"id": companion, "say": "The published book's own content"}] if companion else []
    if has_generated_report(dtxsid):
        return {**out, "role": "report", "report": dtxsid, "related": related,
                "say": ("This report covers several studies and is rendered as one book."
                        if kind == "report" else None)}
    waits = _waits(dtxsid, kind, relations)
    say = ("There is no report to render yet: not every study the report covers has been "
           "processed." if kind == "report"
           else "There is no report to render yet: the study has not been processed.")
    return {**out, "role": "none", "related": related, "waits": waits, "say": say}


# ---------------------------------------------------------------------------
# Draft or final
# ---------------------------------------------------------------------------

def _readiness(report: str) -> dict:
    """The report's publish readiness with each covered study's own folded in
    (a study's out-of-date section is the study's, and still holds the
    report): the read model's shape, each study's item naming the study."""
    from ui_api.read_model import (ReadOnlyDiskPoolStore, members_state,
                                   publish_readiness_state)
    from workflow.engine import WorkflowEngine

    store = ReadOnlyDiskPoolStore()
    readiness = publish_readiness_state(WorkflowEngine(report, store))
    items = list(readiness["items"])
    seen = {(i["id"], i.get("section"), i.get("study"), i.get("reason")) for i in items}
    for member in members_state(report, store) or []:
        for item in ((member.get("readiness") or {}).get("publish") or {}).get("items", []):
            item = {**item, "study": item.get("study") or member["id"]}
            mark = (item["id"], item.get("section"), item.get("study"), item.get("reason"))
            if mark not in seen:
                seen.add(mark)
                items.append(item)
    return {**readiness, "ready": readiness["ready"] and not items, "items": items}


def _label(role: str, report: str) -> dict:
    """``{status, word, say, readiness}``: ``draft`` | ``final`` | ``published``."""
    if role == "published":
        return {"status": "published", "word": "PUBLISHED BOOK", "readiness": None,
                "say": ("These are the published book's own pages and files. They are neither "
                        "a draft nor a version to be approved.")}
    readiness = _readiness(report)
    blocks = len(readiness["items"])
    if blocks:
        things = "1 thing stops" if blocks == 1 else f"{blocks} things stop"
        return {"status": "draft", "word": "DRAFT", "readiness": readiness,
                "say": (f"Everything on this page is a draft: {things} the report being "
                        "published. Each is listed below with the page where it is settled.")}
    if not readiness.get("complete"):
        return {"status": "draft", "word": "DRAFT", "readiness": readiness,
                "say": ("Everything on this page is a draft. The checks that are made found "
                        "nothing that stops publishing, but they are not yet a full check of "
                        "whether the report can be published, so nothing here is called "
                        "final.")}
    return {"status": "final", "word": "FINAL", "readiness": readiness,
            "say": "Nothing stops the report being published: these are the final files."}


# ---------------------------------------------------------------------------
# What is kept
# ---------------------------------------------------------------------------

def _kept_folder(report: str):
    # rendering.kept_render has no public read of what is kept; its folder
    # and stamp are read here the way ``kept`` writes them.
    from rendering.kept_render import _folder
    return _folder(report)


def _variant(report: str, key: str) -> str:
    """What else a kept copy depends on (rendering.kept_render.kept): the
    Bookshelf page is kept with the links it carries."""
    if key != "bookshelf":
        return ""
    from web_routes.bookshelf_routes import _download_links
    return repr(_download_links(report))


def _took_words(seconds: float) -> str:
    if seconds < 10:
        return "a few seconds"
    if seconds < 50:
        return f"about {round(seconds / 10) * 10} seconds"
    if seconds < 90:
        return "about a minute"
    return f"about {round(seconds / 60)} minutes"


def _took(folder, name: str) -> float | None:
    try:
        return float((folder / f"{name}.took").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def _kept_state(report: str, spec: dict, fingerprint: str, folder) -> dict:
    """Whether a rendered copy is kept and still matches the report:
    ``{state, say, rendered_at, size, took_seconds}``; ``state`` is
    ``current`` | ``out_of_date`` | ``none``."""
    name = spec["name"]
    target, stamp_file = folder / name, folder / f"{name}.fingerprint"
    rendered_at = size = None
    state = "none"
    try:
        if target.is_file():
            st = target.stat()
            size = st.st_size
            rendered_at = datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(
                timespec="seconds")
            stamp = stamp_file.read_text(encoding="utf-8")
            state = ("current" if stamp == f"{fingerprint}\t{_variant(report, spec['key'])}"
                     else "out_of_date")
    except OSError:
        state = "out_of_date" if size is not None else "none"
    took = _took(folder, name)
    time_say = (f"The last render took {_took_words(took)}." if took is not None
                else _TIME_UNKNOWN)
    if spec["key"] == "pdf":
        time_say += (" It is made from the Word document, which is rendered first when no "
                     "current copy of it is kept.")
    if state == "current":
        say = ("A rendered copy is kept and matches the report as it stands: it is served "
               "at once.")
    elif state == "out_of_date":
        say = ("The kept copy was rendered before the report, or the program that renders "
               "it, last changed. It is rendered again when asked for. " + time_say)
    else:
        say = "No rendered copy is kept: it is rendered when asked for. " + time_say
    return {"state": state, "say": say, "rendered_at": rendered_at, "size": size,
            "took_seconds": took}


def _filename(report: str, spec: dict, status: str) -> str:
    """The downloaded file's name, which carries the label."""
    mark = {"draft": "-DRAFT", "final": "-final"}.get(status, "")
    stem = spec["name"].rsplit(".", 1)[0]
    return f"{report}-{stem}{mark}.{spec['ext']}"


def _offered(role: str) -> list[dict]:
    """The deliverables a session of this role is offered."""
    return [d for d in DELIVERABLES if role != "published" or d.get("published", True)]


def _deliverable(report: str, spec: dict, status: str, fingerprint: str, folder) -> dict:
    from urllib.parse import quote

    key = spec["key"]
    base = f"/api/v2/studies/{quote(report)}/deliverables/{key}/file"
    page = key == "bookshelf"
    return {
        "key": key, "title": spec["title"], "what": spec["what"],
        # A page is opened; a file is downloaded.
        "opens": "page" if page else "file",
        "url": f"/Bookshelf/{quote(report)}" if page else base,
        "view_url": None if page or not spec["inline"] else f"{base}?inline=1",
        "embed": key == "pdf",
        "filename": None if page else _filename(report, spec, status),
        "kept": _kept_state(report, spec, fingerprint, folder),
    }


# ---------------------------------------------------------------------------
# The read
# ---------------------------------------------------------------------------

def deliverables_view(dtxsid: str) -> dict:
    """Everything the Preview and downloads page shows (the module
    docstring).  Renders nothing and writes nothing."""
    from rendering.kept_render import report_fingerprint

    _session(dtxsid)
    whose = _whose(dtxsid)
    out: dict = {
        "id": dtxsid, "kind": whose["kind"], "role": whose["role"],
        "report": whose["report"], "parent": whose["parent"],
        "say": whose["say"], "related": whose["related"], "waits": whose["waits"],
        "label": None, "deliverables": [], "not_built": NOT_BUILT,
    }
    report = whose["report"]
    if report is None:
        return out
    out["label"] = _label(whose["role"], report)
    fingerprint, folder = report_fingerprint(report), _kept_folder(report)
    out["deliverables"] = [
        _deliverable(report, spec, out["label"]["status"], fingerprint, folder)
        for spec in _offered(whose["role"])]
    if whose["role"] == "published":
        out["not_built"] = f"{NOT_BUILT} {NOT_BUILT_PUBLISHED}"
    return out


# ---------------------------------------------------------------------------
# One file
# ---------------------------------------------------------------------------

def _latex_pdf(report: str) -> bytes:
    """The report typeset with LaTeX: the Overleaf bundle's files
    (rendering.latex_export), built from the same data and tree as every
    other surface, compiled in a scratch folder with the offline engine.
    Not a deliverable build (``strict=False``): what is pending shows.
    Refused ``latex_failed``, with the end of the log, when the engine is
    absent, fails or runs out of time."""
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path

    from document_model.document_tree import rendering_tree
    from document_model.view_config import DEFAULT_VIEW
    from rendering.latex_export import _assemble_bundle_files, _write_files_to_dir
    from rendering.preview_surface import _preview_inputs

    def failed(why: str, log: str = "") -> StudyRefusal:
        return StudyRefusal("latex_failed", f"LaTeX failed for {report}: {why}", 503,
                            {"why": why, "log": "\n".join(log.splitlines()[-40:])})

    if shutil.which(TECT_CMD) is None:
        raise failed(f"the engine {TECT_CMD} is not installed")
    data, tree = _preview_inputs(report, DEFAULT_VIEW)
    with rendering_tree(tree):          # cross-references number from the report's tree
        files = _assemble_bundle_files(data, include_readme=False, strict=False, tree=tree)
    with tempfile.TemporaryDirectory(prefix="d3_latex_") as tmp:
        folder = Path(tmp)
        _write_files_to_dir(files, folder)
        (folder / "out").mkdir()
        try:
            proc = subprocess.run([TECT_CMD, "main.tex", "--outdir", "out"], cwd=str(folder),
                                  capture_output=True, text=True, timeout=_LATEX_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            raise failed(f"it ran longer than {_LATEX_TIMEOUT_S} seconds") from None
        except OSError as e:
            raise failed(str(e)) from None
        pdf = folder / "out" / "main.pdf"
        if proc.returncode != 0 or not pdf.is_file():
            raise failed("the engine stopped with an error",
                         (proc.stdout or "") + (proc.stderr or ""))
        return pdf.read_bytes()


def _render(report: str, spec: dict):
    """``(content, was_kept)`` of one deliverable: the kept copy while the
    report is unchanged, else rendered now and kept."""
    from rendering.kept_render import kept
    from rendering.preview_surface import render_preview

    if spec["key"] == "pdf":
        from web_routes.bookshelf_routes import _docx_to_pdf, _kept_docx
        return kept(report, spec["name"], lambda: _docx_to_pdf(_kept_docx(report)))
    if spec["key"] == "latex_pdf":
        return kept(report, spec["name"], lambda: _latex_pdf(report))
    return kept(report, spec["name"], lambda: render_preview(report, surface=spec["surface"]))


def deliverable_file(dtxsid: str, key: str) -> dict:
    """One deliverable's file: ``{content (bytes), media, filename, inline}``.

    Refused: an unknown deliverable (``deliverable_unknown``); a study of a
    report (``deliverables_on_report``: the report's page has them); a session
    with no report to render (``no_report_to_render``); a PDF the conversion
    could not make (``pdf_conversion_failed``); a report LaTeX could not
    typeset (``latex_failed``).  A render the core refuses
    with a reason (a study processed before a rule its report now needs) is
    answered with that reason.  The Bookshelf page is not a file: it is opened
    at its own address."""
    from common import provenance

    _session(dtxsid)
    spec = _BY_KEY.get(key)
    if spec is None or key == "bookshelf":
        raise StudyRefusal("deliverable_unknown", f"no deliverable {key!r}", 404, {"key": key})
    whose = _whose(dtxsid)
    if whose["role"] == "member":
        raise StudyRefusal("deliverables_on_report", f"{dtxsid} is part of {whose['parent']}",
                           409, {"report": whose["parent"]})
    report = whose["report"]
    if report is None:
        why = " ".join(w["say"] for w in whose["waits"]) or whose["say"]
        raise StudyRefusal("no_report_to_render", f"{dtxsid} has no report", 409, {"why": why})
    if spec not in _offered(whose["role"]):
        raise StudyRefusal("deliverable_unknown", f"{key!r} is not offered for {dtxsid}", 404,
                           {"key": key})
    status = _label(whose["role"], report)["status"]

    began = time.monotonic()
    # The core's events while it renders (cache lookups) are collected apart
    # and dropped: flushed with the request they would be written into the
    # session, and a render writes nothing there (module docstring).
    with provenance.request_context(f"render-{key}"):
        content, was_kept = _render(report, spec)
    if content is None:
        raise StudyRefusal("pdf_conversion_failed", f"docx2pdf failed for {report}", 503, {})
    if not was_kept:
        try:
            (_kept_folder(report) / f"{spec['name']}.took").write_text(
                f"{time.monotonic() - began:.1f}", encoding="utf-8")
        except OSError as e:
            logger.warning("Could not keep the render time of %s of %s: %s", key, report, e)
    return {"content": content.encode("utf-8") if isinstance(content, str) else content,
            "media": spec["media"], "filename": _filename(report, spec, status),
            "inline": spec["inline"]}


__all__ = ["deliverables_view", "deliverable_file", "DELIVERABLES", "PREVIEW_REFUSALS"]
