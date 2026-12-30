"""
ui_api.refusals — refusals as the new interface shows them.

Every refusal is explained by safeguards.refusals (``explain``: code, say,
details …). This module adds two things the interface needs:

* the codes of its own study acts (module M1: creating a study, recording its
  identity, deleting it), registered into the shared catalog at import, so
  ``explain`` takes them at their word like any other;
* ``fix`` in the interface's terms: the catalog names a place in the workflow
  (safeguards.refusals.PLACES); the interface names the module that clears it
  (MODULES.md §3, M1 … D6). ``explain`` here returns the module.
"""

from __future__ import annotations

from safeguards import refusals as _shared
from safeguards.refusals import Refusal, register

# The study acts' refusals (M1). ``fix``: a place, None when the screen that
# refused is where it is cleared.
STUDY_REFUSALS: dict[str, Refusal] = {
    "invalid_casrn": Refusal(400, (
        "This CASRN's check digit doesn't match; a digit is probably mistyped."), None),
    "study_exists": Refusal(409, (
        "A study of this chemical already exists ({id}). Open it instead."), "study"),
    "covers_invalid": Refusal(422, (
        "A report over several studies covers two or more species, each once. This "
        "application knows: {known}."), None),
    "study_not_found": Refusal(404, (
        "There is no study {id}. It may have been deleted."), "study"),
    "study_id_has_suffix": Refusal(400, (
        "A study's id is the DTXSID alone. Ids with a suffix (…_rat, …_published) are "
        "made by the system."), None),
    "identity_changed": Refusal(409, (
        "The lookup now gives a different chemical than the one that was confirmed. It "
        "is to be looked up again."), None),
    "identity_exists": Refusal(409, (
        "This study already has its chemical's identity. Changing it is not done here."),
        None),
    "identity_incomplete": Refusal(400, (
        "The chemical's name is missing from what was confirmed. Its name comes from "
        "the lookup: look the chemical up again."), None),
    "identity_lookup_unreachable": Refusal(503, (
        "The chemical lookup service ({service}) could not be reached. Nothing was "
        "created. Try again in a minute."), None),
    "identity_not_found": Refusal(404, (
        "{service} has no chemical with the DTXSID {id}. A single mistyped digit gives "
        "another chemical or none. Check the id on the CompTox dashboard."), None),
    "identity_unconfirmed": Refusal(400, (
        "The chemical is confirmed before going on: the box that says it is the chemical "
        "of this study is ticked."), None),
    "run_in_flight": Refusal(409, (
        "A long step is under way on this study (since {time}): {what}. Wait for it "
        "to finish."), "process"),
    "confirm_mismatch": Refusal(400, (
        "The id that was typed doesn't match this study's id. Nothing was deleted."), None),
    "delete_choice_invalid": Refusal(400, (
        "Nothing was chosen to delete, or what was chosen is not a part of this "
        "report. Nothing was deleted."), None),
    "changed_since_preview": Refusal(409, (
        "The study changed after the list of what would be deleted was shown. Nothing was "
        "deleted; review the list again."), None),
    "format_changed": Refusal(409, (
        "The report format this id brings changed since it was last shown. It is shown "
        "again for review."),
        None),
    "list_failed": Refusal(500, (
        "The list of studies can't be read: the folder that holds them is missing or "
        "unreadable. Tell the maintainer."), None),
    "structure_unavailable": Refusal(404, (
        "PubChem did not return a structure picture."), None),
    # A finished report and its live copy, kept as a pair (ui_api.demo).
    "demo_reference": Refusal(409, (
        "This is the finished report of a pair, kept as it is for comparison. The "
        "act is done on its live copy ({counterpart})."), "study"),
    "demo_copy_refused": Refusal(409, (
        "The live copy was not reset: {why}."), "study"),
    # The written sections and their acts (ui_api.writing, ui_api.writing_acts).
    "writing_part_not_found": Refusal(404, (
        "This study has no written part called “{part}”."), None),
    "background_is_the_reports": Refusal(409, (
        "The Background belongs to the report ({parent}), not to one of its studies. "
        "It is written on the report's page."), None),
    "citations_are_the_reports": Refusal(409, (
        "The reference list is the report's ({parent}): a study of a report prints none of "
        "its own. The citations are checked on the report's page."), None),
    "citations_no_report_yet": Refusal(409, (
        "The citations can't be checked yet, because there is no report to read: the study "
        "(or one of the studies of the report) has not been processed. The check reads the "
        "report as it is presented, so it is made once the report can be shown."), None),
    "summary_is_a_studys": Refusal(409, (
        "A Summary is written for each study of a report, from that study's results. "
        "It is written on the study's page."), None),
    "summary_not_ready": Refusal(409, (
        "The Summary can't be worded now: {why}"), None),
    "person_name_missing": Refusal(422, ("A person has a name. Type the name, then add."), None),
    "person_exists": Refusal(409, ("That name is already on the list."), None),
    "person_unknown": Refusal(404, (
        "There is no such active person on the list. The list may have changed: open the "
        "page again."), None),
    "person_recorded": Refusal(409, (
        "A study's record names this person, so the name stays on the list. It can be set "
        "aside: it can then no longer be picked or assigned."), None),
    "step_unknown": Refusal(422, ("There is no such step."), None),
    "role_name_missing": Refusal(422, ("A role has a name. Type the name, then add."), None),
    "role_exists": Refusal(409, ("There is already a role of that name."), None),
    "role_unknown": Refusal(404, (
        "There is no such role. The list may have changed: open the page again."), None),
    "no_name_picked": Refusal(403, (
        "No name is picked at the top of the page. Roles are in force here: the reports "
        "are seen and changed under a name that holds a role."), None),
    "no_role_yet": Refusal(403, (
        "{name} holds no role yet, so nothing can be seen or changed under this name. "
        "An administrator gives the roles."), None),
    "first_role_is_administrator": Refusal(409, (
        "Nothing was changed: nobody holds a role yet, and the first role given is one that "
        "manages the people and the roles (Administrator). From then on a name with no role "
        "sees nothing, so somebody has to be able to give the roles."), None),
    "role_already_held": Refusal(409, ("A role is already held under this name."), None),
    "address_invalid": Refusal(422, ("That is not an email address. Nothing was saved."), None),
    "not_within_roles": Refusal(403, (
        "Nothing was changed: \u201c{step}\u201d is not within the roles of {name}. "
        "{holders} An administrator gives the roles, on the Admin page."), None),
    "administrators_only": Refusal(403, (
        "Nothing was changed: the people and the roles are managed by an administrator "
        "({admins})."), None),
    "references_wait_for_check": Refusal(409, (
        "A verdict can't be given now. {why}"), None),
    "verdict_unknown": Refusal(422, (
        "A verdict is either validated or rejected."), None),
    "verdict_needs_reason": Refusal(422, (
        "A rejection says what is wrong, so that whoever corrects it knows. "
        "State the reason, then reject."), None),
    "verdict_reference_unknown": Refusal(422, (
        "The report's reference list has no such source. The list may have changed: "
        "open the page again."), None),
    "verdict_sentence_unknown": Refusal(422, (
        "No sentence the report prints cites this source in those words. The text may "
        "have changed: open the page again."), None),
    # The check that the sections agree with each other (ui_api.coherence).
    "run_through_nothing_to_run": Refusal(409, (
        "No step can be run now. {why}"), None),
    "run_through_files_have_problems": Refusal(409, (
        "The run stopped after the check: the check found problems to fix in the files. "
        "Nothing after the check was run. The problems are listed on the Study files "
        "page; once they are fixed, the steps can be run again."), "files"),
    "coherence_is_the_reports": Refusal(409, (
        "This is a study of the report {parent}. The sections are checked against each "
        "other for the report as a whole, on the report's page."), "study"),
    "coherence_no_report_yet": Refusal(409, (
        "The sections can't be checked against each other yet, because there is no "
        "report to read: the study (or one of the studies of the report) has not been "
        "processed. The check reads the report as it is presented, so it is made once "
        "the report can be shown."), None),
    "coherence_unavailable": Refusal(502, (
        "The language model gave no answer that could be used. Nothing was changed; the "
        "check can be run again."), None),
    "coherence_answer_needs_reason": Refusal(422, (
        "The answer says why the two statements stand as written."), None),
    "coherence_finding_unknown": Refusal(422, (
        "The last check has no such finding. The check may have been run again: open the "
        "page again."), None),
    "coherence_answer_not_given": Refusal(404, (
        "There is no answer to take back. It may already have been taken back."), None),
    "verdict_not_asked": Refusal(422, (
        "This question is asked only of a source that does not name the test article."),
        None),
    "reading_not_possible": Refusal(409, ("{why}"), None),
    "reading_unavailable": Refusal(502, (
        "The language model gave no reading that could be used. Nothing was changed; "
        "the reading can be asked for again."), None),
    "verdict_not_given": Refusal(404, (
        "There is no verdict to take back. It may already have been taken back."), None),
    "citation_source_unknown": Refusal(422, (
        "This is not a source that can be placed by hand. Add the source first, then "
        "place it."), None),
    "citation_sentence_not_found": Refusal(422, (
        "That sentence is not in this section's text as it stands. Open the section "
        "again and choose the sentence from its current text."), None),
    "citation_placement_not_found": Refusal(404, (
        "This study has no such placed citation. It may already have been taken back."),
        None),
    "source_incomplete": Refusal(422, (
        "The source was not recorded: its entry lacks {missing}."), None),
    "summary_run_not_found": Refusal(404, (
        "This study has no such Summary run. It may belong to another study."), None),
    "model_not_allowed": Refusal(403, (
        "The language model this needs is not one this study's data may be sent to. "
        "Nothing was sent. Tell the maintainer: the model allowed for unpublished data "
        "is set in the model policy."), None),
    "writing_failed": Refusal(502, (
        "The language model returned no text. Nothing in the report was changed; "
        "try again."), None),
    # Following a results table back to its files (ui_api.dataset).
    "table_not_found": Refusal(404, (
        "This study's report has no results table {key}. The tables are written "
        "when the analysis is run."), "process"),
    # A row's statistic written out (ui_api.calculation).
    "table_row_not_found": Refusal(404, (
        "The table {key} has no row “{row}” for {sex}. The table may have been "
        "written again since the page was opened."), None),
}
register(STUDY_REFUSALS)

# The module that clears each place (MODULES.md §3).
PLACE_MODULE: dict[str, str] = {
    "study": "M1",
    "files": "M2",
    "dataset": "M3",
    "facts": "M4",
    "method_and_document": "M5",
    "data_review": "M6",
    "process": "P1",
    "sections": "D1",
    "publish": "D1",
    "handoff": "D4",
    # Two steps of the workflow have no page of their own yet (BOARD,
    # 2026-11-18): each is sent to the page that shows it.  A flagged benchmark
    # dose is listed on the Review page as what holds publishing; the knowledge
    # base is shown on the Process page.
    "bmd_review": "D1",
    "knowledge_base": "P1",
    # The citation check is made on the Citations tab of the Written sections
    # page (ADR-0038).
    "citations": "D2",
}


def module_of(fix: str | None) -> str | None:
    """The module that clears a place; None stays None."""
    return PLACE_MODULE.get(fix) if fix else None


def explain(exc: BaseException) -> dict:
    """The §4.2 envelope: safeguards.refusals.explain, ``fix`` as a module."""
    body = _shared.explain(exc)
    body["error"]["fix"] = module_of(body["error"]["fix"])
    return body


def say(code: str, **fields) -> str:
    """A code's plain words with its fields filled (a refusal shown before it
    is raised: a delete the screen will not offer, say)."""
    return _shared.REFUSALS[code].say.format_map(_shared._Fields(fields))
