"""
pipeline.report_definition_file — the report's definition, arriving as a file.

Which sections a report has is stated by a person
(``document_model.session_definition``): ticked in the application, or — for a
study team that provides it with the data package — stated in a **report
definition workbook** that belongs to a study's files, is checked with them,
and is changed only by being replaced (the maintainer, 2026-12-03: the same
way the study facts arrive, ``pipeline.study_facts``).

    the application hands the workbook out   template()   already answered
    a study team edits it and brings it in   (the Study files step)
    the file check reads it                  check()      its findings
    and takes it as the report's statement   apply()      report_definition.json

The statement is the report's: for a study of a report over several studies
the workbook, brought in with that study's files, states the definition of
the report.  Two studies of one report may each bring one only when both say
the same.  ``report_definition.json`` stays the one place the statement lives
and everything reads it as before; what changes is who writes it, and its
``source`` names the file and the study it came with.  While a workbook
states it, it is not changed by ticking (safeguards.guarded).

The workbook's form is ``bmdx_pipe.report_definition``'s.  What the sections
are, where each prints and which the basic layout has are
``document_model.session_definition``'s.
"""

from __future__ import annotations

import dataclasses
import logging
from pathlib import Path

from bmdx_pipe.report_definition import (
    DATA_TYPE, read_report_definition, write_report_definition,
)

logger = logging.getLogger(__name__)

PLATFORM = "report definition"

_WHERE = {"results": "The Results", "appendix": "Appendices", "front": "Front matter"}


def template(path, *, report: str, chosen: list[str] | None = None) -> Path:
    """Write the report definition workbook for a person to answer and bring
    in.  ``chosen``: the sections stated now (else the basic layout's), so
    bringing the file in unchanged changes nothing."""
    from document_model import session_definition as sd

    picked = set(sd.basic_sections() if chosen is None else chosen)
    offered = sd.catalog()
    order = {"results": 0, "appendix": 1, "front": 2}
    rows = [{"key": s["id"], "label": s["title"], "where": _WHERE[s["group"]],
             "chosen": s["id"] in picked, "indent": bool(s["parent"])}
            for s in sorted(offered, key=lambda s: order[s["group"]])]   # stable: layout order
    notes = [
        f"Report definition of {report}: which sections the report has.",
        "Every report has the basic layout: the title page and contents, the authors, "
        "contributors and publication details, the Abstract, the Background, the Materials "
        "and Methods, the Results, the Summary and the References.",
        "Answer each row yes or no in the \"In the report\" column. An indented row is a "
        "part within the section above it: it can be yes only when that section is yes.",
        "A section whose data never arrives is left out of the report whatever is answered.",
        "Save, and bring this file into the study with its other files. To change the "
        "definition later, change it here and bring the file in again.",
        "Do not change the Key column or the name of this sheet.",
    ]
    return write_report_definition(path, rows, notes)


def read(path) -> tuple[list[str], list[str]]:
    """The sections the workbook states (in the layout's order) and why it
    cannot be taken as it is, in words a person reads.  A workbook with any
    problem states nothing: half a statement is not taken."""
    from document_model import session_definition as sd

    answers, problems = read_report_definition(path)
    offered = sd.catalog()
    titles = {s["id"]: s["title"] for s in offered}
    for key in sorted(set(answers) - set(titles)):
        problems.append(f"{key!r} is not a section a report can have")
    missing = [titles[k] for k in titles if k not in answers]
    if missing and not problems:
        problems.append("the workbook does not answer for: " + ", ".join(missing)
                        + ". Take the workbook from the application again and answer "
                          "every row")
    if problems:
        return [], problems
    chosen = [k for k in titles if answers[k]]
    try:
        return sd.check(chosen), []
    except sd.InvalidDefinition as bad:
        parents = {s["id"]: s["parent"] for s in offered if s["parent"]}
        orphans = [k for k in chosen if k in parents and parents[k] not in chosen]
        if orphans:
            return [], [f"{titles[k]} is answered yes, and the section it is within "
                        f"({titles[parents[k]]}) is answered no" for k in orphans]
        return [], list(bad.problems)


def _fp_get(fp, key):
    return fp.get(key) if isinstance(fp, dict) else getattr(fp, key, None)


def definition_files(fps: dict) -> dict[str, str]:
    """{file id: file name} of the pool's report definition workbooks."""
    return {fid: _fp_get(fp, "filename") for fid, fp in fps.items()
            if _fp_get(fp, "data_type") == DATA_TYPE}


def _report_of(dtxsid: str) -> str:
    """The session that states the definition: the report a study belongs to,
    else the study itself."""
    from document_model.document_definition import report_of_member
    return report_of_member(dtxsid) or dtxsid


def _other_statement(dtxsid: str, report: str, sections: list[str]) -> str | None:
    """Why this study's workbook cannot be the report's statement: another
    study's workbook states a different one, or the report is fixed on its
    definition as it was.  None when it can."""
    from document_model import definition_pin as dp
    from document_model import session_definition as sd

    stated = sd.stated(report) or {}
    source = stated.get("source") if isinstance(stated.get("source"), dict) else {}
    if (source.get("file") and source.get("study") not in (None, dtxsid)
            and sorted(stated.get("sections") or []) != sorted(sections)):
        return (f"the report {report} already has its definition from "
                f"{source['file']}, brought in with {source['study']}, which says "
                f"otherwise. A report has one definition: make the two workbooks say "
                f"the same, or remove one")
    try:
        pin = dp.read_pin(report)
    except Exception:  # noqa: BLE001 — an unreadable pin is another check's finding
        pin = None
    if (pin and pin.get("mode") == dp.FIXED
            and sorted(stated.get("sections") or []) != sorted(sections)):
        return (f"the report {report} is fixed on its definition as it was, so the "
                f"workbook is not taken. Set the report to follow its definition, on its "
                f"Report definition page, and check the files again")
    return None


def check(fps: dict, dtxsid: str, session_dir) -> list[dict]:
    """The file check's findings about the report definition workbook, as
    ValidationIssue dicts.

    Errors (each blocks combining the files):
      several_report_definition_files — more than one in this study's files;
      report_definition_unreadable — a row not answered, an unknown section,
          a part answered yes within a section answered no;
      report_definition_conflicts — another study of the same report brought
          one that says otherwise, or the report is fixed on its definition.
    Information: what the workbook states.
    """
    from bmdx_pipe.file_integrator import ValidationIssue
    from document_model import session_definition as sd

    files = definition_files(fps)
    if not files:
        return []
    issues: list[ValidationIssue] = []
    if len(files) > 1:
        names = sorted(files.values())
        issues.append(ValidationIssue(
            severity="error", platform=PLATFORM,
            issue_type="several_report_definition_files",
            message=(f"{' and '.join(names)} are both report definition workbooks. Only "
                     f"one can state the report's definition."),
            files_involved=sorted(files), details={"filenames": names}))
    report = _report_of(dtxsid)
    for fid, name in sorted(files.items(), key=lambda kv: str(kv[1])):
        sections, problems = read(Path(session_dir) / "files" / name)
        if problems:
            issues.append(ValidationIssue(
                severity="error", platform=PLATFORM,
                issue_type="report_definition_unreadable",
                message=f"{name}: " + "; ".join(problems),
                files_involved=[fid], details={"problems": problems}))
            continue
        conflict = _other_statement(dtxsid, report, sections)
        if conflict:
            issues.append(ValidationIssue(
                severity="error", platform=PLATFORM,
                issue_type="report_definition_conflicts",
                message=f"{name}: {conflict}.",
                files_involved=[fid], details={"report": report}))
            continue
        offered = sd.catalog()
        titles = [s["title"] for s in offered if s["id"] in set(sections) and not s["parent"]]
        whose = "the report" if report == dtxsid else f"the report {report}"
        issues.append(ValidationIssue(
            severity="info", platform=PLATFORM, issue_type="report_definition_stated",
            message=(f"{name} states which sections {whose} has: {len(sections)} of the "
                     f"{len(offered)} a report may have ({'; '.join(titles)})."
                     if sections else
                     f"{name} states that {whose} has the basic layout alone: every row "
                     f"is answered no."),
            files_involved=[fid],
            details={"report": report, "count": len(sections), "sections": sections}))
    return [dataclasses.asdict(i) for i in issues]


def apply(dtxsid: str, fps: dict, store) -> list[str] | None:
    """Take the report definition workbook as the report's statement.

    Exactly one workbook, with no problem and no conflict: its sections
    become the report's ``report_definition.json``, with the workbook's name
    and this study as their source; a report that follows its definition
    follows this one.  No workbook, and a statement that came from this
    study's workbook: the statement is withdrawn with the file it came from.
    Anything else leaves the statement as it was; the check's findings say
    why, and block.

    Returns the sections now stated from the file, or None when nothing
    changed.
    """
    from document_model import definition_pin as dp
    from document_model import session_definition as sd

    session_dir = store.session_dir(dtxsid)
    files = definition_files(fps)
    report = _report_of(dtxsid)
    stated = sd.stated(report) or {}
    source = stated.get("source") if isinstance(stated.get("source"), dict) else {}

    def follow() -> None:
        try:
            pin = dp.read_pin(report)
            if pin and pin.get("mode") == dp.TRACK:
                dp.pin_definition(report, dp.TRACK, by=pin.get("pinned_by") or "user")
        except Exception:  # noqa: BLE001 — the pin's own check reports it
            logger.warning("%s: definition pin not renewed", report, exc_info=True)

    if not files:
        if source.get("file") and source.get("study") == dtxsid:
            sd.path_of(sd.name_of(report)).unlink(missing_ok=True)
            follow()
            logger.info("%s: the report definition workbook %s is gone; the statement of "
                        "%s is withdrawn", dtxsid, source["file"], report)
        return None
    if len(files) != 1:
        return None
    (name,) = files.values()
    sections, problems = read(Path(session_dir) / "files" / name)
    if problems or _other_statement(dtxsid, report, sections):
        return None
    if (stated.get("sections") == sections and source.get("file") == name
            and source.get("study") == dtxsid):
        return None
    sd.record(report, sections, by="file", source={"file": name, "study": dtxsid})
    follow()
    logger.info("%s: report definition of %s taken from %s: %s", dtxsid, report, name, sections)
    return sections
