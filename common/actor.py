"""
common/actor.py — the person an act is done as (ADR-0044).

A leaf, like ``common.provenance``: a front end says who is acting for the
length of one request (``acting_as``), and whatever records an act reads it
(``current_person``).  The core never asks who MAY act; it only records who
did.  Outside a request there is no person and every record reads as it did
before.

People are always kept track of: there is no switch (the maintainer,
2026-12-08: "let's not have it turned off at all").
"""

from __future__ import annotations

import contextlib
import contextvars

_person: contextvars.ContextVar[dict | None] = contextvars.ContextVar("bmdx_person", default=None)
# What the act under way is about (a file, a section, a reference): said by
# whatever does the act, read by whatever records it.
_about: contextvars.ContextVar[list | None] = contextvars.ContextVar("bmdx_about", default=None)


def current_person() -> dict | None:
    """``{"id", "name"}`` of the person acting, or None."""
    return _person.get()


def current_name() -> str | None:
    person = _person.get()
    return person["name"] if person else None


@contextlib.contextmanager
def acting_as(person: dict | None):
    """Do what is inside as ``person`` (None: as nobody in particular)."""
    token = _person.set({"id": person["id"], "name": person["name"]} if person else None)
    said = _about.set([])
    try:
        yield
    finally:
        _about.reset(said)
        _person.reset(token)


def about(kind: str, name) -> None:
    """Say what the act under way is about: ``kind`` is "file", "section",
    "reference" …, ``name`` the thing's own name.  Outside ``acting_as`` it is
    said to nobody."""
    said = _about.get()
    if said is not None and name not in (None, ""):
        item = {"kind": kind, "name": str(name)}
        if item not in said:
            said.append(item)


_NOTHING = {"kind": "_nothing_done", "name": "1"}


def nothing_done() -> None:
    """Say that the request under way changed nothing (a dry run, a plan): it
    is then not recorded as an act."""
    said = _about.get()
    if said is not None and _NOTHING not in said:
        said.append(_NOTHING)


def was_nothing_done() -> bool:
    return _NOTHING in (_about.get() or [])


def said_about() -> list[dict]:
    """What the act under way was said to be about, in the order said."""
    return [a for a in (_about.get() or []) if a != _NOTHING]
