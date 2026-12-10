"""
ui_api.report_format — the document definition a session renders from, in a
person's words: which book's format it is, what the report covers, what was
altered, and what a new study of an id would bring (``format_brings``, with
the ``format_hash`` a creation is checked against).

Derived on every call from the definition and the published book's record;
nothing is stored. Re-exported by ``ui_api.studies``.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from ui_api.session_relations import (
    chemical_dtxsid, member_key, month_words, published_record, report_of, session_folder,
)

# ---------------------------------------------------------------------------
# The report format: which definition a session renders from, in words
# ---------------------------------------------------------------------------

def _alteration_words(outline: dict) -> str:
    """"unaltered", "with 1 change", "with its own series details" … from a
    definition's outline (document_definition.definition_outline)."""
    from document_model.document_definition import ALTERATION_WORDS
    parts = []
    n = outline.get("changes") or 0
    if n:
        parts.append(f"{n} change" + ("" if n == 1 else "s"))
    alters = [ALTERATION_WORDS[k] for k in outline.get("alters") or [] if k in ALTERATION_WORDS]
    if alters:
        parts.append("its own " + ", ".join(alters))
    return ("with " + " and ".join(parts)) if parts else "unaltered"


def _report_label(published: dict | None) -> str:
    """"NIEHS-10 (March 2023)" for a published report."""
    return f"{published['report']} ({month_words(published.get('date'))})"


def member_format_say(parent: str, key: str) -> str:
    """What a member study's page says of its format: which study of which
    report it is, and that its results are written into that one report."""
    which = f"the {key} study" if key else "one of the studies"
    return (f"This is {which} of the report {parent}. It makes no report of its own: its "
            f"results are written into that report, in that report's format.")


def format_summary(dtxsid: str, kind: str, relations: dict | None = None,
                   published: dict | None = None, *, prospective: bool = False) -> dict:
    """The report format a session is written in (the M1 contract's
    FormatSummary): ``{definition, source, era, title, title_short, changes, say}``.

    ``source`` is where the structure comes from: ``session`` (the session's own
    document.yaml, a companion's), ``pinned`` (a FIXED snapshot), ``study``
    (templates/studies/<id>/document.yaml), ``default`` (the format for new
    studies) or ``era`` (an era named some other way). The title is the era's
    declared one (its era file's ``names``, document_definition.era_title). A member study is written in
    its report's format. ``prospective`` words it for a study not yet created
    ("A study under this id is written in …")."""
    from document_model import definition_pin as dp
    from document_model.document_config import session_document_path
    from document_model.document_definition import (
        DEFAULT_DEFINITION, current_definition_name, definition_outline, era_title,
        study_definition_name)

    relations = relations or {}
    if kind == "member" and relations.get("parent"):
        parent = relations["parent"]
        out = format_summary(parent, "report", {}, published)
        # Said whole: a member study makes no report of its own (the maintainer,
        # 2026-11-30: "as part of the report" beside a format naming two books
        # read as two reports, one per species).
        key = (member_key(dtxsid) or ("", ""))[1]
        out["say"] = member_format_say(parent, key)
        return out

    if not prospective and session_document_path(dtxsid).is_file():
        if kind == "companion":
            whose = f"{published['report']}'s" if published else "the published book's"
            return {"definition": "session:document.yaml", "source": "session", "era": None,
                    "title": "The published book's own structure", "title_short": "As published",
                    "changes": 0,
                    "say": f"This session holds {whose} own content and structure, built from "
                           "the published book."}
        return {"definition": "session:document.yaml", "source": "session", "era": None,
                "title": "This session's own structure", "title_short": "Own structure",
                "changes": 0,
                "say": "This session renders from its own structure (the document.yaml in its "
                       "folder), not from a format's definition."}

    pin = None
    if not prospective:
        try:
            pin = dp.read_pin(dtxsid)
        except ValueError as exc:
            from common.session_files import UnreadableSessionFile
            raise UnreadableSessionFile(session_folder(dtxsid) / dp.PIN_FILE, exc) from exc
    fixed = bool(pin) and pin.get("mode") == dp.FIXED
    name = pin.get("name") if fixed else current_definition_name(dtxsid)
    if name.startswith("sessions/"):
        # The definition a person created for the report: the basic layout
        # and the sections chosen for it (document_model.session_definition).
        from document_model import session_definition as sd
        stated = sd.stated(name[len("sessions/"):]) or {}
        offered = sd.catalog()
        n = len([s for s in offered if s["id"] in set(stated.get("sections") or [])])
        subject = "The report" if kind == "report" else "The study"
        say = (f"{subject} is written in the definition created for it: the basic layout, "
               f"with {n} of the {len(offered)} sections a report may have.")
        if fixed:
            say += f" It is fixed to the copy pinned on {_day(pin.get('pinned_at'))}."
        return {"definition": name, "source": "pinned" if fixed else "created", "era": None,
                "title": "The basic layout, with the sections chosen for this report",
                "title_short": "Basic layout, own sections", "changes": 0, "say": say}
    outline = definition_outline(name)
    titles = era_title(outline["era"])
    if fixed:
        source = "pinned"
    elif name.startswith("studies/"):
        source = "study"
    elif name == DEFAULT_DEFINITION:
        source = "default"
    else:
        source = "era"

    subject = ("A study under this id" if prospective
               else "The report" if kind == "report" else "The study")
    if name.startswith("studies/"):
        if published:
            say = (f"This chemical has a published report, {_report_label(published)}. "
                   f"{subject} is written in that book's format: {titles['phrase']}, "
                   f"{_alteration_words(outline)}.")
        else:
            say = (f"This chemical has its own document definition (templates/{name}.yaml). "
                   f"{subject} is written in it: {titles['phrase']}, {_alteration_words(outline)}.")
    elif name == DEFAULT_DEFINITION and kind == "other":
        chem = chemical_dtxsid(dtxsid)
        say = "This session's id is not a chemical's DTXSID, so it uses the format for new studies."
        if chem and study_definition_name(chem):
            theirs = published_record(report_of(chem)[0])
            whose = f"{theirs['report']}'s" if theirs else "its own"
            say += f" A study under {chem} would use {whose} format."
    elif name == DEFAULT_DEFINITION:
        say = ("No published report is on file for this chemical, so "
               f"{subject[0].lower() + subject[1:]} uses the format for new studies: "
               f"{titles['phrase']}.")
    else:
        say = f"{subject} is written in {titles['phrase']}."
    if fixed:
        say += f" It is fixed to the copy pinned on {_day(pin.get('pinned_at'))}."
    return {"definition": name, "source": source, "era": outline["era"],
            "title": titles["title"], "title_short": titles["short"],
            "changes": outline["changes"], "say": say}


def _day(stamp: str | None) -> str:
    """"2026-10-12T…" as "Oct 12, 2026"; an unrecorded time says so."""
    try:
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).strftime("%b %-d, %Y")
    except ValueError:
        return "a date not recorded"


def _organ_filters(view: dict) -> str:
    """The organ selections of a study overlay, in words ("gene sets: liver,
    kidney; organ weights: liver")."""
    organs = ((view or {}).get("filters") or {}).get("organs") or {}
    words = {"genomics": "gene sets", "organ-weight": "organ weights"}
    parts = [f"{words.get(area, area.replace('-', ' '))}: {', '.join(map(str, vals))}"
             for area, vals in organs.items() if isinstance(vals, list) and vals]
    return "; ".join(parts)


def format_brings(dtxsid: str) -> list[dict]:
    """What the id brings with it from templates/studies/<id>/ besides the
    format (Q-M1-2): the book's structure, its choice of organs and endpoints,
    its deposit wording, its authored text. Read from the files there."""
    import yaml
    from document_model.document_definition import templates_dir

    folder = templates_dir() / "studies" / dtxsid
    if not folder.is_dir():
        return []
    rel = f"templates/studies/{dtxsid}"
    out: list[dict] = []
    if (folder / "document.yaml").is_file():
        out.append({"what": "document_definition", "path": f"{rel}/document.yaml",
                    "say": "the book's structure and wording"})
    if (folder / "view.yaml").is_file():
        organs = _organ_filters(yaml.safe_load((folder / "view.yaml").read_text(encoding="utf-8")))
        out.append({"what": "report_view", "path": f"{rel}/view.yaml",
                    "say": "the book's choice of organs and endpoints for its tables"
                           + (f" ({organs})" if organs else "")})
    if (folder / "deposit.yaml").is_file():
        deposit = yaml.safe_load((folder / "deposit.yaml").read_text(encoding="utf-8")) or {}
        doi = deposit.get("doi") if isinstance(deposit, dict) else None
        out.append({"what": "deposit", "path": f"{rel}/deposit.yaml",
                    "say": "the book's captions for its deposited files"
                           + (f" and its data DOI, {doi}" if doi else "")})
    authored: dict[str, Path] = {}
    for p in sorted(folder.iterdir()):
        if p.is_file() and p.suffix in (".html", ".tex") and p.stem not in authored:
            authored[p.stem] = p
    for stem, p in authored.items():
        m = re.fullmatch(r"appendix-([a-z])", stem)
        say = (f"Appendix {m.group(1).upper()}'s text as published" if m
               else f"the authored text “{stem}” as published")
        out.append({"what": "authored_content", "path": f"{rel}/{p.name}", "say": say})
    return out


def format_hash(dtxsid: str) -> str:
    """The content hash of the definition the files give an id now (the hash
    a pin records; document_model.definition_pin.definition_hash)."""
    from document_model.definition_pin import definition_hash
    from document_model.document_definition import current_definition_name
    from document_model.document_template import load_raw
    return definition_hash(load_raw(current_definition_name(dtxsid)))
