"""
ui_api/people.py — the people of this installation, the steps of a study or
report each is assigned, and who did what (ADR-0044; the core is
``workflow.people`` and ``common.actor``).

Rudimentary on purpose: a person picks their name, an assignment refuses
nobody, and the whole of it is off unless the server was started with
``BMDX_PEOPLE`` set. Off, every read here answers ``{"enabled": false}`` and
every act is refused as not switched on.
"""

from __future__ import annotations

from ui_api.studies import StudyRefusal
from ui_api.writing import session_of

OFF_SAY = "Keeping track of people is not switched on for this server."
WHAT_SAY = ("Each step of building and approving the report can be assigned to a person. An "
            "assignment says who is expected to do the step; it stops nobody. Whoever does a "
            "step is recorded with it, and the page shows where someone other than the "
            "assigned person acted.")
IDENTITY_SAY = ("A person says who they are by picking their name at the top of the page. "
                "Nothing checks it: this keeps track, it does not protect.")


def _require_on() -> None:
    from common.actor import enabled
    if not enabled():
        raise StudyRefusal("people_off", "the user system is off", 404, {})


def _refuse(error) -> StudyRefusal:
    status = {"person_exists": 409, "person_unknown": 404}.get(error.code, 422)
    return StudyRefusal(error.code, str(error), status, {})


def state() -> dict:
    """Whether people are kept track of here, who is on the list, and who the
    request says is acting."""
    from common.actor import current_person, enabled
    from workflow import people

    if not enabled():
        return {"enabled": False, "say": OFF_SAY, "people": [], "me": None}
    return {"enabled": True, "say": IDENTITY_SAY, "people": people.people(),
            "me": current_person()}


def add_person(name: str) -> dict:
    from workflow import people

    _require_on()
    try:
        made = people.add_person(name)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "person": made, "say": f"{made['name']} is on the list."}


def set_active(person_id: str, active: bool) -> dict:
    from workflow import people

    _require_on()
    try:
        who = people.set_active(person_id, active)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "person": who,
            "say": (f"{who['name']} can be picked and assigned again." if active else
                    f"{who['name']} can no longer be picked or assigned. What they did stays "
                    "recorded under their name.")}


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
    from common.actor import current_person, enabled
    from workflow import people

    session_of(dtxsid)
    if not enabled():
        return {"id": dtxsid, "enabled": False, "say": OFF_SAY, "steps": [], "acts": []}
    found = people.standing(dtxsid)
    steps = [{**s, "state_say": _step_say(s)} for s in found["steps"]]
    open_steps = len(found["unassigned"])
    return {"id": dtxsid, "enabled": True, "what_say": WHAT_SAY, "identity_say": IDENTITY_SAY,
            "say": ("Every step is assigned." if not open_steps else
                    f"{open_steps} of {len(steps)} steps are assigned to nobody."),
            "me": current_person(),
            "people": [p for p in people.people() if p.get("active", True)],
            "steps": steps, "acts": found["acts"][:200], "acts_total": len(found["acts"])}


def assign(dtxsid: str, step: str, person_id: str | None) -> dict:
    """Assign a step of the study or report to a person, or to nobody."""
    from workflow import people

    session_of(dtxsid)
    _require_on()
    try:
        held = people.assign(dtxsid, step, person_id)
    except people.PeopleError as error:
        raise _refuse(error) from error
    who = held.get(step)
    return {"ok": True,
            "say": f"Assigned to {who['name']}." if who else "The step is assigned to nobody."}
