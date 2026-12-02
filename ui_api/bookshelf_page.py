"""
ui_api.bookshelf_page — the new interface's "Bookshelf" page (module D6): a
study's own page for its Bookshelf view.

The Bookshelf is kept as it is (web_routes.bookshelf_routes): ``/Bookshelf/<id>``
shows a report the way NCBI Bookshelf would, and renders the Word document and
the PDF beside it.  That view carries no word about whether the report it
shows may be handed on.  This read supplies what a person needs to read the
view knowingly, and renders nothing itself: the first render of a report takes
up to a minute, so the page asks the Bookshelf for the view after this read
has answered.

What the session's page shows, by what the session is:

  a study that is a report alone,   its book, with the notice: a DRAFT while
  a report over several studies     anything blocks publishing or the publish
                                    check is partial; what blocks, and where
                                    each block is cleared; how many of the
                                    sections that are approved are approved
  a study of a report               no book of its own: it is part of its
                                    report's book, and the page says so and
                                    names the report
  a published book's content        the book as published; read-only, so no
                                    draft notice: nothing here is a draft
  a session with no report yet      no book; the page says why and where the
                                    report comes from (Process)

Everything is derived from what is on disk, by the derivations the rest of
the interface uses, so the pages cannot disagree:

  * what the session is and the sessions beside it: ``ui_api.studies.study_row``
    (its ``bookshelf`` cell says whether the book is on the shelf);
  * what blocks publishing: ``ui_api.read_model.study_state``'s
    ``readiness.publish`` (``publish_readiness_state``), of the report and of
    each study it covers;
  * the sections and their approvals: ``ui_api.review.review``, the read of
    "Review the report", so the count here is the count of the rows there.

The Bookshelf's own download links include a comparison page that this
interface does not offer; it is not among the links served here.

Reads only.  Nothing here writes.
"""

from __future__ import annotations

import logging

from safeguards.refusals import StudyRefusal

logger = logging.getLogger(__name__)

#: What the page does not do, said on the page.
NOT_BUILT = (
    "Whether the Bookshelf has already prepared the view is not known before it is asked "
    "for, so the page cannot say in advance how long the view will take.",
    "The view and its downloads carry no mark of their own that they are a draft: the "
    "notice is on this page only. A file downloaded from here does not say so itself.",
)

_PREPARE_SAY = ("The Bookshelf prepares the view when it is first opened and again after "
                "anything in the report changes. That can take up to a minute; afterwards "
                "it opens at once.")

_DOWNLOADS = (
    ("docx", "Word document", "report.docx",
     "Prepared when it is asked for; the first time can take up to a minute."),
    ("pdf", "PDF", "report.pdf",
     "Made from the Word document when it is asked for; the first time can take a minute "
     "or more."),
)


def _session(dtxsid: str) -> None:
    """Refused when the id is malformed or there is no such study."""
    from common.dtxsid import validate_dtxsid
    from ui_api.studies import session_exists

    validate_dtxsid(dtxsid)
    if not session_exists(dtxsid):
        raise StudyRefusal("study_not_found", f"no session {dtxsid}", 404, {"id": dtxsid})


def _count(n: int, one: str, many: str | None = None) -> str:
    return f"1 {one}" if n == 1 else f"{n} {many or one + 's'}"


def _book_label(published: dict | None) -> str:
    return published["report"] if published and published.get("report") else "the published book"


def _downloads(book_id: str, status: str) -> list[dict]:
    """The Word document and the PDF of the view, labeled as the view is."""
    label = {"draft": "Draft", "final": "Final", "published": "As published"}[status]
    out = []
    for fmt, title, name, say in _DOWNLOADS:
        if status == "published":
            say = ("Made by the application from the published book's content; it is not "
                   "the publisher's own file. " + say)
        out.append({"format": fmt, "title": title, "label": label, "status": status,
                    "url": f"/Bookshelf/{book_id}/{name}",
                    "filename": f"{book_id}-{name}", "say": say})
    return out


def _related(row: dict) -> list[dict]:
    """The sessions beside this one that have a place on the Bookshelf: the
    published book's content of a generated report, and, on that content's
    page, the generated report."""
    rel, out = row["relations"], []
    book = _book_label(row.get("published"))
    if rel.get("companion"):
        cid = rel["companion"]
        out.append({"role": "companion", "id": cid,
                    "say": f"The content of {book} as it was published is kept beside this "
                           "report, to read the two against each other.",
                    "open_say": "Open the published content on the Bookshelf",
                    "url": f"/Bookshelf/{cid}",
                    # The interface's frame offers no page on a published
                    # book's content yet (the shell hides them all), so the
                    # content's own Bookshelf page is not offered from here:
                    # nothing is offered that would be refused.
                    "page_say": None})
    if rel.get("twin"):
        twin = rel["twin"]
        from ui_api.studies import has_generated_report, session_exists
        exists = session_exists(twin)
        shown = exists and has_generated_report(twin)
        if not exists:
            say = (f"The report generated for this book, {twin}, is not in the store.")
        elif shown:
            say = f"The report the application generated for this book is {twin}."
        else:
            say = (f"The report the application generates for this book is {twin}. It has "
                   "no Bookshelf view yet.")
        out.append({"role": "twin", "id": twin if exists else None, "say": say,
                    "open_say": "Open the generated report on the Bookshelf",
                    "url": f"/Bookshelf/{twin}" if shown else None,
                    "page_say": "Its Bookshelf page here"})
    return out


def _next_for_no_book(row: dict) -> list[dict]:
    """Where the report comes from, for a session that has none yet: Process,
    on the study itself or on each study of a report that is not processed."""
    from workflow.engine import _is_processed
    from ui_api.studies import session_folder

    kind = row["kind"]
    if kind == "report":
        out = []
        for m in row["relations"]["members"]:
            folder = session_folder(m["id"])
            if not folder.is_dir():
                out.append({"say": f"The {m['key']} study, {m['id']}, does not exist.",
                            "fix": "M1", "study": None})
            elif not _is_processed(folder):
                out.append({"say": f"Process the {m['key']} study, {m['id']}",
                            "fix": "P1", "study": m["id"]})
        return out
    return [{"say": "Go to Process", "fix": "P1", "study": row["id"]}]


def _blocks(state: dict, titles: dict[tuple[str, str], str],
            owners: dict[str, str]) -> list[dict]:
    """What blocks publishing, of the report and of each study it covers, each
    once: the read model's items, with the section's title and the study the
    block was found in, and the session whose page clears it."""
    report = state["id"]
    found: list[tuple[str, dict]] = [
        (item.get("study") or report, item) for item in state["readiness"]["publish"]["items"]]
    for member in state.get("members") or []:
        for item in (member.get("readiness") or {}).get("publish", {}).get("items", []):
            found.append((item.get("study") or member["id"], item))
    out, seen = [], set()
    for owner, item in found:
        mark = (owner, item["id"], item.get("section"), item.get("against"), item["say"])
        if mark in seen:
            continue
        seen.add(mark)
        section = item.get("section")
        where = owners.get(owner) if owner != report else None
        what = titles.get((owner, section)) if section else None
        out.append({"id": item["id"], "say": item["say"], "fix": item.get("fix"),
                    "study": owner, "where": where, "what": what})
    return out


def _approval(report: str) -> tuple[dict | None, dict, dict]:
    """How many of the sections that are approved one by one are approved, in
    the report and each study it covers; with the sections' titles and the
    groups' titles, for naming a block.  None for the count when the sections
    cannot be read: the page says so and the notice still stands."""
    from ui_api.review import review

    titles: dict[tuple[str, str], str] = {}
    owners: dict[str, str] = {}
    try:
        groups = review(report)["groups"]
    except StudyRefusal:
        raise
    except Exception as exc:  # noqa: BLE001 — said on the page; the notice still stands
        logger.warning("The sections of %s could not be read for its Bookshelf page: %s",
                       report, exc)
        return None, titles, owners
    of = approved = 0
    parts = []
    for g in groups:
        owners[g["owner"]] = g["title"]
        # the core's rule (workflow.section_catalog.approved_one_by_one): approvable
        # and saved as a section, since nothing without a file can be approved
        rows = [r for r in g["sections"] if r.get("approvable") and r.get("has_file", True)]
        for r in g["sections"]:
            titles[(g["owner"], r["key"])] = r["title"]
        done = sum(1 for r in rows if r.get("approved"))
        of, approved = of + len(rows), approved + done
        parts.append({"owner": g["owner"], "title": g["title"], "approved": done,
                      "of": len(rows)})
    if of == 0:
        say = "The report has no section that is approved one by one."
    elif approved == of:
        say = f"All {_count(of, 'section')} that are approved one by one are approved."
    else:
        say = (f"{approved} of the {_count(of, 'section')} that are approved one by one "
               f"{'is' if approved == 1 else 'are'} approved; {of - approved} "
               f"{'is' if of - approved == 1 else 'are'} not.")
    return ({"approved": approved, "of": of, "say": say,
             "parts": parts if len(parts) > 1 else []}, titles, owners)


def _notice(dtxsid: str) -> dict:
    """The draft notice of a generated report: derived, never stored.  A
    DRAFT while anything blocks publishing or the publish check does not yet
    cover everything publishing needs; only a full check that finds nothing
    makes it final."""
    from ui_api.read_model import study_state

    state = study_state(dtxsid)
    publish = state["readiness"]["publish"]
    approval, titles, owners = _approval(dtxsid)
    blocks = _blocks(state, titles, owners)
    complete = bool(publish.get("complete"))
    status = "final" if (not blocks and complete) else "draft"
    if blocks:
        title = "Draft: this report is not ready to be published"
        say = (f"{_count(len(blocks), 'thing')} "
               f"{'stops' if len(blocks) == 1 else 'stop'} publishing. The view below and "
               "its downloads show the report as it stands now, not a finished report.")
    elif not complete:
        title = "Draft: the check for publishing is not a full check yet"
        say = ("Nothing was found that stops publishing, but the check does not yet cover "
               "everything publishing needs, so the view below and its downloads are a "
               "draft. The report is to be read before it is handed on.")
    else:
        title = "Nothing stops this report being published"
        say = "The view below and its downloads show the report as it would be published."
    return {
        "status": status, "title": title, "say": say,
        "complete": complete,
        "checks": publish.get("checks", []),
        "not_checked_say": None if complete else (
            "Not checked yet: whether every section is approved, missing details "
            "(\"[… pending]\"), and the method and report definition."),
        "blocks": blocks,
        "approval": approval,
        "approval_unread_say": None if approval is not None else (
            "How many sections are approved could not be read. Review the report lists "
            "them."),
        "review": {"say": "Review the report", "fix": "D1", "study": dtxsid},
    }


def bookshelf_page(dtxsid: str) -> dict:
    """The Bookshelf page's read (the module docstring).  ``study_not_found``
    for a session that does not exist; a malformed id is ``invalid_study_id``.
    Renders nothing and writes nothing."""
    from ui_api.studies import study_row

    _session(dtxsid)
    row = study_row(dtxsid)
    kind, rel, shelf = row["kind"], row["relations"], row["bookshelf"]
    out: dict = {
        "id": dtxsid, "kind": kind, "published": row.get("published"),
        "shelf": dict(shelf), "shelf_url": "/Bookshelf",
        "book": {"shown": False, "id": None, "url": None, "prepare_say": None},
        "status": None, "notice": None, "downloads": [],
        "related": _related(row), "report": None, "next": [],
        "not_built": [],
    }
    if kind == "member":
        parent = rel.get("parent")
        from ui_api.studies import has_generated_report
        on = bool(parent) and has_generated_report(parent)
        out["role"] = "part"
        out["say"] = (f"This study is part of the report {parent}. It has no book of its "
                      "own: the Bookshelf shows the report, and this study is a part of it.")
        out["report"] = {
            "id": parent, "on_shelf": on,
            "say": (f"The report {parent} is on the Bookshelf." if on else
                    f"The report {parent} is not on the Bookshelf yet: its studies have "
                    "not all been processed."),
            "page_say": f"The Bookshelf page of the report {parent}",
            "url": f"/Bookshelf/{parent}" if on else None,
            "open_say": "Open the report on the Bookshelf"}
        if not row["processed"]:
            out["next"] = [{"say": "Go to Process", "fix": "P1", "study": dtxsid}]
        return out
    if not shelf["on_shelf"]:
        out["role"] = "none"
        out["say"] = {
            "report": ("This report has no Bookshelf view yet: the studies it covers have "
                       "not all been processed. The view exists once each of them is."),
            "companion": ("This published content has no Bookshelf view: " + shelf["say"]),
        }.get(kind, ("There is no Bookshelf view yet: the study has not been processed, "
                     "so it has no report. The view exists once Process has run."))
        out["next"] = [] if kind == "companion" else _next_for_no_book(row)
        return out

    out["book"] = {"shown": True, "id": dtxsid, "url": shelf["url"],
                   "prepare_say": _PREPARE_SAY}
    out["not_built"] = list(NOT_BUILT[:1] if kind == "companion" else NOT_BUILT)
    if kind == "companion":
        book = _book_label(row.get("published"))
        out["role"] = "published"
        out["status"] = "published"
        out["say"] = (f"This is the content of {book} as it was published, shown the way "
                      "the Bookshelf shows it. It is the published book, not a draft, and "
                      "nothing here can change it.")
    else:
        out["role"] = "book"
        out["notice"] = _notice(dtxsid)
        out["status"] = out["notice"]["status"]
        out["say"] = ("This report covers several studies; the Bookshelf shows them as one "
                      "book." if kind == "report" else
                      "The report of this study, as the Bookshelf would show it.")
    out["downloads"] = _downloads(dtxsid, out["status"])
    return out


__all__ = ["bookshelf_page", "NOT_BUILT", "StudyRefusal"]
