"""
ui_api.facts — the study facts: what the report says about the study itself,
and where each fact comes from (module M4).

  facts_view       every parameter a report asserts (species, strain, route,
                   vehicle, duration, dosing days and schedule, dose unit)
                   with its value and its source — recorded by the study's own
                   files, stated in the study facts workbook, or missing.
  facts_workbook   the study facts workbook, already filled, for a person to
                   edit and bring back with the study's files.

**Nothing is typed here.**  A fact no data file records is data all the same
(the maintainer's decision, 2026-11-19), so it arrives in a file: this page
hands the workbook out, and the Study files step takes it back in and checks
it (``pipeline.study_facts``).  The page itself only reads.

The read has no side effects: the parameters are resolved from what is on
disk (``pipeline.study_parameters.resolve``, the one resolution every report
uses), never by fingerprinting the files again.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from safeguards.refusals import Refusal, register
from ui_api.dataset import _fingerprints, _read
from ui_api.studies import StudyRefusal

#: The refusals of this page's own making; the rest are the shared catalog's.
FACTS_REFUSALS: dict[str, Refusal] = {
    "study_facts_invalid": Refusal(422, (
        "The study facts were not saved: {problems}"), None),
    "study_facts_from_workbook": Refusal(409, (
        "This study's facts are stated by {file}, a study facts workbook among its "
        "files. They are changed by replacing that file, or the file is removed on the "
        "Study files page and the facts are filled in here."), "files"),
}
register(FACTS_REFUSALS)

logger = logging.getLogger(__name__)

#: How each source of a fact is said.
_SOURCE_SAY = {
    "recorded": "Recorded by the study's own files",
    "inferred": ("Read from the files by a language model: not recorded by the "
                 "study and not stated by a person"),
}

#: Each parameter's label, as the page heads its row.
_LABELS = {
    "species": "Species", "strain": "Strain", "route": "Route of administration",
    "vehicle": "Vehicle", "duration_days": "Study duration",
    "dosing_days": "Number of dosing days", "dosing_schedule": "Dosing schedule",
    "dose_unit": "Dose unit",
}

#: The workbook rows that state each parameter.
_STATED_BY = {
    "species": ("species",), "strain": ("strain",),
    "route": ("articleRoute", "administrationMeans"), "vehicle": ("articleVehicle",),
    "duration_days": ("studyDuration",), "dosing_days": ("dosingDays",),
    "dosing_schedule": ("dosingSchedule",), "dose_unit": ("doseUnit",),
}


def _session(dtxsid: str) -> Path:
    from ui_api.files import _session as files_session
    return files_session(dtxsid)


def _stated(session: Path) -> tuple[dict, str | None, bool]:
    """(the stated fields, the workbook they came from, whether that workbook
    is still among the study's files)."""
    doc = _read(session / "study_design.json")
    doc = doc if isinstance(doc, dict) else {}
    fields = doc.get("fields") if isinstance(doc.get("fields"), dict) else {}
    source = doc.get("source") if isinstance(doc.get("source"), dict) else {}
    name = source.get("file") if isinstance(source.get("file"), str) else None
    there = bool(name) and (session / "files" / name).is_file()
    # A statement whose workbook has been taken out is withdrawn at the next
    # file check; until then it is not shown as though it still stood.
    return (dict(fields) if (there or not name) else {}), name, there


def _stated_details(session: Path) -> dict:
    """The Methods details the study's statement holds (pipeline.study_details),
    by the same rule as its fields: not shown once its workbook is taken out."""
    from pipeline.study_details import KEY, KEYS

    doc = _read(session / "study_design.json")
    doc = doc if isinstance(doc, dict) else {}
    source = doc.get("source") if isinstance(doc.get("source"), dict) else {}
    name = source.get("file") if isinstance(source.get("file"), str) else None
    if name and not (session / "files" / name).is_file():
        return {}
    held = doc.get(KEY) if isinstance(doc.get(KEY), dict) else {}
    return {k: held[k].strip() for k in KEYS if isinstance(held.get(k), str) and held[k].strip()}


#: The Methods subsection each detail prints in, as a person reads it.
_SUBSECTION_SAY = {
    "study_design": "Study design", "dose_selection": "Dose selection rationale",
    "chemistry": "Chemistry", "clinical_obs": "Clinical observations",
    "clinical_pathology": "Clinical pathology", "internal_dose": "Internal dose assessment",
    "txomics_sample": "Transcriptomics: sample collection",
    "txomics_qc": "Transcriptomics: quality checks",
    "txomics_normalization": "Transcriptomics: normalization",
    "txomics_seq_processing": "Transcriptomics: data processing",
    "data_accessibility": "Data availability",
}


def _details_rows(session: Path) -> list[dict]:
    """Every detail the Materials and Methods print that no data file records:
    stated in the study facts workbook, or not stated yet."""
    from pipeline.study_details import DETAILS

    stated = _stated_details(session)
    return [{"key": d.key, "label": d.label,
             "prints_in": _SUBSECTION_SAY.get(d.section, d.section),
             "what": d.help, "stated": d.key in stated, "value": stated.get(d.key)}
            for d in DETAILS]


def _strain_choices(species: str | None, recorded: str | None) -> list[dict]:
    """The strain list as a report names its strains: each strain with a
    supplier designation the published reports print first, in full
    ("Sprague Dawley (Hsd:Sprague Dawley® SD®)", "B6D2F1/Crl"), then every
    strain on its own.  Of the study's species when it is known; of the strain
    the study's own files record when they record one (the designation is
    then all there is to choose)."""
    from bmdx_pipe import VOCABULARIES
    from pipeline.study_design import STRAIN_DESIGNATIONS, designated_strain

    by_species = VOCABULARIES.get("strain") or {}
    strains = (list(by_species.get(species) or []) if species in by_species
               else [s for values in by_species.values() for s in values])
    if recorded is not None:
        strains = [recorded]
    named = [{"label": designated_strain(s, d), "strain": s, "designation": d}
             for s in strains for d in STRAIN_DESIGNATIONS.get(s, ())]
    return named + [{"label": designated_strain(s), "strain": s, "designation": None}
                    for s in strains]


def _designation(session: Path) -> str | None:
    """The strain's supplier designation on record (front_matter.json: what
    the Report setup page states, and the title prints)."""
    from pipeline import report_details as rd
    return rd.load(session)[rd.STRAIN] or None


def _form(stated: dict, recorded: dict, details: list[dict], workbook: str | None,
          there: bool, designation: str | None = None) -> dict:
    """What the page's form holds: one entry per fact a person may state,
    with its allowed values, what is stated now and what the study's own files
    record (then nothing is stated: a statement never overrides the record);
    and whether it can be filled in here.  It cannot while a study facts
    workbook among the study's files is the statement."""
    from pipeline.study_facts import FACTS, allowed_values

    allowed = allowed_values()
    fields = []
    for key, label, help_text in FACTS:
        fields.append({
            "key": key, "label": label, "help": help_text,
            "kind": ("choice" if key in allowed else "number" if key == "dosingDays" else "text"),
            "allowed": allowed.get(key),
            "value": None if recorded.get(key) is not None else stated.get(key),
            "recorded": recorded.get(key)})
        if key == "strain":
            # One list for the strain and its supplier designation: a choice
            # states both (the designation is the title's, front_matter.json).
            species = recorded.get("species") or stated.get("species")
            fields[-1]["choices"] = _strain_choices(species, recorded.get("strain"))
            fields[-1]["designation"] = designation
    locked = bool(workbook and there)
    return {
        "editable": not locked,
        "locked_say": (f"These facts are stated by {workbook}, a study facts workbook among "
                       "the study's files. They are changed by replacing that file."
                       if locked else None),
        "fields": fields,
        "details": [{"key": d["key"], "label": d["label"], "prints_in": d["prints_in"],
                     "help": d["what"], "value": d["value"]} for d in details],
        "import": {"allowed": False,
                   "say": ("Not available yet. It is for a study team that provides the "
                           "study facts as a workbook.")},
    }


def _recorded(integrated: dict | None, units: list[str]) -> dict:
    """What the study's own files record, by the workbook's keys: the design
    fields every experiment's workbook states alike, and the dose unit when
    the files agree on one."""
    from pipeline.study_design import workbook_facts

    per_experiment = list(workbook_facts(integrated).values())
    out: dict = {}
    for key in {k for fields in per_experiment for k in fields}:
        values = {fields.get(key) for fields in per_experiment}
        if len(values) == 1 and None not in values:
            (out[key],) = values
    distinct = {u.strip().lower(): u.strip() for u in units if u and u.strip()}
    if len(distinct) == 1:
        (out["doseUnit"],) = distinct.values()
    return out


def _resolve(dtxsid: str, session: Path):
    from pipeline.study_parameters import resolve
    from ui_api.read_model import ReadOnlyDiskPoolStore

    integrated = (ReadOnlyDiskPoolStore().get_integrated(dtxsid)
                  if (session / "integrated.json").is_file() else None)
    integrated = integrated if isinstance(integrated, dict) else None
    fps = _fingerprints(session)
    units = [fp["dose_unit"] for fp in fps.values() if fp.get("dose_unit")]
    stated, workbook, there = _stated(session)
    return resolve(integrated, units, stated), integrated, units, stated, workbook, there, fps


def _value_say(param: str, value) -> str | None:
    if value is None:
        return None
    if param in ("duration_days", "dosing_days"):
        return f"{value} day" if value == 1 else f"{value} days"
    return str(value)


def facts_view(dtxsid: str) -> dict:
    """Everything the Study facts page shows, derived from what is on disk."""
    from bmdx_pipe.study_facts import DATA_TYPE
    from pipeline.study_facts import LABELS
    from pipeline.study_parameters import PARAMETERS
    from ui_api.read_model import study_state

    session = _session(dtxsid)
    state = study_state(dtxsid)
    kind = state.get("kind")
    if kind in ("companion", "report"):
        if kind == "companion":
            say = "This is the published book's own content. Its facts are the book's."
        else:
            listed = [m.get("id") for m in (state.get("members") or []) if isinstance(m, dict)]
            say = ("A report over several studies states no facts of its own: each of its "
                   f"studies does. Open {', '.join(m for m in listed if m) or 'one of them'}.")
        return {"id": dtxsid, "phase": state.get("phase"),
                "applies": {"allowed": False, "say": say},
                "complete": False, "say": say, "facts": [], "workbook": None,
                "pending": False, "contradictions": [], "combined": False,
                "details": [], "details_say": None, "form": None,
                "next": {"say": say, "fix": "M1"}}

    params, integrated, units, stated, workbook, there, fps = _resolve(dtxsid, session)
    in_files = sorted(name for name, fp in fps.items() if fp.get("data_type") == DATA_TYPE)
    # A study facts workbook is taken in by the file check, and only what the
    # check wrote is read here.  So a workbook brought in since the last check
    # is not known as one yet: what IS known is that the files have changed
    # since they were checked, which is said instead.
    from ui_api.files import files_view
    checked = files_view(dtxsid).get("check")
    has_files = any((session / "files").iterdir()) if (session / "files").is_dir() else False
    pending = ([n for n in in_files if n != workbook]
               or (["the study's files"] if has_files and not (checked and checked["current"])
                   else []))

    rows = []
    for param in PARAMETERS:
        value, source = params.values.get(param), params.sources.get(param)
        if param in params.conflicting:
            status = "conflicting"
            source_say = ("The study's files do not agree: "
                          + ", ".join(map(str, params.conflicting[param]))
                          + (". Say which one below."
                             if param == "dose_unit" else
                             ". Correct the files, then check them again."))
        elif param in params.not_applicable:
            status, source_say = "not_applicable", "Does not apply to this study's design."
        elif value is None:
            status = "missing"
            source_say = "Not recorded by the study's files and not stated. Fill it in below."
        elif source == "stated":
            status = "stated"
            source_say = (f"Stated in {workbook}" if workbook and there else
                          "Filled in on this page")
        else:
            status, source_say = source or "recorded", _SOURCE_SAY.get(source or "recorded", "")
        rows.append({"key": param, "label": _LABELS[param], "value": value,
                     "value_say": _value_say(param, value), "status": status,
                     "source_say": source_say,
                     "stated_by": [LABELS[k] for k in _STATED_BY[param]]})

    # Where the workbook states one thing and the study's files record another.
    recorded = _recorded(integrated, units)
    contradictions = [
        {"key": key, "label": LABELS[key], "stated": stated[key], "recorded": recorded[key],
         "say": (f"{workbook or 'The statement'} gives {LABELS[key]} as {stated[key]}, but "
                 f"the study's own files record {recorded[key]}. The files' record stands; "
                 f"correct the workbook or leave that row empty.")}
        for key in stated
        if key in recorded and str(stated[key]).strip().lower() != str(recorded[key]).strip().lower()
    ]

    missing = [r["label"] for r in rows if r["status"] in ("missing", "conflicting")]
    legal = set(state.get("legal_actions") or [])
    combined = integrated is not None
    if pending:
        say = ("The study's files have changed since they were last checked. A study "
               "facts workbook among them is taken as the study's statement by the file "
               "check: check the files.")
        nxt = {"say": "Check the files", "fix": "M2"}
    elif missing:
        say = (f"{len(missing)} of {len(rows)} facts "
               f"{'is' if len(missing) == 1 else 'are'} not settled: {', '.join(missing)}."
               + ("" if combined else " What the study's own files record is known once "
                                      "the files are combined."))
        # The facts come first: what is known is filled in before any file
        # arrives, and what the files record is seen once they are combined.
        nxt = ({"say": "Fill in the missing facts below", "fix": "M4"}
               if combined else
               {"say": "Fill in what is known below, then bring in the study's files",
                "fix": "M2"})
    else:
        say = f"All {len(rows)} facts are settled."
        # The study's own step comes first: the files are combined before a method is chosen.
        nxt = ({"say": "Choose the analysis method", "fix": "M5"}
               if combined else {"say": "Combine the files into one dataset", "fix": "M3"})

    # What the Materials and Methods print that no data file records: stated
    # in the same workbook.  None is required for Process; each one left out
    # prints as a placeholder, which holds publishing.
    details = _details_rows(session)
    n_stated = sum(1 for d in details if d["stated"])
    details_say = (
        f"{n_stated} of {len(details)} details of the Materials and Methods are stated. "
        "Each one that applies to the study and is left out prints as a placeholder, "
        "which holds publishing; none is needed to process the study. A detail takes "
        "effect when the study is processed.")

    return {
        "id": dtxsid,
        "phase": state.get("phase"),
        "applies": {"allowed": True, "say": None},
        "complete": params.complete and not pending,
        "say": say,
        "facts": rows,
        "workbook": ({"name": workbook,
                      "states": [{"key": k, "label": LABELS.get(k, k), "value": v}
                                 for k, v in stated.items()]}
                     if workbook and there else None),
        "pending": bool(pending),
        "contradictions": contradictions,
        "combined": combined,
        "details": details,
        "details_say": details_say,
        "form": _form(stated, recorded, details, workbook, there, _designation(session)),
        "bring_in": {"allowed": "ADD_FILES" in legal,
                     "say": None if "ADD_FILES" in legal else
                     "Files cannot be brought into this study now."},
        "download": {"path": f"/api/v2/studies/{dtxsid}/facts/workbook",
                     "name": workbook if (workbook and there) else f"{dtxsid} study facts.xlsx",
                     "say": ("The workbook as it stands, to change and bring back under "
                             "the same name." if workbook and there else
                             "A workbook already filled with what is known, to complete "
                             "and bring in with the study's files.")},
        "next": nxt,
    }


def facts_workbook(dtxsid: str) -> tuple[bytes, str]:
    """The study facts workbook, filled with what is stated now, and its file
    name.  A fact the study's own files record is left empty and says so.
    Nothing is written into the study."""
    from pipeline import study_facts
    from ui_api.read_model import study_state

    session = _session(dtxsid)
    if study_state(dtxsid).get("kind") in ("companion", "report"):
        raise StudyRefusal("report_has_no_data", f"{dtxsid} states no facts of its own",
                           409, {"id": dtxsid})
    _, integrated, units, stated, workbook, there, _ = _resolve(dtxsid, session)
    name = workbook if (workbook and there) else f"{dtxsid} study facts.xlsx"
    with tempfile.TemporaryDirectory() as scratch:
        path = study_facts.template(Path(scratch) / "facts.xlsx", study=dtxsid,
                                    stated=stated, recorded=_recorded(integrated, units),
                                    details=_stated_details(session))
        return path.read_bytes(), name


def save_facts(dtxsid: str, given: dict | None) -> dict:
    """Take the study facts a person filled in as the study's statement
    (safeguards.guarded.state_study_facts): the facts no data file records and
    the details the Materials and Methods print, replaced whole.  Refused,
    with nothing written: for a report or a published book's content, on the
    finished side of a demonstration pair, while a study facts workbook among
    the files is the statement, and when anything filled in is wrong
    (``study_facts_invalid``, each problem in words)."""
    from pipeline import study_details
    from pipeline.study_facts import LABELS, allowed_values
    from safeguards import guarded
    from safeguards.refusals import Refused
    from ui_api.demo import pair_of
    from ui_api.read_model import study_state
    from workflow.steps import facts_workbook_among_files
    from workflow.store import DiskPoolStore

    _session(dtxsid)
    if study_state(dtxsid).get("kind") in ("companion", "report"):
        raise StudyRefusal("report_has_no_data", f"{dtxsid} states no facts of its own",
                           409, {"id": dtxsid})
    pair = pair_of(dtxsid)
    if pair and pair["role"] == "finished":
        raise StudyRefusal("demo_reference", f"{dtxsid} is the finished side of a pair", 409,
                           {"counterpart": pair["counterpart"]})
    store = DiskPoolStore()
    name = facts_workbook_among_files(dtxsid, store)
    if name:
        raise StudyRefusal("study_facts_from_workbook", f"{dtxsid} is stated by {name}",
                           409, {"file": name})

    given = given if isinstance(given, dict) else {}
    fields = given.get("fields") if isinstance(given.get("fields"), dict) else {}
    details = given.get("details") if isinstance(given.get("details"), dict) else {}
    before = (_stated(_session(dtxsid))[0], _stated_details(_session(dtxsid)))
    # The strain's supplier designation, when the request says (absent: left
    # as it is): one the published reports print for the strain in force.
    designation, designated = None, "designation" in given
    if designated:
        from pipeline.study_design import STRAIN_DESIGNATIONS
        designation = " ".join(str(given.get("designation") or "").split())
        view = facts_view(dtxsid)
        strain = fields.get("strain") or next(
            (f["recorded"] for f in view["form"]["fields"] if f["key"] == "strain"), None)
        if designation and designation not in STRAIN_DESIGNATIONS.get(strain, ()):
            problems = (f"Strain: {designation!r} is not a designation the published "
                        f"reports print for {strain or 'no strain'}.")
            raise StudyRefusal("study_facts_invalid", problems, 422,
                               {"problems": problems, "items": [problems]})
        was = _designation(_session(dtxsid)) or ""
    try:
        out = guarded.state_study_facts(dtxsid, fields, details, store)
    except Refused as bad:
        if bad.code not in ("facts_invalid", "facts_contradict_workbook"):
            raise
        allowed = allowed_values()
        problems = []
        for error in (bad.details or {}).get("errors") or (bad.details or {}).get(
                "contradictions") or [bad.message]:
            key = str(error).split("=", 1)[0].split(":", 1)[0].strip()
            if key in LABELS and "vocabulary" in str(error):
                error = (f"{LABELS[key]}: {fields.get(key)!r} is not one of the allowed "
                         f"values ({', '.join(str(v) for v in allowed.get(key, []))}).")
            elif key == "dosingDays":
                error = f"{LABELS[key]}: a whole number of days between 1 and 365 is needed."
            elif key in LABELS:
                error = f"{LABELS[key]}: {str(error).split(key, 1)[1].lstrip('=: ')}"
            problems.append(str(error))
        raise StudyRefusal("study_facts_invalid", bad.message, 422,
                           {"problems": " ".join(problems), "items": problems}) from None
    changed = (out["fields"], out["details"]) != before
    if designated and designation != was:
        guarded.record_report_details(dtxsid, {"strain_designation": designation}, store,
                                      parts=("strain_designation",))
        changed = True
    n = len(out["fields"]) + len(out["details"])
    say = ("Nothing was changed: the facts are as they were." if not changed else
           f"Saved: {n} fact{'' if n == 1 else 's'} and detail{'' if n == 1 else 's'} "
           "stated. A study already processed is processed again for them to take effect.")
    return {"id": dtxsid, "changed": changed, "say": say, "view": facts_view(dtxsid)}


__all__ = ["FACTS_REFUSALS", "facts_view", "facts_workbook", "save_facts"]
