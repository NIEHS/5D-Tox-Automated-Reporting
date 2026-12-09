"""
common/clock.py — the one place that knows what "now" is.

`now_iso()` returns the current UTC time as an ISO 8601 string; it stamps
approval times, version events, view/config saves and corpus-curation records.
`now_z()` and `iso_z(when)` are the same instant to the second with a "Z"
("2026-12-09T14:03:27Z"): the spelling a record or an answer read by a person
or a browser carries.
Kept in the dependency-free `common` package so document_model/ and
knowledge_base/ can timestamp their own files without importing pipeline/.
(pipeline/session_store re-exports it for backward compatibility.)
"""

from datetime import datetime, timezone


def now_iso() -> str:
    """Return the current UTC time as an ISO 8601 string (timezone-aware)."""
    return datetime.now(timezone.utc).isoformat()


def iso_z(when: datetime) -> str:
    """``when`` in UTC, to the second, ending in "Z": 2026-12-09T14:03:27Z."""
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_z() -> str:
    """The current UTC time, to the second, ending in "Z"."""
    return iso_z(datetime.now(timezone.utc))
