"""
workflow/people.py — who works on a report: the people, the steps each is
assigned, and the record of who did what (ADR-0044; a first, rudimentary
version of docs/plans/user-system-plan.md, stage 1 with assignments).

Three things, each a plain file:

  * the PEOPLE of this installation: ``_people.json`` at the root of the
    sessions store.  A person is a name with an id that never changes and a
    mark for active or not.  Nobody a record names is ever deleted; a name
    nothing names yet (a name added by mistake) can be taken off the list.
  * the ASSIGNMENTS of a study or report: ``responsibilities.json`` in its
    session, ``{step: person}``.  The steps are ``STEPS``: the building steps
    and the approval steps of the workflow.
  * the ACTS of a study or report: ``acts.jsonl`` in its session, one line per
    changing act that went through a front end: when, who, which step, what,
    and what it was about (the file, the section, the reference).

Which step a request is an act of, and what its address says it is about, is
knowledge of the routes and lives with them (web_routes.act_recording); this
module records what it is handed.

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
import uuid
from pathlib import Path

from common.session_files import read_json_or, session_folder, write_json_file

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

class PeopleError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _root() -> Path:
    from common.paths import SESSIONS_DIR
    return Path(SESSIONS_DIR)


# ---------------------------------------------------------------------------
# The people
# ---------------------------------------------------------------------------

def people() -> list[dict]:
    """Everyone on the list, in the order they were added."""
    blob = read_json_or(_root() / PEOPLE_FILE, {})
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
    write_json_file(_root() / PEOPLE_FILE, {"people": [*listed, new]})
    return new


def set_active(person_id: str, active: bool) -> dict:
    listed = people()
    for p in listed:
        if p["id"] == person_id:
            p["active"] = bool(active)
            write_json_file(_root() / PEOPLE_FILE, {"people": listed})
            return p
    raise PeopleError("person_unknown", "There is no such person on the list.")


def rename(person_id: str, name: str) -> dict:
    """Correct a person's name.  What is already recorded keeps the name it
    was recorded under; an assignment shows the name as it is now."""
    name = " ".join(str(name or "").split())
    if not name:
        raise PeopleError("person_name_missing", "A person has a name.")
    listed = people()
    if any(p["id"] != person_id and p["name"].casefold() == name.casefold() for p in listed):
        raise PeopleError("person_exists", f"{name} is already on the list.")
    for p in listed:
        if p["id"] == person_id:
            p["name"] = name
            write_json_file(_root() / PEOPLE_FILE, {"people": listed})
            return p
    raise PeopleError("person_unknown", "There is no such person on the list.")


def recorded() -> dict[str, dict]:
    """What the studies of this installation record of each person, by id:
    the steps assigned (``{"study", "step"}`` each), the number of acts and
    the time of the last one.  Read from every study's folder, so it is the
    answer of the moment it is asked."""
    out: dict[str, dict] = {}

    def of(person_id) -> dict:
        return out.setdefault(str(person_id), {"assigned": [], "acts": 0, "last_at": None})

    root = _root()
    folders = sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []
    for folder in folders:
        try:
            held, done = assignments(folder.name), acts(folder.name)
        except ValueError:                        # not a study's folder
            continue
        for step, a in held.items():
            of(a.get("person"))["assigned"].append({"study": folder.name, "step": step})
            if isinstance(a.get("by"), dict) and a["by"].get("id"):
                of(a["by"]["id"])                 # the person who assigned is named by the record
        for a in done:
            who = (a.get("person") or {}).get("id")
            if who:
                entry = of(who)
                entry["acts"] += 1
                entry["last_at"] = max(entry["last_at"] or "", str(a.get("at") or "")) or None
    return out


def remove(person_id: str) -> dict:
    """Take a name off the list: only one that no study's record names."""
    listed = people()
    who = next((p for p in listed if p["id"] == person_id), None)
    if who is None:
        raise PeopleError("person_unknown", "There is no such person on the list.")
    if person_id in recorded():
        raise PeopleError("person_recorded", f"{who['name']} is named by a study's record.")
    write_json_file(_root() / PEOPLE_FILE, {"people": [p for p in listed if p["id"] != person_id]})
    return who


# ---------------------------------------------------------------------------
# The assignments of a study or report
# ---------------------------------------------------------------------------

def assignments(dtxsid: str) -> dict[str, dict]:
    blob = read_json_or(session_folder(dtxsid) / ASSIGNMENTS_FILE, {})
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
    write_json_file(session_folder(dtxsid) / ASSIGNMENTS_FILE, {"steps": held})
    return held


# ---------------------------------------------------------------------------
# The acts
# ---------------------------------------------------------------------------

def record_act(dtxsid: str, *, step: str | None, act: str, method: str, path: str,
               about: list[dict] | None = None) -> None:
    """Append one act to the study's list, as the person acting (or nobody).
    ``about``: the things the act was about (``{"kind", "name"}`` each)."""
    from common.actor import current_person
    from common.clock import now_iso

    folder = session_folder(dtxsid)
    if not folder.is_dir():
        return                                    # the act removed the study, or made none
    line = {"at": now_iso(), "person": current_person(), "step": step, "act": act,
            "about": list(about or []), "method": method, "path": path}
    with open(folder / ACTS_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def acts(dtxsid: str) -> list[dict]:
    out = []
    try:
        lines = (session_folder(dtxsid) / ACTS_FILE).read_text(encoding="utf-8").splitlines()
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
