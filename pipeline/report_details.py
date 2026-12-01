"""
pipeline/report_details.py — who wrote the report and how it is published,
as a person states them.

The authors and contributors of a report, its publication details (report
number, DOI, date) and the supplier's designation of the animals' strain in
its title are not in any data file: the study team states them.  They are
details of the report, not of the data, so a person types them (the
maintainer's decision, 2026-12-01), and this module is the one place they are
read, checked and written.

``front_matter.json`` holds them, in the shape ``rendering.front_matter``
prints from; every render reads that file, so nothing else needs to be told
of a change.  The file as it was before a change is kept under
``history/_report_details/``.

Whose they are:

  * a report over several studies states its authors, contributors and
    publication details; each of its studies states its own strain
    designation, which goes with that study's design;
  * a study that is a report by itself states all four;
  * a published book's content states nothing here.
"""

from __future__ import annotations

import json
import logging
import re

logger = logging.getLogger(__name__)

FILE = "front_matter.json"
HISTORY_KEY = "_report_details"

#: What is stated of a person, in the order a row lists it.
PERSON = ("name", "role", "affiliation", "contribution")
ROSTERS = ("authors", "contributors")
#: The publication details a person states, with the line of the report each fills.
PUBLICATION = (
    ("report_number", "Report Series Number"),
    ("doi", "DOI"),
    ("report_date", "Publication Date"),
)
STRAIN = "strain_designation"

#: The parts a session states: see the module docstring.
PARTS_OF = {
    "report": ("authors", "contributors", "publication"),
    "member": (STRAIN,),
    "study": ("authors", "contributors", "publication", STRAIN),
}

_DOI = re.compile(r"^10\.\d{4,9}/\S+$")
_DOI_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.I)


class InvalidDetails(ValueError):
    """What was stated cannot be recorded; ``problems`` says what, where."""

    def __init__(self, problems: list[dict]):
        super().__init__("; ".join(p["say"] for p in problems))
        self.problems = problems


def empty() -> dict:
    return {"authors": [], "contributors": [], "publication": {}, STRAIN: ""}


def load(session_dir) -> dict:
    """The details on record, in full shape (an absent part is empty)."""
    from pathlib import Path
    try:
        saved = json.loads((Path(session_dir) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return _shape(saved if isinstance(saved, dict) else {})


def _shape(saved: dict) -> dict:
    out = empty()
    for roster in ROSTERS:
        out[roster] = [{k: str(row.get(k) or "").strip() for k in PERSON}
                       for row in saved.get(roster) or [] if isinstance(row, dict)]
    publication = saved.get("publication") if isinstance(saved.get("publication"), dict) else {}
    out["publication"] = {k: str(publication.get(k) or "").strip() for k, _ in PUBLICATION
                          if str(publication.get(k) or "").strip()}
    out[STRAIN] = str(saved.get(STRAIN) or "").strip()
    return out


def check(given: dict, parts: tuple[str, ...]) -> tuple[dict, list[dict]]:
    """What ``given`` states of ``parts``, cleaned, and what is wrong with it:
    ``(stated, problems)``, each problem ``{part, row, field, say}``.

    A row with nothing in it is dropped. A row that says anything names the
    person. A DOI is given as the identifier alone ("10.22427/NIEHS-12"); the
    address form is taken and reduced to it."""
    stated: dict = {}
    problems: list[dict] = []
    for roster in ROSTERS:
        if roster not in parts:
            continue
        rows = []
        for row in given.get(roster) or []:
            if not isinstance(row, dict):
                continue
            clean = {k: " ".join(str(row.get(k) or "").split()) for k in PERSON}
            if not any(clean.values()):
                continue
            if not clean["name"]:
                problems.append({"part": roster, "row": len(rows), "field": "name",
                                 "say": f"Row {len(rows) + 1} of the {roster} names no person."})
            rows.append(clean)
        names = [r["name"].lower() for r in rows if r["name"]]
        for name in sorted({n for n in names if names.count(n) > 1}):
            first = next(r["name"] for r in rows if r["name"].lower() == name)
            problems.append({"part": roster, "row": None, "field": "name",
                             "say": f"{first} is listed twice among the {roster}."})
        stated[roster] = rows
    if "publication" in parts:
        raw = given.get("publication") if isinstance(given.get("publication"), dict) else {}
        publication = {}
        for key, label in PUBLICATION:
            value = " ".join(str(raw.get(key) or "").split())
            if key == "doi" and value:
                value = _DOI_PREFIX.sub("", value)
                if not _DOI.match(value):
                    problems.append({"part": "publication", "row": None, "field": "doi",
                                     "say": f'"{value}" is not a DOI. A DOI begins with "10.", '
                                            'then the publisher\'s number, a slash and the '
                                            'item, for example 10.22427/NIEHS-12.'})
            if value:
                publication[key] = value
        stated["publication"] = publication
    if STRAIN in parts:
        stated[STRAIN] = " ".join(str(given.get(STRAIN) or "").split())
    return stated, problems


def record(dtxsid: str, given: dict, store, *, parts: tuple[str, ...]) -> dict:
    """Record what a person states of the report's details.

    Only ``parts`` are taken from ``given``; every other part of the file
    stays as it is (a collaborator list a tool recorded, a part that is not
    this session's to state). Raises ``InvalidDetails`` and writes nothing
    when anything stated is wrong. Returns ``{"details", "changed",
    "version"}``; a save that changes nothing writes nothing."""
    from pipeline.session_store import archive_document
    from rendering.front_matter import clean_front_matter

    stated, problems = check(given if isinstance(given, dict) else {}, parts)
    if problems:
        raise InvalidDetails(problems)
    saved = store.read_json(dtxsid, FILE)
    saved = saved if isinstance(saved, dict) else {}
    merged = clean_front_matter({**saved, **stated})
    if merged == clean_front_matter(saved):
        return {"details": _shape(merged), "changed": False, "version": None}
    version = None
    if saved:
        _, version = archive_document(dtxsid, HISTORY_KEY, saved)
    store.write_json(dtxsid, FILE, merged)
    logger.info("%s: report details recorded (%s)", dtxsid, ", ".join(parts))
    return {"details": _shape(merged), "changed": True, "version": version}


def printed(details: dict) -> dict:
    """The lines the report prints from the details: ``{"authors": [...],
    "contributors": [...], "publication": [{"label", "value"}]}`` — the same
    lines ``rendering.front_matter`` gives every surface."""
    from rendering.front_matter import build_authors, build_contributors

    return {
        "authors": (build_authors(details) or {}).get("paragraphs", []),
        "contributors": (build_contributors(details) or {}).get("paragraphs", []),
        "publication": [{"key": key, "label": label,
                         "value": (details.get("publication") or {}).get(key) or None}
                        for key, label in PUBLICATION],
    }
