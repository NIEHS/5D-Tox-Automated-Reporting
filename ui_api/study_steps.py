"""
ui_api.study_steps — the study acts of module M1 of the new interface:
create a study, fill a missing chemical identity, and delete a study (its dry
run and the delete itself). docs/ui-redesign/modules/m1/contract.md §2.6–2.9.

HTTP-free, like workflow.steps (which re-exports these names, so callers keep
importing them from there). They work on the session folder directly, not
through a PoolStore: creating and deleting are acts on the folder itself.
Refusals are ``safeguards.refusals.StudyRefusal`` with the M1 codes of
ui_api.refusals.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from common.provenance import step_provenance

logger = logging.getLogger(__name__)


def _casrn_check_digit_holds(casrn: str) -> bool:
    """A CASRN's last digit is the sum of the other digits, each times its
    position counted from the right (from 1), modulo 10."""
    digits = casrn.replace("-", "")
    body, check = digits[:-1], digits[-1]
    return sum(int(d) * i for i, d in enumerate(reversed(body), start=1)) % 10 == int(check)


def _confirmed_identity(dtxsid: str, identity: dict | None, confirmed: bool,
                        dtxsid_checked_by_person: bool) -> dict:
    """The identity a person confirmed, checked against the lookup it came from
    (ui_api.studies.lookup_chemical, cached for 10 minutes), as identity.json
    holds it. Only a looked-up identity is accepted (Q-M1-3: no stated one).
    The only absolute requirement is the DTXSID (the maintainer, 2026-10-16,
    revised), so the CAS number never blocks:
      * the lookup gives one: it is recorded (``casrn_from: "lookup"``), also
        when the identity sent leaves it out;
      * the lookup gives none and the person typed one: it is checked and
        recorded as theirs (``casrn_from: "person"``);
      * neither: the identity is recorded without one (``casrn: null``,
        ``casrn_from: null``), and the study shows it as pending.
    Everything else comes from the lookup.

    Refuses ``identity_unconfirmed`` without the confirmation (and, when the
    service does not list the DTXSID for the compound, without the person's
    check of it); ``identity_incomplete`` without a name; ``invalid_casrn``
    when a typed CAS number fails its pattern or check digit;
    ``identity_changed`` when the lookup now gives another name, or a CAS
    number other than the one sent."""
    from narrative.chem_resolver import CASRN_PATTERN
    from ui_api.studies import StudyRefusal, lookup_chemical

    if not confirmed:
        raise StudyRefusal("identity_unconfirmed", "the identity was not confirmed", 400)
    identity = identity if isinstance(identity, dict) else {}
    source = identity.get("source") if isinstance(identity.get("source"), dict) else {}
    if source.get("kind") != "lookup":
        raise StudyRefusal("identity_unconfirmed",
                           f"identity source {source.get('kind')!r}: only a looked-up identity "
                           "is accepted", 400)
    name = str(identity.get("name") or "").strip()
    casrn = str(identity.get("casrn") or "").strip()
    if not name:
        refusal = StudyRefusal("identity_incomplete", "the identity needs a name", 400)
        refusal.say = ("The chemical's name is missing from what was confirmed. Its name "
                       "comes from the lookup: look the chemical up again.")
        raise refusal
    if casrn and (not CASRN_PATTERN.match(casrn) or not _casrn_check_digit_holds(casrn)):
        raise StudyRefusal("invalid_casrn", f"CASRN {casrn!r} fails its pattern or check digit",
                           400, {"casrn": casrn})
    found = lookup_chemical(dtxsid)
    seen = found["identity"]
    looked_up = {"name": seen["name"], "casrn": seen["casrn"]}
    if name != seen["name"] or (seen["casrn"] and casrn and casrn != seen["casrn"]):
        raise StudyRefusal("identity_changed",
                           f"confirmed {name!r} ({casrn or 'no CASRN'}); the lookup gives "
                           f"{seen['name']!r} ({seen['casrn'] or 'no CASRN'})", 409,
                           {"looked_up": looked_up})
    if not found["dtxsid_matched"] and not dtxsid_checked_by_person:
        raise StudyRefusal("identity_unconfirmed",
                           f"{found['service']} does not list {dtxsid} for {seen['name']}; the "
                           "person did not say they checked the DTXSID", 400)
    if seen["casrn"]:
        casrn, casrn_from = seen["casrn"], "lookup"
    else:
        casrn, casrn_from = (casrn or None), ("person" if casrn else None)
    return {"dtxsid": dtxsid, "name": seen["name"], "casrn": casrn,
            "pubchem_cid": seen["pubchem_cid"],
            "identity_source": {"kind": "lookup", "service": found["service"],
                                "looked_up_at": found["looked_up_at"],
                                "confirmed_at": _now_z(),
                                "dtxsid_matched": found["dtxsid_matched"],
                                "casrn_from": casrn_from}}


def _now_z() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _pending_identity(dtxsid: str, identity: dict | None) -> dict:
    """identity.json for a study created with its identity pending: the DTXSID
    alone (the only absolute requirement, the maintainer 2026-10-16, revised),
    for when the lookup does not know the DTXSID or cannot be reached. The
    name and the CAS number are filled later by ``record_identity_step``.

    Refuses ``bad_request`` when an identity is sent as well (pending or
    confirmed: the request must say which), and ``identity_unconfirmed`` when
    a lookup in the last 10 minutes found the chemical and lists this DTXSID
    for it (it is to be confirmed, not left pending). A found compound the
    service does not list the DTXSID for may be left pending: the person may
    judge it is not their chemical. Only the cached lookup is consulted: no
    network."""
    from ui_api.studies import StudyRefusal, cached_lookup

    if identity:
        raise StudyRefusal("bad_request", "identity_pending is set and an identity was sent; "
                           "send one or the other", 422)
    found = cached_lookup(dtxsid)
    if found and found.get("dtxsid_matched"):
        seen = found["identity"]
        refusal = StudyRefusal("identity_unconfirmed",
                               f"{found['service']} found {seen['name']!r} for {dtxsid} at "
                               f"{found['looked_up_at']}; it is confirmed, not left pending", 400,
                               {"looked_up": {"name": seen["name"], "casrn": seen["casrn"]}})
        refusal.say = (f"{found['service']} found this chemical ({seen['name']}) a moment ago. "
                       "Confirm it instead of leaving its identity pending.")
        raise refusal
    return {"dtxsid": dtxsid,
            "identity_source": {"kind": "pending", "pending_since": _now_z()}}


def _member_studies(dtxsid: str, covers) -> dict[str, str]:
    """{species key: member study id} for a report over several studies, in
    the order given (the book's order); {} for one study.

    A report over several studies has one member study per species: each has
    its own animals, dose levels and files, and is prepared on its own pages
    (rendering.report_compose, ADR-0029 §9). Refuses ``covers_invalid`` for a
    species this application does not know, one named twice, or a single one
    (one species is one study, with no members)."""
    from pipeline.deposit import SPECIES_TITLES
    from ui_api.studies import StudyRefusal

    if not covers:
        return {}
    keys = [str(k).strip().lower() for k in covers] if isinstance(covers, (list, tuple)) else None
    if (keys is None or len(keys) < 2 or len(set(keys)) != len(keys)
            or any(k not in SPECIES_TITLES for k in keys)):
        raise StudyRefusal("covers_invalid",
                           f"covers {covers!r}: two or more of {sorted(SPECIES_TITLES)}, each once",
                           422, {"known": sorted(SPECIES_TITLES)})
    return {k: f"{dtxsid}_{k}" for k in keys}


@step_provenance
def create_study_step(dtxsid: str, identity: dict | None, format_seen: dict | None,
                      *, confirmed: bool, dtxsid_checked_by_person: bool = False,
                      identity_pending: bool = False, covers: list[str] | None = None) -> dict:
    """Create a study under the chemical's DTXSID, with the identity and the
    report format a person confirmed (module M1). Writes identity.json and
    meta.json and nothing else: no files, no pins (Q-M1-10). The phase after is
    EMPTY. Returns ``{"id": dtxsid}``.

    ``identity_pending``: the person chose to create the study without its
    chemical's name and CAS number, because the lookup does not know the
    DTXSID or cannot be reached (the maintainer, 2026-10-16, revised).
    ``identity`` is then None, and identity.json holds the DTXSID alone
    (``_pending_identity``); "Look up the chemical" fills it later.

    ``covers``: the species the report covers when it is a report over
    several studies (``["rat", "mouse"]``, the maintainer 2026-11-25: chosen
    at creation). The session ``dtxsid`` is then the report, which lists its
    member studies (studies.json), and one member study per species is
    created with it (``<dtxsid>_rat`` …), each with the same identity. These
    are the ids "the system makes". Returns ``{"id", "members"}``.

    In order: the id is a bare DTXSID (``study_id_has_suffix``); the format the
    person saw is the one the id gives now (``format_changed``); the identity
    is confirmed and is the lookup's (``_confirmed_identity``), or explicitly
    pending (``_pending_identity``); the folder is created atomically, so two
    people cannot both create one (``study_exists``). An existing EMPTY folder
    counts as absent (a read before C4 may leave one)."""
    import json
    import os
    import shutil

    from pipeline.session_store import session_path
    from ui_api.studies import StudyRefusal, format_hash, require_study_id

    require_study_id(dtxsid)
    seen = (format_seen or {}).get("hash") if isinstance(format_seen, dict) else None
    now_hash = format_hash(dtxsid)
    if seen != now_hash:
        raise StudyRefusal("format_changed",
                           f"format seen {seen!r}; the id now gives {now_hash}", 409,
                           {"hash": now_hash})
    members = _member_studies(dtxsid, covers)
    record = (_pending_identity(dtxsid, identity) if identity_pending else
              _confirmed_identity(dtxsid, identity, confirmed, dtxsid_checked_by_person))
    for member in members.values():
        there = session_path(member)
        if there.is_dir() and any(there.iterdir()):
            raise StudyRefusal("study_exists", f"session {member} already exists", 409,
                               {"existing_id": member, "id": member})

    # The study appears whole or not at all: written under a hidden name, then
    # renamed into place. A rename replaces an EMPTY folder (a read before C4
    # may have left one, R8) and fails on a non-empty one, so of two people
    # creating the same study at once exactly one succeeds.
    import uuid

    from rendering.report_compose import STUDIES_FILE

    def create(sid: str, extra: dict | None = None) -> None:
        folder = session_path(sid)
        folder.parent.mkdir(parents=True, exist_ok=True)
        staging = folder.parent / f".creating-{sid}-{uuid.uuid4().hex[:8]}"
        staging.mkdir()
        try:
            stamp = datetime.now(timezone.utc).isoformat()
            documents = {"identity.json": record,
                         "meta.json": {"dtxsid": sid, "created_at": stamp, "updated_at": stamp},
                         **(extra or {})}
            for name, data in documents.items():
                (staging / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            try:
                os.rename(staging, folder)
            except OSError:
                raise StudyRefusal("study_exists", f"session {sid} already exists", 409,
                                   {"existing_id": sid, "id": sid}) from None
        finally:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)

    # The report (or the one study) first: its rename is the claim on the id.
    # A report's member ids are made from it, so nobody else can be making them.
    create(dtxsid, {STUDIES_FILE: members} if members else None)
    for member in members.values():
        create(member)
    logger.info("Created study %s (%s, %s)", dtxsid, record.get("name") or "name pending",
                record.get("casrn") or "CASRN pending")
    return {"id": dtxsid, "members": members} if members else {"id": dtxsid}


@contextmanager
def _study_lock(dtxsid: str):
    """Hold the study's folder exclusively while an act checks it and then
    changes it, so two requests on one study cannot both pass the check
    (two people filling its identity at once; a double-clicked delete). The
    lock is ``flock`` on the folder itself: no file is added to the study, so
    the delete's token does not change. It holds across threads and processes
    on this machine.

    Refuses ``study_not_found`` when the folder is absent, or when it was
    renamed away (deleted) while this request waited for the lock. Yields the
    folder."""
    import fcntl
    import os

    from ui_api.studies import StudyRefusal, session_folder

    folder = session_folder(dtxsid)
    gone = StudyRefusal("study_not_found", f"no session {dtxsid}", 404, {"id": dtxsid})
    try:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    except (FileNotFoundError, NotADirectoryError):
        raise gone from None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            same = os.stat(folder).st_ino == os.fstat(fd).st_ino
        except FileNotFoundError:
            same = False
        if not same:   # deleted (renamed away) while this request waited
            raise gone
        yield folder
    finally:
        os.close(fd)   # releases the lock


@step_provenance
def record_identity_step(dtxsid: str, identity: dict | None, *, confirmed: bool,
                         dtxsid_checked_by_person: bool = False) -> dict:
    """Fill a study's missing chemical identity from a confirmed lookup (module
    M1): a study made before M1, or one created with its identity pending
    (identity.json holds the DTXSID alone). The chemical looked up is the one
    the session's id names; the CAS number follows ``_confirmed_identity``
    (the lookup's, a typed one, or none). Refuses a session that does not
    exist (``study_not_found``), a companion or a report
    (``read_only_session``), and one whose identity.json already names the
    chemical (``identity_exists``: changing it is not done here, Q-M1-11).
    Keeps what identity.json already holds besides (the short name); the
    pending ``identity_source`` is replaced by the lookup's.

    The check and the write are one act per study (``_study_lock``): of two
    people saving at once, one fills the identity and the other is refused
    ``identity_exists``. Returns ``{"id": dtxsid}``."""
    import json
    import os
    import uuid

    from common.session_files import read_json_file
    from ui_api.studies import (
        StudyRefusal, chemical_dtxsid, session_exists, session_folder, session_kind)

    def current_identity(folder: Path) -> dict:
        current = read_json_file(folder / "identity.json")
        current = current if isinstance(current, dict) else {}
        if current.get("name"):
            raise StudyRefusal("identity_exists", f"{dtxsid}/identity.json already names "
                               f"{current['name']!r}", 409)
        return current

    folder = session_folder(dtxsid)
    if not session_exists(dtxsid):
        raise StudyRefusal("study_not_found", f"no session {dtxsid}", 404, {"id": dtxsid})
    kind = session_kind(dtxsid)["kind"]
    if kind in ("companion", "report"):
        raise StudyRefusal("read_only_session",
                           f"{dtxsid} is a {kind}; its identity is not filled here", 409)
    current_identity(folder)   # refused before the lookup, when it is already there
    chem = chemical_dtxsid(dtxsid)
    if not chem:
        raise StudyRefusal("invalid_study_id", f"{dtxsid} names no chemical to look up", 400,
                           {"id": dtxsid})
    record = _confirmed_identity(chem, identity, confirmed, dtxsid_checked_by_person)
    with _study_lock(dtxsid) as folder:
        current = current_identity(folder)   # again, now that no one else can write it
        record = {**current, **record, "dtxsid": dtxsid}
        tmp = folder / f".identity.json.{uuid.uuid4().hex[:8]}.tmp"
        try:
            tmp.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, folder / "identity.json")
        finally:
            tmp.unlink(missing_ok=True)
    return {"id": dtxsid}


# What a session holds, by plain category, for the delete dry run: (category,
# test on a top-level name, words). First match wins; what matches none is
# "other". The words take the count of entries found.
_DELETE_CATEGORIES: tuple[tuple[str, object, str], ...] = (
    ("dataset", lambda n: n in ("integrated.json", "integrated.bm2", "_category_lookup.json",
                                "genomics.sidecar.json", "_fingerprints.json",
                                "validation_report.json", "precedence.json",
                                "animal_report.json", "session.duckdb", "session_parquet",
                                "references.json", "integration_basis.json",
                                ".session_db.fingerprint")
     or n.startswith(("_cache_", ".prepare_content")),
     "The combined dataset and everything computed from it (statistics, BMDs, genomics, "
     "the query database)"),
    ("statements", lambda n: n in ("study_design.json", "metadata_approved.json",
                                   "front_matter.json", "deposit.json", "efdr.json"),
     "What people stated: {names}"),
    ("identity", lambda n: n == "identity.json",
     "The chemical's identity as recorded for this study"),
    ("pins", lambda n: n in ("method_profile.json", "document_definition.json",
                             "document_definition.yaml"),
     "{names}"),
    ("views", lambda n: n in ("views", "document.yaml", "styles.yaml"),
     "The study's saved report views and its own structure or styles"),
    ("runs", lambda n: n in ("narrative_runs", "narrative_comparisons", "summary"),
     "The saved language-model runs and comparisons of its texts"),
    ("log", lambda n: n == _PROVENANCE_LOG,
     "The record of what was done to the study and when"),
)
# The per-request log the HTTP layer appends to (common.provenance.flush).
_PROVENANCE_LOG = ".provenance.jsonl"

_STATEMENT_WORDS = {"study_design.json": "study design", "metadata_approved.json":
                    "experiment metadata", "front_matter.json": "front matter",
                    "deposit.json": "deposit list", "efdr.json": "eFDR"}


def _count_files(path: Path) -> int:
    return sum(1 for p in path.rglob("*") if p.is_file()) if path.is_dir() else 0


def _dir_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def _megabytes(n: int) -> str:
    return f"{n / 1_000_000:.0f} MB" if n >= 1_000_000 else f"{max(1, round(n / 1000))} kB"


# A family's section in words, for one with no name of its own.
_FAMILY_WORDS = {"bm2": "result section", "genomics": "gene expression section"}


def _section_words(row: dict) -> str:
    """A section as the dialog names it: its title, as D1 shows it. A section
    with no name of its own (no title, the title "unknown", or only its key:
    Process names a table "unknown" when its endpoints match no data type) is
    named by what the catalog knows of it, its family, and the file it is
    saved as: "an unnamed result section saved as bm2_unknown"."""
    key, title = row["key"], str(row.get("title") or "").strip()
    if title and title.lower() != "unknown" and title != key:
        return title
    what = _FAMILY_WORDS.get(row.get("instance_of") or "", "section")
    return f"an unnamed {what} saved as {key}"


def _pin_words(folder: Path) -> str:
    """"The method profile pin (ntp-5day-2021, fixed) and the document
    definition pin (eras/niehs-2026, tracking)" from the pin files."""
    import json
    parts = []
    for file, what in (("method_profile.json", "method profile"),
                       ("document_definition.json", "document definition")):
        try:
            pin = json.loads((folder / file).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(pin, dict):
            mode = {"fixed": "fixed", "track": "tracking"}.get(pin.get("mode"), pin.get("mode"))
            facts = ", ".join(str(x) for x in (pin.get("name") or pin.get("profile"), mode) if x)
            parts.append(f"the {what} pin" + (f" ({facts})" if facts else ""))
    return (" and ".join(parts) or "the pins").capitalize()


def require_deletable(dtxsid: str, index=None) -> dict:
    """The one rule of what may not be deleted, for every act that removes a
    study's folder (the delete pair of M1): a published
    book's content (``read_only_session``), a member of a report
    (``member_of_report``), a study with a run in flight (``run_in_flight``),
    as ``ui_api.studies.delete_verdict`` decides (the safeguards' rule, and the
    run in flight). Raises the refusal; returns ``session_kind``'s answer when
    the study may go."""
    from ui_api.studies import StoreIndex, StudyRefusal, delete_verdict, session_kind

    index = index or StoreIndex()
    info = session_kind(dtxsid, index=index)
    verdict = delete_verdict(dtxsid)
    if not verdict["allowed"]:
        raise StudyRefusal(verdict["code"], f"{dtxsid}: delete refused ({info['kind']})", 409,
                           verdict["details"])
    return info


def delete_study_dry_run(dtxsid: str) -> dict:
    """What deleting the study would delete, keep and lose (module M1; the C8
    dry run, MODULES.md §4.3), with the token the delete must present. Reads
    only: nothing is created or changed.

    Refuses an absent (or empty) session (``study_not_found``), and whatever
    ``require_deletable`` refuses (a published book's content, a member of a
    report, a study with a run in flight).

    A study deleted while this reads it (a second click on Delete, another
    tab) is ``study_not_found`` too, never a server error: the folder is
    checked again after the walk, and a failure while walking a folder that
    is gone is that refusal.

    ``{"confirm": {act, strength, deletes, keeps, approvals_lost, cost,
    reason_required}, "type_to_confirm", "preview_token"}``. The token is a hash
    of every path in the folder with its size and modification time, so any
    change after the review refuses the delete (``changed_since_preview``)."""
    import os

    from ui_api.studies import StudyRefusal, session_exists, session_folder

    folder = session_folder(dtxsid)
    gone = StudyRefusal("study_not_found", f"no session {dtxsid}", 404, {"id": dtxsid})
    try:
        inode = os.stat(folder).st_ino
    except FileNotFoundError:
        raise gone from None
    if not session_exists(dtxsid):
        raise gone

    def vanished() -> bool:
        try:
            return os.stat(folder).st_ino != inode
        except FileNotFoundError:
            return True

    try:
        out = _dry_run(dtxsid, folder)
    except StudyRefusal:
        raise
    except Exception:
        if vanished():
            raise gone from None
        raise
    if vanished():
        raise gone
    return out


def _dry_run(dtxsid: str, folder: Path) -> dict:
    """delete_study_dry_run's listing, over a folder known to exist."""
    import hashlib

    import common.paths
    from ui_api.studies import published_record, report_of

    info = require_deletable(dtxsid)
    kind, relations = info["kind"], info["relations"]

    names = sorted(p.name for p in folder.iterdir())
    deletes: list[dict] = []
    n_files = _count_files(folder / "files")
    n_orig = _count_files(folder / "_originals")
    if n_files or n_orig:
        say = f"The study's {n_files} data file" + ("" if n_files == 1 else "s")
        if n_orig:
            say += f", and the {n_orig} original" + ("" if n_orig == 1 else "s") + \
                   " they were converted from"
        deletes.append({"what": "files", "say": say})
    # The sections as the read model lists them (their titles, as D1 shows them).
    from ui_api.read_model import study_state
    on_disk = [r for r in study_state(dtxsid).get("sections", []) if r.get("has_file")]
    section_keys = {r["key"] for r in on_disk}
    approved = [_section_words(r) for r in on_disk if r.get("approved")]
    approved = [a[:1].upper() + a[1:] for a in approved]   # each stands alone
    if on_disk:
        n = len(on_disk)
        state = ("none is approved" if not approved else
                 "all approved" if len(approved) == n else f"{len(approved)} approved")
        titles = ", ".join(_section_words(r) for r in on_disk)
        deletes.append({"what": "sections",
                        "say": f"{n} report section" + ("" if n == 1 else "s")
                               + f" ({titles}); {state}"})
    seen_cats: dict[str, list[str]] = {}
    for name in names:
        if name in ("files", "_originals", "history", "meta.json") or \
                name[:-5] in section_keys:
            continue
        cat = next((c for c, test, _ in _DELETE_CATEGORIES if test(name)), "other")
        seen_cats.setdefault(cat, []).append(name)
    for cat, test, words in _DELETE_CATEGORIES:
        if cat not in seen_cats:
            continue
        if cat == "statements":
            say = words.format(names=", ".join(_STATEMENT_WORDS.get(n, n) for n in seen_cats[cat]))
        elif cat == "pins":
            say = _pin_words(folder)
        else:
            say = words
        deletes.append({"what": cat, "say": say})
    if "other" in seen_cats:
        deletes.append({"what": "other",
                        "say": "Everything else in the study's folder: " +
                               ", ".join(seen_cats["other"])})
    n_hist = _count_files(folder / "history")
    if n_hist:
        deletes.append({"what": "history",
                        "say": f"The history of every section and pin ({n_hist} "
                               + ("entry" if n_hist == 1 else "entries") + ")"})
    if kind == "report":
        deletes.insert(0, {"what": "report",
                           "say": "The report's list of its studies (studies.json); its studies "
                                  "stay and then show as sessions of their own"})

    keeps: list[dict] = []
    out_dir = common.paths.OUTPUT_DIR / dtxsid
    n_out = _count_files(out_dir)
    if n_out:
        keeps.append({"what": "output",
                      "say": f"The deliverables already written to output/{dtxsid}/ "
                             f"({n_out} file" + ("" if n_out == 1 else "s") + ")"})
    from document_model.document_definition import _templates_dir
    if (_templates_dir() / "studies" / dtxsid).is_dir():
        pub = published_record(report_of(dtxsid)[0])
        whose = f"{pub['report']}'s study definition" if pub else "The study definition"
        keeps.append({"what": "study_definition",
                      "say": f"{whose} under templates/studies/{dtxsid}/ (not part of the study)"})
    if relations.get("companion"):
        keeps.append({"what": "companion",
                      "say": f"The published book's content, {relations['companion']}"})
    for m in relations.get("members", []):
        keeps.append({"what": "member", "say": f"The {m['key']} study {m['id']}"})
    others = relations.get("others", [])
    if others:
        keeps.append({"what": "others",
                      "say": ("The other session of this chemical, " if len(others) == 1
                              else "The other sessions of this chemical, ") + ", ".join(others)})
    if not keeps:   # the dialog always says what stays
        keeps.append({"what": "nothing_else", "say": "Nothing outside the study is affected"})

    size = _dir_bytes(folder)
    cost = f"{_megabytes(size)} will be freed."
    pub = published_record(report_of(dtxsid)[0])
    if pub and kind in ("study", "report"):
        cost = (f"This {'report' if kind == 'report' else 'study'} reproduces {pub['report']}. "
                "It can be rebuilt only from the command line (tooling.build_published_reports), "
                "not from this interface. " + cost)

    # The token covers the study's content. The request log (.provenance.jsonl)
    # is left out: every request that reaches a step appends to it, a refused
    # delete included, so it would refuse the retry that follows.
    listing = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        if p.name == _PROVENANCE_LOG and p.parent == folder:
            continue
        st = p.lstat()
        listing.update(f"{p.relative_to(folder)}\0{st.st_size}\0{st.st_mtime_ns}\n".encode())
    return {"confirm": {"act": "delete_study", "strength": "irreversible",
                        "deletes": deletes, "keeps": keeps,
                        "approvals_lost": approved, "cost": {"say": cost},
                        "reason_required": False},
            "type_to_confirm": dtxsid,
            "preview_token": "sha256:" + listing.hexdigest()}


def _take_away(dtxsid: str, folder: Path) -> Path:
    """Rename the study's folder out of the store (so it leaves the list in
    one step) and forget what the server holds in memory for it. Called under
    ``_study_lock``. Returns the renamed folder, for the caller to remove
    once the lock is released."""
    import uuid

    from pipeline.pool_globals import forget_session
    from ui_api.studies import StudyRefusal

    doomed = folder.parent / f".deleting-{dtxsid}-{uuid.uuid4().hex[:8]}"
    try:
        folder.rename(doomed)
    except FileNotFoundError:   # removed by a route that takes no lock
        raise StudyRefusal("study_not_found", f"no session {dtxsid}", 404,
                           {"id": dtxsid}) from None
    forget_session(dtxsid, folder / "files")
    return doomed


def _remove(dtxsid: str, doomed: Path) -> None:
    import shutil
    shutil.rmtree(doomed, ignore_errors=True)
    if doomed.exists():
        logger.warning("Deleted study %s: %s could not be fully removed", dtxsid, doomed)


@step_provenance
def delete_study_step(dtxsid: str, confirm_id: str, preview_token: str) -> dict:
    """Delete a study for good, after a person reviewed the dry run and typed
    its id (module M1; Q-M1-4: permanent). Re-runs the dry run (so its refusals
    hold here too), then checks the typed id (``confirm_mismatch``: equal to
    the id, case-sensitive, spaces at either end ignored) and the token
    (``changed_since_preview``). Removes the session's folder and forgets what
    the server holds in memory for it. What lies outside the folder (its
    deliverables in output/, a study definition, other sessions) stays.

    One delete at a time per study (``_study_lock``): of two requests sent by
    a double click, one deletes and the other is ``study_not_found``.
    Returns ``{"deleted", "kept", "say"}``."""
    from ui_api.studies import StudyRefusal

    with _study_lock(dtxsid) as folder:
        preview = delete_study_dry_run(dtxsid)
        if (confirm_id or "").strip() != dtxsid:
            raise StudyRefusal("confirm_mismatch", f"typed {confirm_id!r}, the study is {dtxsid}",
                               400)
        if preview_token != preview["preview_token"]:
            raise StudyRefusal("changed_since_preview",
                               f"preview token {preview_token} does not match "
                               f"{preview['preview_token']}", 409)
        doomed = _take_away(dtxsid, folder)
    _remove(dtxsid, doomed)
    logger.info("Deleted study %s (folder removed)", dtxsid)
    return {"deleted": dtxsid, "kept": preview["confirm"]["keeps"],
            "say": f"{dtxsid} was deleted."}
