"""
ui_api.studies — the studies on disk and where each one stands (module M1 of
the new interface; docs/ui-redesign/modules/m1/contract.md).

What the M1 endpoints serve is put together here:

  * ``stands``: the phase in plain words and the next step, with the module
    that does it; ``process_waits_on``: what Process still waits for;
  * ``study_row`` / ``list_studies`` / ``study_summary``: a study as the list
    and its own page show it, with its identity, its relations, its format
    and whether it can be deleted.

It is built on four modules, and re-exports them, so that callers reach all of
M1 as ``ui_api.studies``:

  * ``ui_api.session_relations`` — which session is which and how sessions
    relate (``session_kind``, ``members``, ``report_of``, …);
  * ``ui_api.report_format`` — the document definition a session renders
    from, in a person's words (``format_summary``, ``format_brings``);
  * ``ui_api.study_creation`` — what is shown before a study is created
    (``creation_check``, ``coverage_choices``, ``definition_choices``);
  * ``ui_api.chemical_lookup`` — the chemical a DTXSID names.

The guard that keeps files and data steps out of a companion and a report
(R6) is the safeguards' (safeguards.acts.require_data_session).

Everything is derived on every call and nothing is stored (CONTEXT.md
invariant 3). **Reading has no side effects**: no session folder is created,
no fingerprint scanned, nothing pinned (the read-only store of the read model).
The acts (create, fill the identity, delete) are in ui_api.study_steps.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

# A study act or read is refused with a catalog code (StudyRefusal; the M1
# codes are ui_api.refusals', registered on import). ``details`` is what the
# interface may show and what the plain words name (``{id}``, ``{parent}`` …).
from safeguards.refusals import StudyRefusal  # noqa: F401
import ui_api.refusals  # noqa: F401

logger = logging.getLogger(__name__)

# What this module is built on, re-exported: callers and tests reach all of
# it as ``ui_api.studies``.
from ui_api.session_relations import (  # noqa: F401,E402
    BOOKSHELF, STUDY_ID_RE, StoreIndex, _CHEMICAL_PREFIX_RE, _MONTHS, _book_meta,
    _published_of, _read_json, _root, chemical_dtxsid, clone_record, companion_of,
    has_generated_report, holds_report, member_key, members, month_words, published_date,
    published_record, report_of, require_study_id, session_exists, session_folder,
    session_kind,
)
from ui_api.report_format import (  # noqa: F401,E402
    format_brings, format_hash, format_summary, member_format_say,
)
from ui_api.study_creation import (  # noqa: F401,E402
    coverage_choices, creation_check, creation_facts, definition_choices,
)
from ui_api.chemical_lookup import (  # noqa: F401,E402
    cached_lookup, chemical_structure, lookup_chemical,
)


# ---------------------------------------------------------------------------
# Where it stands, and the next step
# ---------------------------------------------------------------------------

# The phase in plain words (MODULES.md §3 names the modules that move it on).
_PHASE_SAY = {
    "EMPTY": "No files yet",
    "UPLOADED": "Files brought in, not yet checked",
    "VALIDATION_ERRORS": "The files have problems to fix",
    "VALIDATED": "Files checked, not yet combined",
    "INTEGRATED": "Data combined",
    # The accounting of the animals is the act the core calls the data approval;
    # no person reviews anything in it, so the words do not say "reviewed"
    # (the maintainer, 2026-11-19).
    "APPROVED": "Animals accounted for",
}
_PHASE_NEXT = {
    "EMPTY": ("Bring in the study's files", "M2"),
    "UPLOADED": ("Check the files", "M2"),
    "VALIDATION_ERRORS": ("Fix the problems the check found", "M2"),
    "VALIDATED": ("Combine the files into one dataset", "M3"),
    # The data review informs and gates nothing (decision Q3): Process is next.
    "INTEGRATED": ("Process the data", "P1"),
    "APPROVED": ("Process the data", "P1"),
}
_REVIEW = ("Review the report's sections", "D1")
_PUBLISH = ("Publish the report", "D3")


def _next(pair: tuple[str, str] | None) -> dict | None:
    return {"say": pair[0], "fix": pair[1]} if pair else None


def stands(kind: str, phase: str | None, processed: bool, *,
           member_states: list[dict] | None = None, publish: dict | None = None,
           waits: tuple[str, str] | None = None) -> dict:
    """Where a session stands, in plain words, and the next step with the
    module that does it (the M1 contract §3): ``{phase, say, next}``.

    * a companion has no phase and no next step;
    * a report has no phase of its own (its studies have): it waits for its
      studies, then its sections are reviewed;
    * otherwise the derived phase, and the step that moves it on. Once the
      study is processed the sections are reviewed; "Publish" is the next step
      only when the publish readiness is served complete and ready (C6), never
      before.

    ``member_states`` are the report's studies (``{exists, processed}``);
    ``publish`` the read model's ``readiness.publish``; ``waits`` what Process
    would be refused for (a study fact not settled, the method not chosen),
    which is then the next step: a step that would be refused is never the
    one offered."""
    if kind == "companion":
        return {"phase": None, "say": "The published book's content (read-only)", "next": None}
    if kind == "report":
        ms = member_states or []
        n = len(ms)
        if any(not m.get("exists") or not m.get("processed") for m in ms):
            return {"phase": None, "say": f"A report over {n} studies; its studies are being prepared",
                    "next": _next(("Finish the member studies", "M1"))}
        return {"phase": None, "say": f"A report over {n} studies", "next": _next(_REVIEW)}
    say = _PHASE_SAY.get(phase or "", f"At the stage {phase}")
    if processed and phase in ("INTEGRATED", "APPROVED"):
        ready = bool(publish and publish.get("complete") and publish.get("ready"))
        return {"phase": phase, "say": say, "next": _next(_PUBLISH if ready else _REVIEW)}
    if waits and phase in ("INTEGRATED", "APPROVED"):
        return {"phase": phase, "say": say, "next": _next(waits)}
    return {"phase": phase, "say": say, "next": _next(_PHASE_NEXT.get(phase or ""))}


#: Whether a study's facts are complete, by what they are read from: the
#: dataset is large, and the study's state is read every few seconds.
_FACTS_MEMO: dict[tuple, bool] = {}


def _facts_complete(dtxsid: str, session: Path) -> bool | None:
    """Whether every study parameter is recorded or stated; None when that
    cannot be told (the facts page reports why). Memoized on the three files
    it is read from."""
    def stamp(name: str):
        try:
            st = (session / name).stat()
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None
    key = (str(session), stamp("integrated.json"), stamp("study_design.json"),
           stamp("_fingerprints.json"))
    if key in _FACTS_MEMO:
        return _FACTS_MEMO[key]
    try:
        from ui_api.facts import _resolve
        complete = bool(_resolve(dtxsid, session)[0].complete)
    except Exception as exc:  # noqa: BLE001 — the facts page reports it; the stage still reads
        logger.warning("%s: the study's facts could not be resolved: %s", dtxsid, exc)
        return None
    if len(_FACTS_MEMO) > 256:
        _FACTS_MEMO.clear()
    _FACTS_MEMO[key] = complete
    return complete


def process_waits_on(dtxsid: str, session, kind: str, phase: str | None,
                     processed: bool) -> tuple[str, str] | None:
    """What Process would be refused for on a study whose data is combined and
    that is not yet processed, as (words, module): a study fact not settled
    (ADR-0035), then the method no person chose (C1 D1). None when Process
    waits on neither, or the question does not arise. Reads only."""
    if kind in ("report", "companion") or processed or phase not in ("INTEGRATED", "APPROVED"):
        return None
    if _facts_complete(dtxsid, Path(session)) is False:
        return ("State the study facts the files do not record", "M4")
    try:
        from pipeline import method_profile as mp
        if not mp.chosen_by_person(mp.read_pin(dtxsid)):
            return ("Choose the analysis method", "M5")
    except ValueError as exc:      # a damaged pin file is reported by the read model
        logger.warning("%s: the method pin could not be read: %s", dtxsid, exc)
    return None


# ---------------------------------------------------------------------------
# One session as a row of the list
# ---------------------------------------------------------------------------

def identity_of(session: Path) -> dict:
    """The chemical as the session records it (identity.json): name, CASRN,
    short name, and how it was set (``source``). A value not on file is None;
    a session made before M1 has no recorded provenance (``unknown``); one
    created with its identity pending (the DTXSID alone) is ``pending``.
    ``source.casrn_from`` says who gave the CAS number: ``"lookup"``,
    ``"person"`` (typed, the lookup had none), or None (none on file, or not
    recorded)."""
    raw = _read_json(session / "identity.json")
    raw = raw if isinstance(raw, dict) else {}
    src = raw.get("identity_source") if isinstance(raw.get("identity_source"), dict) else {}
    return {"name": raw.get("name") or None, "casrn": raw.get("casrn") or None,
            "short_name": raw.get("abbreviation") or None,
            "source": {"kind": src.get("kind") or "unknown", "service": src.get("service"),
                       "confirmed_at": src.get("confirmed_at"),
                       # "person" when the person typed the CAS number (the
                       # lookup gave none); None when there is none, and for a
                       # session made before M1.
                       "casrn_from": src.get("casrn_from") if "casrn_from" in src else (
                           "lookup" if src.get("kind") == "lookup" and raw.get("casrn")
                           else None)}}


def _identity_notes(identity: dict, kind: str, chem: str | None) -> list[dict]:
    """The chemical's identity gaps, named (a pending identity is a visible gap,
    never a silent one): its name and CAS number, or its CAS number alone. A
    companion or a report is filled elsewhere, and a session whose id names
    no chemical has nothing to look up, so neither is noted here."""
    if kind in ("companion", "report") or not chem:
        return []
    if not identity["name"]:
        say = ("The chemical's name and CAS number are pending: look it up when the service "
               "can be reached." if identity["source"]["kind"] == "pending" else
               "The chemical's name and CAS number are not recorded: look the chemical up.")
        return [{"level": "warn", "code": "identity_pending", "say": say}]
    if not identity["casrn"]:
        return [{"level": "warn", "code": "casrn_pending",
                 "say": "The chemical's CAS number is pending: none is recorded for it."}]
    return []


def last_changed(session: Path) -> str | None:
    """The newest modification on disk: the session's top-level entries and
    everything under files/ and history/ (ISO 8601, UTC)."""
    newest = 0.0
    for p in session.iterdir():
        newest = max(newest, p.stat().st_mtime)
    for sub in ("files", "history"):
        for p in (session / sub).rglob("*"):
            newest = max(newest, p.stat().st_mtime)
    if not newest:
        return None
    return datetime.fromtimestamp(newest, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def running_since(dtxsid: str) -> str | None:
    """When the long act in flight on this study started, None when none is
    (ui_api.runs: this process's record, until C5 serves a run lock)."""
    from ui_api import runs
    return runs.running_since(dtxsid)


def _bookshelf(dtxsid: str, kind: str, relations: dict) -> dict:
    """Whether the session's report is on the Bookshelf, and if not, why."""
    if kind == "member":
        parent = relations.get("parent")
        return {"on_shelf": False, "url": f"/Bookshelf/{parent}", "say": f"Part of {parent}'s book"}
    on = has_generated_report(dtxsid)
    if kind == "companion":
        return {"on_shelf": on, "url": f"/Bookshelf/{dtxsid}" if on else None,
                "say": "The published content, on the Bookshelf" if on
                else "Not on the Bookshelf: its published study is missing"}
    if on:
        return {"on_shelf": True, "url": f"/Bookshelf/{dtxsid}", "say": "On the Bookshelf (draft)"}
    if kind == "report":
        say = "Not yet: its studies have not all been processed"
    elif kind == "study":
        say = "Not yet: the study has no report (it has not been processed)"
    else:
        say = "Not yet: the session has no report"
    return {"on_shelf": False, "url": None, "say": say}


def _refusal_say(code: str, **fields) -> str:
    from ui_api.refusals import say
    return say(code, **fields)


def delete_verdict(dtxsid: str) -> dict:
    """Whether the session may be deleted here, and if not, why: the
    safeguards' rule for removing a session's folder (a companion is the
    book's: safeguards.acts.require_deletable; a study of a report may go,
    since the delete takes it out of its report), and a study with a run in
    flight is busy. ``{allowed, code, say, details}``."""
    from safeguards.acts import require_deletable

    try:
        # A member is deleted by an act that takes it out of its report
        # (ui_api.study_steps.delete_study_step), so it may go.
        require_deletable(dtxsid, releasing=True)
    except StudyRefusal as e:
        return {"allowed": False, "code": e.code, "say": _refusal_say(e.code, **e.details),
                "details": dict(e.details)}
    from ui_api import runs
    run = runs.current(dtxsid)
    if run:
        since = run["started_at"]
        return {"allowed": False, "code": "run_in_flight",
                "say": _refusal_say("run_in_flight", time=since, what=run["what"]),
                "details": {"started_at": since, "what": run["what"]}}
    return {"allowed": True, "code": None, "say": None, "details": {}}


def _phase_and_publish(dtxsid: str, kind: str, relations: dict) -> tuple[dict, bool, str | None]:
    """(stands, processed, phase) from the derived workflow state, read through
    the read-only store."""
    from workflow.engine import WorkflowEngine, _is_processed
    from ui_api.read_model import ReadOnlyDiskPoolStore, publish_readiness_state

    store = ReadOnlyDiskPoolStore()
    session = store.session_dir(dtxsid)
    processed = _is_processed(session)
    engine = WorkflowEngine(dtxsid, store)
    phase = engine.state().phase.value
    member_states = None
    if kind == "report":
        member_states = [{"exists": (_root() / m["id"]).is_dir(),
                          "processed": _is_processed(_root() / m["id"])}
                         for m in relations.get("members", [])]
    publish = (publish_readiness_state(engine, citations=kind not in ("member", "companion"))
               if processed else None)
    return (stands(kind, phase, processed, member_states=member_states, publish=publish,
                   waits=process_waits_on(dtxsid, session, kind, phase, processed)),
            processed, phase)


def _note_for(exc: Exception) -> dict:
    from ui_api.refusals import explain
    err = explain(exc)["error"]
    return {"level": "error", "code": err["code"], "say": err["say"]}


def study_row(dtxsid: str, index: StoreIndex | None = None) -> dict:
    """One session as the list and its page show it (the M1 contract's
    StudyRow). A part that cannot be read (a damaged file) is left empty and
    named in ``notes``: one damaged session never hides the others."""
    index = index or StoreIndex()
    session = index.root / dtxsid
    notes: list[dict] = []
    try:
        kind_info = session_kind(dtxsid, index=index)
    except Exception as exc:  # noqa: BLE001 — named in notes, the row still lists
        notes.append(_note_for(exc))
        chem = chemical_dtxsid(dtxsid)
        kind_info = {"kind": "other", "chemical_dtxsid": chem,
                     "chemical_dtxsid_from": None if chem is None else
                     ("id" if chem == dtxsid else "id_prefix"),
                     "relations": {"parent": None, "members": [], "companion": None,
                                   "twin": None, "others": []}}
    kind, relations = kind_info["kind"], kind_info["relations"]

    def guarded(fn, empty):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 — named in notes, the row still lists
            notes.append(_note_for(exc))
            return empty

    identity = guarded(lambda: identity_of(session),
                       {"name": None, "casrn": None, "short_name": None,
                        "source": {"kind": "unknown", "service": None, "confirmed_at": None,
                                   "casrn_from": None}})
    stood, processed, _phase = guarded(
        lambda: _phase_and_publish(dtxsid, kind, relations),
        ({"phase": None, "say": "Where this session stands can't be read", "next": None},
         False, None))
    clone = guarded(lambda: clone_record(dtxsid), None) if kind == "companion" else None
    published = guarded(lambda: _published_of(dtxsid, kind, clone), None)
    fmt = guarded(lambda: format_summary(dtxsid, kind, relations, published), None)
    verdict = delete_verdict(dtxsid)
    notes.extend(_identity_notes(identity, kind, kind_info["chemical_dtxsid"]))
    if kind == "other":
        chem = kind_info["chemical_dtxsid"]
        notes.insert(0, {"level": "warn", "code": "not_a_chemical_id",
                         "say": "Made by a tool; its id is not a chemical's DTXSID." if chem
                         else "Made by a tool or a test; its id names no chemical."})
    return {
        "id": dtxsid,
        **kind_info,
        "identity": identity,
        "stands": stood,
        "processed": processed,
        "last_changed": guarded(lambda: last_changed(session), None),
        "format": fmt,
        "published": published,
        "bookshelf": guarded(lambda: _bookshelf(dtxsid, kind, relations),
                             {"on_shelf": False, "url": None, "say": "Can't be read"}),
        "actions": {"open": {"allowed": True},
                    "delete": {k: verdict[k] for k in ("allowed", "code", "say")}},
        "notes": notes,
    }


_KIND_ORDER = {"study": 0, "report": 0, "member": 1, "companion": 2, "other": 3}


def list_studies() -> dict:
    """Every session, grouped by the chemical it is about (the M1 contract
    §2.1): ``{chemicals: [{dtxsid, name, casrn, primary, can_create,
    sessions}], unassigned, orphaned, published, partitions, generated_at}``. Chemicals by their
    newest change, most recent first; within one, the primary session (the
    study, or the report), then its member studies.

    Two kinds of session are no study of the list and are served apart:
    ``orphaned`` (a session of a chemical that is neither its study, its
    report, nor a study of its report: left behind when its report was
    deleted, or made by a tool) and ``published`` (a published book's
    content). A chemical with nothing but these is not listed.

    ``partitions``: the sessions a person set apart (ui_api.demo: a finished
    report and its live copy, as "Demo"), ``[{name, sessions: [{id, role,
    session, members}]}]``. A session listed there, and its member studies,
    are not listed again under their chemical. Free of side effects."""
    from ui_api.demo import pair_of, partitions

    index = StoreIndex()
    rows = [study_row(i, index) for i in index.ids]
    by_id = {r["id"]: r for r in rows}
    set_apart: list[dict] = []
    taken: set[str] = set()
    for part in partitions(index.root):
        entries = []
        for sid in part["sessions"]:
            row = by_id.get(sid)
            member_rows = [by_id[m["id"]]
                           for m in (row or {}).get("relations", {}).get("members", [])
                           if m["id"] in by_id]
            pair = pair_of(sid, index.root) if row else None
            entries.append({"id": sid, "role": pair["role"] if pair else None,
                            "session": row, "members": member_rows})
            taken |= {sid, *(m["id"] for m in member_rows)}
        set_apart.append({"name": part["name"], "sessions": entries})
    rows = [r for r in rows if r["id"] not in taken]
    groups: dict[str, list[dict]] = {}
    unassigned: list[dict] = []
    # Set apart from the studies, so the list of studies holds studies only:
    # a published book's content (no study: the Bookshelf is where it is
    # read), and a session of a chemical that is neither its study, its
    # report, nor a study of its report (left behind when its report was
    # deleted, or made by a tool).
    published: list[dict] = []
    orphaned: list[dict] = []
    for row in rows:
        chem = row["chemical_dtxsid"]
        if row["kind"] == "companion":
            published.append(row)
        elif row["kind"] == "other" and chem:
            orphaned.append(row)
        else:
            (groups.setdefault(chem, []) if chem else unassigned).append(row)

    chemicals = []
    for chem, sessions in groups.items():
        sessions.sort(key=lambda r: (_KIND_ORDER.get(r["kind"], 9), r["id"]))
        primary = next((r for r in sessions if r["id"] == chem and r["kind"] in ("study", "report")),
                       None)
        named = primary if primary and primary["identity"]["name"] else \
            next((r for r in sessions if r["identity"]["name"]), None)
        chemicals.append({
            "dtxsid": chem,
            "name": (named or {}).get("identity", {}).get("name"),
            "casrn": (named or {}).get("identity", {}).get("casrn"),
            "primary": primary["id"] if primary else None,
            "can_create": chem not in index.ids,  # the store's ids, set apart or not
            "sessions": sessions,
        })
    newest = lambda rs: max((r["last_changed"] or "" for r in rs), default="")  # noqa: E731
    chemicals.sort(key=lambda c: newest(c["sessions"]), reverse=True)
    unassigned.sort(key=lambda r: r["last_changed"] or "", reverse=True)
    orphaned.sort(key=lambda r: r["id"])
    published.sort(key=lambda r: ((r["identity"]["name"] or "").lower(), r["id"]))
    return {"chemicals": chemicals, "unassigned": unassigned,
            "orphaned": orphaned, "published": published, "partitions": set_apart,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


# ---------------------------------------------------------------------------
# One session, in detail
# ---------------------------------------------------------------------------

_COUNT_WORDS = {2: "two", 3: "three", 4: "four", 5: "five"}


def _banner(row: dict, index: StoreIndex) -> dict | None:
    """What a session's page says first about what it is (None for a study)."""
    kind, rel, sid = row["kind"], row["relations"], row["id"]
    published = row.get("published")
    name = row["identity"]["name"]
    if kind == "companion":
        book = published["report"] if published else "the published book"
        links = [{"say": "Read it on the Bookshelf", "href": f"/Bookshelf/{sid}"}]
        if rel.get("twin"):
            links.append({"say": f"The generated study: {rel['twin']}",
                          "href": f"/app/studies/{rel['twin']}"})
        return {"level": "info", "links": links,
                "say": f"This is the published book's own content ({book}), built by a tool from "
                       "the published book. It can't be changed or deleted here."}
    if kind == "member":
        parent, key = member_key(sid, index) or (rel.get("parent"), "")
        about = ", ".join(x for x in (name, published["report"] if published else None) if x)
        siblings = [(k, m) for m, (p, k) in sorted(index.parent_of.items())
                    if p == parent and m != sid]
        also = ""
        if siblings:
            also = ", which also has " + " and ".join(f"a {k} study" for k, _ in siblings)
        links = [{"say": f"The report {parent}", "href": f"/app/studies/{parent}"}]
        links += [{"say": f"The {k} study {m}", "href": f"/app/studies/{m}"} for k, m in siblings]
        return {"level": "info", "links": links,
                "say": f"This is the {key or 'member'} study of the report {parent}"
                       + (f" ({about})" if about else "") + f"{also}. Its data is prepared here; "
                       "its report is the parent's."}
    if kind == "report":
        n = len(rel.get("members", []))
        return {"level": "info", "links": [],
                "say": f"A report over {_COUNT_WORDS.get(n, n)} studies. The data is prepared in "
                       "each study; this report gathers them."}
    if kind == "other":
        chem = row["chemical_dtxsid"]
        fmt = row.get("format") or {}
        if not chem:
            return {"level": "warning", "links": [],
                    "say": f"This session's id, {sid}, names no chemical: it was made by a tool or "
                           "a test."}
        suffix = sid[len(chem):].lstrip("_-").lower()
        from pipeline.deposit import SPECIES_TITLES
        if suffix in SPECIES_TITLES:
            # A report's studies are named <DTXSID>_<species>; no report lists
            # this one (else it would be a member), so its report is gone.
            say = (f"This session's id, {sid}, names a {suffix} study, as the studies of a "
                   "report over several studies are named, but no report lists it: the report "
                   "it belonged to may have been deleted.")
        else:
            say = (f"This session's id, {sid}, is not a chemical's DTXSID alone, and no report "
                   "lists it: a tool made it, or it was a study of a report that has since been "
                   "deleted.")
        if fmt.get("title_short"):
            say += f" Its report uses the format {fmt['title_short']}"
            theirs = format_summary(chem, "study", {}, published_record(report_of(chem)[0]),
                                    prospective=True)
            if theirs["definition"] != fmt.get("definition"):
                whose = published_record(report_of(chem)[0])
                say += (f"; a study under {chem} would use "
                        + (f"{whose['report']}'s format" if whose else f"the format {theirs['title_short']}"))
            say += "."
        links = ([{"say": f"The study {chem}", "href": f"/app/studies/{chem}"}]
                 if chem in index.ids else [])
        return {"level": "warning", "say": say, "links": links}
    return None


def study_summary(dtxsid: str) -> dict:
    """One session's row with its detail (the M1 contract §2.2): the banner
    by kind, the format with what the id brings and the pin, and for a report
    its member studies' rows. Refuses an absent (or empty) session with
    ``study_not_found``; creates nothing."""
    from common.dtxsid import validate_dtxsid
    from document_model import definition_pin as dp

    validate_dtxsid(dtxsid)
    if not session_exists(dtxsid):
        raise StudyRefusal("study_not_found", f"no session {dtxsid}", 404,
                           {"id": dtxsid})
    index = StoreIndex()
    row = study_row(dtxsid, index)
    fmt = dict(row["format"] or {})
    if fmt:
        try:
            pin = dp.read_pin(dtxsid) if row["kind"] != "member" else None
        except ValueError as exc:  # a damaged pin file: named, the page still opens
            from common.session_files import UnreadableSessionFile
            row["notes"].append(_note_for(UnreadableSessionFile(
                session_folder(dtxsid) / dp.PIN_FILE, exc)))
            pin = None
        fmt["brings"] = format_brings(dtxsid) if row["kind"] in ("study", "report") else []
        fmt["pin"] = {"mode": (pin or {}).get("mode"), "pinned_at": (pin or {}).get("pinned_at"),
                      "pinned_by": (pin or {}).get("pinned_by")}
        fmt["chosen_by"] = "id"
    detail: dict = {"banner": _banner(row, index), "format": fmt or None}
    if row["kind"] == "report":
        detail["members"] = [study_row(m["id"], index) if (_root() / m["id"]).is_dir()
                             else {"id": m["id"], "key": m["key"], "exists": False}
                             for m in row["relations"]["members"]]
    return {**row, "detail": detail}
