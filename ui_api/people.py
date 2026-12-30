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
    status = {"person_exists": 409, "person_unknown": 404, "person_recorded": 409, "role_exists": 409,
              "role_unknown": 404}.get(error.code, 422)
    return StudyRefusal(error.code, str(error), status, {})


def state() -> dict:
    """Whether people are kept track of here, who is on the list, and who the
    request says is acting."""
    from common.actor import current_person
    from workflow import people

    from workflow import roles

    me = current_person()
    return {"enabled": True, "say": IDENTITY_SAY, "people": people.people(), "me": me,
            "roles_in_force": roles.in_force(),
            "my_roles": [r["name"] for r in roles.roles_of(me["id"])] if me else [],
            "may_manage": roles.manage_verdict(me)["allowed"],
            "reading": _reading(me)}


def _request_say(request: dict) -> str:
    when = str(request.get("at") or "")[:16].replace("T", " ") + " UTC"
    if request.get("mailed"):
        return (f"A request for a role was sent to the administrators ({when}), naming "
                f"{request.get('name')}. Nothing can be seen under this name until a role is given.")
    return (f"A request for a role is recorded ({when}) and is listed on the administrators' page. "
            f"No message could be sent: {request.get('why_not')}. An administrator is to be told "
            "another way.")


def _reading(me: dict | None) -> dict:
    """Whether whoever asks may see anything, and, for a person with no role,
    the request for one as it stands."""
    from ui_api.refusals import say as refusal_say
    from workflow import role_requests, roles

    sees = roles.read_verdict(me)
    out = {"allowed": sees["allowed"], "code": sees["code"],
           "say": None if sees["allowed"] else refusal_say(sees["code"], **sees["details"]),
           "request": None}
    if sees["code"] == "no_role_yet":
        request = role_requests.requests().get(me["id"])
        out["request"] = {**request, "say": _request_say(request)} if request else None
    return out


def ask_for_a_role(admin_page: str = "") -> dict:
    """The person acting asks for a role: recorded, and sent to the addresses
    the administrators stated."""
    from common.actor import current_person
    from workflow import people, role_requests

    me = current_person()
    if me is None:
        raise StudyRefusal("no_name_picked", "no_name_picked", 403, {})
    try:
        request = role_requests.ask(me, admin_page)
    except people.PeopleError as error:
        raise StudyRefusal(error.code, str(error), 409, {}) from error
    return {"ok": True, "request": {**request, "say": _request_say(request)}, "say": _request_say(request)}


def set_request_addresses(addresses: list[str]) -> dict:
    from workflow import people, role_requests

    _managing()
    try:
        kept = role_requests.set_addresses(addresses)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "addresses": kept,
            "say": (f"A request for a role is sent to: {', '.join(kept)}." if kept else
                    "No address is stated: a request for a role is recorded and not sent.")}


def add_person(name: str) -> dict:
    from workflow import people

    try:
        made = people.add_person(name)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "person": made, "say": f"{made['name']} is on the list."}


def _managing() -> None:
    """Refuse unless the person acting may manage the people and the roles."""
    from common.actor import current_person
    from workflow import roles

    may = roles.manage_verdict(current_person())
    if not may["allowed"]:
        raise StudyRefusal(may["code"], may["code"], 403, may["details"])


def set_active(person_id: str, active: bool) -> dict:
    from workflow import people

    _managing()

    try:
        who = people.set_active(person_id, active)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "person": who,
            "say": (f"{who['name']} can be picked and assigned again." if active else
                    f"{who['name']} can no longer be picked or assigned. What they did stays "
                    "recorded under their name.")}


ADMIN_SAY = ("Everyone on the list, with the roles each holds and what the studies record of each. "
             "A name is corrected, set aside or brought back here. A name that no study's record "
             "names can be removed; one that a record names stays, and can be set aside.")
ROLES_SAY = ("A role is a set of steps a person may work on. A person may hold several. Everybody "
             "still sees everything: a role limits what is changed, never what is seen. A name is "
             "picked, not proven, so the roles keep a person from working on the wrong step by "
             "mistake; they do not protect.")


def _force_say() -> str:
    from workflow import roles

    if not roles.in_force():
        return ("The roles are not in force: nobody active holds one, so anybody may see and work on "
                "everything. They come into force when the first role is given; from then on a name "
                "with no role sees nothing. The first role to give is Administrator, to whoever "
                "manages this page.")
    admins = roles.administrators()
    return ("The roles are in force: a change to a step is made by a person whose roles it is within. "
            + (f"The people and the roles are managed by {roles._names(admins)}." if admins else
               "Nobody active is an administrator, so anybody may manage the people and the roles."))


def admin() -> dict:
    """Everyone on the list with what the studies record of each, for the
    page that manages them."""
    from workflow import people

    from common.actor import current_person
    from workflow import roles

    from workflow import role_requests

    seen, holds, asked = people.recorded(), roles.held(), role_requests.waiting()
    rows = []
    for p in people.people():
        mine = seen.get(p["id"])
        rows.append({**p, "active": p.get("active", True), "roles": holds.get(p["id"], []),
                     "asked": asked.get(p["id"]),
                     "assigned": len(mine["assigned"]) if mine else 0,
                     "assigned_in": sorted({a["study"] for a in mine["assigned"]}) if mine else [],
                     "acts": mine["acts"] if mine else 0, "last_at": mine["last_at"] if mine else None,
                     "removable": mine is None})
    listed = roles.roles()
    for r in listed:
        r["held_by"] = sum(1 for mine in holds.values() if r["id"] in mine)
    return {"say": ADMIN_SAY, "people": rows, "roles": listed, "roles_say": ROLES_SAY,
            "steps": [{"key": s["key"], "title": s["title"], "kind": s["kind"]} for s in people.STEPS],
            "in_force": roles.in_force(), "force_say": _force_say(),
            "may_manage": roles.manage_verdict(current_person())["allowed"],
            "request_to": role_requests.addresses(), "mail_set_up": role_requests.mail_is_set_up(),
            "mail_say": ("A person who picks a name that holds no role sees nothing, and a request "
                         "for a role is sent to these addresses, naming the person."
                         + ("" if role_requests.mail_is_set_up() else
                            " This server has no mail server stated (BMDX_SMTP_HOST), so nothing is "
                            "sent yet: a request is recorded and marked in the list of people."))}


def give_roles(person_id: str, role_ids: list[str]) -> dict:
    from workflow import people, roles

    _managing()
    # the first role given brings the roles into force: it makes somebody an
    # administrator, or whoever gave it could be left with nobody to ask
    if not roles.in_force() and not any(r["admin"] for r in roles.roles() if r["id"] in (role_ids or [])):
        if role_ids:
            raise StudyRefusal("first_role_is_administrator", "first_role_is_administrator", 409, {})
    try:
        mine = roles.give(person_id, role_ids)
    except people.PeopleError as error:
        raise _refuse(error) from error
    name = people.person(person_id)["name"]
    return {"ok": True, "roles": mine,
            "say": (f"{name} holds: {', '.join(r['name'] for r in mine)}." if mine else
                    f"{name} holds no role.")}


def add_role(name: str, steps: list[str], admin: bool) -> dict:
    from workflow import people, roles

    _managing()
    try:
        made = roles.add_role(name, steps, admin)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "role": made, "say": f"The role {made['name']} is on the list."}


def change_role(role_id: str, name: str | None, steps: list[str] | None, admin: bool | None) -> dict:
    from workflow import people, roles

    _managing()
    try:
        role = roles.change_role(role_id, name=name, steps=steps, admin=admin)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "role": role, "say": f"The role {role['name']} is changed."}


def remove_role(role_id: str) -> dict:
    from workflow import people, roles

    _managing()
    try:
        gone = roles.remove_role(role_id)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "role": gone,
            "say": f"The role {gone['name']} is no longer on the list. Whoever held it no longer does."}


def rename(person_id: str, name: str) -> dict:
    from workflow import people

    _managing()
    try:
        who = people.rename(person_id, name)
    except people.PeopleError as error:
        raise _refuse(error) from error
    return {"ok": True, "person": who,
            "say": f"The name is now {who['name']}. What was already recorded keeps the name it was recorded under."}


def remove(person_id: str) -> dict:
    from workflow import people

    _managing()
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
    from ui_api.refusals import say as refusal_say
    from workflow import roles

    def mine(step: str) -> dict:
        may = roles.verdict(current_person(), step)
        return {"allowed": may["allowed"],
                "say": None if may["allowed"] else refusal_say(may["code"], **may["details"])}

    steps = [{**s, "page": PAGE_OF_STEP.get(s["key"]), "state_say": _step_say(s),
              "mine": mine(s["key"]), "within": [p["name"] for p in roles.within(s["key"])]}
             for s in found["steps"]]
    open_steps = len(found["unassigned"])
    return {"id": dtxsid, "enabled": True, "what_say": WHAT_SAY, "identity_say": IDENTITY_SAY,
            "say": ("Every step is assigned." if not open_steps else
                    f"{open_steps} of {len(steps)} steps are assigned to nobody."),
            "me": current_person(), "roles_in_force": roles.in_force(),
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
