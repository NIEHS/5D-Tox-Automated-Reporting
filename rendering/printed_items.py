"""
rendering.printed_items — every table and every figure of a report as it
prints, and two readings of them held against each other.

The reproducibility run (tooling.reproducibility) asks one question of a
report made twice from the same files: is every table and every figure the
same?  The answer is read off the report as a reader gets it (the rendered
HTML), not off the files the application keeps for itself: what counts is
what is printed.

  - a **table** is its caption, its cells row by row (head and body), and
    its footnotes;
  - a **figure** is its caption and the digest of its image.

``items`` reads them; ``compare`` holds two readings against each other and
says, for each item, ``same``, ``differs`` (with the cells that differ),
``only_first`` or ``only_second``.
"""

from __future__ import annotations

import base64
import hashlib
import html as _html
import re
from html.parser import HTMLParser

_NOTES = re.compile(r'\s*<div class="tablenotes">(.*?)</div>', re.S)
_ITEM = re.compile(r"<li\b[^>]*>(.*?)</li>", re.S)
_TAG = re.compile(r"<[^>]+>")
_NUMBER = re.compile(r"^(Table|Figure)\s+([A-Z]-)?\d+\.?\s*")


def _flat(markup: str) -> str:
    return " ".join(_html.unescape(_TAG.sub(" ", markup or "")).split())


class _Reader(HTMLParser):
    """Tables and figures in the order printed."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found: list[dict] = []
        self._table: dict | None = None
        self._figure: dict | None = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._caption: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table" and self._table is None:
            self._table = {"kind": "table", "caption": "", "rows": [], "at": self.getpos()}
        elif tag == "figure" and self._figure is None:
            self._figure = {"kind": "figure", "caption": "", "images": []}
        elif tag == "img" and self._figure is not None:
            self._figure["images"].append(_digest(attrs.get("src") or ""))
        elif tag in ("caption", "figcaption"):
            self._caption = []
        elif tag == "tr" and self._table is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None and self._table is not None:
            self._table["rows"].append(self._row)
            self._row = None
        elif tag in ("caption", "figcaption") and self._caption is not None:
            text = " ".join("".join(self._caption).split())
            target = self._table if tag == "caption" else self._figure
            if target is not None:
                target["caption"] = text
            self._caption = None
        elif tag == "table" and self._table is not None:
            self.found.append(self._table)
            self._table = None
        elif tag == "figure" and self._figure is not None:
            self.found.append(self._figure)
            self._figure = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)
        elif self._caption is not None:
            self._caption.append(data)


def _digest(src: str) -> str:
    """The digest of an image: of its bytes when it is carried in the page,
    of its address otherwise."""
    if src.startswith("data:") and ";base64," in src:
        try:
            return hashlib.sha256(base64.b64decode(src.split(";base64,", 1)[1])).hexdigest()
        except Exception:  # noqa: BLE001 — bytes that cannot be read are still told apart
            pass
    return hashlib.sha256(src.encode()).hexdigest()


def _sha(value) -> str:
    return hashlib.sha256(repr(value).encode()).hexdigest()


def items(markup: str) -> list[dict]:
    """``[{kind, caption, label, digest, …}]`` in the order printed.  A table
    carries ``rows`` (lists of cell texts) and ``notes`` (its footnotes); a
    figure carries ``images`` (a digest of each).  ``label`` is the caption's
    first sentence, by which a reader names the item."""
    markup = str(markup or "")
    reader = _Reader()
    reader.feed(markup)
    ends = [m.end() for m in re.finditer(r"</table>", markup)]
    out, n_table = [], 0
    for found in reader.found:
        if found["kind"] == "table":
            found.pop("at", None)
            notes = _NOTES.match(markup, ends[n_table]) if n_table < len(ends) else None
            found["notes"] = [_flat(i) for i in _ITEM.findall(notes.group(1))] if notes else []
            n_table += 1
            found["digest"] = _sha((found["caption"], found["rows"], found["notes"]))
        else:
            found["digest"] = _sha((found["caption"], found["images"]))
        found["label"] = found["caption"].split(". ", 2)
        found["label"] = ". ".join(found["label"][:2])[:160] if found["caption"] else "(no caption)"
        out.append(found)
    return out


def _key(item: dict) -> tuple[str, str]:
    """What an item is matched by: its kind and its caption without the
    number (a number is a position, and one item more renumbers the rest)."""
    return item["kind"], _NUMBER.sub("", item["caption"])


def _cells(first: dict, second: dict, most: int) -> tuple[int, list[dict]]:
    """How many cells of two tables differ, and the first of them."""
    count, shown = 0, []
    a, b = first["rows"], second["rows"]
    for r in range(max(len(a), len(b))):
        ra, rb = (a[r] if r < len(a) else []), (b[r] if r < len(b) else [])
        for c in range(max(len(ra), len(rb))):
            was = ra[c] if c < len(ra) else None
            now = rb[c] if c < len(rb) else None
            if was != now:
                count += 1
                if len(shown) < most:
                    shown.append({"row": r + 1, "column": c + 1,
                                  "row_name": (ra or rb or [""])[0],
                                  "first": was, "second": now})
    return count, shown


def compare(first: list[dict], second: list[dict], *, most: int = 12) -> dict:
    """Two readings of a report, item by item, in the first's order:
    ``{"items": [{kind, label, state, …}], "counts": {...}, "same": bool}``.

    ``state``: ``same``; ``differs`` (a table says how: ``cells`` that
    differ of ``of``, the first of them, and whether caption or footnotes
    differ; a figure says its image differs); ``only_first``;
    ``only_second``."""
    pool: dict[tuple[str, str], list[dict]] = {}
    for item in second:
        pool.setdefault(_key(item), []).append(item)
    out = []
    for item in first:
        row = {"kind": item["kind"], "label": item["label"]}
        others = pool.get(_key(item))
        if not others:
            out.append({**row, "state": "only_first"})
            continue
        other = others.pop(0)
        if item["digest"] == other["digest"]:
            out.append({**row, "state": "same",
                        **({"cells": sum(len(r) for r in item["rows"])}
                           if item["kind"] == "table" else {})})
        elif item["kind"] == "table":
            count, shown = _cells(item, other, most)
            out.append({**row, "state": "differs", "cells_differing": count,
                        "cells": max(sum(len(r) for r in item["rows"]),
                                     sum(len(r) for r in other["rows"])),
                        "differences": shown,
                        "caption_differs": item["caption"] != other["caption"],
                        "notes_differ": item["notes"] != other["notes"]})
        else:
            out.append({**row, "state": "differs",
                        "caption_differs": item["caption"] != other["caption"],
                        "image_differs": item["images"] != other["images"]})
    for left in pool.values():
        for item in left:
            out.append({"kind": item["kind"], "label": item["label"], "state": "only_second"})
    counts: dict[str, dict[str, int]] = {}
    for row in out:
        of_kind = counts.setdefault(row["kind"], {})
        of_kind[row["state"]] = of_kind.get(row["state"], 0) + 1
    return {"items": out, "counts": counts,
            "same": bool(out) and all(row["state"] == "same" for row in out)}
