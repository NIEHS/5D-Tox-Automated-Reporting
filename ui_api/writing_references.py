"""
ui_api.writing_references — a report's citations: the check of the report as
it is presented, the reference list that check derived, the recorded sources
the report does not list, and what the writers cited (the demo path, spec §4
S4; ADR-0038).

Three things are served, and they are different things:

  * **the citation check** (rendering.citations_validate): an act on the
    report as presented, with a record. Where it stands is derived, never
    stored (``not_checked``, ``out_of_date``, ``failed``, ``passed``). The
    reference list and its numbers are not stored either: they are derived
    from what the report prints, so the list served here is the one the last
    check derived, and the answer says when it no longer holds;
  * **the recorded sources the report does not list**, each with the reason:
    the text that cites it is not part of this report, or no text cites it;
  * **the writers' check**: whether each citation a model wrote points at a
    source it was offered (the Background's own record; the gene-level
    interpretations' pools, narrative.references_builder). It is recorded
    with the texts, so it is served whether or not the report was checked.

For a paper of a knowledge base the statements the knowledge base extracted
from it are read from its ``paper_claims`` table (knowledge_base.registry
names the database). Nothing here judges whether a paper supports a sentence,
and the answer says so (``CHECK_SAYS``).

A study of a report prints no list of its own: the answer points at the
report's.

Reading has no side effects.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

from narrative.placed_citations import sentences as sentences_of
from ui_api.sessions import existing_session
from ui_api.writing import (
    _json, _kind, _latest, citation_check_of_background, interpretation_title,
)

logger = logging.getLogger(__name__)

# What the checks do and do not establish, in the words the page shows as
# they stand.
CHECK_SAYS = ("The check establishes that a citation points at a source. It does not judge "
              "whether the source supports the sentence.")

NUMBERING_SAY = ("Numbered as the report prints them: each source at its first citation, in "
                 "reading order. Only the sources the printed text cites are listed, each once.")

_KIND_OF_ORIGIN = {"background": "background_source", "knowledge_base": "paper",
                   "library": "boilerplate", "person": "person_source"}

_WHY_NOT_LISTED = {
    "unprinted_text": ("Cited only by text this report does not print: its definition leaves "
                       "that text out."),
    "not_cited": "No text cites it.",
}


# ---------------------------------------------------------------------------
# The check of the report as presented
# ---------------------------------------------------------------------------

def _when(record: dict) -> str:
    stamp = str(record.get("checked_at") or "")
    when = stamp[:16].replace("T", " at ") if stamp else "at an unrecorded time"
    return f"{when}{' by ' + record['checked_by'] if record.get('checked_by') else ''}"


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _state_say(state: str, record: dict | None) -> str:
    if state == "not_checked" or not record:
        return ("The citations of this report have not been checked. The reference list is "
                "derived from what the report prints, so there is no list to show until they "
                "are checked.")
    counts = record.get("counts") or {}
    if state == "out_of_date":
        return (f"The report changed after its citations were checked ({_when(record)}). What "
                "is shown below is the result as it was then. Check the citations again.")
    if state == "failed":
        return (f"The check of {_when(record)} found "
                f"{_plural(counts.get('errors', 0), 'error', 'errors')}. Each is listed below. "
                "The report can't be published until they are corrected and the citations are "
                "checked again.")
    warnings = counts.get("warnings", 0)
    return (f"The citations were checked on the report as it stands ({_when(record)}): no error."
            + (f" {_plural(warnings, 'check', 'checks')} could not be made or "
               f"{'needs' if warnings == 1 else 'need'} a look; "
               f"{'it is' if warnings == 1 else 'they are'} listed below." if warnings else ""))


def _check_verdict(dtxsid: str, kind: dict) -> dict:
    """Whether the page offers "Check the citations" on this session, and why
    not (ui_api.writing_acts)."""
    from ui_api.writing_acts import citation_check_verdict
    return citation_check_verdict(dtxsid, kind)


def _printed(dtxsid: str, kind: dict) -> tuple[dict, dict | None]:
    """(where the check stands and what it found, the record)."""
    from rendering.citations_validate import NOT_JUDGED, read_record, status

    record = read_record(dtxsid)
    stand = status(dtxsid, record)
    return {
        "state": stand["state"], "say": _state_say(stand["state"], record),
        "checked_at": (record or {}).get("checked_at"),
        "checked_by": (record or {}).get("checked_by"),
        "counts": (record or {}).get("counts"),
        "tracked": (record or {}).get("tracked"),
        "findings": [{"severity": f.get("severity"), "code": f.get("code"),
                      "say": f.get("message"), "sentences": list(f.get("sentences") or [])}
                     for f in (record or {}).get("findings") or []],
        "not_judged": list((record or {}).get("not_judged") or NOT_JUDGED),
        "act": _check_verdict(dtxsid, kind),
    }, record


# ---------------------------------------------------------------------------
# The entries
# ---------------------------------------------------------------------------

def _claims(db_path, paper_ids: list[str]) -> dict[str, list[str]]:
    """{paper id: the statements the knowledge base extracted from it}."""
    ids = [p for p in dict.fromkeys(paper_ids) if p]
    if not ids:
        return {}
    from knowledge_base.toxkb import ToxKBQuerier
    with ToxKBQuerier(str(db_path)) as kb:
        rows = kb.con.execute(
            "SELECT paper_id, claim FROM paper_claims "
            f"WHERE paper_id IN ({','.join('?' * len(ids))})", ids).fetchall()
    out: dict[str, list[str]] = {}
    for paper_id, claim in rows:
        if claim and claim not in out.setdefault(paper_id, []):
            out[paper_id].append(claim)
    return out


def _statements(sources: list[dict]) -> dict[tuple[str, str], list[str] | None]:
    """{(knowledge base, paper id): the statements extracted from the paper},
    None where the knowledge base cannot be read."""
    from knowledge_base import registry

    wanted: dict[str, list[str]] = {}
    for s in sources:
        if s.get("knowledge_base") and s.get("paper_id"):
            wanted.setdefault(s["knowledge_base"], []).append(s["paper_id"])
    out: dict[tuple[str, str], list[str] | None] = {}
    for name, ids in wanted.items():
        try:
            claims = _claims(registry.db_path(name), ids)
        except Exception as exc:  # noqa: BLE001 — the list stands without the statements
            logger.warning("Statements of the papers of %s not read: %s", name, exc)
            claims = None
        for paper_id in ids:
            out[(name, paper_id)] = None if claims is None else claims.get(paper_id, [])
    return out


def _entry(dtxsid: str, source: dict, statements: dict) -> dict:
    """One source of the check's record as the page shows it."""
    kind = _KIND_OF_ORIGIN.get(source.get("origin"), "as_given")
    doi = source.get("doi") or None
    sentences = list(source.get("sentences") or [])
    return {
        "n": source.get("number"), "slug": source.get("slug"), "kind": kind,
        "listed": source.get("number") is not None,
        "why_not_listed": _WHY_NOT_LISTED.get(source.get("reason")),
        "study": None, "study_id": dtxsid,
        "entry": source.get("entry"),
        "text": None if source.get("title") else (source.get("text") or source.get("entry")),
        "url": source.get("url") or (f"https://doi.org/{doi}" if doi else None),
        "title": source.get("title"), "year": source.get("year"),
        "venue": source.get("container"), "doi": doi,
        "genes": list(source.get("genes") or []),
        "knowledge_base": source.get("knowledge_base"),
        "checked": source.get("doi_state") or source.get("address_state"),
        "cited": source.get("cited", 0),
        "cited_in": ([{"part": "", "part_title": "In the report as presented", "study": None,
                       "study_id": dtxsid, "sentences": sentences}] if sentences else []),
        "statements": (statements.get((source.get("knowledge_base"), source.get("paper_id")))
                       if kind == "paper" else None),
    }


# ---------------------------------------------------------------------------
# The sources recorded with the written parts
# ---------------------------------------------------------------------------

RECORDED_SAY = ("The sources recorded with the written parts, whether or not the report's "
                "citations were checked: the sources gathered for the Background, the "
                "papers of the knowledge base offered to each gene-level interpretation, "
                "and, for every other section, the sources its text cites (a section that "
                "cites none is listed with none; one that was never written is listed "
                "as not written yet). "
                "Each shows the sentences that cite it, as the writer wrote them, and for a "
                "paper the statements the knowledge base extracted from it. They carry no "
                "numbers: the report's numbers follow from what it prints, at the check.")

_POOLED = re.compile(r"\[(P\d+(?:\s*,\s*P\d+)*)\]")


def _blank(dtxsid: str, study: str | None) -> dict:
    return {"n": None, "slug": None, "listed": False, "why_not_listed": None,
            "study": study, "study_id": dtxsid, "entry": None, "text": None, "url": None,
            "title": None, "year": None, "venue": None, "doi": None, "genes": [],
            "knowledge_base": None, "checked": None, "cited": 0, "cited_in": [],
            "statements": None,
            # What "Add this source" starts from (the parts of the entry that
            # are recorded); None for a source that is already one a person
            # can place (the library's, one added by hand).
            "prefill": None, "added_by_hand": False}


def _addable(session: Path, entries: list[dict]) -> list[dict]:
    """Mark, on each entry that has a ``prefill``, whether the study already
    holds it among the sources added by hand (the same DOI, address or
    entry): it is then not offered again."""
    from narrative.sources import identity_of, load_session_sources

    held = {r.get("identity") for r in load_session_sources(session).values()}
    for e in entries:
        fill = e.get("prefill")
        if fill and identity_of(fill) in held:
            e["prefill"], e["added_by_hand"] = None, True
    return entries


def _clean(fields: dict) -> dict:
    return {k: v for k, v in fields.items() if v not in (None, "", [])}


def _prefill_background(line: str, record: dict) -> dict:
    """A Background source as the parts of an entry: its record when the
    gatherer kept one, else the line as given and its address."""
    from narrative.sources import background_source

    if record.get("title"):
        return _clean({"kind": record.get("kind") or "other",
                       "authors": "\n".join(record.get("authors") or []),
                       "title": record.get("title"), "container": record.get("container"),
                       "year": str(record["year"]) if record.get("year") else None,
                       "volume": record.get("volume"), "issue": record.get("issue"),
                       "pages": record.get("pages"), "doi": record.get("doi"),
                       "url": record.get("url")})
    as_line = background_source(line)
    return _clean({"kind": as_line["kind"], "text": as_line["text"], "url": as_line["url"]})


def _background_recorded(dtxsid: str, session: Path) -> list[dict]:
    """The sources gathered for the Background, each with the sentences of
    the Background that cite it by its number."""
    from narrative.sources import NUMBERED_RE, expand_numbers

    section = _json(session / "background.json")
    if not isinstance(section, dict):
        return []
    lines = [l for l in section.get("references") or [] if isinstance(l, str)]
    records = section.get("sources") if isinstance(section.get("sources"), list) else []
    citing: dict[int, list[str]] = {}
    for sentence in sentences_of(section.get("paragraphs")):
        for run in NUMBERED_RE.findall(sentence):
            for n in expand_numbers(run):
                if sentence not in citing.setdefault(n, []):
                    citing[n].append(sentence)
    out = []
    for i, line in enumerate(lines):
        match = re.match(r"\s*\[(\d+)\]\s*", line)
        number = int(match.group(1)) if match else i + 1
        record = records[i] if i < len(records) and isinstance(records[i], dict) else {}
        said = citing.get(number, [])
        out.append({**_blank(dtxsid, None), "kind": "background_source",
                    "slug": f"background-{number}",
                    "entry": line[match.end():] if match else line,
                    "title": record.get("title"), "year": record.get("year"),
                    "venue": record.get("container"), "url": record.get("url"),
                    "prefill": _prefill_background(line[match.end():] if match else line, record),
                    "cited": len(said),
                    "cited_in": ([{"part": "background", "part_title": "Background",
                                   "study": None, "study_id": dtxsid, "sentences": said}]
                                 if said else [])})
    return out


def _papers_recorded(dtxsid: str, session: Path, study: str | None,
                     only: str | None = None) -> list[dict]:
    """The papers offered to a study's gene-level interpretations, each once,
    with the sentences of each interpretation that cite it."""
    from ui_api.writing import _paragraphs, interpretation_keys, interpretation_of

    papers: dict[str, dict] = {}
    for key, organ, sex in interpretation_keys(session):
        if only is not None and key != only:
            continue
        cache = interpretation_of(session, organ, sex) or {}
        kb = cache.get("knowledge_base") if isinstance(cache.get("knowledge_base"), dict) else {}
        sentences = sentences_of(_paragraphs(cache.get("gene_set_narrative"))
                               + _paragraphs(cache.get("gene_narrative")))
        citing: dict[str, list[str]] = {}
        for sentence in sentences:
            for run in _POOLED.findall(sentence):
                for token in re.split(r"\s*,\s*", run):
                    if sentence not in citing.setdefault(token, []):
                        citing[token].append(sentence)
        for paper in cache.get("reference_pool") or []:
            if not isinstance(paper, dict) or not paper.get("paper_id"):
                continue
            doi = paper.get("doi") or None
            entry = papers.setdefault(paper["paper_id"], {
                **_blank(dtxsid, study), "kind": "paper", "slug": paper["paper_id"],
                "paper_id": paper["paper_id"], "title": paper.get("title"),
                "year": paper.get("year"), "venue": paper.get("venue"), "doi": doi,
                "url": f"https://doi.org/{doi}" if doi else None,
                "knowledge_base": kb.get("name"),
                "prefill": _clean({
                    "kind": "paper", "authors": "\n".join(paper.get("authors") or []),
                    "title": paper.get("title"), "container": paper.get("venue"),
                    "year": str(paper["year"]) if paper.get("year") else None, "doi": doi})})
            entry["genes"] = sorted(set(entry["genes"]) | set(paper.get("genes") or []))
            # The name this interpretation's text cites the paper by ("P2"):
            # one interpretation's own, so only told for a single part.
            if only is not None and paper.get("token"):
                entry["token"] = paper["token"]
            said = citing.get(paper.get("token"), [])
            if said:
                entry["cited"] += len(said)
                entry["cited_in"].append({
                    "part": key, "part_title": interpretation_title(organ, sex),
                    "study": study, "study_id": dtxsid, "sentences": said})
    return list(papers.values())


def _citable(session: Path) -> dict[str, dict]:
    """The sources any text of the study may cite by a token: the definitions'
    source library (what a document of this kind cites whatever the study),
    and the sources people added, the study's own and its report's."""
    from narrative.sources import load_library, load_session_sources
    from ui_api.studies import session_folder

    out = dict(load_library())
    kind = _kind(session.name)
    parent = (kind.get("relations") or {}).get("parent") if kind["kind"] == "member" else None
    if parent:
        out.update(load_session_sources(session_folder(parent)))
    out.update(load_session_sources(session))
    return out


def _texts(value) -> list[str]:
    """Every paragraph of a part's text, as the part's answer holds it."""
    out: list[str] = []
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for key in ("paragraphs", "caption", "text", "also", "sentences"):
            out.extend(_texts(value.get(key)))
    elif isinstance(value, list):
        for item in value:
            out.extend(_texts(item))
    return out


def _token_entries(dtxsid: str, session: Path, part: str, part_title: str | None,
                   text) -> tuple[list[dict], list[dict]]:
    """(the sources the part's text cites by a token, the citable sources it
    does not cite).  A token that names no source record is listed too, as
    what it is: a citation of nothing."""
    from narrative.sources import TOKEN_RE, format_entry

    citable = _citable(session)
    citing: dict[str, list[str]] = {}
    for sentence in sentences_of(_texts(text)):
        for slug in TOKEN_RE.findall(sentence):
            if sentence not in citing.setdefault(slug, []):
                citing[slug].append(sentence)

    def entry(slug: str, said: list[str]) -> dict:
        record = citable.get(slug)
        if record is None:
            return {**_blank(dtxsid, None), "kind": "unknown", "slug": slug,
                    "entry": f"No source is recorded under “{slug}”. The citation names "
                             "nothing the report can list.",
                    # Added under the name the text already cites it by.
                    "prefill": {"kind": "paper", "slug": slug},
                    "cited": len(said),
                    "cited_in": [{"part": part, "part_title": part_title or part, "study": None,
                                  "study_id": dtxsid, "sentences": said}]}
        origin = (record.get("origin") or {}).get("from")
        doi = record.get("doi") or None
        return {**_blank(dtxsid, None), "kind": _KIND_OF_ORIGIN.get(origin, "as_given"),
                "slug": slug, "entry": format_entry(record),
                "title": record.get("title"), "year": record.get("year"),
                "venue": record.get("container"), "doi": doi,
                "url": record.get("url") or (f"https://doi.org/{doi}" if doi else None),
                "added_by": (record.get("origin") or {}).get("added_by"),
                "cited": len(said),
                "cited_in": ([{"part": part, "part_title": part_title or part, "study": None,
                               "study_id": dtxsid, "sentences": said}] if said else [])}

    cited = [entry(slug, said) for slug, said in citing.items()]
    idle = [entry(slug, []) for slug in citable if slug not in citing]
    return cited, idle


def part_sources(dtxsid: str, session: Path, part: str, text=None,
                 part_title: str | None = None) -> dict:
    """The sources of one written part, for every part: first the ones its
    text cites, each with the sentences that cite it (and, for a paper of the
    knowledge base, the knowledge base's statements); then the ones it could
    cite and does not.

    Cited: the sources recorded with the part (the Background's own list, the
    papers offered to a gene-level interpretation) by their number, and any
    source cited by a token (``[[cite:jonckheere1954]]``): the definitions'
    library and the sources people added.  ``text``: the part's text, as its
    answer holds it."""
    entries: list[dict] = []
    title = "The sources of this section"
    if part == "background":
        entries = _background_recorded(dtxsid, session)
        title = "The sources gathered for the Background"
    elif part.startswith("genomics_"):
        entries = _papers_recorded(dtxsid, session, None, only=part)
        statements = _statements(entries)
        for paper in entries:
            paper["statements"] = statements.get((paper["knowledge_base"], paper.pop("paper_id")))
        title = "The papers offered to the model"
    by_token, idle = _token_entries(dtxsid, session, part, part_title, text)
    recorded = len(entries)
    entries = _addable(session, entries + by_token + idle)
    entries.sort(key=lambda e: e["cited"] == 0)                  # stable: cited first
    cited = sum(1 for e in entries if e["cited"])
    unknown = sum(1 for e in entries if e["kind"] == "unknown")
    if cited:
        say = f"{_plural(cited, 'source is', 'sources are')} cited in this section."
        if cited < len(entries):
            say += " The others are listed after them: they are not cited here."
    elif entries:
        say = "This section cites no source. The sources listed can be cited in it."
    else:
        say = "This section cites no source, and none is recorded that it could cite."
    if unknown:
        say += (f" {_plural(unknown, 'citation names', 'citations name')} no recorded source.")
    return {"title": title if recorded else "The sources of this section",
            "cited": cited, "unknown": unknown, "say": say, "entries": entries}


PLACING_SAY = ("A source can be cited at a sentence of this section: choose the source and "
               "the sentence. The citation is kept as a statement and shown in the text; "
               "the text itself is not edited, so it stays as long as the sentence stands.")


def placing(dtxsid: str, session: Path, part: str, answer: dict, placed: list[dict],
            applied: set[str], sources: dict) -> dict:
    """What the page needs to place a citation in a part: whether it can be
    done, the sources that can be placed (the definitions' library and the
    ones people added), the part's sentences, and the placements made, each
    with whether its sentence is still in the text."""
    from ui_api.demo import pair_of

    by_slug = {e["slug"]: e for e in sources["entries"]}
    pair = pair_of(dtxsid)
    if pair and pair["role"] == "finished":
        allowed, why = False, ("This is the finished report of a demonstration pair: it "
                               "is not changed.")
    elif not answer.get("exists", True):
        allowed, why = False, "This section has no text yet."
    else:
        allowed, why = True, None
    return {
        "say": PLACING_SAY,
        "allowed": allowed, "why_not": why,
        # A change a person makes to an approved section carries the approval:
        # the section stays approved, with the citation.
        "approved_say": ("This section is approved. A citation placed or taken back here "
                         "is a person's change to it, and the section stays approved with "
                         "that change." if allowed and answer.get("approved") else None),
        "sources": [{"slug": e["slug"], "label": (e["entry"] or e["title"] or e["slug"])[:200],
                     "kind": e["kind"]}
                    for e in sources["entries"] if e["kind"] in ("boilerplate", "person_source")],
        "sentences": sentences_of(_texts(answer.get("text"))),
        "placed": [{"id": p["id"], "slug": p["slug"], "sentence": p.get("sentence"),
                    "source": ((by_slug.get(p["slug"]) or {}).get("entry")
                               or (by_slug.get(p["slug"]) or {}).get("title") or p["slug"]),
                    "by": p.get("by"), "at": p.get("at"),
                    # False: the sentence is no longer in the text, so the
                    # citation is not printed.
                    "applied": p["id"] in applied}
                   for p in placed],
    }


def _recorded(dtxsid: str, session: Path, kind: dict) -> dict:
    """The sources recorded with the written parts, by where they come from;
    within each, the cited ones first."""
    from ui_api.studies import session_exists, session_folder

    groups = []
    if kind["kind"] != "member":
        background = _background_recorded(dtxsid, session)
        if background:
            groups.append({"key": "background", "title": "The Background's sources",
                           "entries": background})
    members = ([(m["id"], m["key"]) for m in kind["relations"]["members"]
                if session_exists(m["id"])]
               if kind["kind"] == "report" else [(dtxsid, None)])
    for sid, key in members:
        papers = _papers_recorded(sid, session_folder(sid), key)
        if papers:
            statements = _statements(papers)
            for paper in papers:
                paper["statements"] = statements.get(
                    (paper["knowledge_base"], paper.pop("paper_id")))
            groups.append({
                "key": f"papers-{sid}",
                "title": ("The papers offered to the gene-level interpretations"
                          + (f", {key} study" if key else "")),
                "entries": papers})
    # Every other written part of each study, whether or not it cites
    # anything: what its text cites by a token (the definitions' source
    # library, the sources people added).  Then, once, the sources of those
    # two kinds that no part cites: they can be cited.
    from ui_api.writing import RESULTS_KEY, writing_part
    token_kinds = ("boilerplate", "person_source", "unknown")
    cited_slugs: set[str] = set()
    idle: dict[str, dict] = {}
    for sid, key in members:
        for part in ("methods", RESULTS_KEY, "bmd_summary", "summary"):
            try:
                answer = writing_part(sid, part)
            except Exception:  # noqa: BLE001 — a part the study does not have is not listed
                continue
            own = [e for e in (answer.get("sources") or {}).get("entries") or []
                   if e["kind"] in token_kinds]
            for e in own:
                e["study"], e["study_id"] = key, sid
                (cited_slugs.add(e["slug"]) if e["cited"] else idle.setdefault(e["slug"], e))
            groups.append({
                "key": f"{part}-{sid}",
                "title": (answer.get("title") or part) + (f", {key} study" if key else ""),
                # A section never written cites nothing because it says nothing.
                "written": bool(answer.get("exists")),
                "entries": [e for e in own if e["cited"]]})
    can_be_cited = [e for slug, e in idle.items() if slug not in cited_slugs]
    if can_be_cited:
        groups.append({"key": "can-be-cited",
                       "title": "Sources that can be cited and that no section cites",
                       "entries": can_be_cited})
    for group in groups:
        for sid in {e["study_id"] for e in group["entries"]}:
            _addable(session_folder(sid), [e for e in group["entries"] if e["study_id"] == sid])
        group["entries"].sort(key=lambda e: e["cited"] == 0)     # stable: cited first
        group["cited"] = sum(1 for e in group["entries"] if e["cited"])
    return {"say": RECORDED_SAY, "groups": groups,
            "count": sum(len(g["entries"]) for g in groups)}


# ---------------------------------------------------------------------------
# The writers' check
# ---------------------------------------------------------------------------

def _knowledge_base(dtxsid: str, session: Path) -> dict:
    """The knowledge base a study reads now, and the one recorded with its
    results (knowledge_base.json): ``{name, recorded_name, same, usable}``."""
    from knowledge_base.registry import kb_or_none
    recorded = _json(session / "knowledge_base.json")
    recorded = recorded if isinstance(recorded, dict) else {}
    try:
        kb = kb_or_none(dtxsid)
    except Exception as exc:  # noqa: BLE001 — reported as not usable
        logger.warning("Knowledge base of %s not resolved: %s", dtxsid, exc)
        kb = None
    return {"name": (kb or {}).get("name"), "recorded_name": recorded.get("name"),
            "same": bool(kb) and (not recorded.get("sha256") or kb.get("sha256") == recorded.get("sha256")),
            "usable": kb is not None}


def _study_check(dtxsid: str, session: Path, key: str | None) -> tuple[dict, dict]:
    """(what a study's gene-level interpretations cited outside the papers
    offered to them, its knowledge base)."""
    from narrative.references_builder import build_session_references

    # The writers' own assembly reports what they cited outside their pools
    # and the citations in text a person edited; its numbering is not used.
    genomics = _latest(session, "genomics") or {}
    warnings = build_session_references(session, genomics, dtxsid=dtxsid)["warnings"]
    unresolved = [w for w in warnings if w.get("issue") == "unresolved_citation"]
    edited = [w for w in warnings if w.get("issue") != "unresolved_citation"]
    untraced = sum(len(w.get("tokens") or []) for w in unresolved)
    kb = _knowledge_base(dtxsid, session)
    check = {
        "where": "interpretations", "study": key, "study_id": dtxsid,
        "untraced": untraced, "removed": True,
        "say": ("Every citation in the gene-level interpretations points at a paper that "
                "was offered." if not untraced else
                f"{untraced} citation{'' if untraced == 1 else 's'} in the gene-level "
                "interpretations could not be traced to a paper that was offered. Each was "
                "removed from the printed text."),
        "items": [{"token": ", ".join(f"[{t}]" for t in w.get("tokens") or []), "sentence": s,
                   "what": f"{interpretation_title(w.get('organ', ''), w.get('sex', ''))}"}
                  for w in unresolved for s in w.get("sentences") or []],
        # Citations in text a person edited, which no record ties to a source.
        "edited_text_warnings": len(edited),
    }
    return check, {"study": key, "study_id": dtxsid, **kb}


# ---------------------------------------------------------------------------
# The read
# ---------------------------------------------------------------------------

def references(dtxsid: str) -> dict:
    """The check of the report's citations, the reference list it derived
    (with what cites each entry and what the knowledge base holds of a paper),
    the recorded sources not listed, and the writers' check."""
    from ui_api.studies import session_exists, session_folder

    session = existing_session(dtxsid)
    kind = _kind(dtxsid)
    checks: list[dict] = []
    knowledge_bases: list[dict] = []
    out: dict = {"id": dtxsid, "kind": kind["kind"], "check_says": CHECK_SAYS,
                 "numbering_say": NUMBERING_SAY}

    if kind["kind"] != "member":
        check = citation_check_of_background(_json(session / "background.json"))
        if check is not None:
            checks.append({"where": "background", "study": None, "study_id": dtxsid,
                           "untraced": check["untraced"], "removed": False,
                           "say": check["say"], "items": check["items"],
                           "edited_text_warnings": 0})
    if kind["kind"] == "report":
        for member in kind["relations"]["members"]:
            if not session_exists(member["id"]):
                continue
            check, kb = _study_check(member["id"], session_folder(member["id"]), member["key"])
            checks.append(check)
            knowledge_bases.append(kb)
    else:
        check, kb = _study_check(dtxsid, session, None)
        checks.append(check)
        knowledge_bases.append(kb)

    entries: list[dict] = []
    not_listed: list[dict] = []
    if kind["kind"] == "member":
        # The report prints the list; a study of it has none of its own.
        out["report"] = {"id": kind["relations"]["parent"]}
        out["printed"] = None
    else:
        out["printed"], record = _printed(dtxsid, kind)
        listed = list((record or {}).get("references") or [])
        idle = list((record or {}).get("not_listed") or [])
        statements = _statements(listed + idle)
        entries = [_entry(dtxsid, s, statements) for s in listed]
        not_listed = [_entry(dtxsid, s, statements) for s in idle]

    untraced = sum(c["untraced"] for c in checks)
    out["recorded"] = _recorded(dtxsid, session, kind)
    out.update({
        "entries": entries,
        "not_listed": not_listed,
        "check": {"untraced": untraced,
                  "removed": sum(c["untraced"] for c in checks if c["removed"]),
                  "say": ("Every citation a model wrote points at a source that was supplied "
                          "to it." if not untraced
                          else f"{untraced} citation{'' if untraced == 1 else 's'} a model "
                               "wrote could not be traced to a supplied source."),
                  "parts": checks},
        "knowledge_bases": knowledge_bases,
    })
    return out
