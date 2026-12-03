"""
ui_api.writing_tables — a results table as the report prints it, for the
Written sections page (the maintainer, 2026-12-03).

The Written sections page lists each results table's caption and sentences as
text.  This read gives the table itself the way a reader gets it: lifted from
the study's Bookshelf view (rendering.preview_surface, the facsimile of the
published form), with its label and caption, its body and its footnotes, and
the sentences the report prints with it.  Nothing is drawn here: the element
is the Bookshelf's own, under the Bookshelf's own stylesheet.

The Bookshelf view is rendered once and kept while the study is unchanged
(rendering.kept_render), so the first table of a study takes a few seconds
and the rest are immediate.

Reads only.
"""

from __future__ import annotations

import html as _html
import logging

from safeguards.refusals import Refusal, StudyRefusal, register

logger = logging.getLogger(__name__)

TABLE_REFUSALS: dict[str, Refusal] = {
    "results_table_not_found": Refusal(404, (
        "This study has no results table {key}. The tables are built when the study is "
        "processed."), None),
    "results_table_not_printed": Refusal(409, (
        "The report does not print a table for {title}: {why}"), None),
    "results_table_not_rendered": Refusal(409, (
        "The table could not be shown as the report prints it: {why}"), None),
}
register(TABLE_REFUSALS)

_KEPT_NAME = "bookshelf_tables.html"


def _book_page(dtxsid: str) -> str:
    """The study's Bookshelf view, kept while the study is unchanged."""
    from rendering.kept_render import kept
    from rendering.preview_surface import render_preview

    page, _ = kept(dtxsid, _KEPT_NAME, lambda: render_preview(dtxsid, surface="bookshelf"))
    return page if isinstance(page, str) else page.decode("utf-8")


def _node_ids(dtxsid: str, platform: str) -> list[str]:
    """The ids of the tree's tables of a platform, in the report's order."""
    from document_model.document_tree import walk_tree
    from rendering.preview_surface import DEFAULT_VIEW, _preview_inputs

    _data, tree = _preview_inputs(dtxsid, DEFAULT_VIEW)
    found: list[str] = []

    def see(node) -> None:
        if getattr(node, "platform", None) == platform and node.id not in found:
            found.append(node.id)
    if tree:
        walk_tree(tree, see)
    return found


def table_as_printed(dtxsid: str, key: str) -> dict:
    """``{key, title, tables, html}``: one results table (every table the
    report prints for that section) as a page of its own, in the Bookshelf's
    form, with the sentences printed with it."""
    from lxml import html as lxml_html

    from rendering.jats_generator import table_wrap_id
    from ui_api.writing import _sections, session_of

    session_of(dtxsid)
    section = _sections(dtxsid).get(key) if key.startswith("bm2_") else None
    if not isinstance(section, dict):
        raise StudyRefusal("results_table_not_found", f"{dtxsid} has no table {key}", 404,
                           {"id": dtxsid, "key": key})
    title = section.get("title") or key
    try:
        page = _book_page(dtxsid)
        nodes = _node_ids(dtxsid, section.get("platform") or "")
    except StudyRefusal:
        raise
    except Exception as exc:  # noqa: BLE001 — said, with the reason
        from workflow.errors import StepError
        why = exc.message if isinstance(exc, StepError) else "the report could not be rendered."
        logger.warning("Table %s of %s not shown as printed: %s", key, dtxsid, exc)
        raise StudyRefusal("results_table_not_rendered", f"{dtxsid}/{key}: {exc}", 409,
                           {"id": dtxsid, "key": key, "why": why}) from None

    root = lxml_html.fromstring(page)
    wanted = {f"obj-{table_wrap_id(n)}" for n in nodes}
    objects = [el for el in root.iter("div")
               if "bk-object" in (el.get("class") or "").split()
               and any((el.get("id") or "") == w or (el.get("id") or "").startswith(w + "--")
                       for w in wanted)]
    if not objects:
        raise StudyRefusal(
            "results_table_not_printed", f"{dtxsid}/{key}: no table in the book", 409,
            {"id": dtxsid, "key": key, "title": title,
             "why": "its definition leaves the table out, or the section has no table."})

    styles = "\n".join(s.text or "" for s in root.iter("style"))
    narrative = section.get("narrative")
    paragraphs = ([narrative] if isinstance(narrative, str)
                  else [p for p in narrative or [] if isinstance(p, str)])
    text = "".join(f"<p>{_html.escape(p)}</p>" for p in paragraphs)
    tables = "".join(lxml_html.tostring(el, encoding="unicode") for el in objects)
    document = (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<title>{_html.escape(title)}</title><style>{styles}\n"
        # The full table is the Bookshelf's lightbox object, hidden in its page.
        "body{background:#fff;margin:0;padding:20px 28px;}"
        ".bk-object{display:block !important;position:static !important;margin:0 0 28px;}"
        ".facsimile-text{max-width:80ch;margin:0 0 20px;}"
        ".large_tbl{overflow-x:auto;}"
        "</style></head><body>"
        f"<div class=\"facsimile-text\">{text}</div>{tables}</body></html>")
    return {"id": dtxsid, "key": key, "title": title, "tables": len(objects), "html": document}


__all__ = ["table_as_printed"]
