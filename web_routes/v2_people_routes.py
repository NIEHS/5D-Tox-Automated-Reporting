"""
web_routes/v2_people_routes.py — people, assignments and the record of acts
(ADR-0044): the routes of ``ui_api.people``.

Always on.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2", "people"])


@router.get("/people")
def api_v2_people():
    """Whether people are kept track of, and who is on the list."""
    from ui_api.people import state
    return JSONResponse(state())


class PersonToAdd(BaseModel):
    name: str


@router.post("/people")
def api_v2_add_person(body: PersonToAdd):
    """Add a person to the list."""
    from ui_api.people import add_person
    return JSONResponse(add_person(body.name))


class PersonActive(BaseModel):
    active: bool


@router.put("/people/{person_id}")
def api_v2_set_person_active(person_id: str, body: PersonActive):
    """Say whether a person can still be picked and assigned."""
    from ui_api.people import set_active
    return JSONResponse(set_active(person_id, body.active))


@router.get("/admin/people")
def api_v2_admin_people():
    """Everyone on the list, with what the studies record of each."""
    from ui_api.people import admin
    return JSONResponse(admin())


@router.put("/people/{person_id}/name")
def api_v2_rename_person(person_id: str, body: PersonToAdd):
    """Correct a person's name."""
    from ui_api.people import rename
    return JSONResponse(rename(person_id, body.name))


@router.delete("/people/{person_id}")
def api_v2_remove_person(person_id: str):
    """Take a name off the list: only one that no study's record names."""
    from ui_api.people import remove
    return JSONResponse(remove(person_id))


@router.get("/studies/{dtxsid}/responsibilities")
def api_v2_responsibilities(dtxsid: str):
    """Who is assigned each step, and who did what."""
    from ui_api.people import responsibilities
    return JSONResponse(responsibilities(dtxsid))


class StepAssignment(BaseModel):
    """The person a step is assigned to; null: nobody."""
    person: str | None = None


@router.put("/studies/{dtxsid}/responsibilities/{step}")
def api_v2_assign_step(dtxsid: str, step: str, body: StepAssignment):
    """Assign a step to a person, or to nobody."""
    from ui_api.people import assign
    return JSONResponse(assign(dtxsid, step, body.person))
