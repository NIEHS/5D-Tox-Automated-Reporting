"""
rendering/reference_chemical.py — does a cited source name the test article?

A report's Background is written from public documents gathered for the
chemical, and a person may add sources of their own.  Either can be a
document about another chemical: an isomer, a compound of a similar name, a
class the test article belongs to.  A program cannot say that such a source is
wrong, since a rightly cited source need not name the chemical.  It can say
that the source does not name it, and leave the rest to the person who
validates the reference (rendering.reference_verdicts).

So, for each reference of the two origins the question applies to:

  * what is searched: the reference's entry as printed, and the text the
    writer was given of it when that is on record (the document read, or a
    paper's abstract: narrative.background_writer.documents_said, from the
    recorded prompt of the Background's last run);
  * what is searched for: the names the study has of its test article
    (identity.json: the name, the CAS number, the DTXSID) and the names the
    Background's sources were gathered by, where its last run recorded them
    (the IUPAC name and the synonyms of the chemical's public record: a
    document that says "p-dichlorobenzene" names 1,4-dichlorobenzene);
  * the answer: named, and by which of them, or not named.

Not asked of the other origins: a paper of the knowledge base is about a gene
or a pathway, a boilerplate source about a method or a program, a document of
the study's own files is the study's.

Derived on every read from what is on record; nothing is stored, no network,
no model.
"""

from __future__ import annotations

import re
from pathlib import Path

from common.session_files import read_dict_or

#: The origins of a source (narrative.sources) the question is asked of.
ASKED_OF = ("background", "person")

ENTRY, TEXT = "its entry", "the text the writer was given of it"

_SPLIT = re.compile(r"[^0-9a-z]+")


def _flat(text) -> str:
    """Lower case, every run of other characters one space, padded: so that
    "1,4-Dichlorobenzene" and "1,4 dichlorobenzene" read the same and a term
    is found only as whole words."""
    return " " + " ".join(w for w in _SPLIT.split(str(text or "").lower()) if w) + " "


#: A synonym is searched for only when it is this long without its
#: punctuation: a short trade name or abbreviation is found in too many texts
#: that do not mean the chemical.
_SYNONYM_AT_LEAST = 6


def terms(identity: dict | None, gathered_by=()) -> list[dict]:
    """The names the study has of its test article: ``[{what, term}]``.
    ``gathered_by``: the names the Background's sources were gathered by."""
    identity = identity if isinstance(identity, dict) else {}
    out, seen = [], set()

    def add(what: str, term, at_least: int = 3) -> None:
        term = str(term or "").strip()
        if len(_flat(term).strip()) >= at_least and _flat(term) not in seen:
            seen.add(_flat(term))
            out.append({"what": what, "term": term})

    add("name", identity.get("name"))
    add("CAS number", identity.get("casrn"))
    add("DTXSID", str(identity.get("dtxsid") or "").split("_")[0])
    for name in [*(identity.get("synonyms") or []), *gathered_by]:
        add("synonym", name, _SYNONYM_AT_LEAST)
    return out


def named_by(text, names: list[dict]) -> list[dict]:
    """The terms of ``names`` the text holds, as whole words."""
    flat = _flat(text)
    return [t for t in names if _flat(t["term"]) in flat]


def _last_run(session: Path) -> dict:
    """The record of the Background's last run that can be read; {} when none."""
    import json

    folder = session / "narrative_runs" / "background"
    for path in sorted(folder.glob("r*.json"), reverse=True) if folder.is_dir() else []:
        try:
            run = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(run, dict):
            return run
    return {}


def names_of(session) -> list[dict]:
    """The names a study's sources are searched for: ``terms`` of its
    identity and of what its Background's last run was gathered by."""
    session = Path(session)
    gathered_by = _last_run(session).get("chemical_names")
    return terms(read_dict_or(session / "identity.json", {}),
                 gathered_by if isinstance(gathered_by, list) else ())


def texts_given(session) -> dict[str, str]:
    """{a Background source's slug: the text the writer was given of it}, from
    the record of the Background's last run.  Empty when there is no such
    record or it holds no prompt."""
    from narrative.background_writer import documents_said
    from narrative.sources import background_sources

    session = Path(session)
    background = read_dict_or(session / "background.json", {})
    _, by_number = background_sources(background.get("references") or [],
                                      background.get("sources") or [])
    prompt = (_last_run(session).get("prompt") or {}).get("user")
    said = documents_said(prompt or "")
    return {by_number[n]: text for n, text in said.items() if n in by_number}


def flags(session, record: dict | None) -> dict[str, dict]:
    """For each reference the question is asked of, by slug::

        {"named": bool, "by": [{what, term}], "searched": [ENTRY, TEXT?],
         "text_on_record": bool, "terms": [{what, term}]}

    ``record``: the citation check's record.  A study that records no name of
    its test article asks nothing: there is nothing to search for."""
    session = Path(session)
    names = names_of(session)
    if not names:
        return {}
    given = None
    out = {}
    for ref in (record or {}).get("references") or []:
        slug = ref.get("slug")
        if not slug or ref.get("origin") not in ASKED_OF:
            continue
        if given is None:
            given = texts_given(session)
        entry = " ".join(str(ref.get(k) or "") for k in ("entry", "title", "text", "container"))
        text = given.get(slug)
        found = named_by(entry, names)
        searched = [ENTRY]
        if text:
            searched.append(TEXT)
            found += [t for t in named_by(text, names) if t not in found]
        out[slug] = {"named": bool(found), "by": found, "searched": searched,
                     "text_on_record": bool(text), "terms": names}
    return out


def flagged(session, record: dict | None) -> set[str]:
    """The slugs of the references that do not name the test article."""
    return {slug for slug, flag in flags(session, record).items() if not flag["named"]}
