"""
pipeline.bmd_analyses — the study team's own benchmark dose analyses of the
non-genomic endpoints, arriving as a BMDExpress project.

A package's ``…_NonGenomic_….bm2`` holds the team's benchmark dose analyses of
the body weights, organ weights, clinical chemistry and hematology.  It is not
one kind of data, and it often holds several studies' analyses at once
(``bmdx_pipe.bm2_contents``).  It is read for itself, so nothing has to be
said about what it is, and **its analyses of this study are combined with the
study's data** (``bmdx_pipe.team_analyses``, ADR-0042): the team's benchmark
doses are printed as its analysis gave them, a value the project filled in
for an animal is counted as imputed, and the application's own fit fills what
the team did not model and is compared with what it did.  A study without
such a file is computed by the application alone: the files brought in decide.

What does have to be settled is **which of its analyses are this study's**:

    the study number the study's own workbooks record     decides it, when the
                                                          project has analyses
                                                          under that number
    else a person's statement (bmd_analyses.json)         "these are the study's"

``check`` says, per project, what it holds: every analysis with its study
number, its endpoints and their kinds, which are taken as this study's, and
which are set aside as another study's.  When neither the workbooks nor a
person's statement decides, it says so and asks; nothing is blocked, because
nothing is combined from the file.

``state`` records a person's choice.  ``read`` gives the analyses with the
verdict on each — what a page shows.
"""

from __future__ import annotations

import dataclasses
import json
import logging
from pathlib import Path

from bmdx_pipe import bm2_contents

logger = logging.getLogger(__name__)

PLATFORM = "benchmark dose analyses"
DATA_TYPE = bm2_contents.DATA_TYPE

#: A person's statements of which study's analyses a project's are:
#: {file name: study number}, beside the study's other files.
FILE = "bmd_analyses.json"


def _fp_get(fp, key):
    return fp.get(key) if isinstance(fp, dict) else getattr(fp, key, None)


def analysis_files(fps: dict) -> dict[str, str]:
    """{file id: file name} of the pool's projects of several kinds."""
    return {fid: _fp_get(fp, "filename") for fid, fp in fps.items()
            if _fp_get(fp, "data_type") == DATA_TYPE}


def own_study_numbers(fps: dict) -> list[str]:
    """The study numbers the study's own workbooks record."""
    return list(dict.fromkeys(
        str(_fp_get(fp, "study_number")) for fp in fps.values()
        if _fp_get(fp, "study_number") and _fp_get(fp, "file_type") == "xlsx"))


def stated(session_dir) -> dict[str, str]:
    """A person's statements: {file name: study number}."""
    path = Path(session_dir) / FILE
    try:
        doc = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError):
        return {}
    files = doc.get("files") if isinstance(doc, dict) else None
    return {str(k): str(v) for k, v in (files or {}).items() if v}


def read(fp, fps: dict, session_dir) -> dict:
    """What one project holds and which of it is this study's:

        {numbers, kinds, chosen, basis, analyses: [{…, belongs}], choices}

    ``basis``: ``workbooks`` (the study's own workbooks record the number),
    ``stated`` (a person said), or None (not settled; ``choices`` are the
    study numbers a person may choose among)."""
    found = [dict(a) for a in _fp_get(fp, "bm2_analyses") or []]
    numbers = bm2_contents.study_numbers(found)
    said = stated(session_dir).get(_fp_get(fp, "filename"))
    own = [n for n in own_study_numbers(fps) if n in numbers]
    if said in numbers:
        chosen, basis = said, "stated"
    elif len(own) == 1:
        chosen, basis = own[0], "workbooks"
    elif len(numbers) == 1 and not own_study_numbers(fps):
        chosen, basis = None, None           # one study's, and nothing says it is this one
    else:
        chosen, basis = None, None
    for a in found:
        a["belongs"] = (a.get("study_number") == chosen) if chosen else None
    mine = [a for a in found if a["belongs"]]
    return {"numbers": numbers, "kinds": bm2_contents.kinds(mine if chosen else found),
            "chosen": chosen, "basis": basis, "analyses": found, "choices": numbers,
            "own_numbers": own_study_numbers(fps)}


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def check(fps: dict, session_dir) -> list[dict]:
    """The file check's findings about each project of several kinds, as
    ValidationIssue dicts.

      bmd_analyses_read       what it holds, which analyses are this study's
                              and which are set aside (information)
      bmd_analyses_unsettled  it holds analyses of studies the study's own
                              files do not tell apart: a person chooses,
                              and until then nothing can be combined (an error)
    """
    from bmdx_pipe.file_integrator import ValidationIssue

    issues: list[ValidationIssue] = []
    for fid, name in sorted(analysis_files(fps).items(), key=lambda kv: str(kv[1])):
        held = read(fps[fid], fps, session_dir)
        total = len(held["analyses"])
        if held["chosen"]:
            mine = [a for a in held["analyses"] if a["belongs"]]
            others = [n for n in held["numbers"] if n != held["chosen"]]
            endpoints = sum(len(a["endpoints"]) for a in mine)
            message = (
                f"{name} holds the study team's benchmark dose analyses: "
                f"{_count(len(mine), 'analysis is', 'analyses are')} of this study "
                f"({held['chosen']}), of {_count(endpoints, 'endpoint', 'endpoints')} "
                f"({', '.join(held['kinds']) or 'no kind named'}).")
            if others:
                message += (f" {_count(total - len(mine), 'analysis', 'analyses')} of "
                            f"{'another study' if len(others) == 1 else 'other studies'} "
                            f"({', '.join(others)}) "
                            f"{'is' if total - len(mine) == 1 else 'are'} set aside.")
            message += (" The analyses of this study are combined with the study's data: "
                        "each benchmark dose is printed as the team's analysis gave it, a "
                        "value the project filled in for an animal is counted as imputed, "
                        "and the application's own fit fills what the team did not model "
                        "and is compared with what it did.")
            issues.append(ValidationIssue(
                severity="info", platform=PLATFORM, issue_type="bmd_analyses_read",
                message=message, files_involved=[fid],
                details={"study_number": held["chosen"], "basis": held["basis"],
                         "analyses": len(mine), "set_aside": total - len(mine),
                         "kinds": held["kinds"]}))
        else:
            own = held["own_numbers"]
            why = (f"the study's own workbooks record {', '.join(own)}, which none of its "
                   f"analyses is under" if own else
                   "none of the study's own files records a study number")
            issues.append(ValidationIssue(
                severity="error", platform=PLATFORM, issue_type="bmd_analyses_unsettled",
                message=(f"{name} holds the study team's benchmark dose analyses of "
                         f"{_count(len(held['numbers']), 'study', 'studies')} "
                         f"({', '.join(held['numbers']) or 'no study number'}), and {why}. "
                         f"Which of them are this study's is not settled, so its analyses "
                         f"cannot be combined with the study's data."),
                files_involved=[fid],
                details={"choices": held["choices"], "own_numbers": own}))
    return [dataclasses.asdict(i) for i in issues]


def to_combine(fps: dict, session_dir) -> list[dict]:
    """The projects whose analyses of this study are combined with the
    study's data: [{filename, study_number, basis}], by file name.  A project
    that is not settled is not among them (the file check stops on it)."""
    out = []
    for fid, name in sorted(analysis_files(fps).items(), key=lambda kv: str(kv[1])):
        held = read(fps[fid], fps, session_dir)
        if held["chosen"]:
            out.append({"filename": name, "study_number": held["chosen"],
                        "basis": held["basis"]})
    return out


def state(session_dir, filename: str, study_number: str | None, fps: dict) -> dict:
    """Record a person's statement of which study's analyses a project's are
    (None withdraws it).  Raises ValueError, in words, for a file that is no
    such project and for a study number the project has no analysis under."""
    from common.clock import now_iso

    fp = next((f for f in fps.values() if _fp_get(f, "filename") == filename
               and _fp_get(f, "data_type") == DATA_TYPE), None)
    if fp is None:
        raise ValueError(f"{filename} is not a project of benchmark dose analyses")
    numbers = bm2_contents.study_numbers(_fp_get(fp, "bm2_analyses") or [])
    if study_number is not None and study_number not in numbers:
        raise ValueError(f"{filename} has no analysis under {study_number}; it has "
                         f"{', '.join(numbers) or 'none under any study number'}")
    path = Path(session_dir) / FILE
    files = stated(session_dir)
    if study_number is None:
        files.pop(filename, None)
    else:
        files[filename] = study_number
    path.write_text(json.dumps({"files": files, "recorded_at": now_iso()}, indent=2) + "\n",
                    encoding="utf-8")
    return read(fp, fps, session_dir)
