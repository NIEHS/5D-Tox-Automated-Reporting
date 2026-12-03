"""
document_model.session_definition — the report definition a person creates
for a study, kept with the study.

A report's definition used to follow from its chemical: the definition
written for the DTXSID when there was one (the published books'), else the
proposed standard.  A new report now assumes neither (the maintainer,
2026-12-02): it starts from the **basic layout** — the front matter, the
Background, the Materials and Methods, the Results, the Summary and the
References — and a person says **which sections it has**: the parts of the
Results, the appendices, the optional front-matter pages.  Order and titles
are the layout's.

    catalog()                    every section a report may have, with whether
                                 the basic layout has it
    stated(dtxsid)               what a study states: {"sections": [...]} or None
    record(dtxsid, sections)     state it (report_definition.json)
    raw(statement)               the definition that statement makes: the
                                 layout with the sections left out removed

The definition is an ordinary one (document_definition, ADR-0029): it
``extends`` the layout and ``remove``s what was not chosen, so everything that
reads a definition reads this one unchanged.  Its name is
``sessions/<session id>``; ``document_definition.current_definition_name``
gives it before anything keyed to the chemical, and a study of a report over
several studies reads its report's.

A section whose data never arrives is left out of the report as before: the
choice says what the report may have, the data what it does have.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

#: The study's statement, beside its other files.
FILE = "report_definition.json"
#: The name of a study's stated definition: ``sessions/<session id>``.
PREFIX = "sessions/"

#: The front-matter pages a report may leave out.  The others (the title page,
#: the contents, the authors, contributors and publication details, the
#: abstract) are every report's.
_OPTIONAL_FRONT = ("foreword", "tables-list", "figures-list", "peer-review", "acknowledgments")

#: Words for the ``${…}`` a layout title holds until a study's facts fill it.
_NEUTRAL = {"internal_dose_term": "Internal Dose", "dose_term": "Dose"}

#: What a ``requires`` condition means to a person.
_REQUIRES_SAY = {"inhaled": "Printed for an inhalation study."}


class InvalidDefinition(ValueError):
    """What was stated cannot be a report's definition; ``problems`` says why."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def layout_name() -> str:
    """The definition every created definition extends: the application's
    full grammar, from which the sections not chosen are removed."""
    from document_model.document_definition import DEFAULT_DEFINITION
    return DEFAULT_DEFINITION


def _title(node: dict) -> str:
    title = str(node.get("title") or node.get("id") or "")
    return re.sub(r"\$\{(\w+)\}", lambda m: _NEUTRAL.get(m.group(1), ""), title).strip()


def _children(document: list, node_id: str) -> list[dict]:
    for entry in document:
        if not isinstance(entry, dict):
            continue
        if entry.get("id") == node_id:
            return [c for c in entry.get("children") or [] if isinstance(c, dict)]
        found = _children(entry.get("children") or [], node_id)
        if found:
            return found
    return []


def _region(document: list, region: str) -> list[dict]:
    for entry in document:
        if isinstance(entry, dict) and entry.get("region") == region:
            return [c for c in entry.get("children") or [] if isinstance(c, dict)]
    return []


def catalog() -> list[dict]:
    """Every section a report may have or leave out, in the layout's order:
    ``{id, title, group, parent, basic, note}``.  ``group``: ``front`` (the
    optional front-matter pages), ``results`` (the parts of the Results, and
    the titled parts within each: ``parent`` names the part it is within),
    ``appendix``.  ``basic``: whether the basic layout has it — the parts of
    the Results every generation of the report has had (the shared base
    grammar's); nothing else until a person adds it."""
    from document_model.document_definition import load_definition

    composed = load_definition(layout_name())
    document = composed["document"] if isinstance(composed, dict) else composed
    out = []

    def add(node: dict, group: str, basic: bool, parent: str | None = None) -> None:
        requires = node.get("requires_route") or node.get("requires")
        out.append({"id": node["id"], "title": _title(node), "group": group, "parent": parent,
                    "basic": basic,
                    "note": _REQUIRES_SAY.get(str(requires)) if requires else None})

    front = {n["id"]: n for n in _region(document, "front") if n.get("id")}
    for node_id in _OPTIONAL_FRONT:
        if node_id in front:
            add(front[node_id], "front", False)
    every = _base_ids()
    for node in _children(document, "results"):
        if not node.get("id"):
            continue
        # The titled parts within it that stand on their own: not a table,
        # and not one repeated for each tissue or study.
        within = [c for c in node.get("children") or []
                  if isinstance(c, dict) and c.get("id") and c.get("title")
                  and "${" not in str(c["title"]) and not c.get("repeat")
                  and c.get("type") != "data-table"]
        add(node, "results", node["id"] in every or any(c["id"] in every for c in within))
        for child in within:
            add(child, "results", child["id"] in every, parent=node["id"])
    for node in _region(document, "back"):
        if node.get("id"):
            add(node, "appendix", False)
    return out


def _ids(nodes) -> set[str]:
    found = set()
    for node in nodes or []:
        if isinstance(node, dict):
            if node.get("id"):
                found.add(node["id"])
            found |= _ids(node.get("children"))
    return found


def _base_ids() -> set[str]:
    """The ids of the body of the grammar every generation of the report
    extends (the root of the layout's ``extends`` chain): what "basic" means."""
    from document_model.document_definition import _read, is_extension, load_definition

    name = layout_name()
    for _ in range(20):
        own = _read(name)
        if not is_extension(own):
            break
        name = str(own["extends"])
    root = load_definition(name)
    document = root["document"] if isinstance(root, dict) else root
    return _ids(_children(document, "results"))


def basic_sections() -> list[str]:
    """The sections the basic layout has, before a person adds any."""
    return [s["id"] for s in catalog() if s["basic"]]


def check(sections) -> list[str]:
    """The sections stated, checked: each one the layout offers, once, in the
    layout's order.  Raises InvalidDefinition otherwise."""
    known = [s["id"] for s in catalog()]
    problems = []
    if not isinstance(sections, (list, tuple)) or any(not isinstance(s, str) for s in sections):
        raise InvalidDefinition(["the sections are a list of section ids"])
    unknown = sorted(set(sections) - set(known))
    if unknown:
        problems.append("not a section a report can have: " + ", ".join(unknown))
    if len(set(sections)) != len(sections):
        problems.append("a section is named twice")
    parents = {s["id"]: s["parent"] for s in catalog() if s["parent"]}
    orphans = sorted(s for s in sections if s in parents and parents[s] not in sections)
    if orphans:
        problems.append("a part is chosen without the section it is within: " + ", ".join(orphans))
    if problems:
        raise InvalidDefinition(problems)
    chosen = set(sections)
    return [s for s in known if s in chosen]


def raw(statement: dict) -> dict:
    """The definition a statement makes: the layout, with every section a
    report may leave out and this one does not have removed."""
    chosen = set(statement.get("sections") or [])
    # A section left out goes with everything within it: its parts are not
    # removed a second time.
    return {"extends": layout_name(),
            "changes": [{"remove": s["id"]} for s in catalog()
                        if s["id"] not in chosen
                        and not (s["parent"] and s["parent"] not in chosen)]}


def name_of(session: str) -> str:
    return f"{PREFIX}{session}"


def path_of(name: str) -> Path:
    """The statement a ``sessions/<id>`` definition is read from."""
    import common.paths
    from common.dtxsid import validate_dtxsid
    return common.paths.SESSIONS_DIR / validate_dtxsid(name[len(PREFIX):]) / FILE


def read(name: str) -> dict:
    """The raw definition named ``sessions/<id>`` (document_definition._read)."""
    path = path_of(name)
    if not path.is_file():
        raise FileNotFoundError(f"no report definition is stated at {path}")
    statement = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(statement, dict):
        raise ValueError(f"{path} does not hold a report definition")
    return raw(statement)


def stated(dtxsid: str) -> dict | None:
    """What a study states about its report's definition, or None."""
    try:
        path = path_of(name_of(dtxsid))
    except ValueError:
        return None
    if not path.is_file():
        return None
    try:
        statement = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return statement if isinstance(statement, dict) else None


def from_workbook(dtxsid: str) -> dict | None:
    """``{file, study}`` when the statement came from a report definition
    workbook (pipeline.report_definition_file), else None."""
    source = (stated(dtxsid) or {}).get("source")
    return source if isinstance(source, dict) and source.get("file") else None


def record(dtxsid: str, sections, *, by: str = "person", source: dict | None = None) -> dict:
    """State which sections the study's report has.  ``source``: the workbook
    the statement came from and the study it was brought in with
    (``{file, study}``).  Returns the statement."""
    from common.clock import now_iso

    statement = {"sections": check(sections), "layout": layout_name(),
                 "recorded_at": now_iso(), "by": by}
    if source:
        statement["source"] = source
    path = path_of(name_of(dtxsid))
    path.write_text(json.dumps(statement, indent=2) + "\n", encoding="utf-8")
    return statement
