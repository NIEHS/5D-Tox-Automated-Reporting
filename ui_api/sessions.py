"""
ui_api.sessions — the session a page is asked about, found or refused.

Every read and act of the interface starts by finding the session its address
names.  There are three ways to ask, and each page uses the one its rule is:

  * ``existing_folder`` — the folder is there.  For the pages that show a
    study from its first moment (its files, its facts, its method), when the
    folder may still hold nothing.
  * ``existing_session`` — the folder is there and holds something.  For the
    pages that read what a study has produced (the written text, the preview,
    the Bookshelf page).
  * ``data_session`` — a study with data of its own: a report over several
    studies is refused, with the studies its data is in.

None of them creates anything, and each validates the id first.  The refusal
is ``StudyRefusal`` (``study_not_found``, 404), which the routes turn into the
interface's error envelope.
"""

from __future__ import annotations

from pathlib import Path


def _not_found(dtxsid: str):
    from ui_api.studies import StudyRefusal
    return StudyRefusal("study_not_found", f"no session {dtxsid}", 404, {"id": dtxsid})


def existing_folder(dtxsid: str) -> Path:
    """The session's folder; refused when the id is malformed or there is no
    such folder.  A report over several studies and a published book's content
    are not refused here: a page shows each of them why it does not apply."""
    from common.dtxsid import validate_dtxsid
    from pipeline.session_store import session_path

    validate_dtxsid(dtxsid)
    session = session_path(dtxsid)
    if not session.is_dir():
        raise _not_found(dtxsid)
    return session


def existing_session(dtxsid: str) -> Path:
    """The session's folder; refused when the id is malformed or the session
    does not exist (an empty folder is no session: ``studies.session_exists``)."""
    from ui_api.studies import session_exists, session_folder

    if not session_exists(dtxsid):
        raise _not_found(dtxsid)
    return session_folder(dtxsid)


def data_session(dtxsid: str) -> Path:
    """The folder of a study with data of its own; refused as
    ``existing_folder`` refuses, and for a report over several studies (its
    data is its studies')."""
    from ui_api.studies import StudyRefusal, members

    session = existing_folder(dtxsid)
    listed = members(dtxsid)
    if listed:
        raise StudyRefusal(
            "report_has_no_data", f"{dtxsid} is a report over several studies "
            f"({', '.join(listed.values())}); its data is in those studies", 409,
            {"id": dtxsid, "members": list(listed.values())})
    return session
