"""
common/session_files.py — read one of a session's JSON documents
(sessions/<DTXSID>/<name>: identity.json, animal_report.json, ...).

Absent and unreadable are different facts and are reported differently:

  * absent  → ``None``. The session has not produced that artifact yet; the
    caller decides what that means (most treat it as "not available").
  * present but unreadable (truncated write, hand edit, bad encoding) →
    ``UnreadableSessionFile``. That is a broken session, not missing data, and
    must never be quietly turned into ``{}`` — a report built over it would
    lose its chemical identity or animal counts with nothing to say why.

That strict reading is ``read_json_file`` / ``read_session_json``. A few
records are read leniently on purpose — a missing or damaged one means "none
yet" (a person's verdicts, the record of a check, a kept guess): those say so
by calling ``read_json_or`` / ``read_dict_or``, so the choice is visible at the
call and not buried in a private try/except.

``write_json_file`` is the one spelling of a record written for a person to
be able to read: indented, non-ASCII kept, a trailing newline.  It never
leaves a record half written, and it keeps the version the save replaced
(``<name>.previous``).  A lenient read of a record that is damaged all the
same uses that version, and ``fallbacks_in_use`` says so, so that a person is
told: a damaged record is never quietly read as empty and then overwritten.

SESSIONS_DIR is read from ``common.paths`` at call time, so an environment
override or a test's monkeypatch is honored, and the id goes through
``validate_dtxsid`` (the same gate as every other session path). Reading never
creates the session directory.
"""

import json
import logging
import os
import shutil
from pathlib import Path

from common import paths
from common.dtxsid import validate_dtxsid


logger = logging.getLogger(__name__)


class UnreadableSessionFile(ValueError):
    """A session JSON document exists but cannot be read or parsed. The FastAPI
    app maps it to a 422 naming the file (web_routes/background_server)."""

    def __init__(self, path: Path, cause: Exception):
        self.path = path
        self.cause = cause
        super().__init__(f"{path.parent.name}/{path.name} is unreadable: {cause}")


def session_folder(dtxsid: str) -> Path:
    """Path of sessions/<dtxsid>, with the id validated. Never created here."""
    return Path(paths.SESSIONS_DIR) / validate_dtxsid(dtxsid)


def session_file(dtxsid: str, name: str) -> Path:
    """Path of sessions/<dtxsid>/<name>, with the id validated."""
    return session_folder(dtxsid) / name


def read_json_file(path: Path):
    """``path`` parsed as JSON, ``None`` when it does not exist; raises
    UnreadableSessionFile when it exists but cannot be read or parsed."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # JSONDecodeError and UnicodeDecodeError are ValueErrors
        raise UnreadableSessionFile(path, exc) from exc


def read_session_json(dtxsid: str, name: str):
    """sessions/<dtxsid>/<name> parsed as JSON; see read_json_file."""
    return read_json_file(session_file(dtxsid, name))


#: A record's version before its last save is kept beside it under this suffix.
PREVIOUS = ".previous"


def previous_of(path) -> Path:
    """Where the version of a record before its last save is kept."""
    path = Path(path)
    return path.with_name(path.name + PREVIOUS)


def _parsed(path: Path):
    """(True, the JSON of ``path``), or (False, None) when it cannot be read
    or parsed.  The caller has checked that it exists."""
    try:
        return True, json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, None


def read_json_or(path, default=None):
    """``path`` parsed as JSON, or ``default`` when there is no such file.
    The lenient reading: for a record whose absence means "none yet".

    A record that is there and cannot be read (a save that did not finish, a
    change made outside the application) is not read as "none": the version
    kept from before its last save is used in its place (``write_json_file``
    keeps it), and ``fallbacks_in_use`` reports that it is.  Only when that is
    missing or damaged too is the answer ``default``.

    Anything a report is built from is read with ``read_json_file``, which
    refuses a damaged file."""
    path = Path(path)
    if not path.exists():
        return default
    ok, found = _parsed(path)
    if ok:
        return found
    previous = previous_of(path)
    if previous.exists():
        ok, found = _parsed(previous)
        if ok:
            logger.warning("%s/%s cannot be read; the version before its last save is used",
                           path.parent.name, path.name)
            return found
    logger.warning("%s/%s cannot be read and no earlier version is kept; read as none",
                   path.parent.name, path.name)
    return default


def read_dict_or(path, default=None):
    """``read_json_or`` for a record that is a JSON object: anything else in
    the file (a list, a bare value) is ``default`` too."""
    found = read_json_or(path, None)
    return found if isinstance(found, dict) else default


def write_json_file(path, data, *, sort_keys: bool = False) -> None:
    """Write ``data`` as a JSON record a person can read: indented by two,
    non-ASCII characters kept, one trailing newline.

    The record is never left half written: the new text is written beside it
    and put in its place in one step.  The version it replaces is kept
    (``previous_of``), so that a record found damaged later has something to
    fall back to.  A record that is itself damaged is not kept as the previous
    version (the one kept already is the last good one); a record written for
    the first time has no previous version, and one left over from an earlier
    life of the file is removed."""
    path = Path(path)
    text = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=sort_keys) + "\n"
    new = path.with_name(path.name + ".writing")
    new.write_text(text, encoding="utf-8")
    previous = previous_of(path)
    if not path.exists():
        previous.unlink(missing_ok=True)
    elif _parsed(path)[0]:
        kept = previous.with_name(previous.name + ".writing")
        shutil.copyfile(path, kept)
        os.replace(kept, previous)
    os.replace(new, path)


def fallbacks_in_use(folder) -> list[dict]:
    """The records of ``folder`` that cannot be read and are read from the
    version before their last save: ``[{"file", "previous_saved_at"}]``, by
    file name.  Derived from what is on disk every time; nothing is stored."""
    from datetime import datetime, timezone

    folder = Path(folder)
    if not folder.is_dir():
        return []
    out = []
    for previous in sorted(folder.glob(f"*{PREVIOUS}")):
        record = previous.with_name(previous.name[:-len(PREVIOUS)])
        if not record.exists() or _parsed(record)[0] or not _parsed(previous)[0]:
            continue
        saved = datetime.fromtimestamp(previous.stat().st_mtime, timezone.utc)
        out.append({"file": record.name,
                    "previous_saved_at": saved.strftime("%Y-%m-%dT%H:%M:%SZ")})
    return out
