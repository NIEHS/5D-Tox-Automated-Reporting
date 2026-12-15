"""
workflow.publish_gate — what publishing waits for, derived.

``WorkflowEngine.publish_readiness`` composes the checks of this module
(``workflow.publish_checks.CHECKS`` names them and their order), each derived
from what is on disk, without rendering the report (a render takes a minute;
the gate is read on every page).  Four are of long standing: the sections a
change of data left out of date, the apical BMDs awaiting review, the citation
check with the validation of the references, and a table that differs from the
laboratory's own summary.  The further ones are what makes the verdict
complete, so that what it lets through may be called final:

  * the studies: a report over several studies covers at least one, each one
    listed exists and was processed; a study that is a report by itself was
    processed;
  * the method and the definition: a person chose each study's method, the
    chosen profile can be read, and it is the one the last Process ran under;
    the definition the report renders from can be read;
  * nothing printed is pending: the authors and contributors are stated, the
    test article is named, a section the definition prints has text, and the
    text Process and the sections hold carries no "[Placeholder: …]" /
    "[… pending]" marker (``rendering.render_common.scan_pending_markers``);
  * approvals: every section approved one by one
    (``workflow.section_catalog.approved_one_by_one``) is approved, and nothing
    it prints changed since.

Who answers for what: a report over several studies owns what no study's data
changes (the front matter, the Background: the catalog's ``data_dependent``)
and its own identity; each study owns the rest, its method and its Process.
A study's blockers fold into its report's, named with the study's session.
A published book's content (``published_clone.json``) is published by
definition: none of these checks apply to it.

Every blocker is ``{"section_key", "reason", …}``. ``section_key`` is unique
within a verdict and says what kind it is by its prefix, as ``bmd_review:`` and
``comparison:`` do; a study's carries ``session``:

  ``studies``                         no_study
  ``study`` / ``study:<session>``     study_missing, study_not_processed
  ``method[:<session>]``              method_not_chosen, method_unreadable,
                                      method_changed_since_process
  ``definition[:<session>]``          definition_unreadable
  ``pending:[<session>:]<what>``      pending (``where``: report_details /
                                      identity / section / text)
  ``section:<session>:<key>``         a study's section out of date (the
                                      report's own keep their bare key)
  ``approval:[<session>:]<key>``      not_approved

What a render alone can show is not checked here; see ``NOT_DERIVABLE``.
"""

from __future__ import annotations

import json
import logging

logger = logging.getLogger(__name__)

REPORT, MEMBER, STUDY, COMPANION = "report", "member", "study", "companion"

#: Placeholders the report can print that only a render shows, with why. Kept
#: beside the checks so the gap is stated where the gate is, not forgotten.
NOT_DERIVABLE = {
    "table or figure with no data": (
        "\"[Table data pending]\", \"[Figure pending]\", \"[Genomics data pending]\", \"[Top "
        "genes pending]\": whether a node the definition prints has data is decided when "
        "the tree is resolved against the report's data"),
    "gene and GO definitions": (
        "\"[Placeholder: gene definition]\", \"[Placeholder: gene name]\", \"[Placeholder: GO "
        "definition]\", \"[Table data pending: GO eFDR]\": looked up while the appendix "
        "tables are built"),
    "measurement units": (
        "\"[Placeholder: … unit not recorded in the data]\" is written by a table builder; "
        "caught here only where Process kept the table's text"),
    "supplemental files": (
        "\"[Supplemental files pending: no data deposit has been recorded]\": the deposit "
        "is resolved per node at render"),
    "abstract": (
        "\"[Abstract: not yet generated]\": composed at render from the Background and "
        "the Summary, which are checked"),
    "authored content of the definition": (
        "a freeform node whose study text was not supplied, and \"[Appendix body "
        "pending]\": resolved with the tree"),
}

# The Process results that hold text the report prints: (cache unit prefix, the
# section the text is of — None: named by the rest of the unit).
_TEXT_CACHES = (
    ("methods", "methods"),
    ("sections", "results"),
    ("bmd_summary", "bmd_summary"),
    ("apical_narrative", "apical_narrative"),
    ("interpretation_", None),
)
# What a model was given, kept beside what it wrote: not printed.
_NOT_PRINTED = ("context", "context_text", "reference_pool", "analysis_result")


def role_of(store, dtxsid: str) -> str:
    """What the session is, for the gate: a published book's content, a report
    over several studies (it has a studies.json, even an empty one), a study
    of such a report, or a study that is a report by itself."""
    from rendering.published_clone import CLONE_FILE
    from rendering.report_compose import STUDIES_FILE

    if store.read_json(dtxsid, CLONE_FILE) is not None:
        return COMPANION
    if isinstance(store.read_json(dtxsid, STUDIES_FILE), dict):
        return REPORT
    from document_model.document_definition import report_of_member
    try:
        parent = report_of_member(dtxsid)
    except Exception:  # noqa: BLE001 — an unreadable store lists no report
        parent = None
    return MEMBER if parent and parent != dtxsid else STUDY


def session_exists(store, dtxsid: str) -> bool:
    """Whether the session's folder exists, asked without creating it (the
    production store's ``session_dir`` creates what it is asked for, and an
    empty folder then lists as a study)."""
    asks = getattr(store, "session_exists", None)
    if asks is not None:
        return bool(asks(dtxsid))
    try:
        return store.session_dir(dtxsid).is_dir()
    except Exception:  # noqa: BLE001 — a name that is no session's
        return False


# ---------------------------------------------------------------------------
# The checks, one session at a time (keys local; ``fold`` names the study)
# ---------------------------------------------------------------------------

def _catalog(dtxsid: str):
    """(catalog, {node id: title}) of the tree the report renders from."""
    from document_model.document_tree import walk_tree
    from document_model.view_config import build_view_tree
    from workflow.section_catalog import catalog_for_tree

    tree = build_view_tree(dtxsid, "")
    titles: dict[str, str] = {}
    walk_tree(tree, lambda n: titles.setdefault(n.id, n.title)
              if getattr(n, "title", None) and "${" not in n.title else None)
    return catalog_for_tree(tree), titles


def _title(spec, titles: dict) -> str:
    return next((titles[n] for n in spec.node_ids if n in titles),
                spec.key.replace("_", " ").capitalize())


def definition_blockers(store, dtxsid: str) -> tuple[list[dict], tuple | None]:
    """The definition the session renders from, read: ``(blockers, (catalog,
    titles) | None)``. A snapshot that no longer matches its pin, or a
    definition that cannot be built, blocks; nothing is then said of the
    sections it would print (there is no other definition to fall back on)."""
    from document_model import definition_pin

    try:
        pin = store.read_json(dtxsid, definition_pin.PIN_FILE)
        if isinstance(pin, dict) and pin.get("mode") == definition_pin.FIXED:
            definition_pin.load_snapshot(dtxsid)
        return [], _catalog(dtxsid)
    except Exception as exc:  # noqa: BLE001 — whatever stops the read is the blocker
        return [{"section_key": "definition", "reason": "definition_unreadable",
                 "problem": str(exc)}], None


def method_blockers(store, dtxsid: str) -> list[dict]:
    """A study's analysis method: chosen by a person, readable as pinned, and
    the one the last Process ran under (the Methods results record the profile
    they were written for: ``context.method_profile``)."""
    from pipeline import method_profile as mp

    pin = store.read_json(dtxsid, mp.PIN_FILE)
    if not mp.chosen_by_person(pin if isinstance(pin, dict) else None):
        return [{"section_key": "method", "reason": "method_not_chosen",
                 "chosen": (pin or {}).get("name") if isinstance(pin, dict) else None}]
    name = pin.get("name")
    try:
        current = mp.content_hash(mp.profile_path(name))
        mp.load_profile(name)
    except Exception as exc:  # noqa: BLE001 — the profile is gone or invalid
        return [{"section_key": "method", "reason": "method_unreadable", "chosen": name,
                 "problem": str(exc)}]
    if pin.get("hash") != current:
        return [{"section_key": "method", "reason": "method_unreadable", "chosen": name,
                 "problem": f"the method profile {name} changed since it was chosen"}]
    ran = processed_with(store, dtxsid)
    if ran and ran != name:
        return [{"section_key": "method", "reason": "method_changed_since_process",
                 "chosen": name, "processed_with": ran}]
    return []


def facts_blockers(store, dtxsid: str) -> list[dict]:
    """The study facts a person states (the fields and the details of the
    Materials and Methods) are the ones the last Process ran under: its
    Methods results record the statement they were written from.  Results
    recorded before statements were kept there are not held against it."""
    from pipeline import study_details
    from pipeline.study_parameters import stated_fields

    for doc in _cached(store, dtxsid, "methods"):
        context = doc.get("context") if isinstance(doc, dict) else None
        if not isinstance(context, dict) or context.get("stated_fields") is None:
            continue
        then = (context.get("stated_fields") or {}, context.get("details") or {})
        now = (stated_fields(dtxsid, store), study_details.stated(dtxsid, store))
        if then != now:
            changed = sorted({k for a, b in zip(then, now) for k in set(a) | set(b)
                              if a.get(k) != b.get(k)})
            return [{"section_key": "facts", "reason": "facts_changed_since_process",
                     "changed": changed}]
        return []
    return []


def processed_with(store, dtxsid: str) -> str | None:
    """The method profile the last Process ran under, as its Methods results
    record it; None when they record none (nothing to compare)."""
    for doc in _cached(store, dtxsid, "methods"):
        context = doc.get("context") if isinstance(doc, dict) else None
        name = context.get("method_profile") if isinstance(context, dict) else None
        if name:
            return str(name)
    return None


def _cached(store, dtxsid: str, unit: str):
    """The Process results kept for ``unit``, parsed."""
    return [doc for _, doc in _cached_named(store, dtxsid, unit)]


def _cached_named(store, dtxsid: str, unit: str) -> list[tuple[str, object]]:
    """[(file stem, parsed document)] of the Process results kept under
    ``_cache_<unit>*.json``. Only the small ones that hold text are asked for
    here; the dataset and the chart results are never read."""
    found = []
    for path in sorted(store.session_dir(dtxsid).glob(f"_cache_{unit}*.json")):
        try:
            found.append((path.stem, json.loads(path.read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            continue
    return found


def _strings(value, skip=()):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            if k not in skip:
                yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)


def text_pending(store, dtxsid: str, sections: dict) -> list[dict]:
    """Every "[Placeholder: …]" / "[… pending]" marker in the text the report
    prints from this session: its saved sections and the text Process kept."""
    from rendering.render_common import scan_pending_markers
    from pipeline.study_details import LABELS, named_in

    seen: set[tuple[str, str]] = set()
    out: list[dict] = []

    def scan(section: str, doc) -> None:
        for marker in scan_pending_markers("\n".join(_strings(doc, _NOT_PRINTED))):
            if (section, marker) in seen:
                continue
            seen.add((section, marker))
            n = sum(1 for s, _ in seen if s == section)
            entry = {"section_key": f"pending:text:{section}:{n}", "reason": "pending",
                     "where": "text", "section": section, "marker": marker,
                     "what": marker.strip("[]").removeprefix("Placeholder:").strip()}
            # The details a person states in the study facts workbook to
            # clear it (pipeline.study_details), when it is one of theirs.
            if named := named_in(marker):
                entry["details"] = [{"key": k, "label": LABELS[k]} for k in named]
            out.append(entry)

    for key in sorted(sections):
        scan(key, sections[key])
    for unit, section in _TEXT_CACHES:
        for stem, doc in _cached_named(store, dtxsid, unit):
            if section is None:
                # _cache_interpretation_<organ>_<sex>_<hash> → genomics_<organ>_<sex>
                rest = stem.removeprefix(f"_cache_{unit}").rsplit("_", 1)[0]
                scan(f"genomics_{rest}", doc)
            else:
                scan(section, doc)
    return out


def identity_pending(store, dtxsid: str) -> list[dict]:
    """The test article the report is titled with: its name and its CASRN are
    on record (identity.json)."""
    identity = store.read_json(dtxsid, "identity.json")
    identity = identity if isinstance(identity, dict) else {}
    words = {"name": "The test article's name is not on record.",
             "casrn": "The test article's CASRN is not on record."}
    return [{"section_key": f"pending:identity:{field}", "reason": "pending",
             "where": "identity", "field": field, "what": say}
            for field, say in words.items() if not str(identity.get(field) or "").strip()]


def section_blockers(store, dtxsid: str, catalog, titles: dict, sections: dict, owns,
                     *, processed: bool, already: frozenset = frozenset()) -> list[dict]:
    """Of the sections ``owns`` selects: the front matter a person states that
    is not stated, a written section with no text, and each section approved
    one by one that is not approved (or whose printed content changed since).
    ``already``: keys the verdict lists as out of date, not listed twice."""
    from pipeline.report_details import FILE as DETAILS_FILE
    from rendering.front_matter import resolve_front_matter_status
    from workflow.section_catalog import approved_one_by_one

    out: list[dict] = []
    stated = None
    for spec in catalog:
        if not owns(spec) or spec.instance_of is not None:
            continue
        if spec.kind == "authored" and not spec.approvable:
            # Supplied or standard text: only what a person states can be missing.
            if stated is None:
                details = store.read_json(dtxsid, DETAILS_FILE)
                stated = resolve_front_matter_status(
                    details if isinstance(details, dict) else None, abstract_filled=True)
            if not stated.get(spec.key, {}).get("has_content", True):
                out.append({"section_key": f"pending:report_details:{spec.key}",
                            "reason": "pending", "where": "report_details", "part": spec.key,
                            "what": f"The {_title(spec, titles)} are not stated."})
            continue
        if not spec.approvable or spec.key in sections:
            continue
        if spec.data_dependent and not processed:
            continue                      # the study is not processed: said once, there
        if not _cached_named(store, dtxsid, spec.key + "_"):
            # No saved section and nothing Process keeps under its name.
            out.append({"section_key": f"pending:section:{spec.key}", "reason": "pending",
                        "where": "section", "section": spec.key,
                        "what": f"The {_title(spec, titles)} has no text."})
    for key in approved_one_by_one(catalog, sections, owns):
        section = sections[key]
        if key in already:
            continue
        if not section.get("approved"):
            out.append({"section_key": f"approval:{key}", "reason": "not_approved",
                        "section": key})
        elif section.get("review"):
            # Approved, and what it prints changed under the approval (C2).
            out.append({"section_key": f"approval:{key}", "reason": "not_approved",
                        "section": key, "why": "changed_since_approval"})
    return out


# ---------------------------------------------------------------------------
# One session's own blockers, and a report's with its studies folded in
# ---------------------------------------------------------------------------

def _data_blockers(store, dtxsid: str, catalog_titles, *, owns, stale: frozenset) -> list[dict]:
    """A study's own: processed, its method, its sections and its text."""
    from workflow.engine import is_processed

    out: list[dict] = []
    processed = is_processed(store.session_dir(dtxsid))
    if not processed:
        out.append({"section_key": "study", "reason": "study_not_processed"})
    out += method_blockers(store, dtxsid)
    out += facts_blockers(store, dtxsid)
    sections = store.read_section_dicts(dtxsid)
    if processed:
        out += text_pending(store, dtxsid, sections)
    if catalog_titles is not None:
        catalog, titles = catalog_titles
        out += section_blockers(store, dtxsid, catalog, titles, sections, owns,
                                processed=processed, already=stale)
    return out


# ---------------------------------------------------------------------------
# The first four checks: out-of-date sections, BMD review, citations, and the
# comparison with the laboratory's own summaries
# ---------------------------------------------------------------------------

def stale_blockers(sections: dict) -> list[dict]:
    """The session's own sections a change of data left out of date
    (workflow.reprocess): each blocks until a person accepts it again.  The
    reason is the one the reprocess stamped, else "stale"."""
    from workflow.reprocess import blocking_llm_sections

    out = []
    for key in blocking_llm_sections(sections):
        regen = sections.get(key, {}).get("regenerated")
        out.append({"section_key": key,
                    "reason": regen.get("reason") if isinstance(regen, dict) else "stale"})
    return out


def existing_members(store, dtxsid: str) -> list[str]:
    """The sessions of the studies a report covers that exist.  A listed study
    that does not is a blocker of its own (``further_blockers``), and is not
    read: the production store would create its folder."""
    from rendering.report_compose import STUDIES_FILE

    members = store.read_json(dtxsid, STUDIES_FILE)
    return [session for session in (members if isinstance(members, dict) else {}).values()
            if session_exists(store, session)]


def _of_session(entry: dict, session: str, dtxsid: str) -> dict:
    """A blocker with the study it is of, when that is not the report itself."""
    return entry if session == dtxsid else {**entry, "session": session}


def bmd_review_blockers(store, dtxsid: str, sessions: list[str]) -> list[dict]:
    """An apical BMD far below its NOEL/LOEL needs a reviewer's decision, and
    the decision a Process to take effect (pipeline.bmd_review): one blocker
    per flag not settled, in the study it is of."""
    from pipeline.bmd_review import FLAGS_FILE, REVIEWS_FILE, unsettled

    out = []
    for session in sessions:
        flags = (store.read_json(session, FLAGS_FILE) or {}).get("flags") or []
        reviews = store.read_json(session, REVIEWS_FILE) or {}
        prefix = "" if session == dtxsid else f"{session}:"
        for item in unsettled(flags, reviews):
            out.append(_of_session({"section_key": f"bmd_review:{prefix}{item['key']}",
                                    "reason": item["reason"]}, session, dtxsid))
    return out


def citation_blockers(store, dtxsid: str) -> list[dict]:
    """The citations are checked on the report as it stands, and the check
    found no error (rendering.citations_validate, ADR-0038).  Once that check
    holds, what it does not judge is a person's: each listed reference and
    each sentence that cites it has a verdict that holds, and none is a
    rejection (rendering.reference_verdicts, ADR-0043).  A reference that does
    not name the test article has a third verdict to wait for
    (rendering.reference_chemical).  The verdicts are read from the check that
    holds, so only then; a published book's content has none."""
    from rendering.citations_validate import PASSED, RECORD_FILE, status
    from rendering.reference_verdicts import FILE as VERDICTS, unsettled

    record = store.read_json(dtxsid, RECORD_FILE)
    check = status(dtxsid, record)
    if check["state"] != PASSED:
        return [{"section_key": "citations", "reason": f"citations_{check['state']}"}]
    if role_of(store, dtxsid) == COMPANION:
        return []
    from common.session_files import session_folder
    from rendering.reference_chemical import flagged

    return unsettled(record, store.read_json(dtxsid, VERDICTS),
                     flagged(session_folder(dtxsid), record))


def coherence_blockers(store, dtxsid: str) -> list[dict]:
    """The report's sections were checked against each other on the report as
    it stands, and every contradiction the check found has a person's answer
    (narrative.coherence_check, ADR-0046).  A report never checked, or changed
    since its check, blocks, as the citation check does.  The check is the
    report's: a study of a report over several studies has none of its own,
    and a published book's content has none."""
    from narrative.coherence_check import ANSWERS_FILE, RECORD_FILE, unanswered

    if role_of(store, dtxsid) in (COMPANION, MEMBER):
        return []
    return unanswered(dtxsid, store.read_json(dtxsid, RECORD_FILE),
                      store.read_json(dtxsid, ANSWERS_FILE) or {})


def comparison_blockers(store, dtxsid: str, sessions: list[str]) -> list[dict]:
    """What the application computed is held against what a package's PDF
    states of the same thing (pipeline.pdf_compare, ADR-0041): a real
    difference blocks, in the study it is of."""
    from pipeline.pdf_compare import RECORD_FILE, blocking
    from pipeline.pdf_data import DATA_FILE

    out = []
    for session in sessions:
        prefix = "" if session == dtxsid else f"{session}:"
        for item in blocking(store.read_json(session, DATA_FILE),
                             store.read_json(session, RECORD_FILE)):
            key = item["section_key"].replace("comparison:", f"comparison:{prefix}", 1)
            out.append(_of_session({**item, "section_key": key}, session, dtxsid))
    return out


# ---------------------------------------------------------------------------
# The further checks, folded per study
# ---------------------------------------------------------------------------

def fold(blockers: list[dict], session: str) -> list[dict]:
    """A study's blockers as its report lists them: the key names the study's
    session after its kind, and the entry carries ``session``."""
    out = []
    for b in blockers:
        kind, _, rest = b["section_key"].partition(":")
        key = f"{kind}:{session}:{rest}" if rest else f"{kind}:{session}"
        out.append({**b, "section_key": key, "session": session})
    return out


def further_blockers(store, dtxsid: str, own_stale: frozenset = frozenset()) -> list[dict]:
    """Everything publishing waits for beyond the four checks the engine makes
    itself, in the order of ``workflow.publish_checks.CHECKS`` within each
    session: the report's own first, then each study it covers.
    ``own_stale``: the session's own sections already listed as out of date."""
    from rendering.report_compose import STUDIES_FILE
    from workflow.reprocess import blocking_llm_sections

    role = role_of(store, dtxsid)
    if role == COMPANION:
        return []
    out, catalog_titles = definition_blockers(store, dtxsid)
    if role in (STUDY, MEMBER):
        owns = (lambda spec: True) if role == STUDY else (lambda spec: spec.data_dependent)
        if role == STUDY:
            out += identity_pending(store, dtxsid)
        return out + _data_blockers(store, dtxsid, catalog_titles, owns=owns, stale=own_stale)

    members = store.read_json(dtxsid, STUDIES_FILE) or {}
    if not members:
        out.append({"section_key": "studies", "reason": "no_study"})
    out += identity_pending(store, dtxsid)
    if catalog_titles is not None:
        catalog, titles = catalog_titles
        out += section_blockers(store, dtxsid, catalog, titles,
                                store.read_section_dicts(dtxsid),
                                lambda spec: not spec.data_dependent,
                                processed=True, already=own_stale)
    for key, member in members.items():
        if not session_exists(store, member):
            out.append({"section_key": f"study:{member}", "reason": "study_missing",
                        "session": member, "study": key})
            continue
        own, _ = definition_blockers_of_member(store, member)
        sections = store.read_section_dicts(member)
        stale = blocking_llm_sections(sections)
        for section in stale:
            regen = sections.get(section, {}).get("regenerated")
            own.append({"section_key": f"section:{section}", "section": section,
                        "reason": regen.get("reason") if isinstance(regen, dict) else "stale"})
        own += _data_blockers(store, member, catalog_titles,
                              owns=lambda spec: spec.data_dependent, stale=frozenset(stale))
        out += [{**b, "study": key} for b in fold(own, member)]
    return out


def definition_blockers_of_member(store, member: str) -> tuple[list[dict], None]:
    """A study of a report prints through the report's definition; of its own
    only a fixed snapshot can be broken (it is what the study renders from
    when it is looked at alone, and what its Process wrote its text for)."""
    from document_model import definition_pin

    try:
        pin = store.read_json(member, definition_pin.PIN_FILE)
        if isinstance(pin, dict) and pin.get("mode") == definition_pin.FIXED:
            definition_pin.load_snapshot(member)
    except Exception as exc:  # noqa: BLE001 — whatever stops the read is the blocker
        return [{"section_key": "definition", "reason": "definition_unreadable",
                 "problem": str(exc)}], None
    return [], None
