"""
ui_api.session_relations — which session is which, and how sessions relate.

A study is a folder under SESSIONS_DIR. Beside the studies a person creates,
the system makes sessions of its own: a published book's content (a
companion, ``<id>_published``), the studies of a report over several studies
(``<id>_rat``, ``<id>_mouse``), and working copies made by tools. This module
is the one place that says which is which, so the list, a study's page and
the read model agree:

  * a session's id and folder: ``session_folder``, ``session_exists``,
    ``chemical_dtxsid``, ``require_study_id``;
  * the relation predicates, read strictly (a damaged file is reported, never
    read as absent): ``clone_record``, ``companion_of``, ``members``,
    ``has_generated_report``, ``report_of``, and what a published book's
    bundle records (``published_date``, ``published_record``);
  * ``session_kind``: study / report / member / companion / other, with its
    relations, derived from what is on disk; ``StoreIndex`` reads the store
    once for a whole list.

Everything is derived on every call and nothing is stored. Reading has no
side effects: no session folder is created. The base of ``ui_api.studies``,
which re-exports all of it; it imports no other module of the interface.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import common.paths
from common.paths import REPO_ROOT
from safeguards.refusals import StudyRefusal

# A chemical's own id: the DTXSID, digits only (Gate 0 decision Q7). A
# session id may carry a suffix (common.dtxsid.DTXSID_RE); the chemical it is
# about is the id's DTXSID-and-digits prefix.
STUDY_ID_RE = re.compile(r"^DTXSID\d+$")
_CHEMICAL_PREFIX_RE = re.compile(r"^DTXSID\d+")

# The published books' Bookshelf bundles (their breakdown holds each book's
# date and NBK number).
BOOKSHELF = REPO_ROOT / "assets" / "cebs" / "_bookshelf"



def _root() -> Path:
    # Read at call time, so a redirected SESSIONS_DIR (tests, workspaces) is honoured.
    return common.paths.SESSIONS_DIR


def _read_json(path: Path):
    """A session JSON document: None when absent; UnreadableSessionFile when
    it exists but cannot be parsed (never silently empty)."""
    from common.session_files import read_json_file
    return read_json_file(path)


def session_folder(dtxsid: str) -> Path:
    """The session's folder, located and never created (the id is validated)."""
    from common.dtxsid import validate_dtxsid
    return _root() / validate_dtxsid(dtxsid)


def session_exists(dtxsid: str) -> bool:
    """Whether a session of that id exists. An empty folder does not count: a
    read before C4 may have left one behind, and it holds nothing (R8)."""
    d = session_folder(dtxsid)
    return d.is_dir() and any(d.iterdir())


def chemical_dtxsid(dtxsid: str) -> str | None:
    """The chemical a session is about: its id's ``DTXSID<digits>`` prefix,
    None when the id carries none (``DTXSID_TEST``). The ``dtxsid`` written in
    a session's identity.json is not used: a member's names its own id."""
    m = _CHEMICAL_PREFIX_RE.match(dtxsid)
    return m.group(0) if m else None


# ---------------------------------------------------------------------------
# The session-relation predicates (R7), read strictly
# ---------------------------------------------------------------------------

def holds_report(dtxsid: str) -> bool:
    """Whether the session's own data was integrated and processed
    (integrated.json plus a processed-sections cache)."""
    sess = _root() / dtxsid
    return (sess / "integrated.json").is_file() and any(sess.glob("_cache_sections_*.json"))


def members(dtxsid: str) -> dict[str, str]:
    """{study key: member session} of a report over several studies
    (studies.json, rendering.report_compose); {} for a single study."""
    from rendering.report_compose import STUDIES_FILE
    data = _read_json(_root() / dtxsid / STUDIES_FILE)
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def clone_record(dtxsid: str) -> dict | None:
    """The companion record (published_clone.json: report, twin, bundle …)
    when the session is a published book's content; else None."""
    from rendering.published_clone import CLONE_FILE
    data = _read_json(_root() / dtxsid / CLONE_FILE)
    return data if isinstance(data, dict) else None


def companion_of(dtxsid: str) -> str | None:
    """The companion session of a generated report — the published book's
    content (tooling.published_clone) — when one was built for it."""
    from tooling.published_clone import companion_id
    cid = companion_id(dtxsid)
    clone = clone_record(cid)
    return cid if clone and clone.get("twin") == dtxsid else None


def has_generated_report(dtxsid: str) -> bool:
    """Whether the session holds a generated report: it was integrated and
    processed, or it is a report over several studies each of which was, or it
    is a published book's content (a companion, served beside its twin).  An
    empty, abandoned or test-made session directory is not a report, so it is
    neither shelved nor served."""
    if holds_report(dtxsid) or clone_record(dtxsid):
        return True
    ms = members(dtxsid)
    return bool(ms) and all(holds_report(m) for m in ms.values())


def report_of(dtxsid: str) -> tuple[str | None, str | None]:
    """(published report, member study) for a session: ("NIEHS-10", None), or
    ("NIEHS-13", "rat") for one study of a report over several studies (the
    composed session's studies.json names its members), or (None, None) for an
    unpublished study."""
    try:
        from tooling.build_published_reports import STUDIES
    except ImportError:  # tooling absent in a slim deployment
        return None, None
    by_dtxsid = {row[0]: r for r, row in STUDIES.items()}
    if dtxsid in by_dtxsid:
        return by_dtxsid[dtxsid], None
    for parent, report in by_dtxsid.items():
        try:
            listed = json.loads((_root() / parent / "studies.json").read_text())
        except (OSError, ValueError):
            continue
        for study, member in (listed or {}).items():
            if member == dtxsid:
                return report, study
    return None, None


def _book_meta(report: str | None) -> dict:
    """The published book's breakdown header (assets/cebs/_bookshelf/<report>/
    breakdown/report.json); {} for no report or an absent bundle."""
    if not report:
        return {}
    try:
        meta = json.loads((BOOKSHELF / report / "breakdown" / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return meta if isinstance(meta, dict) else {}


def published_date(report: str | None) -> str | None:
    """When a published report came out ("2023-03"), from its Bookshelf bundle
    breakdown; None for no report, or a bundle that is absent or undated."""
    return _book_meta(report).get("published") or None


def published_record(report: str | None) -> dict | None:
    """``{report, date, nbk}`` of a published report (date and NBK None when
    the bundle does not record them); None for an unpublished study."""
    if not report:
        return None
    meta = _book_meta(report)
    return {"report": report, "date": meta.get("published") or None, "nbk": meta.get("nbk") or None}


_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December")


def month_words(date: str | None) -> str:
    """"2023-03" as "March 2023"; a missing date is a visible placeholder."""
    if not date:
        return "[publication date pending]"
    year, _, month = date.partition("-")
    if month.isdigit() and 1 <= int(month) <= 12:
        return f"{_MONTHS[int(month) - 1]} {year}"
    return year


def _published_of(dtxsid: str, kind: str, clone: dict | None) -> dict | None:
    """The published book a session reproduces (a study, a report, a member)
    or holds (a companion)."""
    if kind == "companion":
        return published_record((clone or {}).get("report"))
    return published_record(report_of(dtxsid)[0])


# ---------------------------------------------------------------------------
# What kind of session it is
# ---------------------------------------------------------------------------

class StoreIndex:
    """One look at the store, for a read that covers many sessions: the
    session folders (non-empty, not ``_`` or ``.``), and which report lists
    which member. Built once per list; a single read builds its own."""

    def __init__(self, root: Path | None = None):
        from rendering.published_clone import CLONE_FILE
        from rendering.report_compose import STUDIES_FILE
        self.root = root or _root()
        try:
            folders = sorted(p for p in self.root.iterdir()
                             if p.is_dir() and not p.name.startswith(("_", ".")))
        except OSError:
            folders = []
        self.ids = [p.name for p in folders if any(p.iterdir())]
        self.companions = {i for i in self.ids if (self.root / i / CLONE_FILE).is_file()}
        self.parent_of: dict[str, tuple[str, str]] = {}
        for listing in sorted(self.root.glob(f"*/{STUDIES_FILE}")):
            try:
                stated = json.loads(listing.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue  # that report's own read reports its damaged file
            if isinstance(stated, dict):
                for key, member in stated.items():
                    if isinstance(member, str):
                        self.parent_of.setdefault(member, (listing.parent.name, str(key)))

    def by_chemical(self, chem: str | None) -> list[str]:
        """The sessions about one chemical, in id order."""
        return [i for i in self.ids if chem and chemical_dtxsid(i) == chem]


def session_kind(dtxsid: str, sessions_root: Path | None = None,
                 index: StoreIndex | None = None) -> dict:
    """What the session is, and the sessions it belongs with (the rule of the
    M1 contract §3, first match wins):

      * ``companion``: a published book's content (``published_clone.json``);
      * ``report``: a report over several studies (``studies.json``);
      * ``member``: listed in another session's ``studies.json``;
      * ``study``: the id is a bare DTXSID (a chemical's own study);
      * ``other``: anything else (a suffixed working copy, a test's folder).

    ``{"kind", "chemical_dtxsid", "chemical_dtxsid_from", "relations"}``, the
    relations being ``{parent, members: [{key, id}], companion, twin, others}``
    (``others``: the chemical's other sessions, those not already named as
    parent, member or companion, and no companion, which belongs with its twin;
    a member's sibling is one; a companion has none). A screen uses
    it to offer only what makes sense: a companion is read-only, a report has
    no files of its own (its members do)."""
    from rendering.published_clone import CLONE_FILE
    from rendering.report_compose import STUDIES_FILE

    index = index or StoreIndex(sessions_root)
    session = index.root / dtxsid
    chem = chemical_dtxsid(dtxsid)
    relations: dict = {"parent": None, "members": [], "companion": None, "twin": None,
                       "others": []}
    clone = _read_json(session / CLONE_FILE)
    if clone is not None:
        kind = "companion"
        twin = clone.get("twin") if isinstance(clone, dict) else None
        relations["twin"] = twin if isinstance(twin, str) else None
    elif (session / STUDIES_FILE).is_file():
        kind = "report"
        stated = _read_json(session / STUDIES_FILE)
        relations["members"] = [{"key": str(k), "id": str(v)}
                                for k, v in (stated.items() if isinstance(stated, dict) else ())]
    elif dtxsid in index.parent_of:
        kind = "member"
        relations["parent"] = index.parent_of[dtxsid][0]
    else:
        kind = "study" if STUDY_ID_RE.fullmatch(dtxsid) else "other"
    if kind != "companion":
        comp = f"{dtxsid}_published"
        if comp in index.ids:
            record = _read_json(index.root / comp / CLONE_FILE)
            if isinstance(record, dict) and record.get("twin") == dtxsid:
                relations["companion"] = comp
    if kind != "companion":   # a companion belongs with its twin alone
        named = {dtxsid, relations["parent"], relations["companion"],
                 *(m["id"] for m in relations["members"])}
        relations["others"] = [i for i in index.by_chemical(chem)
                               if i not in named and i not in index.companions]
    return {"kind": kind, "chemical_dtxsid": chem,
            "chemical_dtxsid_from": None if chem is None else ("id" if chem == dtxsid else "id_prefix"),
            "relations": relations}


def member_key(dtxsid: str, index: StoreIndex | None = None) -> tuple[str, str] | None:
    """(report, study key) of a member study ("DTXSID1020431", "rat"); None otherwise."""
    return (index or StoreIndex()).parent_of.get(dtxsid)


def require_study_id(dtxsid: str) -> str:
    """A study id a person may create: the chemical's DTXSID, digits only.
    InvalidDtxsid when it is not a session id at all; ``study_id_has_suffix``
    when it is one only the system makes."""
    from common.dtxsid import validate_dtxsid
    validate_dtxsid(dtxsid)
    if not STUDY_ID_RE.fullmatch(dtxsid):
        raise StudyRefusal("study_id_has_suffix", f"study id {dtxsid!r} must match {STUDY_ID_RE.pattern}",
                           400, {"id": dtxsid})
    return dtxsid
