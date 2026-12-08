"""
common/actor.py — the person an act is done as (ADR-0044).

A leaf, like ``common.provenance``: a front end says who is acting for the
length of one request (``acting_as``), and whatever records an act reads it
(``current_person``).  The core never asks who MAY act; it only records who
did.  Outside a request, and wherever the user system is switched off, there
is no person and every record reads as it did before.

``enabled()`` is the switch: the environment variable ``BMDX_PEOPLE`` set when
the server starts.  Off unless set.
"""

from __future__ import annotations

import contextlib
import contextvars
import os

_person: contextvars.ContextVar[dict | None] = contextvars.ContextVar("bmdx_person", default=None)


def enabled() -> bool:
    """Whether this process keeps track of people."""
    return os.environ.get("BMDX_PEOPLE", "").strip().lower() in ("1", "on", "true", "yes")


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
