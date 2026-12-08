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
    try:
        yield
    finally:
        _person.reset(token)
