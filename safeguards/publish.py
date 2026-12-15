"""
safeguards.publish — the publish gate: the report ships only when everything
publishing waits for is settled (workflow.publish_checks.CHECKS, the whole
list): the studies it covers exist and were processed; a person chose each
study's method and it is the one Process ran under; its definition can be
read; no computed table differs from the laboratory's own summary of it
(pipeline.pdf_compare); nothing it prints is pending; every section a data
change regenerated has been read and accepted again; every section approved
one by one is approved; every flagged apical BMD is reviewed; and its
citations, checked on the report as it stands, passed
(rendering.citations_validate); and every pair of statements the coherence
check found has a person's answer (narrative.coherence_check).

Readiness is derived state (workflow.engine.WorkflowEngine.publish_readiness);
refusing to ship on it is the safeguard. Every route that ships the report
(the preview download, the Overleaf bundle) and the command line apply it; the
command line's ``--draft`` is the one named override, logged. The notebook's
renders are ungated: a working view.

**The order of the refusal.** One refusal is given, with every blocker beside
it (``details["blocking"]``). It names the first kind that blocks, from the
data outward, because settling an earlier one redoes the later ones:

  1. the studies (``publish_studies_not_ready``): nothing else can be said of
     a report whose study is absent or was never processed;
  2. the method (``publish_method_not_settled``): choosing it, or processing
     under the one chosen, recomputes every number;
  3. the definition (``publish_definition_unreadable``): it decides what the
     report prints;
  4. a table that differs from the laboratory's summary (``comparison_differs``):
     an error of the data or of the computation;
  5. what is still pending (``publish_pending``);
  6. sections out of date (``publish_blocked``), then sections not approved
     (``publish_sections_not_approved``): reading comes after the content is whole;
  7. apical BMDs awaiting review (``bmd_review_required``);
  8. the citations (``citations_*``): checked on the report as it stands;
  9. the references (``references_*``): a person's validation of what that
     check lists;
 10. the check that the sections agree with each other (``coherence_*``),
     made on the text as it stands, and the statements it found to
     contradict each other that have no answer
     (``contradictions_unanswered``): answered by a person (ADR-0046), so last.
"""

from __future__ import annotations

import logging

from safeguards.refusals import Refused

logger = logging.getLogger(__name__)


_CITATIONS = {
    "citations_not_checked": "its citations have not been checked",
    "citations_out_of_date": "it changed after its citations were checked",
    "citations_failed": "the check of its citations found errors",
}

_REFERENCES = {
    "references_rejected": "a person rejected a reference or a sentence that cites one",
    "references_not_validated": "its references have not all been validated",
}

_COHERENCE = {
    "coherence_not_checked": "its sections have not been checked against each other",
    "coherence_out_of_date": "it changed after its sections were checked against each other",
    "contradictions_unanswered": "statements of it that contradict each other have no answer",
}

_STUDY_SAY = {
    "no_study": "the report covers no study",
    "study_missing": "{session} does not exist",
    "study_not_processed": "{session} has not been processed",
}
_METHOD_SAY = {
    "method_not_chosen": "no person has chosen the analysis method of {session}",
    "method_unreadable": "the analysis method chosen for {session} cannot be read",
    "method_changed_since_process": (
        "{session} was processed under {processed_with}, and {chosen} is chosen now"),
    "facts_changed_since_process": (
        "the study facts of {session} were changed after it was processed"),
}


def _listed(blockers: list[dict], words: dict, dtxsid: str) -> str:
    """The blockers of one kind, each in its words, for the refusal's text."""
    return "; ".join(words[b["reason"]].format(**{
        "processed_with": "another method", "chosen": "another", **b,
        "session": b.get("session") or dtxsid}) for b in blockers)


def _of_check(blocking: list[dict], check: str) -> list[dict]:
    from workflow.publish_checks import check_of
    return [b for b in blocking if check_of(b) == check]


def _first_new_refusal(dtxsid: str, blocking: list[dict]) -> Refused | None:
    """The refusal for the first of the kinds 1–3 that blocks (module docstring)."""
    for check, code, words, lead in (
            ("studies", "publish_studies_not_ready", _STUDY_SAY, "its studies are not ready"),
            ("method", "publish_method_not_settled", _METHOD_SAY,
             "the analysis method is not settled")):
        found = _of_check(blocking, check)
        if found:
            keys = _listed(found, words, dtxsid)
            return Refused(code, f"Report is not publishable: {lead} ({keys})",
                           status_code=409, details={"keys": keys, "blocking": blocking})
    found = _of_check(blocking, "definition")
    if found:
        keys = "; ".join(f"{b.get('session') or dtxsid}: {b.get('problem')}" for b in found)
        return Refused("publish_definition_unreadable",
                       f"Report is not publishable: its definition cannot be read ({keys})",
                       status_code=409, details={"keys": keys, "blocking": blocking})
    return None


def require_publishable(dtxsid: str, store=None, *, draft: bool = False) -> dict:
    """The study's publish readiness; refused when it is closed (one refusal,
    for the first kind that blocks: the order is the module docstring's),
    unless ``draft`` — the override, logged."""
    from safeguards.acts import reading_store
    from workflow.engine import WorkflowEngine

    # Read through a store that never creates a session folder: a guard only checks.
    readiness = WorkflowEngine(dtxsid, reading_store(store)).publish_readiness()
    if readiness.get("can_publish", True):
        return readiness
    blocking = readiness.get("blocking") or []
    keys = ", ".join(b.get("section_key", "?") for b in blocking)
    if draft:
        logger.warning("publish gate closed for %s (%s): rendering anyway, as a draft",
                       dtxsid, keys)
        return readiness
    refusal = _first_new_refusal(dtxsid, blocking)
    if refusal is not None:
        raise refusal
    differing = [b for b in blocking if str(b.get("section_key", "")).startswith("comparison:")]
    if differing:
        # A computed table that is not the laboratory's own summary of it: an
        # error of the data or of the computation, before anything else.
        cells = sum(b.get("count") or 0 for b in differing)
        raise Refused(
            "comparison_differs",
            f"Report is not publishable: a computed table differs from the laboratory's "
            f"summary among the study's files ({cells} cell(s))",
            status_code=409, details={"keys": ", ".join(b["section_key"] for b in differing),
                                      "blocking": blocking})
    pending = _of_check(blocking, "pending")
    if pending:
        what = "; ".join(b.get("what") or b["section_key"] for b in pending)
        raise Refused(
            "publish_pending",
            f"Report is not publishable: {len(pending)} thing(s) it prints are still "
            f"pending ({what})",
            status_code=409, details={"keys": what, "count": len(pending),
                                      "blocking": blocking})
    # The check that the sections agree is cleared after the citations and the
    # references (the order of the module docstring): it does not hide them.
    before_coherence = [b for b in blocking if b.get("section_key") != "coherence"]
    citations = [b for b in blocking if b.get("section_key") == "citations"]
    if citations and len(citations) == len(before_coherence):
        # Everything else is settled: the citation check is the last act.
        reason = citations[0].get("reason", "citations_not_checked")
        raise Refused(reason, f"Report is not publishable: {_CITATIONS[reason]}",
                      status_code=409, details={"keys": "citations", "blocking": blocking})
    references = _of_check(blocking, "references")
    if references and len(references) == len(before_coherence):
        # The check holds; what it does not judge is still a person's to say.
        first = references[0]
        raise Refused(first["reason"],
                      f"Report is not publishable: {_REFERENCES[first['reason']]}",
                      status_code=409, details={"keys": "references", "count": first["count"],
                                                "blocking": blocking})
    contradictions = _of_check(blocking, "coherence")
    if contradictions and len(contradictions) == len(blocking):
        # Everything else is settled: what the coherence check found still
        # waits for a person's answer.
        first = contradictions[0]
        raise Refused(first["reason"],
                      f"Report is not publishable: {_COHERENCE[first['reason']]}",
                      status_code=409, details={"keys": "coherence",
                                                "count": first.get("count", 0),
                                                "blocking": blocking})
    sections = _of_check(blocking, "stale_llm_sections")
    unapproved = _of_check(blocking, "approvals")
    if unapproved and not sections:
        keys = ", ".join(
            f"{b['section']} of {b['session']}" if b.get("session") else b["section"]
            for b in unapproved)
        raise Refused(
            "publish_sections_not_approved",
            f"Report is not publishable: sections approved one by one are not approved ({keys})",
            status_code=409, details={"keys": keys, "blocking": blocking})
    if not sections:
        bmds = ", ".join(b["section_key"].split(":", 1)[1]
                         for b in _of_check(blocking, "bmd_review"))
        raise Refused(
            "bmd_review_required",
            f"Report is not publishable: apical BMDs await review or a Process ({bmds})",
            status_code=409, details={"keys": bmds, "blocking": blocking})
    raise Refused(
        "publish_blocked",
        f"Report is not publishable: re-accept the sections a change of data or knowledge base "
        f"invalidated ({', '.join(b['section_key'] for b in sections)})",
        status_code=409,
        details={"keys": ", ".join(b["section_key"] for b in sections), "blocking": blocking})
