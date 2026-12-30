"""
workflow/roles.py — roles: what a person may work on (ADR-0044, amended
2026-12-30; the lighter of the two forms in ``docs/plans/user-system-plan.md``).

  * a ROLE is a named bundle of the workflow's steps (``workflow.people.STEPS``),
    written by an administrator; it may also carry the managing of the people
    and the roles themselves (``admin``).  The roles are configuration: the
    list this module starts from (the kinds of expertise of the pre-flight
    checklist) is a first draft, to be corrected on the admin page.
  * a PERSON HOLDS roles, on every study and report of this installation.
  * the roles are IN FORCE once an active person holds one.  Until then
    everything is as it was: anybody may do anything.  In force, a changing
    act on a step is within a person's roles, or it is refused with who the
    step is within the roles of.  Whoever holds a role sees everything; a
    person with no role, and nobody in particular, see nothing
    (``read_verdict``) and a role is asked for (``workflow.role_requests``).

``_roles.json`` at the root of the session store holds both.  Nothing here
proves who a person is: a name is still picked, not signed in.  The roles keep
a person from working on the wrong step by mistake; they do not protect
(``project_access_control_deferred``).  The check itself is asked for by the
server's people middleware (``verdict``); the core steps never ask who may.
"""

from __future__ import annotations

import uuid

from common.session_files import read_json_or, write_json_file
from workflow import people
from workflow.people import PeopleError, STEP_KEYS, STEPS

ROLES_FILE = "_roles.json"

#: The roles an installation starts from: the kinds of expertise of the
#: pre-flight checklist, each with the steps it works on.  A first draft.
STARTING_ROLES: tuple[dict, ...] = (
    {"id": "administrator", "name": "Administrator", "admin": True, "steps": list(STEP_KEYS),
     "say": "Manages the people and the roles, and may work on every step."},
    {"id": "every-step", "name": "Every step", "admin": False, "steps": list(STEP_KEYS),
     "say": "May work on every step; does not manage the people or the roles."},
    {"id": "data-handling", "name": "Data handling", "admin": False,
     "steps": ["files", "dataset"],
     "say": "The data files: bringing them in, checking them, combining them."},
    {"id": "study-conduct", "name": "Study conduct", "admin": False, "steps": ["facts"],
     "say": "The facts of the study as the protocol states them."},
    {"id": "statistics-genomics", "name": "Statistics and genomics", "admin": False,
     "steps": ["method", "process"],
     "say": "The analysis method and the run of the analysis."},
    {"id": "toxicology", "name": "Toxicology", "admin": False,
     "steps": ["writing", "citations", "references"],
     "say": "The text and its sources, and the checking of the citations and references."},
    {"id": "report-policy", "name": "Report policy", "admin": False,
     "steps": ["definition", "setup"],
     "say": "The report definition and the report's details."},
    {"id": "accountable-author", "name": "Accountable author", "admin": False,
     "steps": ["sections", "release"],
     "say": "Approving the sections and handing the report out."},
)


def _read() -> dict:
    blob = read_json_or(people._root() / ROLES_FILE, {})
    return blob if isinstance(blob, dict) else {}


_KEEP = object()


def _write(listed: list[dict], held: dict[str, list[str]], *, request_to=_KEEP, requests=_KEEP) -> None:
    """Save the roles and who holds them; the addresses and the requests for a
    role (``workflow.role_requests``) are kept as they are unless given."""
    was = _read()
    people._root().mkdir(parents=True, exist_ok=True)
    write_json_file(people._root() / ROLES_FILE, {
        "roles": listed, "held": held,
        "request_to": was.get("request_to") or [] if request_to is _KEEP else (request_to or []),
        "requests": was.get("requests") or {} if requests is _KEEP else (requests or {})})


def roles() -> list[dict]:
    """The roles, in the order they were written; the starting ones until an
    administrator changes the list."""
    listed = _read().get("roles")
    if not isinstance(listed, list):
        listed = [dict(r) for r in STARTING_ROLES]
    return [{"id": str(r["id"]), "name": str(r["name"]), "say": str(r.get("say") or ""),
             "admin": bool(r.get("admin")),
             "steps": [s for s in STEP_KEYS if s in (r.get("steps") or [])]}
            for r in listed if isinstance(r, dict) and r.get("id") and r.get("name")]


def held() -> dict[str, list[str]]:
    """The ids of the roles each person holds, by the person's id.  A role
    that is no longer on the list is held by nobody."""
    known = {r["id"] for r in roles()}
    raw = _read().get("held")
    return {str(who): [r for r in mine if r in known]
            for who, mine in (raw if isinstance(raw, dict) else {}).items() if isinstance(mine, list)}


def roles_of(person_id: str | None) -> list[dict]:
    mine = held().get(str(person_id), [])
    return [r for r in roles() if r["id"] in mine]


def _clean(name, steps) -> tuple[str, list[str]]:
    name = " ".join(str(name or "").split())
    if not name:
        raise PeopleError("role_name_missing", "A role has a name.")
    unknown = [s for s in (steps or []) if s not in STEP_KEYS]
    if unknown:
        raise PeopleError("step_unknown", f"There is no step {unknown[0]!r}.")
    return name, [s for s in STEP_KEYS if s in (steps or [])]


def add_role(name: str, steps: list[str] | None = None, admin: bool = False, say: str = "") -> dict:
    name, steps = _clean(name, steps)
    listed = roles()
    if any(r["name"].casefold() == name.casefold() for r in listed):
        raise PeopleError("role_exists", f"There is already a role {name}.")
    new = {"id": "r" + uuid.uuid4().hex[:8], "name": name, "say": " ".join(str(say or "").split()),
           "admin": bool(admin), "steps": steps}
    _write([*listed, new], held())
    return new


def change_role(role_id: str, *, name: str | None = None, steps: list[str] | None = None,
                admin: bool | None = None) -> dict:
    listed, mine = roles(), held()
    for r in listed:
        if r["id"] == role_id:
            new_name, new_steps = _clean(r["name"] if name is None else name,
                                         r["steps"] if steps is None else steps)
            if any(o["id"] != role_id and o["name"].casefold() == new_name.casefold() for o in listed):
                raise PeopleError("role_exists", f"There is already a role {new_name}.")
            r.update(name=new_name, steps=new_steps, admin=r["admin"] if admin is None else bool(admin))
            _write(listed, mine)
            return r
    raise PeopleError("role_unknown", "There is no such role.")


def remove_role(role_id: str) -> dict:
    """Take a role off the list.  Whoever held it no longer does."""
    listed = roles()
    gone = next((r for r in listed if r["id"] == role_id), None)
    if gone is None:
        raise PeopleError("role_unknown", "There is no such role.")
    _write([r for r in listed if r["id"] != role_id],
           {who: [r for r in mine if r != role_id] for who, mine in held().items()})
    return gone


def give(person_id: str, role_ids: list[str]) -> list[dict]:
    """Say which roles a person holds (all of them at once; none: no role)."""
    if people.person(person_id) is None:
        raise PeopleError("person_unknown", "There is no such person on the list.")
    known = {r["id"] for r in roles()}
    unknown = [r for r in (role_ids or []) if r not in known]
    if unknown:
        raise PeopleError("role_unknown", "There is no such role.")
    mine = held()
    mine[person_id] = [r["id"] for r in roles() if r["id"] in role_ids]
    if not mine[person_id]:
        del mine[person_id]
    _write(roles(), mine)
    return roles_of(person_id)


# ---------------------------------------------------------------------------
# What the roles allow: derived, never stored
# ---------------------------------------------------------------------------

def _active_holders() -> dict[str, list[dict]]:
    """The roles of each ACTIVE person who holds any, by the person's id."""
    by_id = {r["id"]: r for r in roles()}
    active = {p["id"] for p in people.people() if p.get("active", True)}
    return {who: [by_id[r] for r in mine] for who, mine in held().items() if who in active and mine}


def in_force() -> bool:
    """Whether the roles decide anything: an active person holds one."""
    return bool(_active_holders())


def administrators() -> list[dict]:
    holders = _active_holders()
    return [p for p in people.people() if any(r["admin"] for r in holders.get(p["id"], []))]


def within(step: str) -> list[dict]:
    """The active people whose roles the step is within."""
    holders = _active_holders()
    return [p for p in people.people()
            if any(r["admin"] or step in r["steps"] for r in holders.get(p["id"], []))]


def _names(found: list[dict]) -> str:
    names = [p["name"] for p in found]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def verdict(person: dict | None, step: str | None) -> dict:
    """Whether ``person`` may do a changing act of ``step`` now:
    ``{"allowed", "code", "details"}``.  A request that belongs to no step is
    asked with ``step=None``: it needs a name once the roles are in force, and
    no role."""
    if not in_force():
        return {"allowed": True, "code": None, "details": {}}
    if person is None:
        return {"allowed": False, "code": "no_name_picked", "details": {}}
    if step is None:
        return {"allowed": True, "code": None, "details": {}}
    mine = _active_holders().get(person["id"], [])
    if any(r["admin"] or step in r["steps"] for r in mine):
        return {"allowed": True, "code": None, "details": {}}
    title = next(s["title"] for s in STEPS if s["key"] == step)
    holders = within(step)
    return {"allowed": False, "code": "not_within_roles",
            "details": {"name": person["name"], "step": title,
                        "holders": (f"It is within the roles of {_names(holders)}." if holders else
                                    "It is within nobody's roles yet.")}}


def read_verdict(person: dict | None) -> dict:
    """Whether ``person`` may see anything now.  In force, a person sees once
    they hold a role; a person with none, and nobody in particular, do not."""
    if not in_force():
        return {"allowed": True, "code": None, "details": {}}
    if person is None:
        return {"allowed": False, "code": "no_name_picked", "details": {}}
    if _active_holders().get(person["id"]):
        return {"allowed": True, "code": None, "details": {}}
    return {"allowed": False, "code": "no_role_yet", "details": {"name": person["name"]}}


def manage_verdict(person: dict | None) -> dict:
    """Whether ``person`` may manage the people and the roles now.  While
    nobody active is an administrator, anybody may: there would be nobody to
    ask otherwise."""
    admins = administrators()
    if not admins or (person and any(a["id"] == person["id"] for a in admins)):
        return {"allowed": True, "code": None, "details": {}}
    return {"allowed": False, "code": "administrators_only", "details": {"admins": _names(admins)}}
