"""
safeguards.guarded — the workflow's acts, guarded: the one entry point for a
front end (the web routes, the command line).

Each function has the name and signature of the core step it guards
(workflow.steps, pipeline.process_integrated, pipeline.pool_state,
pipeline.metadata_approval): it runs the act's checks (safeguards.acts: R6,
the phase, the person's method choice; safeguards.sections: ownership and
reasons), then calls the core step, passing the C2 write policy where the step
writes sections. A refusal is raised before anything is read or written; it
carries a code that safeguards.refusals explains.

The notebook calls the core steps directly: the same workflow, unguarded.
"""

from __future__ import annotations

from safeguards.acts import require
from safeguards.inputs import (
    require_valid_bmd_review, require_valid_design, require_valid_experiment_metadata,
)
from safeguards.refusals import Refused
from safeguards.sections import ownership_policy, owned, require_reason
from workflow import steps as _steps
from workflow.phases import Action


# --- files ------------------------------------------------------------------

def require_add_files(dtxsid: str, store=None) -> None:
    """Bringing files into a study (R6; ADD_FILES is legal in every phase of
    a study whose data is its own)."""
    require(dtxsid, Action.ADD_FILES, store)


def bring_in_step(dtxsid: str, batch_dir, store, *, answers: dict | None = None,
                  apply: bool = True) -> dict:
    """Bringing a batch of files into a study, each one checked first."""
    require(dtxsid, Action.ADD_FILES, store)
    return _steps.bring_in_step(dtxsid, batch_dir, store, answers=answers, apply=apply)


def require_reset(dtxsid: str, store=None) -> None:
    """Clearing a study's files and all derived from them."""
    require(dtxsid, Action.RESET, store)


def reset_files_step(dtxsid: str, store) -> dict:
    """Taking every data file out of a study, and all that was made from them."""
    require(dtxsid, Action.RESET, store)
    return _steps.reset_files_step(dtxsid, store)


def would_reset(dtxsid: str, store) -> dict:
    """What starting the files over would take — shown before the act, and
    guarded like it: a dry run of something that would be refused must be
    refused in the same words, or it reads as an offer."""
    require(dtxsid, Action.RESET, store)
    return _steps.would_reset(dtxsid, store)


def remove_pool_file(dtxsid: str, filename: str) -> dict:
    from pipeline.pool_state import remove_pool_file as _remove
    require(dtxsid, Action.REMOVE_FILE)
    return _remove(dtxsid, filename)


def would_remove(dtxsid: str, filename: str) -> dict:
    """What removing this file would take with it — shown before the act.

    Guarded like the act itself: a dry run of something that would be refused
    must be refused in the same words, or it reads as an offer.
    """
    from pipeline.pool_state import would_remove as _would
    require(dtxsid, Action.REMOVE_FILE)
    return _would(dtxsid, filename)


def validate_step(dtxsid: str, store) -> dict:
    require(dtxsid, Action.VALIDATE, store)
    return _steps.validate_step(dtxsid, store)


def resolve_step(dtxsid: str, issue_index, chosen_file_id: str, store) -> dict:
    require(dtxsid, Action.RESOLVE, store)
    return _steps.resolve_step(dtxsid, issue_index, chosen_file_id, store)


def confirm_metadata_step(dtxsid: str, confirmed: dict, store) -> dict:
    require(dtxsid, Action.CONFIRM_CLASSIFICATION, store)
    return _steps.confirm_metadata_step(dtxsid, confirmed, store)


def guess_classifications_step(dtxsid: str, store) -> dict:
    """Asking a language model what each file is. Gated like saying it: the
    guess is only of use to someone who may then confirm or correct."""
    require(dtxsid, Action.CONFIRM_CLASSIFICATION, store)
    return _steps.guess_classifications_step(dtxsid, store)


def require_classify(dtxsid: str, store=None) -> None:
    """Saying what a file is — including taking a statement back, which
    changes what the study is built from just as much as making one."""
    require(dtxsid, Action.CONFIRM_CLASSIFICATION, store)


def state_bmd_analyses(dtxsid: str, filename: str, study_number: str | None, store) -> dict:
    """A person's statement of which study's analyses a project of benchmark
    dose analyses holds for this study (pipeline.bmd_analyses.state; None
    withdraws it). Gated like saying what a file is. The choice takes effect
    at the next file check, which records it; the dataset is then out of date."""
    from pipeline import bmd_analyses
    from pipeline.pool_fingerprints import recorded_fingerprints
    from safeguards.refusals import StudyRefusal

    require(dtxsid, Action.CONFIRM_CLASSIFICATION, store)
    fps = {str(i): fp for i, fp in enumerate(recorded_fingerprints(dtxsid))}
    try:
        return bmd_analyses.state(store.session_dir(dtxsid), filename, study_number, fps)
    except ValueError as bad:
        raise StudyRefusal("bmd_analyses_choice_invalid", str(bad), 422,
                           {"id": dtxsid, "file": filename, "why": str(bad)}) from None


# --- the dataset --------------------------------------------------------------

def integrate_step(dtxsid: str, identity: dict | None, store) -> dict:
    require(dtxsid, Action.INTEGRATE, store)
    return _steps.integrate_step(dtxsid, identity, store)


def approve_experiment_metadata(dtxsid: str, metadata_by_name: dict, *, merge: bool = False):
    """Stating the experiment details onto the dataset (STATE_DATASET_FACTS):
    experiments the dataset has, values from the vocabularies."""
    from pipeline.metadata_approval import approve_experiment_metadata as _approve
    require(dtxsid, Action.STATE_DATASET_FACTS)
    require_valid_experiment_metadata(dtxsid, metadata_by_name)
    return _approve(dtxsid, metadata_by_name, merge=merge)


def record_study_design(dtxsid: str, fields: dict, store) -> int:
    """Stating the study design onto the dataset: its fields, from the
    vocabularies."""
    require(dtxsid, Action.STATE_DATASET_FACTS, store)
    require_valid_design(dtxsid, fields)
    return _steps.record_study_design(dtxsid, fields, store)


def state_study_facts(dtxsid: str, fields: dict, details: dict, store) -> dict:
    """A person's statement of the study facts, filled in: usable values, no
    fact the study's own files record otherwise, details that are sentences.
    A study's own act (R6: a companion and a report over several studies
    state none).  Legal in every phase — what it makes out of date is derived
    afterwards, never refused beforehand."""
    from pipeline import study_details
    from safeguards.acts import require_data_session
    from safeguards.inputs import _invalid, require_valid_design

    require_data_session(dtxsid, store)
    stated = {k: v for k, v in (fields or {}).items()
              if v is not None and not (isinstance(v, str) and not v.strip())}
    require_valid_design(dtxsid, stated)
    errors = study_details.errors({k: v for k, v in (details or {}).items()
                                   if v is not None and not (isinstance(v, str) and not v.strip())})
    if errors:
        raise _invalid(dtxsid, "the details of the Materials and Methods", errors)
    return _steps.state_study_facts_step(dtxsid, stated, details or {}, store)


def choose_method(dtxsid: str, name: str, store=None) -> dict:
    """A person's choice of the study's analysis method (C1 D1): a named
    profile fixes the study on it; ``newest`` makes it follow the newest of
    its series. A study's own act (R6): a companion and a report over several
    studies have no method of their own. Legal in every phase — what it makes
    out of date is derived afterwards, never refused beforehand."""
    from pipeline import method_profile as mp
    from safeguards.acts import require_data_session
    require_data_session(dtxsid, store)
    return mp.pin_profile(dtxsid, name, by="user")


def pin_definition(dtxsid: str, mode: str, store=None) -> dict:
    """A person's choice of how the study follows its report definition:
    ``fixed`` keeps the definition as it is now, ``track`` follows the files.
    Not done on a published book's companion."""
    from document_model import definition_pin as dp
    import common.paths
    from rendering.published_clone import CLONE_FILE
    from safeguards.refusals import StudyRefusal
    if (common.paths.SESSIONS_DIR / dtxsid / CLONE_FILE).is_file():
        raise StudyRefusal("read_only_session",
                           f"{dtxsid} is a published book's companion ({CLONE_FILE}); "
                           "its definition is the book's", 409, {"id": dtxsid})
    return dp.pin_definition(dtxsid, mode, by="user")


def record_report_details(dtxsid: str, given: dict, store, *, parts: tuple[str, ...]) -> dict:
    """A person's statement of who wrote the report and how it is published
    (pipeline.report_details). Legal in every phase: it changes no data and
    nothing computed. Not done on a published book's companion, whose content
    is the book's."""
    import common.paths
    from pipeline import report_details
    from rendering.published_clone import CLONE_FILE
    from safeguards.refusals import StudyRefusal
    if (common.paths.SESSIONS_DIR / dtxsid / CLONE_FILE).is_file():
        raise StudyRefusal("read_only_session",
                           f"{dtxsid} is a published book's companion ({CLONE_FILE}); "
                           "its details are the book's", 409, {"id": dtxsid})
    return report_details.record(dtxsid, given, store, parts=parts)


def review_bmds(dtxsid: str, decisions: dict, store) -> dict:
    """A reviewer's decisions on the apical BMDs the last Process flagged
    (pipeline.bmd_review): each ``{key: {decision, reason}}``, "unreliable"
    (UREP) or "reliable", with the reviewer's reason.  Recorded only; the next
    Process applies them (the publish gate waits for it)."""
    from pipeline.bmd_review import FLAGS_FILE, record_reviews
    require(dtxsid, Action.PROCESS, store)
    flags = (store.read_json(dtxsid, FLAGS_FILE) or {}).get("flags") or []
    require_valid_bmd_review(dtxsid, decisions, flags)
    return record_reviews(store, dtxsid, decisions, flags)


def require_state_dataset_facts(dtxsid: str, store=None) -> None:
    """Stating a fact onto the dataset (the study design, the experiment
    details): it needs a usable dataset."""
    require(dtxsid, Action.STATE_DATASET_FACTS, store)


def state_report_definition(dtxsid: str, sections, store=None) -> dict:
    """A person's statement of which sections the report has
    (document_model.session_definition): the definition the report is written
    in from then on. Legal in every phase: it changes no data and nothing
    computed. Not done on a published book's companion (its definition is the
    book's), on a study of a report over several studies (the report states
    it), or while the report is fixed on its definition as it was (it is set
    to follow its definition first)."""
    import common.paths
    from document_model import definition_pin as dp
    from document_model import session_definition as sd
    from document_model.document_definition import report_of_member
    from rendering.published_clone import CLONE_FILE
    from safeguards.refusals import StudyRefusal

    if (common.paths.SESSIONS_DIR / dtxsid / CLONE_FILE).is_file():
        raise StudyRefusal("read_only_session",
                           f"{dtxsid} is a published book's companion ({CLONE_FILE}); "
                           "its definition is the book's", 409, {"id": dtxsid})
    report = report_of_member(dtxsid)
    if report and report != dtxsid:
        raise StudyRefusal("definition_is_the_reports",
                           f"{dtxsid} is a study of the report {report}, which states the "
                           "definition", 409, {"id": dtxsid, "parent": report})
    held = sd.from_workbook(dtxsid)
    if held:
        raise StudyRefusal("definition_from_workbook",
                           f"{dtxsid}'s definition is stated by {held['file']}", 409,
                           {"id": dtxsid, "file": held["file"],
                            "study": held.get("study") or dtxsid})
    pin = dp.read_pin(dtxsid)
    if pin and pin.get("mode") == dp.FIXED:
        raise StudyRefusal("definition_fixed",
                           f"{dtxsid} is fixed on its definition as it was", 409, {"id": dtxsid})
    try:
        statement = sd.record(dtxsid, sections)
    except sd.InvalidDefinition as bad:
        raise StudyRefusal("report_definition_invalid", str(bad), 422,
                           {"problems": " ".join(p[:1].upper() + p[1:] + "." for p in bad.problems),
                            "items": bad.problems}) from None
    # A report that follows its definition follows this one from now on.
    if pin and pin.get("mode") == dp.TRACK:
        dp.pin_definition(dtxsid, dp.TRACK, by=pin.get("pinned_by") or "user")
    return statement


def generate_animal_report_step(dtxsid: str, store) -> dict:
    require(dtxsid, Action.APPROVE, store)
    return _steps.generate_animal_report_step(dtxsid, store)


# --- Process --------------------------------------------------------------------

async def run_process(dtxsid: str, params: dict, store) -> dict:
    from pipeline.process_integrated import run_process as _run
    require(dtxsid, Action.PROCESS, store, method=True)
    return await _run(dtxsid, params, store)


async def run_document(dtxsid: str, params: dict, store) -> dict:
    from pipeline.process_integrated import run_document as _run
    require(dtxsid, Action.PROCESS, store, method=True)
    return await _run(dtxsid, params, store)


async def process_step(dtxsid: str, params: dict, store) -> dict:
    require(dtxsid, Action.PROCESS, store, method=True)
    return await _steps.process_step(dtxsid, params, store)


async def document_step(dtxsid: str, params: dict, store) -> dict:
    require(dtxsid, Action.PROCESS, store, method=True)
    return await _steps.document_step(dtxsid, params, store)


def materialize_result_sections(dtxsid: str, store) -> dict:
    require(dtxsid, Action.PROCESS, store)
    return _steps.materialize_result_sections(dtxsid, store, policy=ownership_policy)


def materialize_summary(dtxsid: str, store) -> dict:
    require(dtxsid, Action.PROCESS, store)
    return _steps.materialize_summary(dtxsid, store, policy=ownership_policy)


# --- sections -------------------------------------------------------------------

def write_section(dtxsid: str, key: str, content: dict, store, **kw) -> dict:
    """A write to a section under the C2 policy (a person's or a machine's)."""
    from workflow.section_writes import write_section as _write
    return _write(dtxsid, key, content, store, policy=ownership_policy, **kw)


def accept_section_step(dtxsid: str, section_key: str, store) -> dict:
    return _steps.accept_section_step(dtxsid, section_key, store)


def release_section_step(dtxsid: str, section_key: str, store, *, reason: str = "") -> dict:
    """Reopening an approved section needs a reason (C2 D3)."""
    from workflow import section_writes as sw
    if section_key and sw.validate_section_key(dtxsid, section_key):
        prior = sw.read_prior(dtxsid, section_key, store)
        if prior is not None and prior.get("approved"):
            require_reason(reason, section_key, "reopen")
    return _steps.release_section_step(dtxsid, section_key, store, reason=reason)


def restore_section_step(dtxsid: str, section_key: str, version, store, *,
                         reason: str = "") -> dict:
    """Restoring a past version needs a reason (C2 D3); it never replaces
    content a person owns without one."""
    from workflow import section_writes as sw
    key = sw.validate_section_key(dtxsid, section_key)
    current = sw.read_prior(dtxsid, key, store)
    if current is None or current.get("version") != version:
        require_reason(reason, key, "restore")
    return _steps.restore_section_step(dtxsid, key, version, store, reason=reason,
                                       policy=ownership_policy)


def discard_section_step(dtxsid: str, section_key: str, store, *, reason: str = "") -> dict:
    """An approved section is released before it is discarded; a discard needs
    a reason."""
    from workflow import section_writes as sw
    key = sw.validate_section_key(dtxsid, section_key)
    current = sw.read_prior(dtxsid, key, store)
    if current is None:
        raise sw.not_found(key, "discard")
    if sw.is_locked(current):
        raise owned(key, "discard")
    require_reason(reason, key, "discard")
    return _steps.discard_section_step(dtxsid, key, store, reason=reason)


# --- the knowledge bases (safeguards.knowledge) ------------------------------

def assign_knowledge_base(dtxsid: str, name: str | None) -> dict:
    """Name the knowledge base the report reads (None: the default again)."""
    from document_model.knowledge_base_assignment import assign
    from safeguards.knowledge import require_assignable
    require_assignable(dtxsid, name)
    return assign(dtxsid, name)


def set_default_knowledge_base(name: str) -> None:
    """Make ``name`` the knowledge base of every report that names none."""
    from knowledge_base.registry import set_default
    from safeguards.knowledge import require_serves_genomics
    require_serves_genomics(name)
    set_default(name)


def save_crawl_query(name: str, text: str) -> dict:
    """Save a crawl query's text (the old text archived); refused when it ties
    a test article to genes (safeguards.knowledge)."""
    from knowledge_base import crawl_queries
    from safeguards.knowledge import require_query_may_be_saved
    try:
        query = crawl_queries.parse(text)
    except crawl_queries.QueryError as e:
        raise Refused("crawl_query_invalid", str(e), 422, {"problem": str(e)}) from None
    require_query_may_be_saved(name, query)
    return crawl_queries.save(name, text)


def require_crawl_run(query_name: str, kb_name: str, resume: bool = False) -> None:
    """The checks of running a crawl, for a front end that runs it itself (the
    web route, in the background)."""
    from safeguards.knowledge import require_crawl_may_run
    require_crawl_may_run(query_name, kb_name, resume)


def run_crawl(query_name: str, kb_name: str, resume: bool = False) -> dict:
    """Run a crawl query into a named knowledge base (knowledge_base.run_crawl)."""
    from knowledge_base.run_crawl import run
    require_crawl_run(query_name, kb_name, resume)
    return run(query_name, kb_name, resume)
