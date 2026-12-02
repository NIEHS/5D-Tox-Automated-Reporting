"""
pipeline.study_facts — the study facts a person states, arriving as a file.

Species, strain, route, vehicle and duration are sometimes recorded by the
study's workbooks; the dose unit when the files disagree, the number of dosing
days and the dosing schedule never are.  What no data file records, a person
states.  Those statements are data (the maintainer's decision, 2026-11-19:
"treat as data"), so they are not typed into the application: they arrive in a
**study facts workbook** that belongs to the study's files, is checked with
them, and is changed only by being replaced.

    the application hands the workbook out   template()   already filled
    a person edits it and brings it back     (the Study files step)
    the file check reads it                  check()      its findings
    and takes it as the study's statement    apply()      study_design.json

``study_design.json`` stays the one place stated values live, and everything
downstream reads it as before (``pipeline.study_parameters``, integration's
``reapply_study_design``).  What changes is who writes it: the file check, from
the workbook, with the workbook's name beside the values (``source``).  A
study with no facts workbook keeps a statement recorded the older way
(``workflow.steps.record_study_design``); one whose facts workbook has been
removed loses the statement that came from it.

The workbook's form is ``bmdx_pipe.study_facts``'s.  What the facts are, how
they are worded and which values each allows are here.
"""

from __future__ import annotations

import dataclasses
import logging
from pathlib import Path

from bmdx_pipe.study_facts import DATA_TYPE, read_study_facts, write_study_facts

logger = logging.getLogger(__name__)

PLATFORM = "study facts"

#: The facts a person may state, in the order the workbook lists them: the key
#: study_design.json holds, how it is named to a person, and what to enter.
FACTS: tuple[tuple[str, str, str], ...] = (
    ("species", "Species",
     "The species of the study's animals."),
    ("strain", "Strain",
     "The strain of the study's animals."),
    ("articleRoute", "Route of administration",
     "How the test article reached the animal."),
    ("administrationMeans", "How it was given",
     "The means of administration: by gavage, in the feed or the drinking water, "
     "or (for inhalation) whole-body or nose-only exposure."),
    ("articleVehicle", "Vehicle",
     "What the test article was given in. Leave empty for an inhalation study."),
    ("studyDuration", "Study duration",
     "The length of the study (5d is five days)."),
    ("doseUnit", "Dose unit",
     "Only when the study's files do not agree on one: the unit of the doses."),
    ("dosingDays", "Number of dosing days",
     "A whole number: on how many days the animals were dosed."),
    ("dosingSchedule", "Dosing schedule",
     "How the dose was given on each of those days."),
)

LABELS = {key: label for key, label, _ in FACTS}


def allowed_values() -> dict[str, list]:
    """The values each fact may take; a fact with no list is absent."""
    from bmdx_pipe import VOCABULARIES
    from pipeline.study_parameters import STATED_VOCABULARIES

    out: dict[str, list] = {}
    for key, _, _ in FACTS:
        vocab = STATED_VOCABULARIES.get(key) or VOCABULARIES.get(key)
        if isinstance(vocab, dict):          # the strains, by species
            vocab = [v for values in vocab.values() for v in values]
        if vocab:
            out[key] = list(vocab)
    return out


# ---------------------------------------------------------------------------
# Handing the workbook out
# ---------------------------------------------------------------------------

def template(path, *, study: str, stated: dict | None = None,
             recorded: dict | None = None, details: dict | None = None) -> Path:
    """Write the study facts workbook for a person to fill in and bring back.

    ``stated``: what is stated now (study_design.json's fields) — written into
    the Value cells, so bringing the file back unchanged changes nothing.
    ``recorded``: what the study's workbooks record, by the same keys — said
    beside the fact, whose Value is left empty: a statement never overrides
    the study's own record, so there is nothing to state there.
    ``details``: the details of the Materials and Methods stated now
    (pipeline.study_details) — listed after the facts, each a row of its own.
    """
    from pipeline import study_details

    stated, recorded = stated or {}, recorded or {}
    allowed = allowed_values()
    rows = []
    for key, label, help_text in FACTS:
        if recorded.get(key) is not None:
            help_text = (f"The study's own files record this: {recorded[key]}. "
                         f"Leave it empty.")
        elif key in allowed:
            help_text += " Choose from the list."
        rows.append({"key": key, "label": label, "help": help_text,
                     "value": None if recorded.get(key) is not None else stated.get(key),
                     "allowed": allowed.get(key)})
    for d in study_details.DETAILS:
        rows.append({"key": d.key, "label": f"Methods: {d.label}",
                     "help": f"{d.help} {study_details.HOW}",
                     "value": (details or {}).get(d.key), "allowed": None})
    notes = [
        f"Study facts of {study}: what none of the study's data files records.",
        "The rows named \"Methods: …\" are details the Materials and Methods print. Each "
        "one left empty prints as a placeholder, which holds publishing.",
        "Fill in the Value column, save, and bring this file into the study with its "
        "other files. To change a fact later, change it here and bring the file in again.",
        "Do not change the Key column or the name of this sheet.",
    ]
    return write_study_facts(path, rows, notes)


# ---------------------------------------------------------------------------
# Reading it back
# ---------------------------------------------------------------------------

def read(path) -> tuple[dict, list[str]]:
    """The fields the workbook states, as study_design.json holds them, and
    why it cannot be taken as it is (``read_all`` without the details)."""
    fields, _, problems = read_all(path)
    return fields, problems


def read_all(path) -> tuple[dict, dict, list[str]]:
    """The fields and the Methods details the workbook states, as
    study_design.json holds them ("fields", "details"), and why it cannot be
    taken as it is (in words a person reads).  A workbook with any problem
    states nothing: half a statement is not taken."""
    from bmdx_pipe import VOCABULARIES
    from pipeline import study_details
    from pipeline.study_design import design_field_errors
    from pipeline.study_parameters import STATED_FIELDS, stated_field_errors

    facts, problems = read_study_facts(path)
    fields: dict = {}
    details: dict = {}
    for key, value in facts.items():
        if key in study_details.BY_KEY:
            details[key] = value
            continue
        if key not in STATED_FIELDS:
            problems.append(f"{key!r} is not a study fact this application knows")
            continue
        if key == "dosingDays" and isinstance(value, str) and value.isdigit():
            value = int(value)
        fields[key] = value
    allowed = allowed_values()
    for error in (design_field_errors(fields, VOCABULARIES, allowed=STATED_FIELDS)
                  + stated_field_errors(fields)):
        key = error.split("=", 1)[0]
        if key in LABELS and "vocabulary" in error:
            error = (f"{LABELS[key]}: {fields[key]!r} is not one of the allowed values "
                     f"({', '.join(str(v) for v in allowed.get(key, []))})")
        elif key == "dosingDays":
            error = (f"{LABELS[key]}: {fields[key]!r} is not a whole number of days "
                     f"between 1 and 365")
        problems.append(error)
    problems.extend(study_details.errors(details))
    if problems:
        return {}, {}, problems
    return fields, {k: v.strip() for k, v in details.items()}, problems


def _fp_get(fp, key):
    return fp.get(key) if isinstance(fp, dict) else getattr(fp, key, None)


def facts_files(fps: dict) -> dict[str, str]:
    """{file id: file name} of the pool's study facts workbooks."""
    return {fid: _fp_get(fp, "filename") for fid, fp in fps.items()
            if _fp_get(fp, "data_type") == DATA_TYPE}


def check(fps: dict, session_dir) -> list[dict]:
    """The file check's findings about the study facts workbook, as
    ValidationIssue dicts.

    Errors (each blocks combining the files):
      several_study_facts_files — more than one: only one can be the study's
          statement, and the application does not choose;
      study_facts_unreadable — a value outside its list, an unknown fact, a
          row that cannot be followed.
    Information: what the workbook states.
    """
    from bmdx_pipe.file_integrator import ValidationIssue

    files = facts_files(fps)
    if not files:
        return []
    issues: list[ValidationIssue] = []
    if len(files) > 1:
        names = sorted(files.values())
        issues.append(ValidationIssue(
            severity="error", platform=PLATFORM, issue_type="several_study_facts_files",
            message=(f"{' and '.join(names)} are both study facts workbooks. Only one "
                     f"can be the study's statement."),
            files_involved=sorted(files), details={"filenames": names}))
    for fid, name in sorted(files.items(), key=lambda kv: str(kv[1])):
        fields, details, problems = read_all(Path(session_dir) / "files" / name)
        if problems:
            issues.append(ValidationIssue(
                severity="error", platform=PLATFORM, issue_type="study_facts_unreadable",
                message=f"{name}: " + "; ".join(problems),
                files_involved=[fid], details={"problems": problems}))
        else:
            from pipeline import study_details
            said = [f"{LABELS[k]}: {v}" for k, v in fields.items()]
            methods = [study_details.LABELS[k] for k in details]
            message = (f"{name} states {len(said)} study fact(s): " + "; ".join(said) + "."
                       if said else f"{name} states no study fact.")
            if methods:
                message += (f" It states {len(methods)} detail(s) of the Materials and "
                            f"Methods: {'; '.join(methods)}.")
            elif not said:
                message = f"{name} states no study fact: every Value is empty."
            issues.append(ValidationIssue(
                severity="info", platform=PLATFORM, issue_type="study_facts_stated",
                message=message, files_involved=[fid],
                details={"count": len(said), "stated": said, "methods_details": methods}))
    return [dataclasses.asdict(i) for i in issues]


def apply(dtxsid: str, fps: dict, store) -> dict | None:
    """Take the study facts workbook as the study's statement.

    Exactly one workbook, with no problem: its fields become
    study_design.json, with the workbook's name as their source.  No workbook,
    and a statement that came from one: the statement is withdrawn with the
    file it came from.  Anything else (two workbooks, an unreadable one) leaves
    the statement as it was; the check's findings say why, and block.

    Returns the fields now stated from a file, or None when nothing changed.
    """
    from common.clock import now_iso
    from pipeline.study_design import DESIGN_FILE

    session_dir = store.session_dir(dtxsid)
    files = facts_files(fps)
    current = store.read_json(dtxsid, DESIGN_FILE)
    current = current if isinstance(current, dict) else {}

    if not files:
        if isinstance(current.get("source"), dict) and current["source"].get("file"):
            (Path(session_dir) / DESIGN_FILE).unlink(missing_ok=True)
            logger.info("%s: the study facts workbook %s is gone; its statement is withdrawn",
                        dtxsid, current["source"]["file"])
        return None
    if len(files) != 1:
        return None
    (name,) = files.values()
    fields, details, problems = read_all(Path(session_dir) / "files" / name)
    if problems:
        return None
    from pipeline import study_details
    store.write_json(dtxsid, DESIGN_FILE, {
        "fields": fields, study_details.KEY: details,
        "recorded_at": now_iso(), "source": {"file": name}})
    logger.info("%s: study facts taken from %s: %s", dtxsid, name, fields)
    return fields
