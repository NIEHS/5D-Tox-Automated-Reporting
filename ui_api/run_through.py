"""
ui_api.run_through — the steps of a study taken one after another, in one act.

A study whose package is complete (its files, its workbook of study facts, a
method a person chose) needs no decision between bringing the files in and
reading the results.  This act takes each next step in turn, by the SAME
guarded steps the pages use:

  1. check the files (and ask a language model what each is, as the Files
     page does with its check);
  2. combine the files into one dataset and account for every animal;
  3. Process, the results sections and the Summary.

**It decides nothing.**  It goes on until a safeguard refuses, and that
refusal, in its own words and with its own place to clear it, is where the
run stops: problems the check found, a method no person chose, a study fact
neither recorded nor stated.

**It gives no person's word.**  Confirming what each file was read as is a
person's word (the Files page); combining does not wait for it, so the run
does not give it.  The plan says how many files are not confirmed.  What ran before the stop
stays done; running it again takes up from there.  A step already done is
not done again.

``plan`` says, from the study as it stands, which steps a run would take and
what is known now to stop it.  Nothing is stored: where a study stands is
derived (invariant 3), before the run and after every step of it.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Iterator

from ui_api.studies import StudyRefusal

logger = logging.getLogger(__name__)

# A file's classification that still waits for a person's word.
_WAITING = ("unconfirmed", "not_recognized", "needs_reconfirm")

AFTER_SAY = ("After the run a person reads what it made: the data review, the results "
             "sections, the benchmark doses the screen flags, the written sections, the "
             "citations. Nothing the run makes is approved by it.")


def _unconfirmed(dtxsid: str) -> int:
    """How many files still wait for a person's word on what they are."""
    from ui_api.files import files_view

    return sum(1 for row in files_view(dtxsid).get("files") or []
               if row["classification"]["status"] in _WAITING)


def _stands(dtxsid: str) -> dict:
    """Where the study stands now, derived: phase, processed, method chosen,
    and whether what Process ran under has changed since."""
    from pipeline.method_profile import chosen_by_person, read_pin
    from workflow.engine import WorkflowEngine, is_processed
    from workflow.store import DiskPoolStore

    store = DiskPoolStore()
    engine = WorkflowEngine(dtxsid, store)
    since = [b for b in engine.publish_readiness().get("blocking") or []
             if b.get("reason") in ("method_changed_since_process",
                                    "facts_changed_since_process")
             and (b.get("session") or dtxsid) == dtxsid]
    return {"phase": engine.state().phase.value,
            "processed": is_processed(store.session_dir(dtxsid)),
            "method_chosen": chosen_by_person(read_pin(dtxsid)),
            "changed_since_process": bool(since)}


def plan(dtxsid: str) -> dict:
    """What a run would do now: ``{id, steps: [{step, title, state, say}],
    act: {allowed, say}, after_say}``.  ``state``: ``done``, ``will_run``, or
    ``waits`` (known now to stop the run, with the page that clears it in
    ``fix``).  A step later than one that waits is ``after``: whether it can
    run is known when the run reaches it.  ``not_run``: a person's word the
    run does not give, and nothing waits for."""
    from ui_api.demo import pair_of
    from ui_api.sessions import data_session

    data_session(dtxsid)
    stands = _stands(dtxsid)
    phase = stands["phase"]
    steps: list[dict] = []

    def add(step, title, state, say, fix=None):
        steps.append({"step": step, "title": title, "state": state, "say": say, "fix": fix})

    if phase == "EMPTY":
        add("check", "Check the files", "waits",
            "The study has no files. They are brought in on the Study files page.", "M2")
    elif phase == "UPLOADED":
        add("check", "Check the files", "will_run",
            "Each file is read, and the files are held against each other and against "
            "the workbook of study facts.")
    elif phase == "VALIDATION_ERRORS":
        add("check", "Check the files", "waits",
            "The check found problems to fix in the files. They are listed on the Study "
            "files page; the check is run again there once they are fixed.", "M2")
    else:
        add("check", "Check the files", "done", "The files were checked.")

    if phase in ("EMPTY", "UPLOADED", "VALIDATION_ERRORS"):
        add("confirm", "Confirm what each file is", "not_run",
            "The run does not confirm what each file was read as: that is a person's "
            "word, given on the Study files page. Combining does not wait for it.", "M2")
    else:
        n = _unconfirmed(dtxsid)
        if n:
            add("confirm", "Confirm what each file is", "not_run",
                f"{n} file{'s are' if n != 1 else ' is'} not confirmed as the check read "
                f"{'them' if n != 1 else 'it'}. The run does not confirm: that is a "
                "person's word, given on the Study files page. Combining does not wait "
                "for it.", "M2")
        else:
            add("confirm", "Confirm what each file is", "done", "Every file is confirmed.")

    blocked = any(s["state"] == "waits" for s in steps)
    if phase in ("INTEGRATED", "APPROVED") and not blocked:
        add("combine", "Combine the files and account for every animal", "done",
            "The files are combined into one dataset.")
    else:
        add("combine", "Combine the files and account for every animal",
            "after" if blocked else "will_run",
            "The files are combined into one dataset, and every animal is accounted for.")

    if not stands["method_chosen"]:
        add("process", "Process", "waits",
            "No person has chosen the analysis method. It is never chosen by the "
            "application: it is chosen on the Method and layout page.", "M5")
    elif stands["processed"] and not stands["changed_since_process"] \
            and all(s["state"] in ("done", "not_run") for s in steps):
        add("process", "Process", "done",
            "The study is processed under the method and the facts as they stand.")
    else:
        add("process", "Process", "after" if blocked else "will_run",
            "The statistics, the benchmark doses and the genomic results are computed, "
            "and the results sections and the Summary are written. It is refused, and "
            "the run stops, if a study fact is neither recorded in the files nor stated.")

    to_run = [s for s in steps if s["state"] == "will_run"]
    finished = pair_of(dtxsid)
    if finished and finished["role"] == "finished":
        act = {"allowed": False,
               "say": "This is the finished report of a pair: steps are run on its live copy."}
    elif not to_run:
        waits = next((s for s in steps if s["state"] == "waits"), None)
        act = {"allowed": False,
               "say": waits["say"] if waits else "Every step is done: there is nothing to run."}
    else:
        act = {"allowed": True, "say": None}
    return {"id": dtxsid, "steps": steps, "act": act, "after_say": AFTER_SAY}


def start_run_through(dtxsid: str) -> Iterator[str]:
    """Take the study's steps one after another, told as it goes
    (ui_api.long_acts).  Refused before anything is run: on the finished side
    of a pair, for a report over several studies, when the plan has nothing
    to run, and while another long act runs on the study.  A refusal met on
    the way ends the run as that refusal; what ran before it stays done."""
    from safeguards import guarded
    from safeguards.acts import require
    from ui_api import long_acts
    from ui_api.demo import require_not_reference
    from ui_api.files_acts import _guess_with_the_check
    from ui_api.process_run import _compound_name, unit_say
    from ui_api.sessions import data_session
    from workflow.engine import WorkflowEngine
    from workflow.phases import Action
    from workflow.store import DiskPoolStore

    session = data_session(dtxsid)
    require_not_reference(dtxsid)
    planned = plan(dtxsid)
    if not planned["act"]["allowed"]:
        waits = next((s for s in planned["steps"] if s["state"] == "waits"), None)
        raise StudyRefusal("run_through_nothing_to_run", f"{dtxsid}: nothing to run", 409,
                           {"why": planned["act"]["say"], "fix_module": waits and waits["fix"]})
    store = DiskPoolStore()

    def phase() -> str:
        return WorkflowEngine(dtxsid, store).state().phase.value

    def work(report) -> dict:
        ran: list[str] = []

        if phase() == "UPLOADED":
            with long_acts.timed_step(report, "check", "Checking the study's files"):
                guarded.validate_step(dtxsid, store)
            _guess_with_the_check(dtxsid, store, report)
            ran.append("check")
        if phase() == "VALIDATION_ERRORS":
            raise StudyRefusal("run_through_files_have_problems",
                               f"{dtxsid}: the check found problems", 409, {})

        if phase() == "VALIDATED":
            require(dtxsid, Action.INTEGRATE, store)
            identity = store.read_json(dtxsid, "identity.json")
            with long_acts.timed_step(report, "integrate", "Combining the files into one dataset"):
                guarded.integrate_step(dtxsid, identity if isinstance(identity, dict) else None,
                                       store)
            ran.append("combine")
        if phase() == "INTEGRATED":
            with long_acts.timed_step(report, "accounting", "Accounting for every animal"):
                guarded.generate_animal_report_step(dtxsid, store)

        stands = _stands(dtxsid)
        summary: dict = {}
        if not stands["processed"] or stands["changed_since_process"] or ran:
            require(dtxsid, Action.PROCESS, store, method=True)
            params = {"compound_name": _compound_name(dtxsid, store)}

            def on_unit(unit: str, status: str, ms: float | None) -> None:
                report(f"unit:{unit}", status, unit_say(unit), ms)

            with long_acts.unit_events(dtxsid, on_unit):
                with long_acts.timed_step(report, "process", "The analysis"):
                    payload = asyncio.run(guarded.process_step(dtxsid, params, store))
            with long_acts.timed_step(report, "result_sections", "Writing the results sections"):
                written = guarded.materialize_result_sections(dtxsid, store)
            with long_acts.timed_step(report, "summary", "Writing the Summary"):
                guarded.materialize_summary(dtxsid, store)
            ran.append("process")
            summary = {"apical_sections": len(payload.get("sections") or []),
                       "genomics_sections": len(payload.get("genomics_sections") or []),
                       "result_sections": len(written.get("materialized") or [])}
        logger.info("%s: steps run through: %s", session.name, ", ".join(ran))
        return {"ran": ran, **summary, "after_say": AFTER_SAY}

    return long_acts.start(dtxsid, "the study's steps, one after another", work,
                           path=f"/api/v2/studies/{dtxsid}/run-through")
