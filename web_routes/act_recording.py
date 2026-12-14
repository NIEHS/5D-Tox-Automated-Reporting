"""
web_routes/act_recording.py — a changing request, as an act of somebody.

``workflow.people`` keeps the record of who did what (ADR-0044).  What it is
handed comes from here, because it is read from the request: which step of the
workflow the address belongs to, what the address names (a file, a section, a
reference), and what the route calls the act (the first line of its
docstring).  The server's middleware calls ``record``; nothing else does.

Recording never changes the answer: ``record`` logs a failure and returns.
"""

from __future__ import annotations

import logging
import re

from common import actor
from workflow import people

logger = logging.getLogger(__name__)

#: The methods of a request that changes something.
CHANGING = ("POST", "PUT", "PATCH", "DELETE")

# A changing request's path under the study, to the step it is an act of. The
# first that matches wins.
_STEP_OF_PATH: tuple[tuple[str, str], ...] = (
    (r"^facts\b", "facts"),
    (r"^pins/definition\b", "definition"),
    (r"^pins/method\b", "method"),
    (r"^(files|check)\b", "files"),
    (r"^integrate\b", "dataset"),
    (r"^(process|run-through)\b", "process"),
    (r"^citations/check\b", "citations"),
    (r"^(writing|sources|citations/placed)\b", "writing"),
    (r"^report-details\b", "setup"),
    (r"^references/", "references"),
    (r"^coherence\b", "sections"),
    (r"^sections/", "sections"),
    (r"^handoff/", "release"),
)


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


def _act_name(request, tail: str) -> str:
    """What the route calls the act: the first line of its docstring, or the
    request itself when it has none."""
    endpoint = getattr(request.scope.get("route"), "endpoint", None)
    lines = (getattr(endpoint, "__doc__", None) or "").strip().splitlines()
    return (lines[0] if lines else f"{request.method} {tail}").rstrip(".")


def is_an_act(request, response, tail: str) -> bool:
    """Whether a request on a study is recorded: it changed something, it
    succeeded, it said nothing was done, and it is not the assigning of a step
    (which is not work on the report)."""
    return (request.method in CHANGING
            and response.status_code < 400
            and not tail.strip("/").startswith("responsibilities")
            and not actor.was_nothing_done())


def record(request, response, dtxsid: str) -> None:
    """Append the request to the study's acts, when it is one.  Called while
    the person acting is still set (inside ``actor.acting_as``)."""
    path = request.url.path
    try:
        tail = path.split(dtxsid, 1)[1]
        if not is_an_act(request, response, tail):
            return
        # what it was about: what its address names, then what the act said
        about = about_of(tail, request.scope.get("path_params"))
        about += [a for a in actor.said_about() if a not in about]
        people.record_act(dtxsid, step=step_of(tail), act=_act_name(request, tail),
                          about=about, method=request.method, path=path)
    except Exception:  # noqa: BLE001 — the record must not break the act
        logger.exception("people: the act on %s was not recorded", path)
