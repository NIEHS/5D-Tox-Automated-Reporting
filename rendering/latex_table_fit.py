r"""
rendering/latex_table_fit.py — column widths for a LaTeX table whose cells do
not fit the line.

A matrix that states no ``col_widths`` used to be set with one ``l`` column
per column: every cell on one line, whatever its length.  A table of a
published book whose last column is a paragraph of text (NIEHS-12's Table E-7,
"Gene Identifiers and Definitions": gene symbol, two identifiers, a
definition of several sentences) is then tens of thousands of points wide;
past 16,383pt TeX stops ("Dimension too large"), and well before that the
table runs off the page.  HTML and Word lay such a table out for themselves
(automatic table layout); LaTeX does not, so the widths are worked out here,
the way a browser does it:

  * a column's widest cell is what it would like (its ``max``), its longest
    unbreakable piece what it needs (its ``min``);
  * a table whose ``max`` widths fit the line is left alone (``None``: the
    caller keeps the ``l`` columns, so a table that fits is typeset as before);
  * otherwise every column becomes a wrapping ``p{}`` column, the widths
    summing to exactly ``\linewidth``: each column its ``min``, the rest of
    the line shared in proportion to what each still lacks.

A short cell (a value such as "98,300 ± 16,700", an identifier) is kept on
one line while that fits: the table is first set in a smaller type, twice,
before a short cell is allowed to break.  The smallest type is the limit of
what reads; ``prose_shrunk_illegible`` applies the same limit to a table of
running text that is shrunk as a whole to the line (the float path's adjustbox).

Widths are ESTIMATED from the text (TeX measures; Python cannot), with
average glyph widths of the report's font.  The estimate decides only how the
line is shared; the sum is exact, so the table is within the page whatever
the estimate's error.
"""

from __future__ import annotations

import re

from rendering.render_common import inline_plain_text

# The text block of niehs.cls: US Letter, 1in margins (geometry) — the line is
# 6.5in upright and 9in on a landscape page (pdflscape).  In TeX points.
LINE_PT = {False: 6.5 * 72.27, True: 9.0 * 72.27}

# The type sizes tried, largest first: (size command, its size in pt in the
# 11pt class, the size its glyphs are as WIDE as, \tabcolsep in pt).  "" is
# the text size with LaTeX's own 6pt.  Latin Modern is cut wider at the small
# sizes (optical sizes), so 6pt type is as wide as the 10pt cut scaled to
# 7.35pt: measured with the report class (a line of digits, of text, of a
# value "0.0305 ± 0.00647"), not assumed.
SIZES: tuple[tuple[str, float, float, float], ...] = (
    ("", 10.95, 10.95, 6.0),
    ("\\footnotesize", 9.0, 9.25, 3.0),
    ("\\scriptsize", 8.0, 8.5, 2.0),
    ("\\tiny", 6.0, 7.35, 2.0),
)

# A cell up to this many characters is a value or a label, not prose: it is
# kept on one line while the table can afford it.
_SHORT_CELL = 20
# Margin on every estimate: a cell estimated to just fit must fit.
_PAD = 1.06
# The most, in ems, that a word of a prose cell asks of its column: about the
# width of a short cell.
_LONG_WORD = _SHORT_CELL * 0.5 * _PAD
# Where a cell may break: at a space, and after a hyphen or an underscore
# (the emitter adds \allowbreak after an underscore in a fitted table).  Not
# at a no-break space: the books set "80.6 ± 11.9" with them, and TeX keeps it.
_PIECE = re.compile(r"[^ \t\n_-]*[_-]+|[^ \t\n_-]+")
# The last resort, when no type size holds the table otherwise: a no-break
# space may break too (the emitter then sets it as a space).
_PIECE_ANY = re.compile(r"[^\s_-]*[_-]+|[^\s_-]+")
NO_BREAK_SPACES = "\u00a0\u202f\u2007"


def _em(text: str) -> float:
    """The width of ``text`` in ems of Latin Modern Roman, by glyph class."""
    width = 0.0
    for ch in text:
        if ch == " ":
            width += 0.33
        elif ch.isdigit():
            width += 0.5
        elif ch.isupper():
            width += 0.7
        elif ch in "mw":
            width += 0.8
        elif ch.islower():
            width += 0.47
        elif ch in ",.;:'|!":
            width += 0.28
        elif ch in "±×−–=+<>≤≥":
            width += 0.78
        else:
            width += 0.5
    return width * _PAD


def _cell_text(cell) -> str:
    return inline_plain_text(cell) if isinstance(cell, list) else str(cell or "")


def group_label(row: list) -> str | None:
    """The label of a group row (``**Male**`` in the first cell: a heading
    across the whole table), or None for a row of cells."""
    first = row[0] if row and isinstance(row[0], str) else ""
    if len(first) > 4 and first.startswith("**") and first.endswith("**"):
        return first.strip("*").strip()
    return None


def _texts(head_rows: list, rows: list) -> list[list[str]]:
    """The cells that set column widths: a group row spans the table, so it
    sets none."""
    return [[_cell_text(c) for c in r] for r in list(head_rows) + list(rows)
            if group_label(r) is None]


def _column_needs(texts: list[list[str]], ncols: int) -> tuple[list, list, list]:
    """Per column, in ems: ``max`` (the widest cell on one line), ``whole``
    (the least width that keeps every short cell on one line and breaks the
    others where TeX would) and ``word`` (the least width at all: the longest
    piece when a no-break space may break too)."""
    widest, whole, word = [0.0] * ncols, [0.0] * ncols, [0.0] * ncols
    for row in texts:
        for i, text in enumerate(row[:ncols]):
            text = text.strip()
            if not text:
                continue
            full = _em(text)
            piece = max((_em(p) for p in _PIECE.findall(text)), default=0.0)
            widest[i] = max(widest[i], full)
            word[i] = max(word[i], max((_em(p) for p in _PIECE_ANY.findall(text)),
                                       default=0.0))
            # One long word in a cell of prose (a database identifier, a
            # chemical name) does not set the column: it may run over, rather
            # than the whole table be set in smaller type for it.
            whole[i] = max(whole[i], full if len(text) <= _SHORT_CELL
                           else min(piece, _LONG_WORD))
    return widest, whole, word


def _share(least: list[float], most: list[float], room: float) -> list[float]:
    """``room`` shared over the columns: each its ``least``, what is left in
    proportion to ``most - least``; when even ``least`` does not fit (or no
    column wants more), in proportion to ``least``."""
    need, want = sum(least), sum(most)
    if need >= room or want <= need:
        return [room * (x / need) if need else room / len(least) for x in least]
    spare = (room - need) / (want - need)
    return [lo + (hi - lo) * spare for lo, hi in zip(least, most)]


def fit_columns(head_rows: list, rows: list, ncols: int, *,
                landscape: bool = False) -> dict | None:
    r"""The layout of a matrix that states no column widths, or None when its
    cells fit the line as they are (the table is then set as before).

    ``{"fractions": [...], "size": "\\footnotesize" | …, "tabcolsep": pt}``:
    ``fractions`` are each column's share of ``\linewidth``, its two
    ``\tabcolsep`` included, summing to 1 — so the table is exactly as wide as
    the line; ``size`` is the type size it is set in ("" for the text size).
    ``break_no_break_spaces`` is True for the table that no type size holds
    with its values whole (seven columns of "213,000 ± 45,200" on an upright
    page): its cells break at their no-break spaces too, since a value on two
    lines reads and a value printed over its neighbor does not.
    """
    if ncols < 1:
        return None
    widest, whole, word = _column_needs(_texts(head_rows, rows), ncols)
    line = LINE_PT[bool(landscape)]

    def room(sep: float) -> float:
        return line - 2 * sep * ncols

    size, _, pt, sep = SIZES[0]
    if sum(widest) * pt <= room(sep):
        return None
    last_resort = False
    for size, _, pt, sep in SIZES:
        if sum(whole) * pt <= room(sep):
            widths = _share([w * pt for w in whole], [w * pt for w in widest], room(sep))
            break
    else:
        # Not even the smallest type keeps the short cells whole: they break too.
        last_resort = True
        widths = _share([w * pt for w in word], [w * pt for w in widest], room(sep))
    return {
        "fractions": [(w + 2 * sep) / line for w in widths],
        "size": size,
        "tabcolsep": sep,
        "break_no_break_spaces": last_resort,
    }


def fitted_colspec(fit: dict) -> str:
    r"""The longtable/tabular column specification of a ``fit_columns`` layout:
    ragged-right ``p{}`` columns.  Each is its share of ``\linewidth`` less
    the column's own padding, so the shares add up to the line whatever
    ``\tabcolsep`` is.  The type size is set in the column, not around the
    table, so the caption keeps its own size.  ``\hspace{0pt}`` lets the first
    word of a cell hyphenate."""
    size = fit.get("size") or ""
    return " ".join(
        f">{{{size}\\raggedright\\arraybackslash\\hspace{{0pt}}}}"
        # Rounded DOWN, so the shares never add up to more than the line.
        f"p{{\\dimexpr {int(f * 10000) / 10000:.4f}\\linewidth-2\\tabcolsep\\relax}}"
        for f in fit["fractions"]
    )


def prose_shrunk_illegible(head_rows: list, rows: list, ncols: int, *,
                           landscape: bool = False, size_pt: float = 10.0) -> bool:
    r"""Whether a table set on one line per row in ``size_pt`` type and then
    shrunk as a whole to the line (adjustbox ``max width=\linewidth``) is a
    table of running text shrunk past reading: it would come out in a type
    smaller than the smallest of ``SIZES``, and it has a column of prose (a
    cell that alone, on one line, takes more than half the line).  Wrapping is
    the remedy for that table.  A table of many value columns has nothing to
    wrap; shrinking stays its remedy, as for the generated tables."""
    if ncols < 1:
        return False
    widest, _, _ = _column_needs(_texts(head_rows, rows), ncols)
    line = LINE_PT[bool(landscape)]
    natural = sum(widest) * size_pt + 2 * SIZES[0][3] * ncols
    return (natural * SIZES[-1][1] > line * size_pt
            and max(widest) * size_pt > line / 2)
