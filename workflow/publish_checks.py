"""
workflow.publish_checks — what the publish gate checks, in words.

The gate is ``workflow.engine.WorkflowEngine.publish_readiness`` (derived, never
stored); ``safeguards.publish`` refuses to ship on it. This module only names
its checks, so a front end serves the list from here instead of keeping its own:
``CHECKS`` maps each check to what it asks, in the order the gate is cleared,
and ``COMPLETE`` says the list is everything publishing waits for. The reasons
each check gives are in ``REASONS`` (a blocker's ``reason``).
"""

from __future__ import annotations

#: Whether ``CHECKS`` is everything publishing needs. A report the gate lets
#: through may be called final; while this was False it could only be a draft.
COMPLETE = True

#: {check: what it asks}, in the order the checks are cleared (the order
#: ``safeguards.publish`` reports them in).
CHECKS: dict[str, str] = {
    "studies": ("Whether the report covers at least one study, and every study it "
                "covers exists and has been processed."),
    "method": ("Whether a person chose the analysis method of each study, and what was "
               "computed was computed under the method chosen and the study facts "
               "stated now."),
    "definition": "Whether the report's definition can be read.",
    "comparisons": ("Whether a table the application computed agrees with the laboratory's "
                    "own summary of it among the study's files."),
    "pending": ("Whether anything the report prints is still missing: the authors and "
                "contributors, the test article's name, a section that has no text, or a "
                "detail the text marks as not in the study's data."),
    "stale_llm_sections": ("Whether any section written by the language model is out of "
                           "date with the study's data."),
    "approvals": "Whether every section that is approved one by one is approved.",
    "bmd_review": ("Whether every apical benchmark dose far below the study's NOEL and LOEL "
                   "has a reviewer's decision, and Process has applied it."),
    "citations": ("Whether the report's citations were checked on the report as it stands, "
                  "and the check found no error."),
    "references": ("Whether a person has validated every reference the report lists (it is "
                   "the work its entry describes) and every sentence that cites it (the "
                   "source supports the sentence), and rejected none."),
    "coherence": ("Whether the report's sections were checked against each other on the "
                  "report as it stands, and every contradiction between two statements "
                  "that the check found has a person's answer."),
}

#: {check: the reasons its blockers carry}. A stale section's reason is the one
#: recorded with it (``data_changed``, ``studies_changed`` …), else ``stale``.
REASONS: dict[str, tuple[str, ...]] = {
    "studies": ("no_study", "study_missing", "study_not_processed"),
    "method": ("method_not_chosen", "method_unreadable", "method_changed_since_process",
               "facts_changed_since_process"),
    "definition": ("definition_unreadable",),
    "comparisons": ("comparison_differs",),
    "pending": ("pending",),
    "stale_llm_sections": (),
    "approvals": ("not_approved",),
    "bmd_review": ("bmd_review_pending", "bmd_review_not_applied"),
    "citations": ("citations_not_checked", "citations_out_of_date", "citations_failed"),
    "references": ("references_rejected", "references_not_validated"),
    "coherence": ("coherence_not_checked", "coherence_out_of_date",
                  "contradictions_unanswered"),
}


def check_of(blocker: dict) -> str:
    """The check a blocker of ``publish_readiness`` belongs to: by its reason,
    and for a section out of date (whose reason is the recorded cause) by
    elimination."""
    reason = blocker.get("reason")
    for check, reasons in REASONS.items():
        if reason in reasons:
            return check
    return "stale_llm_sections"
