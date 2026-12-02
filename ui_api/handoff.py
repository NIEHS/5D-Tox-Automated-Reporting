"""
ui_api.handoff — the new interface's "Word and Overleaf" page (module D4),
first version.

The application is not an editor (ADR-0018): a report is generated, handed
out, edited in Word or in Overleaf, and comes back.  This module stands at
the two ends of that hand-off, with what the application can already do:

  hand out      the report as a Word document, or as the LaTeX source Overleaf
                takes as an uploaded project.  Each hand-out is recorded: when,
                which kind, a fingerprint of the report it was made from and of
                the file itself, and whether the report was a draft.  The LaTeX
                hand-out's record also keeps the report's body as handed out,
                which is what a returned version is compared with.
  bring back    a returned ``report.tex`` (or the source archive Overleaf
                gives) is compared with the body as handed out, section by
                section (``roundtrip.reconcile``, ADR-0005).  The comparison
                is SHOWN and nothing else: no section is written, no approval
                is touched, nothing is kept.

What is not here, and is said so on the page (``not_built``):

  * a returned Word document is not read (ADR-0018's open gap: nothing in the
    application compares a .docx with the generated report);
  * a returned version is not brought INTO the report, and there is no report
    changelog (C11);
  * the automatic exchange with Overleaf through a GitHub repository
    (``roundtrip.transport``) is not offered: this page states what it needs
    and what of that is in place, by local checks only.

Where the record lives: ``history/_handouts/`` of the report's session,
through ``pipeline.session_store.archive_document``.  A report's fingerprint
leaves ``history/`` out (``rendering.kept_render``), so recording a hand-out
does not make the report read as changed, and does not put a kept render or
the citation check out of date.

The view is derived from what is on disk and writes nothing.
"""

from __future__ import annotations

import difflib
import hashlib
import io
import logging
import re
import zipfile

from safeguards.refusals import Refusal, StudyRefusal, register

logger = logging.getLogger(__name__)

#: Where the hand-outs are recorded: history/<HISTORY_KEY>/ of the session.
HISTORY_KEY = "_handouts"

WORD, LATEX = "word", "latex"

#: The refusals of this page's own making; the rest are the shared catalog's.
HANDOFF_REFUSALS: dict[str, Refusal] = {
    "handoff_no_report": Refusal(409, (
        "There is no report to hand out yet: the study's analysis has not been run. "
        "The report is written when Process is run."), "process"),
    "handoff_from_report": Refusal(409, (
        "This study is part of the report {parent}. Its text is handed out with that "
        "report, from the report's own Word and Overleaf page."), None),
    "handoff_kind_unknown": Refusal(422, (
        "The report is handed out as a Word document or as LaTeX source for Overleaf. "
        "Nothing else is offered."), None),
    "handoff_report_changed": Refusal(409, (
        "The report changed while the hand-out was being made, so nothing was recorded. "
        "Hand it out again."), None),
    "handout_not_found": Refusal(404, (
        "This report has no such hand-out."), None),
    "handout_superseded": Refusal(409, (
        "The report has changed since this hand-out was made, so the file as it was "
        "handed out can no longer be made here. Hand the report out again for the "
        "report as it is now."), None),
    "returned_nothing_handed_out": Refusal(409, (
        "No LaTeX source has been handed out for this report, so there is nothing to "
        "compare a returned version with. Hand out the LaTeX source first."), None),
    "returned_word_not_read": Refusal(422, (
        "A returned Word document cannot be read yet: nothing in the application "
        "compares a Word document with the report as generated. Only the report body "
        "of the LaTeX source (report.tex, or the source archive from Overleaf) can be "
        "compared."), None),
    "returned_unreadable": Refusal(422, (
        "The file could not be read as a report body: {why}"), None),
    "returned_other_document": Refusal(422, (
        "The file carries none of the section marks of the report that was handed out, "
        "so it cannot be compared with it. The file to bring back is report.tex of the "
        "project that was handed out (or the source archive downloaded from Overleaf)."),
        None),
}
register(HANDOFF_REFUSALS)

_KIND = {
    WORD: {
        "title": "Word document",
        "file": "report.docx",
        "kept": "report.docx",
        "media": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "describes": ("The report as a Word document (.docx), on the report template's "
                      "styles. Edited in Word."),
    },
    LATEX: {
        "title": "LaTeX source for Overleaf",
        "file": "overleaf-project.zip",
        "kept": "overleaf-project.zip",
        "media": "application/zip",
        "describes": ("The report as a LaTeX project (.zip): uploaded to Overleaf as a new "
                      "project and edited there. The report's text is in report.tex."),
    },
}

#: The largest returned file that is read (a report body is a few hundred kB).
MAX_RETURNED_BYTES = 30 * 1024 * 1024
MAX_BODY_BYTES = 8 * 1024 * 1024
#: The most changed lines of one section that are sent to the page.
MAX_LINES = 120

_WORD_NOT_READ = (
    "A Word document that comes back cannot be brought in yet. Nothing in the "
    "application compares a Word document with the report as generated, so its "
    "changes cannot be shown here.")

_NOT_BUILT = [
    "Reading a returned Word document. Nothing in the application compares a Word "
    "document with the report as generated, so a Word document that comes back cannot "
    "be shown against it here.",
    "Bringing a returned version into the report. The comparison on this page is shown "
    "and nothing else: no section's text is replaced, no approval is changed, and the "
    "comparison is not kept.",
    "The report changelog: one record of every version generated and every version "
    "brought back.",
    "The automatic exchange with Overleaf. The LaTeX source is handed out and brought "
    "back as a file.",
]


# ---------------------------------------------------------------------------
# Whose report this is
# ---------------------------------------------------------------------------

def _session(dtxsid: str):
    from ui_api.files import _session as files_session
    return files_session(dtxsid)


def _has_report(dtxsid: str) -> bool:
    """Whether the session holds a generated report: the Bookshelf's own rule,
    so this page never offers a document the Bookshelf would not serve."""
    from web_routes.bookshelf_routes import has_generated_report
    return has_generated_report(dtxsid)


def _whose(dtxsid: str, state: dict) -> dict:
    """What this page does for the session: ``{role, say, report, members,
    hands_out, waits_on}``."""
    kind, relations = state["kind"], state["relations"]
    members = list(relations.get("members") or [])
    if kind == "companion":
        return {"role": "companion", "report": None, "members": [], "hands_out": False,
                "waits_on": [],
                "say": "This is the published book's own content. It is read on the "
                       "Bookshelf; nothing is handed out for editing and nothing is "
                       "brought back."}
    if kind == "member":
        parent = relations.get("parent")
        return {"role": "member", "report": parent, "members": [], "hands_out": False,
                "waits_on": [],
                "say": f"This study is part of the report {parent}. Its text is handed "
                       "out with that report, from the report's own Word and Overleaf "
                       "page."}
    if kind == "report":
        waits = [m["id"] for m in state.get("members") or []
                 if not (m.get("exists") and m.get("processed"))]
        if waits or not _has_report(dtxsid):
            return {"role": "report", "report": None, "members": members,
                    "hands_out": False, "waits_on": waits or [m["id"] for m in members],
                    "say": "There is no report to hand out yet: the report covers "
                           "several studies, and the analysis has not been run for "
                           "every one of them. The report is written when Process has "
                           "been run in each study."}
        return {"role": "report", "report": None, "members": members, "hands_out": True,
                "waits_on": [], "say": None}
    if not _has_report(dtxsid):
        return {"role": "study", "report": None, "members": [], "hands_out": False,
                "waits_on": [dtxsid],
                "say": "There is no report to hand out yet: the study's analysis has "
                       "not been run. The report is written when Process is run."}
    return {"role": "study", "report": None, "members": [], "hands_out": True,
            "waits_on": [], "say": None}


def _publish(state: dict) -> dict:
    """The report's publish readiness with its studies' items beside its own,
    each naming the study it was found in."""
    own = (state.get("readiness") or {}).get("publish") or {"ready": False, "items": []}
    items = list(own.get("items") or [])
    for member in state.get("members") or []:
        found = ((member.get("readiness") or {}).get("publish") or {}).get("items") or []
        items.extend({**item, "study": member["id"]} for item in found)
    return {"ready": not any(i.get("level") == "block" for i in items),
            "complete": bool(own.get("complete")),
            "checks": list(own.get("checks") or []), "items": items}


def _draft(publish: dict) -> dict:
    """Whether what is handed out is a draft, in words. Until the publish
    checks are complete the report is a draft whatever they found."""
    blocks = sum(1 for i in publish["items"] if i.get("level") == "block")
    if blocks:
        say = (f"DRAFT. {blocks} thing{'' if blocks == 1 else 's'} found by the checks "
               f"stop{'s' if blocks == 1 else ''} the report being published. What is "
               "handed out is a draft: the file's name says so, the document itself "
               "does not.")
    elif not publish["complete"]:
        say = ("DRAFT. The checks found nothing that stops publishing, but they are not "
               "a full check of the report. What is handed out is a draft: the file's "
               "name says so, the document itself does not.")
    else:
        return {"is_draft": False, "blocks": 0,
                "say": "Nothing stops the report being published."}
    return {"is_draft": True, "blocks": blocks, "say": say}


def _act(dtxsid: str, whose: dict) -> dict:
    """Whether a hand-out may be made now, with the reason when not."""
    from ui_api.demo import pair_of
    from ui_api.refusals import say

    if not whose["hands_out"]:
        return {"allowed": False, "say": whose["say"]}
    pair = pair_of(dtxsid)
    if pair and pair["role"] == "finished":
        return {"allowed": False, "counterpart": pair["counterpart"],
                "say": say("demo_reference", counterpart=pair["counterpart"])}
    return {"allowed": True, "say": None}


# ---------------------------------------------------------------------------
# The record of the hand-outs
# ---------------------------------------------------------------------------

def _records(dtxsid: str) -> list[dict]:
    from pipeline.session_store import list_archived
    return [data for _name, data in list_archived(dtxsid, HISTORY_KEY)
            if data.get("kind") in _KIND]


def _record(dtxsid: str, n: int) -> dict:
    for record in _records(dtxsid):
        if record.get("version") == n:
            return record
    raise StudyRefusal("handout_not_found", f"{dtxsid} has no hand-out {n}", 404,
                       {"id": dtxsid, "handout": n})


def _file_path(dtxsid: str, n: int) -> str:
    return f"/api/v2/studies/{dtxsid}/handoff/handouts/{n}/file"


def _file_name(dtxsid: str, record: dict) -> str:
    """The name a hand-out's file is saved under: a draft's says DRAFT."""
    stem, _, ext = _KIND[record["kind"]]["file"].rpartition(".")
    return f"{dtxsid}-{stem}{'-DRAFT' if record.get('draft') else ''}.{ext}"


def _handout_row(dtxsid: str, record: dict, content_now: str | None) -> dict:
    kind = _KIND[record["kind"]]
    n = record["version"]
    current = content_now is not None and record.get("content_fingerprint") == content_now
    if current:
        say = "The report has not changed since this hand-out."
    elif record["kind"] == LATEX:
        say = ("The report has changed since this hand-out. A version brought back is "
               "still compared with the report as it was handed out.")
    else:
        say = ("The report has changed since this hand-out. The document as handed out "
               "can no longer be downloaded here.")
    return {
        "n": n,
        "kind": record["kind"],
        "title": kind["title"],
        "at": record.get("at"),
        "draft": bool(record.get("draft")),
        "blocks": record.get("blocks") or 0,
        "bytes": record.get("bytes"),
        "report_mark": (record.get("content_fingerprint") or "")[:8],
        "file_mark": (record.get("sha256") or "")[:8],
        "current": current,
        "say": say,
        "file": {"href": _file_path(dtxsid, n), "name": _file_name(dtxsid, record)}
                if current else None,
        "compares": record["kind"] == LATEX and isinstance(record.get("report_tex"), str),
    }


# ---------------------------------------------------------------------------
# Overleaf, as the code reaches it
# ---------------------------------------------------------------------------

def _signed_in(gh: str) -> bool:
    """Whether the server's ``gh`` holds a credential. Read locally (no request
    leaves the machine) and never shown."""
    import subprocess
    try:
        done = subprocess.run([gh, "auth", "token"], capture_output=True, text=True,
                              timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0 and bool(done.stdout.strip())


def overleaf_state(dtxsid: str) -> dict:
    """What the automatic exchange with Overleaf needs (roundtrip.transport,
    styling_export.github_provision: a GitHub repository the report is bound
    to, which Overleaf syncs with; the ``gh`` command signed in on the server)
    and what of it is in place. Local checks only: nothing here reaches out."""
    import shutil

    import common.paths
    from roundtrip import get_binding, load_overrides, repo_status
    from styling_export.github_provision import DEFAULT_OWNER, repo_slug

    binding = get_binding(dtxsid, sessions_dir=common.paths.SESSIONS_DIR)
    remote = binding.get("git_remote") if isinstance(binding.get("git_remote"), str) else None
    try:
        clone = repo_status(dtxsid)
    except Exception as exc:  # noqa: BLE001 — an unreadable clone is "no working copy"
        logger.warning("%s: the working copy could not be read: %s", dtxsid, exc)
        clone = {"has_clone": False}
    gh = shutil.which("gh")
    signed_in = bool(gh) and _signed_in(gh)
    try:
        overrides = load_overrides(dtxsid, sessions_dir=common.paths.SESSIONS_DIR)
    except Exception as exc:  # noqa: BLE001
        logger.warning("%s: the override store could not be read: %s", dtxsid, exc)
        overrides = {}
    earlier = len(overrides) if isinstance(overrides, dict) else 0
    conventional = f"{DEFAULT_OWNER}/{repo_slug(dtxsid)}"
    needs = [
        {"id": "repository", "met": bool(remote),
         "say": (f"The report is bound to the GitHub repository {remote}." if remote else
                 "No GitHub repository is bound to this report. The automatic exchange "
                 "goes through a GitHub repository that the Overleaf project syncs with "
                 f"(by the application's naming, {conventional}).")},
        {"id": "working_copy", "met": bool(clone.get("has_clone")),
         "say": ("The server holds a working copy of that repository."
                 if clone.get("has_clone") else
                 "The server holds no working copy of a repository for this report.")},
        {"id": "github_command", "met": bool(gh),
         "say": ("The GitHub command-line tool is installed on the server." if gh else
                 "The GitHub command-line tool is not installed on the server.")},
        {"id": "github_sign_in", "met": signed_in,
         "say": ("The server is signed in to GitHub." if signed_in else
                 "The server is not signed in to GitHub, so it can neither create a "
                 "repository nor send to one.")},
    ]
    missing = [n for n in needs if not n["met"]]
    if missing:
        say = ("The automatic exchange with Overleaf is not available in this "
               "installation: " + " ".join(n["say"] for n in missing) + " Whether GitHub "
               "can be reached from this server is not tested here. The hand-off by file "
               "works without any of it.")
    else:
        say = ("What the automatic exchange with Overleaf needs is in place, but the "
               "exchange is not offered on this page yet. Whether GitHub can be reached "
               "from this server is not tested here. The hand-off by file works without "
               "it.")
    return {
        "available": False,
        "say": say,
        "needs": needs,
        "by_file": [
            "Hand out the LaTeX source below and download the file.",
            "In Overleaf: New Project, then Upload Project, and choose the file.",
            "Edit the text in report.tex. The lines that begin with %% rlm: mark the "
            "report's sections: they are left as they are.",
            "In Overleaf: Menu, then Download Source. Bring the downloaded file (or its "
            "report.tex) back on this page.",
        ],
        "earlier_edits": ({"count": earlier,
                           "say": (f"{earlier} part{'' if earlier == 1 else 's'} of this "
                                   "report carr" + ("ies" if earlier == 1 else "y") +
                                   " text brought back from an earlier exchange with "
                                   "Overleaf, made outside this page.")}
                          if earlier else None),
    }


# ---------------------------------------------------------------------------
# The view
# ---------------------------------------------------------------------------

def handoff_view(dtxsid: str) -> dict:
    """Everything the Word and Overleaf page shows. Writes nothing."""
    from rendering.kept_render import content_fingerprint
    from ui_api.read_model import study_state

    _session(dtxsid)
    state = study_state(dtxsid)
    whose = _whose(dtxsid, state)
    act = _act(dtxsid, whose)
    publish = _publish(state) if whose["hands_out"] else None
    draft = _draft(publish) if publish else None
    content_now = content_fingerprint(dtxsid) if whose["hands_out"] else None
    records = _records(dtxsid) if whose["role"] in ("study", "report") else []
    handouts = [_handout_row(dtxsid, r, content_now) for r in reversed(records)]
    against = next((h for h in handouts if h["compares"]), None)

    if not whose["hands_out"]:
        say = whose["say"]
    elif not handouts:
        say = "The report has not been handed out yet."
    else:
        last = handouts[0]
        say = (f"The report was last handed out as {_a(last['title'])}. " + last["say"])

    if not whose["hands_out"]:
        returned = {"allowed": False, "say": whose["say"], "against": None,
                    "accepts": [".tex", ".zip"]}
    elif against is None:
        returned = {"allowed": False, "against": None, "accepts": [".tex", ".zip"],
                    "say": "A returned version can be compared once the LaTeX source has "
                           "been handed out: it is compared with the report as it was "
                           "handed out."}
    else:
        returned = {"allowed": True, "against": against["n"], "accepts": [".tex", ".zip"],
                    "say": "The report body edited in Overleaf (report.tex, or the source "
                           "archive Overleaf gives) is compared with the report as handed "
                           f"out in hand-out {against['n']}, section by section. Nothing "
                           "is changed by it."}

    return {
        "id": dtxsid,
        "role": whose["role"],
        "say": say,
        "whose_say": whose["say"],
        "report": whose["report"],
        "members": whose["members"],
        "hands_out": whose["hands_out"],
        "waits_on": whose["waits_on"],
        "draft": draft,
        "publish": publish,
        "kinds": [{"kind": k, "title": v["title"], "describes": v["describes"]}
                  for k, v in _KIND.items()] if whose["hands_out"] else [],
        "takes": ("Making the file renders the whole report, which can take a minute or "
                  "two. The page waits."),
        "acts": {"hand_out": act},
        "handouts": handouts,
        "returned": {"latex": returned,
                     "word": {"allowed": False, "say": _WORD_NOT_READ}},
        "overleaf": overleaf_state(dtxsid) if whose["hands_out"] else None,
        "not_built": _NOT_BUILT,
    }


def _a(title: str) -> str:
    return ("a " if title[:1] not in "AEIOUaeiou" else "an ") + title


# ---------------------------------------------------------------------------
# Hand out
# ---------------------------------------------------------------------------

def _word_document(dtxsid: str) -> bytes:
    """The report's Word document: the copy the Bookshelf keeps, while the
    report is unchanged."""
    from rendering.kept_render import kept
    from rendering.preview_surface import render_preview
    docx, _ = kept(dtxsid, _KIND[WORD]["kept"], lambda: render_preview(dtxsid, surface="docx"))
    return docx


def _latex_project(dtxsid: str) -> bytes:
    """The report as the LaTeX project Overleaf takes (rendering.latex_export),
    built from the same data and tree as every other surface, kept while the
    report is unchanged. Not the gated deliverable: a draft's pending marks
    stay in it."""
    from rendering.kept_render import kept

    def build() -> bytes:
        from document_model.document_tree import rendering_tree
        from rendering.latex_export import _assemble_bundle_files
        from rendering.preview_surface import DEFAULT_VIEW, _preview_inputs

        data, tree = _preview_inputs(dtxsid, DEFAULT_VIEW)
        with rendering_tree(tree):
            files = _assemble_bundle_files(data, tree=tree)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for path, raw in files.items():
                zf.writestr(path, raw)
        return out.getvalue()

    project, _ = kept(dtxsid, _KIND[LATEX]["kept"], build)
    return project


def _made(dtxsid: str, kind: str) -> bytes:
    return _word_document(dtxsid) if kind == WORD else _latex_project(dtxsid)


def _require_hand_out(dtxsid: str) -> dict:
    """The state the hand-out is made in; refused when this session hands
    nothing out."""
    from ui_api.demo import pair_of
    from ui_api.read_model import study_state

    _session(dtxsid)
    state = study_state(dtxsid)
    whose = _whose(dtxsid, state)
    if whose["role"] == "companion":
        raise StudyRefusal("read_only_session", f"{dtxsid} is published content", 409,
                           {"id": dtxsid})
    if whose["role"] == "member":
        raise StudyRefusal("handoff_from_report", f"{dtxsid} is a study of {whose['report']}",
                           409, {"id": dtxsid, "parent": whose["report"]})
    if not whose["hands_out"]:
        raise StudyRefusal("handoff_no_report", f"{dtxsid} holds no generated report", 409,
                           {"id": dtxsid, "waits_on": whose["waits_on"]})
    pair = pair_of(dtxsid)
    if pair and pair["role"] == "finished":
        raise StudyRefusal("demo_reference", f"{dtxsid} is the finished side of a pair", 409,
                           {"counterpart": pair["counterpart"]})
    return state


def hand_out(dtxsid: str, kind: str | None) -> dict:
    """Make the file and record the hand-out: ``{handout, say, view}``.

    The record is written only when the report is the same after the file was
    made as before: a hand-out names one state of the report."""
    from common.clock import now_iso
    from pipeline.session_store import archive_document
    from rendering.kept_render import content_fingerprint

    if kind not in _KIND:
        raise StudyRefusal("handoff_kind_unknown", f"unknown kind {str(kind)[:40]!r}", 422,
                           {"kind": str(kind)[:40]})
    state = _require_hand_out(dtxsid)
    draft = _draft(_publish(state))
    before = content_fingerprint(dtxsid)
    made = _made(dtxsid, kind)
    if content_fingerprint(dtxsid) != before:
        raise StudyRefusal("handoff_report_changed",
                           f"{dtxsid} changed while its {kind} hand-out was made", 409,
                           {"id": dtxsid})
    record = {
        "kind": kind,
        "at": now_iso(),
        "content_fingerprint": before,
        "sha256": hashlib.sha256(made).hexdigest(),
        "bytes": len(made),
        "draft": draft["is_draft"],
        "blocks": draft["blocks"],
    }
    if kind == LATEX:
        record["report_tex"] = _body_of_project(made)
    _name, n = archive_document(dtxsid, HISTORY_KEY, record)
    logger.info("%s: handed out as %s (hand-out %s, report %s)", dtxsid, kind, n, before[:8])
    view = handoff_view(dtxsid)
    row = next(h for h in view["handouts"] if h["n"] == n)
    return {"id": dtxsid, "handout": row,
            "say": f"Recorded as hand-out {n}. The file is ready to download.",
            "view": view}


def handout_file(dtxsid: str, n: int) -> tuple[bytes, str, str]:
    """The file of hand-out ``n`` as it was handed out: ``(content, file name,
    media type)``. Refused once the report has changed, and when the file made
    now is not the one the record names."""
    from rendering.kept_render import content_fingerprint

    _session(dtxsid)
    record = _record(dtxsid, n)
    kind = _KIND[record["kind"]]
    if content_fingerprint(dtxsid) != record.get("content_fingerprint"):
        raise StudyRefusal("handout_superseded", f"{dtxsid} changed since hand-out {n}", 409,
                           {"id": dtxsid, "handout": n})
    made = _made(dtxsid, record["kind"])
    if hashlib.sha256(made).hexdigest() != record.get("sha256"):
        raise StudyRefusal("handout_superseded",
                           f"the file made now is not the one hand-out {n} of {dtxsid} names",
                           409, {"id": dtxsid, "handout": n})
    return made, _file_name(dtxsid, record), kind["media"]


# ---------------------------------------------------------------------------
# Bring back: compare a returned report body with the one handed out
# ---------------------------------------------------------------------------

def _unreadable(why: str, **details) -> StudyRefusal:
    return StudyRefusal("returned_unreadable", why, 422, {"why": why, **details})


def _body_of_project(project: bytes) -> str:
    """report.tex of a LaTeX project archive, as text."""
    try:
        with zipfile.ZipFile(io.BytesIO(project)) as zf:
            found = sorted((i for i in zf.infolist()
                            if not i.is_dir() and i.filename.rsplit("/", 1)[-1] == "report.tex"),
                           key=lambda i: (i.filename.count("/"), i.filename))
            if not found:
                raise _unreadable("the archive holds no report.tex.")
            if found[0].file_size > MAX_BODY_BYTES:
                raise _unreadable("its report.tex is larger than a report body can be.")
            raw = zf.read(found[0])
    except zipfile.BadZipFile:
        raise _unreadable("it is not a .zip archive that can be opened.") from None
    return _text(raw)


def _text(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise _unreadable("it is not text (UTF-8).") from None


def _returned_body(name: str, raw: bytes) -> str:
    lower = (name or "").lower()
    if lower.endswith((".docx", ".doc", ".docm", ".dotx")):
        raise StudyRefusal("returned_word_not_read", f"{name[:80]!r} is a Word document", 422,
                           {"name": name[:80]})
    if not raw:
        raise _unreadable("the file is empty.")
    if len(raw) > MAX_RETURNED_BYTES:
        raise _unreadable("the file is larger than a report's source can be.")
    if raw[:4] == b"PK\x03\x04":
        return _body_of_project(raw)
    if len(raw) > MAX_BODY_BYTES:
        raise _unreadable("the file is larger than a report body can be.")
    return _text(raw)


_HEADING_RE = re.compile(r"\\(?:sub)*section\*?\{")
_TABLE_RE = re.compile(r"\\begin\{niehstable\}\{[^{}]*\}\{")
_BOLD_RE = re.compile(r"\\textbf\{((?:Table|Figure) [A-Z]?-?\d+\.)")
_PLAIN = (("\\&", "&"), ("\\%", "%"), ("\\_", "_"), ("\\#", "#"), ("\\$", "$"), ("~", " "))


def _braced(text: str, start: int) -> str:
    """The text from ``start`` to the brace that closes the one before it."""
    depth, out = 1, []
    for ch in text[start:]:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                break
        out.append(ch)
    return "".join(out)


def _plain(latex: str) -> str:
    """A heading as a person reads it: the commands' braces and the escapes
    taken off."""
    text = re.sub(r"\\[A-Za-z]+\*?\{", "", latex).replace("{", "").replace("}", "")
    for a, b in _PLAIN:
        text = text.replace(a, b)
    return " ".join(text.split())


def _title_of(own_text: str) -> str | None:
    """What a part of the report is called, read from its own text: its
    heading, else its table's or figure's caption (shortened)."""
    m = _HEADING_RE.search(own_text) or _TABLE_RE.search(own_text)
    if m:
        title = _plain(_braced(own_text, m.end()))
        return (title[:117] + "…") if len(title) > 118 else title or None
    m = _BOLD_RE.search(own_text)
    if m:
        title = _plain(_braced(own_text, m.start(1)))
        return (title[:117] + "…") if len(title) > 118 else title
    return None


def _outline(tex: str) -> dict[str, dict]:
    """Each marked part of a report body, in the order it is printed:
    ``{id: {order, title, within}}``. ``within``: the headings the part is
    under, outermost first (the marks of most parts are not nested, so the
    place of a part is read from the headings before it)."""
    from roundtrip import BEGIN_RE, parse_regions

    regions, _warnings = parse_regions(tex)
    ids = []
    for line in tex.split("\n"):
        b = BEGIN_RE.match(line)
        if b and b.group(2) in regions and b.group(2) not in ids:
            ids.append(b.group(2))
    out: dict[str, dict] = {}
    over: list[str] = []           # the headings open at this point, by depth
    for order, aid in enumerate(ids):
        own = regions[aid].own_text
        title = _title_of(own)
        heading = _HEADING_RE.search(own)
        if heading:
            depth = heading.group(0).count("sub")
            del over[depth:]
            out[aid] = {"order": order, "title": title, "within": list(over)}
            over.extend([""] * (depth - len(over)))
            over.append(title or "")
        else:
            out[aid] = {"order": order, "title": title, "within": list(over)}
    for entry in out.values():
        entry["within"] = [t for t in entry["within"] if t]
    return out


def _named(aid: str, outline: dict[str, dict]) -> dict:
    """A part in a person's words: its own title, or the heading it is under."""
    entry = outline.get(aid) or {}
    within = list(entry.get("within") or [])
    title = entry.get("title")
    if not title:
        title = f"A part of {within[-1]}" if within else "A part of the report without a heading"
    return {"id": aid, "title": title, "within": within}


_WORD_RE = re.compile(r"\s+|[^\s]+")


def _words(before: str, after: str) -> list[dict]:
    """One changed line, word by word: ``[{op: same|removed|added, text}]``."""
    a, b = _WORD_RE.findall(before), _WORD_RE.findall(after)
    parts: list[dict] = []

    def put(op: str, text: str) -> None:
        if not text:
            return
        if parts and parts[-1]["op"] == op:
            parts[-1]["text"] += text
        else:
            parts.append({"op": op, "text": text})

    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            put("same", "".join(a[i1:i2]))
        else:
            put("removed", "".join(a[i1:i2]))
            put("added", "".join(b[j1:j2]))
    return parts


def _lines(before: str, after: str) -> tuple[list[dict], dict]:
    """The lines of a part that differ: ``[{op: changed|removed|added, …}]``
    and the counts. The section marks are not text and are left out."""
    from roundtrip import BEGIN_RE, END_RE

    def text_lines(body: str) -> list[str]:
        return [ln for ln in body.split("\n")
                if ln.strip() and not BEGIN_RE.match(ln) and not END_RE.match(ln)]

    a, b = text_lines(before), text_lines(after)
    out: list[dict] = []
    counts = {"changed": 0, "removed": 0, "added": 0}
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        pairs = min(i2 - i1, j2 - j1) if tag == "replace" else 0
        for k in range(pairs):
            counts["changed"] += 1
            out.append({"op": "changed", "parts": _words(a[i1 + k], b[j1 + k])})
        for line in a[i1 + pairs:i2]:
            counts["removed"] += 1
            out.append({"op": "removed", "parts": [{"op": "removed", "text": line}]})
        for line in b[j1 + pairs:j2]:
            counts["added"] += 1
            out.append({"op": "added", "parts": [{"op": "added", "text": line}]})
    return out, counts


def _count_say(counts: dict) -> str:
    said = [f"{n} line{'' if n == 1 else 's'} {word}"
            for word, n in (("changed", counts["changed"]), ("added", counts["added"]),
                            ("removed", counts["removed"])) if n]
    return ", ".join(said) if said else "Only spacing or blank lines differ."


_STRUCTURAL = (
    ("region no longer anchored in edit: ", "missing",
     "{title}: its section marks are gone from the returned version, so its text cannot "
     "be told from its neighbors'."),
    ("new region in edit, unmapped: ", "new",
     "The returned version marks a part the report as handed out does not have ({id})."),
    ("child structure changed under: ", "rearranged",
     "{title}: the parts inside it were added, removed or put in another order. The "
     "report's structure is set in the application, not in the text."),
)
_MARKS = (
    ("mismatched end sentinel: ", "A section mark closes a part that is not open ({id})."),
    ("duplicate anchor id: ", "A section mark appears twice ({id})."),
    ("unclosed sentinel: ", "A section mark opens a part that is never closed ({id})."),
)


def _structure_items(result, outline: dict[str, dict]) -> list[dict]:
    """What the comparison could not attribute to a part's text, in words."""
    items = []
    for message in result.structural:
        for prefix, kind, say in _STRUCTURAL:
            if message.startswith(prefix):
                aid = message[len(prefix):]
                named = _named(aid, outline)
                items.append({"kind": kind, "id": aid,
                              "say": say.format(title=named["title"], id=aid)})
                break
        else:
            items.append({"kind": "other", "id": None, "say": message})
    return items


def _mark_items(edited_tex: str) -> list[dict]:
    from roundtrip import parse_regions

    items = []
    for message in parse_regions(edited_tex)[1]:
        for prefix, say in _MARKS:
            if message.startswith(prefix):
                aid = message[len(prefix):].split(" ", 1)[-1]
                items.append({"kind": "mark", "id": aid, "say": say.format(id=aid)})
                break
        else:
            items.append({"kind": "mark", "id": None, "say": message})
    return items


def compare_returned(dtxsid: str, name: str, raw: bytes, handout: int | None = None) -> dict:
    """What changed in a returned report body against the report as handed
    out, part by part (roundtrip.reconcile). Read-only: nothing is written
    into the session, no section and no approval is touched."""
    from roundtrip import parse_regions, reconcile

    _session(dtxsid)
    edited = _returned_body(name, raw)
    records = [r for r in _records(dtxsid)
               if r["kind"] == LATEX and isinstance(r.get("report_tex"), str)]
    if handout is not None:
        record = _record(dtxsid, handout)
        if record not in records:
            raise StudyRefusal("handout_not_found",
                               f"hand-out {handout} of {dtxsid} keeps no report body", 404,
                               {"id": dtxsid, "handout": handout})
    elif records:
        record = records[-1]
    else:
        raise StudyRefusal("returned_nothing_handed_out",
                           f"{dtxsid} has no LaTeX hand-out", 409, {"id": dtxsid})
    baseline = record["report_tex"]

    outline = _outline(baseline)
    returned_ids = set(parse_regions(edited)[0])
    if not returned_ids & set(outline):
        raise StudyRefusal("returned_other_document",
                           f"{name[:80]!r} shares no section mark with hand-out "
                           f"{record['version']} of {dtxsid}", 422,
                           {"id": dtxsid, "handout": record["version"]})

    result = reconcile(baseline, edited)
    changes = []
    for aid, change in result.edits.items():
        lines, counts = _lines(change["baseline_body"], change["edited_body"])
        changes.append({**_named(aid, outline), "counts": counts, "say": _count_say(counts),
                        "lines": lines[:MAX_LINES], "more_lines": max(0, len(lines) - MAX_LINES),
                        "_order": (outline.get(aid) or {}).get("order", 0)})
    changes.sort(key=lambda c: c.pop("_order"))
    structure = _structure_items(result, outline) + _mark_items(edited)

    n = len(changes)
    if not n and not structure:
        say = "The returned version reads the same as the report as it was handed out."
    else:
        said = []
        if n:
            said.append(f"The text of {n} part{'' if n == 1 else 's'} of the report was "
                        "changed.")
        if structure:
            said.append(f"{len(structure)} thing{'' if len(structure) == 1 else 's'} in "
                        "the returned version could not be compared part by part.")
        say = " ".join(said)
    return {
        "id": dtxsid,
        "name": name[:200],
        "against": {"n": record["version"], "at": record.get("at"),
                    "report_mark": (record.get("content_fingerprint") or "")[:8]},
        "identical": edited == baseline,
        "parts_compared": len(returned_ids & set(outline)),
        "changes": changes,
        "structure": structure,
        "say": say,
        "kept_say": ("Nothing was changed by this comparison and it is not kept: bringing "
                     "a returned version into the report is not built."),
        "source_say": "The text is shown as LaTeX source, as it is in report.tex.",
    }


__all__ = ["handoff_view", "hand_out", "handout_file", "compare_returned", "overleaf_state",
           "HANDOFF_REFUSALS", "HISTORY_KEY"]
