"""
workflow/people.py — who works on a report: the people, the steps each is
assigned, and the record of who did what (ADR-0044; a first, rudimentary
version of docs/plans/user-system-plan.md, stage 1 with assignments).

Three things, each a plain file:

  * the PEOPLE of this installation: ``_people.json`` at the root of the
    sessions store.  A person is a name with an id that never changes and a
    mark for active or not.  Nobody is ever deleted: a record may name them.
  * the ASSIGNMENTS of a study or report: ``responsibilities.json`` in its
    session, ``{step: person}``.  The steps are ``STEPS``: the building steps
    and the approval steps of the workflow.
  * the ACTS of a study or report: ``acts.jsonl`` in its session, one line per
    changing act that went through a front end: when, who, which step, what,
    and what it was about (the file, the section, the reference).

What this is NOT: protection.  A person says who they are by picking their
name; nothing checks it.  An assignment refuses nobody: an act by someone
else goes through and is recorded under their name.  ``standing`` derives
what the page shows (who is assigned, who acted last, whether someone other
than the assigned person acted); nothing of that is stored.

None of the three files is report content (rendering.kept_render): assigning
a step or recording an act does not put a check of the report out of date.
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

PEOPLE_FILE = "_people.json"
ASSIGNMENTS_FILE = "responsibilities.json"
ACTS_FILE = "acts.jsonl"

BUILD, APPROVE = "build", "approve"

#: The steps a person can be assigned, in the order of the workflow.
STEPS: tuple[dict, ...] = (
    {"key": "facts", "kind": BUILD, "title": "State the study facts",
     "say": "The species, the design, the dosing and the details the Methods print."},
    {"key": "definition", "kind": BUILD, "title": "Choose the report definition",
     "say": "Which definition the report is written in, and which sections it prints."},
    {"key": "files", "kind": BUILD, "title": "Bring in and check the files",
     "say": "The data files: bringing them in, checking them, saying what each one is."},
    {"key": "dataset", "kind": BUILD, "title": "Combine the files",
     "say": "Merging the checked files into the study's one dataset."},
    {"key": "method", "kind": BUILD, "title": "Choose the analysis method",
     "say": "The method every statistic and benchmark dose is computed under."},
    {"key": "process", "kind": BUILD, "title": "Run the analysis",
     "say": "Process: the statistics, the benchmark doses, the tables and the draft text."},
    {"key": "writing", "kind": BUILD, "title": "Write the text and its sources",
     "say": "The Background and the Summary, the sources added by hand, the citations placed."},
    {"key": "setup", "kind": BUILD, "title": "Fill in the report's details",
     "say": "The authors, the contributors and the publication details."},
    {"key": "citations", "kind": APPROVE, "title": "Check the citations",
     "say": "The check of the report's citations against its recorded sources."},
    {"key": "references", "kind": APPROVE, "title": "Validate the references",
     "say": "A verdict on each reference and on each sentence that cites it."},
    {"key": "sections", "kind": APPROVE, "title": "Approve the sections",
     "say": "Reading each section and approving it, reopening it, or bringing back a version."},
    {"key": "release", "kind": APPROVE, "title": "Hand the report out",
     "say": "Handing the report out as Word or LaTeX, and comparing what comes back."},
)
STEP_KEYS = tuple(s["key"] for s in STEPS)

# A changing request's path under the study, to the step it is an act of. The
# first that matches wins.
_STEP_OF_PATH: tuple[tuple[str, str], ...] = (
    (r"^facts\b", "facts"),
    (r"^pins/definition\b", "definition"),
    (r"^pins/method\b", "method"),
    (r"^(files|check)\b", "files"),
    (r"^integrate\b", "dataset"),
    (r"^process\b", "process"),
    (r"^citations/check\b", "citations"),
    (r"^(writing|sources|citations/placed)\b", "writing"),
    (r"^report-details\b", "setup"),
    (r"^references/", "references"),
    (r"^sections/", "sections"),
    (r"^handoff/", "release"),
)


class PeopleError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _root() -> Path:
    from common.paths import SESSIONS_DIR
    return Path(SESSIONS_DIR)


def _session_dir(dtxsid: str) -> Path:
    from common.dtxsid import validate_dtxsid
    return _root() / validate_dtxsid(dtxsid)


def _read(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(path: Path, blob) -> None:
    path.write_text(json.dumps(blob, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# The people
# ---------------------------------------------------------------------------

def people() -> list[dict]:
    """Everyone on the list, in the order they were added."""
    blob = _read(_root() / PEOPLE_FILE, {})
    listed = blob.get("people") if isinstance(blob, dict) else None
    return [p for p in (listed or []) if isinstance(p, dict) and p.get("id") and p.get("name")]


def person(person_id: str | None, *, active_only: bool = False) -> dict | None:
    for p in people():
        if p["id"] == person_id and (p.get("active", True) or not active_only):
            return p
    return None


def add_person(name: str) -> dict:
    from common.clock import now_iso

    name = " ".join(str(name or "").split())
    if not name:
        raise PeopleError("person_name_missing", "A person has a name.")
    listed = people()
    if any(p["name"].casefold() == name.casefold() for p in listed):
        raise PeopleError("person_exists", f"{name} is already on the list.")
    new = {"id": "p" + uuid.uuid4().hex[:8], "name": name, "active": True, "added_at": now_iso()}
    _root().mkdir(parents=True, exist_ok=True)
    _write(_root() / PEOPLE_FILE, {"people": [*listed, new]})
    return new


def set_active(person_id: str, active: bool) -> dict:
    listed = people()
    for p in listed:
        if p["id"] == person_id:
            p["active"] = bool(active)
            _write(_root() / PEOPLE_FILE, {"people": listed})
            return p
    raise PeopleError("person_unknown", "There is no such person on the list.")


# ---------------------------------------------------------------------------
# The assignments of a study or report
# ---------------------------------------------------------------------------

def assignments(dtxsid: str) -> dict[str, dict]:
    blob = _read(_session_dir(dtxsid) / ASSIGNMENTS_FILE, {})
    steps = blob.get("steps") if isinstance(blob, dict) else None
    return {k: v for k, v in (steps or {}).items() if k in STEP_KEYS and isinstance(v, dict)}


def assign(dtxsid: str, step: str, person_id: str | None) -> dict[str, dict]:
    """Assign a step to a person (None: to nobody)."""
    from common.actor import current_person
    from common.clock import now_iso

    if step not in STEP_KEYS:
        raise PeopleError("step_unknown", f"There is no step {step!r}.")
    held = assignments(dtxsid)
    if person_id is None:
        held.pop(step, None)
    else:
        who = person(person_id, active_only=True)
        if who is None:
            raise PeopleError("person_unknown", "There is no such active person on the list.")
        held[step] = {"person": who["id"], "name": who["name"], "at": now_iso(),
                      "by": current_person()}
    _write(_session_dir(dtxsid) / ASSIGNMENTS_FILE, {"steps": held})
    return held


# ---------------------------------------------------------------------------
# The acts
# ---------------------------------------------------------------------------

def step_of(tail: str) -> str | None:
    """The step a changing request is an act of; ``tail``: its path after the
    study's id."""
    tail = tail.strip("/")
    for pattern, step in _STEP_OF_PATH:
        if re.search(pattern, tail):
            return step
    return None


# A path parameter of a changing route, to the kind of thing it names.
_KIND_OF_PARAM = {"name": "file", "key": "section", "slug": "reference",
                  "placement_id": "placed citation", "run_id": "run"}
# A text the route itself names: /writing/background, /writing/summary.
_SECTION_OF_PATH = re.compile(r"^writing/(background|summary)\b")


def about_of(tail: str, path_params: dict | None = None) -> list[dict]:
    """What a changing request is about, as far as its address says: the file,
    section or reference it names.  What the act itself says
    (``common.actor.about``) is added to this by whoever records it."""
    out = [{"kind": _KIND_OF_PARAM[k], "name": str(v)}
           for k, v in (path_params or {}).items() if k in _KIND_OF_PARAM and v]
    named = _SECTION_OF_PATH.search(tail.strip("/"))
    if named:
        out.append({"kind": "section", "name": named.group(1)})
    return out


def record_act(dtxsid: str, *, step: str | None, act: str, method: str, path: str,
               about: list[dict] | None = None) -> None:
    """Append one act to the study's list, as the person acting (or nobody).
    ``about``: the things the act was about (``{"kind", "name"}`` each)."""
    from common.actor import current_person
    from common.clock import now_iso

    folder = _session_dir(dtxsid)
    if not folder.is_dir():
        return                                    # the act removed the study, or made none
    line = {"at": now_iso(), "person": current_person(), "step": step, "act": act,
            "about": list(about or []), "method": method, "path": path}
    with open(folder / ACTS_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def acts(dtxsid: str) -> list[dict]:
    out = []
    try:
        lines = (_session_dir(dtxsid) / ACTS_FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for raw in lines:
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if isinstance(line, dict):
            out.append(line)
    return out


def standing(dtxsid: str) -> dict:
    """Each step with who is assigned and who acted, derived."""
    held, done = assignments(dtxsid), acts(dtxsid)
    names = {p["id"]: p for p in people()}
    steps = []
    for s in STEPS:
        mine = [a for a in done if a.get("step") == s["key"]]
        assigned = held.get(s["key"])
        who = None
        if assigned:
            known = names.get(assigned["person"])
            who = {"id": assigned["person"], "name": (known or assigned).get("name"),
                   "active": bool((known or {}).get("active", False)), "at": assigned.get("at")}
        by: dict[str | None, dict] = {}
        for a in mine:
            p = a.get("person") or {}
            entry = by.setdefault(p.get("id"), {"id": p.get("id"), "name": p.get("name"), "acts": 0})
            entry["acts"] += 1
        others = [e for e in by.values() if who and e["id"] != who["id"]]
        steps.append({**s, "assigned": who, "acts": len(mine),
                      "last": mine[-1] if mine else None,
                      "done_by": list(by.values()),
                      "by_others": sum(e["acts"] for e in others)})
    return {"steps": steps, "acts": done[::-1],
            "unassigned": [s["key"] for s in steps if not s["assigned"]]}
