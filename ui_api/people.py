"""
ui_api/people.py — the people of this installation, the steps of a study or
report each is assigned, and who did what (ADR-0044; the core is
``workflow.people`` and ``common.actor``).

Rudimentary on purpose: a person picks their name and an assignment refuses
nobody. Always on: there is no switch (``enabled`` in the answers is kept for
the front end and is always true).
"""

from __future__ import annotations

from ui_api.sessions import existing_session
from ui_api.studies import StudyRefusal

WHAT_SAY = ("Each step of building and approving the report can be assigned to a person. An "
            "assignment says who is expected to do the step; it stops nobody. Whoever does a "
            "step is recorded with it, and the page shows where someone other than the "
            "assigned person acted.")
IDENTITY_SAY = ("A person says who they are by picking their name at the top of the page. "
                "Nothing checks it: this keeps track, it does not protect.")


def _refuse(error) -> StudyRefusal:
    status = {"person_exists": 409, "person_unknown": 404, "person_recorded": 409}.get(error.code, 422)
    return StudyRefusal(error.code, str(error), status, {})


def state() -> dict:
    """Whether people are kept track of here, who is on the list, and who the
    request says is acting."""
    from common.actor import current_person
    from workflow import people

    return {"enabled": True, "say": IDENTITY_SAY, "people": people.people(),
            "me": current_person()}


def add_person(name: str) -> dict:
    from workflow import people

    try:
        made = people.add_person(name)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "person": made, "say": f"{made['name']} is on the list."}


def set_active(person_id: str, active: bool) -> dict:
    from workflow import people

    try:
        who = people.set_active(person_id, active)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "person": who,
            "say": (f"{who['name']} can be picked and assigned again." if active else
                    f"{who['name']} can no longer be picked or assigned. What they did stays "
                    "recorded under their name.")}


ADMIN_SAY = ("Everyone on the list, with what the studies record of each. A name is corrected, "
             "set aside or brought back here. A name that no study's record names can be removed; "
             "one that a record names stays, and can be set aside. Nothing checks who opens this "
             "page: this keeps track, it does not protect.")


def admin() -> dict:
    """Everyone on the list with what the studies record of each, for the
    page that manages them."""
    from workflow import people

    seen = people.recorded()
    rows = []
    for p in people.people():
        mine = seen.get(p["id"])
        rows.append({**p, "active": p.get("active", True),
                     "assigned": len(mine["assigned"]) if mine else 0,
                     "assigned_in": sorted({a["study"] for a in mine["assigned"]}) if mine else [],
                     "acts": mine["acts"] if mine else 0, "last_at": mine["last_at"] if mine else None,
                     "removable": mine is None})
    return {"say": ADMIN_SAY, "people": rows}


def rename(person_id: str, name: str) -> dict:
    from workflow import people

    try:
        who = people.rename(person_id, name)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "person": who,
            "say": f"The name is now {who['name']}. What was already recorded keeps the name it was recorded under."}


def remove(person_id: str) -> dict:
    from workflow import people

    try:
        who = people.remove(person_id)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "person": who, "say": f"{who['name']} is no longer on the list."}


#: The page of a study each step is done on (the page's address under the
#: study).  The checking of the citations is done on the written sections'
#: page, beside the text.
PAGE_OF_STEP = {
    "facts": "facts", "definition": "definition", "files": "files", "dataset": "dataset",
    "method": "pins", "process": "process", "writing": "writing", "citations": "writing",
    "references": "references", "setup": "setup", "sections": "review", "release": "handoff",
}


def _step_say(step: dict) -> str:
    who, last = step["assigned"], step["last"]
    if not who and not last:
        return "Assigned to nobody; nothing done yet."
    parts = [f"Assigned to {who['name']}." if who else "Assigned to nobody."]
    if last:
        doer = (last.get("person") or {}).get("name") or "nobody in particular"
        parts.append(f"Last act by {doer}.")
    if step["by_others"]:
        n = step["by_others"]
        parts.append(f"{n} act{'' if n == 1 else 's'} by someone other than {who['name']}.")
    return " ".join(parts)


def responsibilities(dtxsid: str) -> dict:
    """Each step of the study or report: who is assigned, who acted, and the
    list of acts, the latest first."""
    from common.actor import current_person
    from workflow import people

    existing_session(dtxsid)
    found = people.standing(dtxsid)
    steps = [{**s, "page": PAGE_OF_STEP.get(s["key"]), "state_say": _step_say(s)}
             for s in found["steps"]]
    open_steps = len(found["unassigned"])
    return {"id": dtxsid, "enabled": True, "what_say": WHAT_SAY, "identity_say": IDENTITY_SAY,
            "say": ("Every step is assigned." if not open_steps else
                    f"{open_steps} of {len(steps)} steps are assigned to nobody."),
            "me": current_person(),
            "people": [p for p in people.people() if p.get("active", True)],
            "steps": steps, "acts": found["acts"][:1000], "acts_total": len(found["acts"])}


def assign(dtxsid: str, step: str, person_id: str | None) -> dict:
    """Assign a step of the study or report to a person, or to nobody."""
    from workflow import people

    existing_session(dtxsid)
    try:
        held = people.assign(dtxsid, step, person_id)
    except people.PeopleError as error:
        raise _refuse(error) from error
    who = held.get(step)
    return {"ok": True,
            "say": f"Assigned to {who['name']}." if who else "The step is assigned to nobody."}
