"""
rendering/kept_render.py — a rendered report, kept until what it is rendered
from changes.

A report's Bookshelf page, its Word document and its PDF are rendered on
request (rendering.preview_surface.render_preview), so they always show the
report as it stands; for a report over two studies that takes most of a
minute each time.  ``kept`` keeps the result beside a fingerprint of
everything the render reads, and serves it again while the fingerprint is the
same:

  * every file of the report's session and of the studies it is composed of
    (path, size, modification time), the folders of past versions, kept
    previews and model run records aside — nothing renders from them;
  * the report definition each of those sessions renders from, by the hash of
    the composed definition;
  * the code and the declared content the render runs (the first-party
    packages, templates/, profiles/, vocab/), by path, size and time.

A change to any of them gives another fingerprint and the next request
renders again.  Nothing is kept of a render that fails or is refused.  The
copies live under OUTPUT_DIR/_kept_renders/<id>/ — never in the session, so a
read of a report still writes nothing into the study's own folder.

Every form of a report (the page, the Word document, the BITS XML, the bundle,
the LaTeX project) renders from the same inputs: one data dict and one tree,
loaded from the report's sessions.  That load is most of a render, so
``kept_inputs`` keeps the loaded inputs of the last few reports in this
process, under the same fingerprint: the first form of an unchanged report
loads, the others render from what was loaded.
"""

from __future__ import annotations

import hashlib
import logging
import os
import pickle
import threading
import time
from collections import OrderedDict
from pathlib import Path

logger = logging.getLogger(__name__)

# Folders of a session no render reads.
_NOT_RENDERED_FROM = {"history", "preview", "narrative_runs", "_originals"}
# Files of a session no render reads: the record of a citation check is about
# the report, not part of it (rendering.citations_validate), and so are a
# person's verdicts on its references (rendering.reference_verdicts): giving
# one must not put the check they are read from out of date.  A model's
# reading of a citing sentence (narrative.citation_reading) is a suggestion
# shown beside them, and no part of the report either.
# Who is assigned a step and who did what (workflow.people) is about the work,
# not part of the report either.
_NOT_RENDERED_FROM_FILES = {"citations_check.json", "reference_verdicts.json",
                            "reference_readings.json",
                            # the record of a check of the report's coherence and
                            # the answers to its findings (narrative.coherence_check)
                            "coherence_check.json", "coherence_answers.json",
                            "responsibilities.json", "acts.jsonl"}
# Beside a record, the version before its last save and the text of a save
# under way (common.session_files): the record itself is what is read, and its
# own change is what counts.
_KEPT_BESIDE = (".previous", ".writing")
# What the render runs, beside the sessions.
_CODE_DIRS = ("common", "document_model", "genomics", "knowledge_base", "narrative", "pipeline",
              "rendering", "styling_export", "tables", "workflow", "templates", "profiles", "vocab")

_locks: dict[tuple[str, str], threading.Lock] = {}
_locks_guard = threading.Lock()
_code_stamp: str | None = None

# The loaded inputs of the reports rendered last, in this process:
# {(sessions root, id, view): (fingerprint, the inputs pickled)}, the most
# recently used last.  A report over two studies is some tens of megabytes
# (its figures), so only a few are held.
_INPUTS_HELD = 3
_SETTLED_NS = 2_000_000_000
_inputs: "OrderedDict[tuple[str, str, str], tuple[str, bytes]]" = OrderedDict()
_inputs_guard = threading.Lock()


def _repo() -> Path:
    return Path(__file__).resolve().parent.parent


def _stat_lines(root: Path, skip: set[str] = frozenset(),
                skip_files: set[str] = frozenset()) -> list[str]:
    lines = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip and d != "__pycache__")
        for name in sorted(filenames):
            if name in skip_files or name.endswith(_KEPT_BESIDE):
                continue
            path = Path(dirpath) / name
            try:
                st = path.stat()
            except OSError:
                continue
            lines.append(f"{path.relative_to(root)}\t{st.st_size}\t{st.st_mtime_ns}")
    return lines


def code_stamp() -> str:
    """The code and declared content this process renders with; read once."""
    global _code_stamp
    if _code_stamp is None:
        h = hashlib.sha256()
        for name in _CODE_DIRS:
            folder = _repo() / name
            if folder.is_dir():
                h.update(("\n".join([name, *_stat_lines(folder)]) + "\n").encode())
        _code_stamp = h.hexdigest()[:16]
    return _code_stamp


def _definition_stamp(dtxsid: str) -> str:
    try:
        from document_model.definition_pin import definition_hash
        from document_model.document_definition import definition_name
        from document_model.document_template import load_raw
        name = definition_name(dtxsid)
        return f"{name}\t{definition_hash(load_raw(name))}"
    except Exception as e:  # noqa: BLE001 — an unreadable definition is its own state
        return f"unreadable\t{type(e).__name__}: {e}"


def report_sessions(dtxsid: str) -> list[str]:
    """The report's session and the studies it is composed of."""
    from rendering.report_compose import member_sessions
    return [dtxsid, *(member for _, member in member_sessions(dtxsid) or [])]


def _content_lines(dtxsid: str) -> str:
    """The report's own content: every file of its sessions and the definition
    each renders from."""
    from common.dtxsid import is_valid_dtxsid
    from common.paths import SESSIONS_DIR

    out = []
    for sid in report_sessions(dtxsid):
        out.append(f"session\t{sid}")
        if not is_valid_dtxsid(sid):
            continue
        folder = SESSIONS_DIR / sid
        if folder.is_dir():
            out.extend(_stat_lines(folder, _NOT_RENDERED_FROM, _NOT_RENDERED_FROM_FILES))
        out.append(f"definition\t{_definition_stamp(sid)}")
    return "\n".join(out) + "\n"


def content_fingerprint(dtxsid: str) -> str:
    """One hash of the report's content as it stands (its sessions' files and
    their definitions), the code aside: what a check of the report was made
    on, so a later change of the content shows the check is out of date."""
    return hashlib.sha256(_content_lines(dtxsid).encode()).hexdigest()[:32]


def report_fingerprint(dtxsid: str) -> str:
    """One hash of everything a render of the report reads (module docstring)."""
    return _fingerprint(_content_lines(dtxsid))


def _fingerprint(content_lines: str) -> str:
    h = hashlib.sha256()
    h.update(f"code\t{code_stamp()}\n".encode())
    h.update(content_lines.encode())
    return h.hexdigest()[:32]


def _settled(content_lines: str) -> bool:
    """False while a file of the report was written within the last two
    seconds: such a file can be written again without its modification time
    moving (the clock a file system stamps with is coarser than a write), so
    what was loaded from it is not held yet."""
    newest = 0
    for line in content_lines.splitlines():
        parts = line.rsplit("\t", 2)
        # A file's line ends in its time in nanoseconds (19 digits); a
        # definition's ends in a 16-character hash.
        if len(parts) == 3 and parts[2].isdigit() and len(parts[2]) > 16:
            newest = max(newest, int(parts[2]))
    return newest < time.time_ns() - _SETTLED_NS


def _root() -> Path:
    from common.paths import OUTPUT_DIR
    return OUTPUT_DIR / "_kept_renders"


def _folder(dtxsid: str) -> Path:
    from common.dtxsid import validate_dtxsid
    return _root() / validate_dtxsid(dtxsid)


def _lock(key: tuple[str, str]) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


def kept(dtxsid: str, name: str, build, *, variant: str = ""):
    """``(content, was_kept)``: the kept copy ``name`` of the report when its
    fingerprint still holds, else ``build()`` — kept for the next request when
    it returns text or bytes (None, a failed conversion, is returned and not
    kept).  ``variant``: whatever else the content depends on (the links a
    page carries).  Two requests for the same copy render once."""
    folder = _folder(dtxsid)
    target, stamp_file = folder / name, folder / f"{name}.fingerprint"
    with _lock((dtxsid, name)):
        stamp = f"{report_fingerprint(dtxsid)}\t{variant}"
        try:
            if target.is_file() and stamp_file.read_text(encoding="utf-8") == stamp:
                data = target.read_bytes()
                return (data.decode("utf-8") if name.endswith(".html") else data), True
        except OSError:
            pass
        content = build()
        if content is None:
            return None, False
        # Kept under the fingerprint taken BEFORE the render (a render writes
        # nothing into a session): a change made while it ran leaves a copy
        # whose fingerprint no longer holds, and the next request renders again.
        try:
            folder.mkdir(parents=True, exist_ok=True)
            tmp = folder / f".{name}.tmp"
            tmp.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
            os.replace(tmp, target)
            stamp_file.write_text(stamp, encoding="utf-8")
        except OSError as e:
            logger.warning("Could not keep %s of %s: %s", name, dtxsid, e)
        return content, False


def kept_inputs(dtxsid: str, view: str, load):
    """What ``load()`` returns — the ``(data, tree)`` every form of the report
    renders from — loaded once while the report's fingerprint holds.

    The fingerprint is taken at every call, so nothing is ever handed out for
    a report that has changed since the load: a change to a session file, the
    definition or the code gives another fingerprint and loads again (and the
    inputs are held under the fingerprint taken BEFORE the load, as ``kept``
    holds a render).  Two requests for the same report wait on one load.
    Every caller gets its OWN copy (the inputs are held pickled), so no
    render can alter what another renders from.  Held in memory only, for the
    last ``_INPUTS_HELD`` reports; a load that fails, or whose result cannot
    be copied, holds nothing, and neither does a load of a report a file of
    which was written within the last two seconds (_settled)."""
    from common.paths import SESSIONS_DIR
    key = (str(SESSIONS_DIR), dtxsid, view)
    with _lock((dtxsid, f"inputs\t{view}")):
        lines = _content_lines(dtxsid)
        stamp = _fingerprint(lines)
        with _inputs_guard:
            held = _inputs.get(key)
            if held is not None and held[0] == stamp:
                _inputs.move_to_end(key)
            else:
                held = None
        if held is not None:
            return pickle.loads(held[1])
        value = load()
        blob = None
        if _settled(lines):
            try:
                blob = pickle.dumps(value, pickle.HIGHEST_PROTOCOL)
            except Exception as e:  # noqa: BLE001 — not copyable: every render loads
                logger.warning("Could not hold the loaded inputs of %s: %s", dtxsid, e)
        if blob is None:
            with _inputs_guard:
                _inputs.pop(key, None)
            return value
        with _inputs_guard:
            _inputs[key] = (stamp, blob)
            _inputs.move_to_end(key)
            while len(_inputs) > _INPUTS_HELD:
                _inputs.popitem(last=False)
        return value


def forget_inputs() -> None:
    """Hold no loaded inputs (tests)."""
    with _inputs_guard:
        _inputs.clear()
