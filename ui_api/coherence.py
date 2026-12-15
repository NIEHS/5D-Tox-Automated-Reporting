"""
ui_api.coherence — the check that a report's sections agree with each other:
the Review page's read and its acts (narrative.coherence_check).

  coherence          where the check stands, in words, and what it found:
                     each pair of statements with the section each is in, why
                     they disagree, and the answer a person gave.
  run_check          the act: a model reads the report as printed.  It takes
                     a minute or so.
  give_answer        a person says the two statements stand as written, and why.
  take_back_answer

The check is of the report: a study of a report over several studies is
pointed at its report; a published book's content is not checked.
"""

from __future__ import annotations

import logging

from ui_api.sessions import existing_session
from ui_api.studies import StudyRefusal
from ui_api.writing import _kind

logger = logging.getLogger(__name__)

WHAT_SAY = ("A report is written by several hands, and a person's change stands over a "
            "model's text, so two sections can come to state one finding differently. A "
            "language model reads the report as printed and lists the pairs of statements "
            "that cannot both be true as written. Only statements found word for word in "
            "the report are listed. Each finding is settled by a person: the text is "
            "changed and the check run again, or the answer says why the two stand.")

_STATE_SAY = {
    "not_checked": ("The report's sections have not been checked against each other. "
                    "Publishing waits for the check."),
    "out_of_date": ("The report changed after its sections were checked against each "
                    "other. What that check found may no longer hold: check again. "
                    "Publishing waits for a check of the report as it stands."),
    "agrees": "The check found no two statements that contradict each other.",
}


def _require_a_report(dtxsid: str) -> None:
    """The check reads the report as it is presented: there must be one (the
    citation check's rule: every study of the report processed)."""
    from ui_api.studies import _bookshelf

    kind = _kind(dtxsid)
    shelf = _bookshelf(dtxsid, kind["kind"], kind.get("relations") or {})
    if not shelf["on_shelf"]:
        raise StudyRefusal("coherence_no_report_yet",
                           f"{dtxsid} has no report to read: {shelf['say']}", 409,
                           {"id": dtxsid, "why": shelf["say"]})


def _act(dtxsid: str) -> dict:
    from ui_api.demo import require_not_reference
    from ui_api.refusals import explain

    try:
        require_not_reference(dtxsid)
        _require_a_report(dtxsid)
    except Exception as exc:  # noqa: BLE001 — shown as the reason, in plain words
        return {"allowed": False, "say": explain(exc)["error"]["say"]}
    return {"allowed": True, "say": None}


def coherence(dtxsid: str) -> dict:
    """Where the check stands and what it found."""
    from narrative import coherence_check as cc

    existing_session(dtxsid)
    kind = _kind(dtxsid)
    out = {"id": dtxsid, "kind": kind["kind"], "what_say": WHAT_SAY, "findings": [],
           "act": {"allowed": False, "say": None}}
    if kind["kind"] == "member":
        parent = kind["relations"]["parent"]
        return {**out, "state": "of_report", "report": {"id": parent},
                "say": ("The sections are checked against each other for the report as a "
                        "whole, on the report's page.")}
    if kind["kind"] == "companion":
        return {**out, "state": "not_asked",
                "say": "This is a published book's content, published as it is: it is not "
                       "checked here."}
    record = cc.read_record(dtxsid)
    given = cc.answers(dtxsid)
    stand = cc.status(dtxsid, record, given)
    found = cc.findings(record, given) if stand["state"] == cc.DISAGREES else []
    if stand["state"] == cc.DISAGREES:
        n, open_ = stand["findings"], stand["unanswered"]
        say = (f"The check found {n} pair{'s' if n != 1 else ''} of statements that "
               f"contradict each other; {open_} {'have' if open_ != 1 else 'has'} no answer."
               + (" Publishing waits for each." if open_ else " Each is answered."))
    else:
        say = _STATE_SAY[stand["state"]]
    return {**out, "state": stand["state"], "say": say, "findings": found,
            "checked_at": stand.get("checked_at"), "checked_by": stand.get("checked_by"),
            "model": stand.get("model"),
            "sections_read": (record or {}).get("sections") if record else None,
            "dropped": (record or {}).get("dropped") if record else None,
            "act": _act(dtxsid)}


def _the_reports(dtxsid: str) -> None:
    from ui_api.demo import require_not_reference

    existing_session(dtxsid)
    require_not_reference(dtxsid)
    kind = _kind(dtxsid)
    if kind["kind"] == "companion":
        raise StudyRefusal("read_only_session", f"{dtxsid} is a published book's content",
                           409, {"id": dtxsid})
    if kind["kind"] == "member":
        parent = kind["relations"]["parent"]
        raise StudyRefusal("coherence_is_the_reports",
                           f"{dtxsid} is a study of the report {parent}", 409,
                           {"id": dtxsid, "parent": parent})


def run_check(dtxsid: str) -> dict:
    """Have a model read the report as printed and record what it finds."""
    from common.actor import current_name
    from narrative import coherence_check as cc
    from narrative.model_policy import ModelNotAllowed

    _the_reports(dtxsid)
    _require_a_report(dtxsid)
    try:
        record = cc.check(dtxsid, checked_by=current_name() or "person")
    except cc.CheckUnavailable as unavailable:
        if isinstance(unavailable.__cause__, ModelNotAllowed):
            raise StudyRefusal("model_not_allowed", str(unavailable), 403,
                               {"id": dtxsid}) from unavailable
        raise StudyRefusal("coherence_unavailable", f"{dtxsid}: {unavailable}", 502,
                           {"id": dtxsid}) from unavailable
    n = len(record["findings"])
    logger.info("%s: coherence check, %d sections, %d findings", dtxsid, record["sections"], n)
    return {"ok": True, "findings": n, "sections": record["sections"],
            "say": (f"{record['sections']} sections were read. "
                    + ("No two statements contradict each other." if not n else
                       f"{n} pair{'s' if n != 1 else ''} of statements contradict each other."))}


def give_answer(dtxsid: str, finding: str, note: str | None) -> dict:
    from narrative import coherence_check as cc

    _the_reports(dtxsid)
    try:
        cc.answer(dtxsid, finding, note, by="person")
    except cc.AnswerError as error:
        raise StudyRefusal(error.code, f"{dtxsid}: {error}", 422, {"id": dtxsid}) from error
    return {"ok": True, "say": "Recorded: the two statements stand as written."}


def take_back_answer(dtxsid: str, finding: str) -> dict:
    from narrative import coherence_check as cc

    _the_reports(dtxsid)
    try:
        cc.take_back(dtxsid, finding)
    except cc.AnswerError as error:
        raise StudyRefusal(error.code, f"{dtxsid}: {error}", 404, {"id": dtxsid}) from error
    return {"ok": True, "say": "The answer is taken back."}
