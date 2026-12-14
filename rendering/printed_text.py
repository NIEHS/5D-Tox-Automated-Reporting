"""
rendering/printed_text.py — the report's prose as a reader gets it, section by
section.

The report is rendered the way the Bookshelf view is, and its text is cut at
the headings: one entry per heading, with the paragraphs under it.  Tables are
left out (their captions stay): what a table prints is checked against the
data elsewhere, and a model asked to read the report's statements should read
sentences, not cells.  The reference list is left out too.

For a check that reads the report whole (narrative.coherence_check).  No I/O.
"""

from __future__ import annotations

import html as _html
import re

_HEADING = re.compile(r"<h([1-6])\b[^>]*>(.*?)</h\1>", re.IGNORECASE | re.DOTALL)
_TABLE = re.compile(r"<table\b.*?</table>", re.IGNORECASE | re.DOTALL)
_DROP = re.compile(r"<(script|style|nav)\b.*?</\1>", re.IGNORECASE | re.DOTALL)
_BLOCK_END = re.compile(r"</(?:p|li|div|caption|figcaption|section|blockquote)>|<br\s*/?>",
                        re.IGNORECASE)
_NOT_PROSE = re.compile(r"^(references|contents|table of contents|tables|figures)$", re.I)


def _text(markup: str) -> str:
    text = _BLOCK_END.sub("\n", markup)
    text = _html.unescape(re.sub(r"<[^>]+>", " ", text))
    lines = (" ".join(line.split()) for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def sections_of(markup: str) -> list[dict]:
    """``[{"heading", "where", "level", "text"}]`` in the order printed: each
    heading of the rendered report with the prose under it, before the next
    heading.  ``where`` is the heading under the headings above it ("Results ›
    Rats"): many sections share a heading, none a place.  A heading with no
    prose under it is kept out (it still places the ones below it)."""
    markup = _TABLE.sub(" ", _DROP.sub(" ", str(markup or "")))
    heads = list(_HEADING.finditer(markup))
    out = []
    above: list[tuple[int, str]] = []          # the headings this one is under
    for i, head in enumerate(heads):
        heading = " ".join(_text(head.group(2)).split())
        level = int(head.group(1))
        end = heads[i + 1].start() if i + 1 < len(heads) else len(markup)
        text = _text(markup[head.end():end])
        above = [(lv, h) for lv, h in above if lv < level]
        if heading and text and not _NOT_PROSE.match(heading):
            # the report's own title (level 1) places nothing
            where = " › ".join([h for lv, h in above if lv > 1] + [heading])
            out.append({"heading": heading, "where": where, "level": level, "text": text})
        if heading:
            above.append((level, heading))
    return out


def printed_sections(data: dict, tree=None) -> list[dict]:
    """The sections of a report's data as presented with ``tree``, citations
    as the numbers a reader sees."""
    from rendering.citations import numbered
    from rendering.html_generator import generate_html

    return sections_of(generate_html({**numbered(data, tree), "_override_stale": []}, tree=tree))
