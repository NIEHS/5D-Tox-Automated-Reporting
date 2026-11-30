"""rendering.inhaled_dose — an inhaled study's "Theoretical Inhaled Dose"
section, from the inhaled dose document among the study's files.

The 2026 books' Results carry the section (NIEHS-12, NIEHS-13): what the dose
is for, how it was calculated, and a table of the dose of each species and
exposure group.  Its author's source is one document the laboratory wrote,
deposited with the package as a PDF; the section is that document's text and
its table.  The file check reads it (pipeline.pdf_data, ADR-0041), and here
what was read becomes the content of the two nodes a definition declares:

    the section's prose     data["unified_narratives"]["theoretical_inhaled_dose"]
    its table               data["theoretical_inhaled_dose_matrix"]
                            (a ``data-table`` node, id ``table-inhaled-dose``)

Both are the document's own words and numbers: nothing is computed and no
model writes.  The document's "Table 1" becomes a reference to the report's
table, its superscript reference numbers citations of the two sources it
lists (source records, narrative.sources), and each value is printed as the
document prints it.  A report over several studies has a row for each
study's species; a study alone has its own.

Prose a person wrote for the section stands: this fills only an empty one.
A study with no inhaled dose document gets nothing, and its definition's
section says so in its own placeholder.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)

NARRATIVE_KEY = "theoretical_inhaled_dose"
DATA_KEY = "theoretical_inhaled_dose_matrix"
TABLE_NODE = "table-inhaled-dose"

_REF = re.compile(r"\[\[ref:([^\]]+)\]\]")
_TABLE_MENTION = re.compile(r"\bTable \d+\b")


def _stated(dtxsid: str) -> list[tuple[str, str, dict]]:
    """[(species, file name, the kept inhaled dose document)] of the study, or
    of each study of a report over several, in the report's order."""
    import json

    from common.paths import SESSIONS_DIR
    from pipeline.efdr_files import study_species
    from pipeline.pdf_data import DATA_FILE, INHALED_DOSE

    def kept(sid: str):
        try:
            files = json.loads((Path(SESSIONS_DIR) / sid / DATA_FILE).read_text(
                encoding="utf-8")).get("files") or {}
        except (OSError, ValueError):
            return None
        found = [(n, f) for n, f in files.items() if f.get("kind") == INHALED_DOSE]
        return found[0] if len(found) == 1 else None

    try:
        from rendering.report_compose import member_sessions
        members = [(key, sid) for key, sid in member_sessions(dtxsid)]
    except Exception:  # noqa: BLE001 — a study alone has no members
        members = []
    out = []
    for species, sid in members or [(study_species(dtxsid, Path(SESSIONS_DIR) / dtxsid), dtxsid)]:
        got = kept(sid)
        if species and got:
            out.append((str(species).lower(), got[0], got[1]))
    return out


def inhaled_dose_content(stated: list[tuple[str, str, dict]]) -> dict | None:
    """{"paragraphs", "matrix", "sources"} from ``_stated``'s list, or None
    when no study states an inhaled dose for its species.

    paragraphs — the document's prose; ``[[ref:n]]`` and "Table 1" still in it
                 (``attach`` turns them into citations and the cross-reference);
    matrix     — {caption, headers, rows, footnotes}: a row per species;
    sources    — {reference number: the entry as the document lists it}.
    """
    rows, groups = [], []
    for species, _name, doc in stated:
        printed = ((doc.get("data") or {}).get("printed") or {}).get(species)
        if printed:
            rows.append((species, printed))
            groups += [g for g in printed if g not in groups]
    if not rows:
        return None
    first = stated[0][2]["data"]
    groups.sort(key=float)
    unit = first.get("group_unit") or ""
    # The document's sign for a group a species does not have.
    absent = "NA" if any(n.startswith("NA") for n in first.get("notes") or []) else "−"
    caption = re.sub(r"^Table \d+\.\s*", "", first.get("caption") or "").strip()
    matrix = {
        "caption": caption,
        "headers": [""] + [f"{g} {unit}".strip() for g in groups],
        "rows": [[species.capitalize()] + [printed.get(g, absent) for g in groups]
                 for species, printed in rows],
        "footnotes": [{"kind": "definition", "text": note}
                      for note in first.get("notes") or []
                      if not note.startswith("NA") or any(
                          g not in printed for _, printed in rows for g in groups)],
    }
    lead = {"bullet": "• ", "indented": "", "paragraph": ""}
    paragraphs = [lead.get(b.get("kind"), "") + b["text"] for b in first.get("blocks") or []]
    return {"paragraphs": paragraphs, "matrix": matrix,
            "sources": dict(first.get("references") or {})}


def attach_inhaled_dose(data: dict, dtxsid: str | None) -> None:
    """Fill the report's inhaled dose section and table from the inhaled dose
    document of its study, or studies (module docstring).  Nothing when there
    is none; prose already in the section is left."""
    if not dtxsid:
        return
    try:
        content = inhaled_dose_content(_stated(dtxsid))
    except Exception:  # noqa: BLE001 — the report renders without the section's content
        logger.exception("%s: the inhaled dose section could not be filled", dtxsid)
        return
    if not content:
        return
    data.setdefault(DATA_KEY, content["matrix"])

    unified = data.get("unified_narratives")
    if not isinstance(unified, dict):
        unified = data["unified_narratives"] = {}
    entry = unified.get(NARRATIVE_KEY)
    written = entry.get("paragraphs") if isinstance(entry, dict) else entry
    if written or not content["paragraphs"]:
        return

    # Each reference the document lists is a source record, as a line of the
    # Background's list is: the entry's words, its address apart.
    from narrative.sources import background_source, merge, register, token
    found: dict = {}
    slug_of = {number: register(found, {**background_source(text),
                                         "origin": {"from": "study_file"}})
               for number, text in content["sources"].items()}
    in_report = merge(data.setdefault("sources", {}), found)

    def cite(m):
        slug = slug_of.get(m.group(1))
        return token(in_report.get(slug, slug)) if slug else ""

    unified[NARRATIVE_KEY] = {
        "title": "Theoretical Inhaled Dose",
        "paragraphs": [_TABLE_MENTION.sub(f"[[xref:{TABLE_NODE}]]", _REF.sub(cite, p))
                       for p in content["paragraphs"]],
        "source": "inhaled dose document",
    }
