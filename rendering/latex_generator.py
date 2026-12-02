"""
latex_generator.py — LaTeX rendering of the NIEHS biological potency report.

This module is the LaTeX-side counterpart to report_data.py's Typst pipeline.
It walks the canonical document_tree.DOCUMENT_TREE and emits a flat report.tex
that, together with latex/niehs.cls, compiles via pdflatex to a NIEHS-styled
PDF.  The .tex output is the artifact authors upload to Overleaf and hand-edit.

Why this exists
---------------
The project is migrating its final-output path from Typst to LaTeX (see
[[project_latex_pivot]] in memory).  The reason is authoring ergonomics:
NIEHS authors and reviewers know LaTeX; they do not know Typst.  Overleaf
is the editing surface they expect for the polish/sign-off step.

Architecture (per 2026-05-19 grilling session, "Option B")
---------------------------------------------------------
The eleven design decisions that shape this module:

  1. Render-time architecture — Python pre-renders a flat report.tex from
     DOCUMENT_TREE + data.  No JIT JSON parsing at LaTeX compile time.
  2. Regen policy — one-shot hand-off.  After export, the .tex is the
     author's; we do not round-trip their edits back into session JSON.
  3. Styling — hybrid.  Vanilla \\section / \\subsection for prose;
     niehs.cls only for tables and a handful of specialized environments.
  4. Tables — Python emits ready-to-render tabular rows; the class wraps
     them with caption + footnote chrome.
  5. Footnotes — threeparttable + \\tnote{a}.  Python keeps assigning
     letters (existing finalize_footnotes logic stays put).
  6. Cover + title — skip the NIEHS-branded cover in v1; emit a plain
     \\maketitle title page.
  7. Genomics charts — Plotly to_image(format="pdf") into figures/; the
     export bundles report.tex + niehs.cls + figures/ as a zip.
  8. Empty sections — emit every section in tree order.  Empty sections
     get a visible "[Section pending]" placeholder so authors see the gap.
  9. Preview scope — LaTeX replaces Typst entirely, including per-section
     preview PDFs in the web app.  Typst (eventually) goes away.
 10. Preview compile — fragment compile.  When section_filter is set, the
     generator emits a stripped .tex containing only the requested subtree.
 11. PDF/UA accessibility — dropped in v1; documented as a regression
     against the Typst path.  Re-evaluate in v2+.

Tracer-bullet scope (this commit)
---------------------------------
End-to-end pipeline: DOCUMENT_TREE + data dict → compilable report.tex.

Implemented node_types: front-matter, narrative, appendix, heading-only,
tables-list (stub).

Everything else — tables, BMD summary, genomics, narrative+tables, cover,
title-page, incidence-table, narrative+tables — falls through to
_render_unimplemented, which emits a visible "[Section pending]" placeholder
so the .tex still compiles and the author sees the structural gap in
Overleaf.

Future sessions will fill in the unimplemented handlers, wire the fragment-
compile preview path into the web app, and bundle figures/ for export.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------
# DOCUMENT_TREE is the canonical structure (heading hierarchy, section ids,
# data_keys).  DocNode is the per-node type; we annotate handlers with it.

import re

from document_model.document_tree import (
    DocNode,
    find_node,
    first_body_node_id,
    walk_tree,
)
from document_model.render_capabilities import (
    content_item_landscape_requested,
    content_item_break_requested,
    landscape_requested,
)
from rendering.latex_table_fit import (
    NO_BREAK_SPACES, fit_columns, fitted_colspec, group_label, prose_shrunk_illegible,
)
from rendering.render_common import (
    supplied_files,
    supplied_files_pending,
    NarrativeContent,
    resolve_narrative_content,
    has_paragraph_content,
    normalize_inline,
    inline_plain_text,
    paragraph_has_inline,
    INLINE_EXT_LINK,
    INLINE_STYLES,
    assert_dispatch_covers,
    walk_emit,
    resolve_protection,
    is_protected,
    LATEX_OMITS,
    incidence_table_plan,
    apical_table_plan,
    bmd_summary_plan,
    BMD_SUMMARY_HEADERS,
    appendix_heading_text,
    section_heading_text,
    matrix_caption,
    matrix_head_rows,
    sample_counts_table,
    genomics_role,
    genomics_intro_paragraphs,
    resolve_content_items,
    authored_item_paragraphs,
    gene_set_table_rows,
    gene_table_rows,
    genomics_description_items,
    genomics_chart_caption,
    genomics_table_caption,
    gene_set_table_headers,
    gene_table_headers,
    table_caption as _table_caption,
    figure_prefix,
    figure_payload,
    list_entries,
    authored_table_matrix,
)
from document_model.layout_style import resolve_layout_style
from styling_export.freeform_content import pending_note as _freeform_pending_note
from document_model.cover_layouts import get_cover_layout
from roundtrip.overrides import region_hash
from roundtrip.anchors import wrap as _anchor
from rendering.cross_references import (
    resolve_xrefs_latex,
    latex_label_key,
    build_genomics_table_index,
    set_genomics_table_index,
)
# Shared display-precision knob: rounds the raw modeling-step BMD/BMDL/fold-
# change floats to a configurable number of decimals at render time (see
# table_builder_common.DISPLAY_DECIMALS).


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Map DocNode.level → article-class LaTeX sectioning command.
# Level 0 means "no heading" (cover, title-page, table nodes) — the dispatch
# skips heading emission for those.  Level 1/2/3 are H1/H2/H3 in the tree
# and map to article's three top-most sectioning units.  Anything deeper
# falls back to \paragraph in _heading() to avoid a KeyError; the tree
# does not produce level > 3 today, so this is defensive only.
_HEADING_BY_LEVEL: dict[int, str] = {
    1: r"\section",
    2: r"\subsection",
    3: r"\subsubsection",
}

# LaTeX characters that have syntactic meaning and must be escaped when
# user-supplied or session-derived text gets spliced into the .tex output.
#
# Order matters: the backslash substitution must run first.  If we replaced
# "&" → "\&" before "\\" → "\\textbackslash{}", the backslash in "\&" would
# itself get substituted on the next pass, producing
# "\textbackslash{}&", which is wrong.
#
# Without escaping, an ampersand in a chemical name (e.g., a salt form)
# would terminate a tabular cell mid-row, and a percent sign in a footnote
# would comment out the rest of the line.  Both are common failure modes
# when piping arbitrary scientific text into LaTeX.
_LATEX_ESCAPES: list[tuple[str, str]] = [
    ("\\", r"\textbackslash{}"),
    ("&", r"\&"),
    ("%", r"\%"),
    ("$", r"\$"),
    ("#", r"\#"),
    ("_", r"\_"),
    ("{", r"\{"),
    ("}", r"\}"),
    ("~", r"\textasciitilde{}"),
    ("^", r"\textasciicircum{}"),
]

# Unicode characters common in toxicology/statistics text that the report's
# font (lmodern / T1) cannot render — they silently DROP from the PDF under
# both tectonic and Overleaf's pdflatex (confirmed by a real compile: e.g.
# "p ≤ 0.05" and "BMD₁Std" lost their ≤ and subscript).  Translate
# them to LaTeX commands (math fonts carry the relations; \textsubscript for
# subscript digits).  Applied as a post-pass AFTER the special-character
# escaping above, so the backslashes/braces we insert here are not re-escaped.
# Superscript-digit codepoints are NOT contiguous: 1/2/3 are the legacy
# Latin-1 chars (U+00B9/B2/B3) while 0 and 4–9 live in U+2070–2079.  Mapped
# to \textsuperscript{N} so scientific-notation exponents in LLM prose (e.g.
# an FDR of "6.66×10⁻³⁴") survive the compile instead of silently dropping
# their exponent — which changes the value by orders of magnitude.
_SUPERSCRIPT_DIGIT_CP: dict[int, int] = {
    0: 0x2070, 1: 0x00B9, 2: 0x00B2, 3: 0x00B3, 4: 0x2074,
    5: 0x2075, 6: 0x2076, 7: 0x2077, 8: 0x2078, 9: 0x2079,
}

_UNICODE_TO_LATEX: list[tuple[str, str]] = [
    ("≤", r"\ensuremath{\le}"),   # ≤
    ("≥", r"\ensuremath{\ge}"),   # ≥
    # Subscript digits ₀–₉ → \textsubscript{N}
    *((chr(0x2080 + d), rf"\textsubscript{{{d}}}") for d in range(10)),
    # Superscript minus ⁻ (U+207B) + superscript digits → \textsuperscript{…}
    ("⁻", r"\textsuperscript{-}"),
    *((chr(cp), rf"\textsuperscript{{{d}}}") for d, cp in _SUPERSCRIPT_DIGIT_CP.items()),
    # Registered-trademark ® (U+00AE) — not in lmodern under T1, so pdflatex
    # silently drops it (the strain "(Hsd:Sprague Dawley® SD®)" on the cover
    # would lose both marks).  textcomp (loaded via lmodern/T1) provides it.
    ("®", r"\textregistered{}"),
    # Characters of a published book's text (and of text taken from the
    # agencies' pages) that Latin Modern Roman has no glyph for: each was
    # dropped from the PDF with only a "Missing character" line in the log.
    # The text is not rewritten; the page prints what the character denotes.
    # GREEK QUESTION MARK (U+037E): canonically the semicolon, and a semicolon
    # is what the books' gene lists mean by it ("Cyp1a1; Cyp1b1").
    ("\u037e", ";"),
    # Greek kappa ("NF-κB"), lambda (a wavelength) and mu ("μg", the micro
    # sign's Greek twin).
    ("κ", r"\ensuremath{\kappa}"),
    ("λ", r"\ensuremath{\lambda}"),
    ("μ", r"\textmu{}"),
    # PRIME (U+2032: "3′-end", "17′") and EM SPACE (U+2003), in other books.
    ("\u2032", r"\ensuremath{'}"),
    ("\u2003", r"\hspace{1em}"),
    # Superscript plus ⁺ (U+207A), beside the superscript minus above ("Na⁺").
    ("⁺", r"\textsuperscript{+}"),
    # LEFT-TO-RIGHT MARK (U+200E): a formatting character with no glyph in any
    # font; it prints as nothing, which is what is emitted.
    ("\u200e", ""),
]


# ---------------------------------------------------------------------------
# Helper functions (private)
# ---------------------------------------------------------------------------

def _escape_latex(text: str) -> str:
    """
    Escape LaTeX-special characters in plain text.

    Called wherever we splice arbitrary strings (chemical names, narrative
    paragraphs, section titles, footnote bodies) into the .tex output.
    Returns the empty string for None / empty input so callers can chain
    safely without None-checks.

    Note: this is not a full sanitizer.  Math expressions and intentional
    LaTeX commands (e.g., LLM output that already contains \\textit{...})
    are also escaped, which is a small cost — at v1 we accept that prose
    will not contain embedded LaTeX.  When/if the LLM starts emitting
    formatted output, this routine grows a "trusted-input" bypass.
    """
    if not text:
        return ""
    for raw, repl in _LATEX_ESCAPES:
        text = text.replace(raw, repl)
    # Translate font-unrenderable Unicode to LaTeX commands AFTER escaping, so
    # the commands we insert (\ensuremath{...}, \textsubscript{...}) survive.
    for raw, repl in _UNICODE_TO_LATEX:
        text = text.replace(raw, repl)
    # Resolve semantic cross-references AFTER escaping (ADR-0004 amendment c):
    # [[xref:id]] tokens survive the escape pass (brackets are not LaTeX-
    # special), and the \ref{} we insert is therefore not re-escaped.
    text = resolve_xrefs_latex(text)
    return text


def _heading(level: int, title: str) -> str:
    """
    Emit a LaTeX sectioning command for the given level + title.

    Level 0 returns "" so callers can unconditionally splice the result.
    Title text is escaped before splicing — section titles can contain
    ampersands (e.g., "Body Weights & Organ Weights").
    """
    if level <= 0 or not title:
        return ""
    cmd = _HEADING_BY_LEVEL.get(level, r"\paragraph")
    return f"{cmd}{{{_escape_latex(title)}}}"


def _section_heading(node: DocNode) -> str:
    """A section's heading.  Inside an appendix the title carries the
    appendix's own numbering ("C.1. Gene Expression Quality Control", as in
    the reference), so the heading is unnumbered — LaTeX would otherwise
    prefix the body section number ("15.1 C.1. …") — and is added to the
    contents by hand."""
    if node.appendix_scope and node.level > 0 and node.title:
        return _unnumbered_heading(node.level, section_heading_text(node))
    return _heading(node.level, section_heading_text(node))


def _unnumbered_heading(level: int, title: str) -> str:
    """A heading whose title carries its own number, put in the contents by hand."""
    cmd = _HEADING_BY_LEVEL.get(level, r"\paragraph")
    title = _escape_latex(title)
    return f"{cmd}*{{{title}}}\n\\addcontentsline{{toc}}{{{cmd.lstrip(chr(92))}}}{{{title}}}"


# Match an http/https URL up to the next whitespace.  Trailing sentence
# punctuation (e.g. the period in "...11603678.") gets pulled back out in
# _splice_urls so it stays in the prose and out of the clickable link.
_URL_RE = re.compile(r"https?://\S+")
_URL_TRAILING_PUNCT = ".,;:!?)]}>\"'"


def _splice_urls(text: str) -> str:
    r"""
    Escape `text` for LaTeX, but render any embedded http(s) URL as a
    breakable \url{...} instead of escaped prose.

    Why this exists: a URL escaped as ordinary text is one long unbreakable
    token — its '/' and '.' are not TeX line-break points — so a long
    reference URL (PubChem, ATSDR, CDC links) runs past the right margin
    (overfull \hbox).  \url, with xurl loaded in niehs.cls, breaks after any
    character AND renders the URL as a blue clickable link via hyperref,
    matching the NIEHS references convention.  Only the URL substrings are
    special-cased; all surrounding prose is escaped normally.
    """
    out: list[str] = []
    pos = 0
    for m in _URL_RE.finditer(text):
        url = m.group(0)
        start, end = m.start(), m.end()
        # Peel trailing sentence punctuation back off the URL so "...123."
        # keeps its period in the prose and out of the \url link target.
        while url and url[-1] in _URL_TRAILING_PUNCT:
            url = url[:-1]
            end -= 1
        # Escape the prose before the URL, then emit the URL raw inside \url{}
        # (the url/xurl package handles its own special characters).
        out.append(_escape_latex(text[pos:start]))
        out.append("\\url{" + url + "}")
        pos = end
    out.append(_escape_latex(text[pos:]))
    return "".join(out)


# Each styling inline unit's LaTeX command.
_LATEX_STYLE = {"italic": "textit", "sub": "textsubscript", "sup": "textsuperscript",
                "bold": "textbf"}


def _render_inline(paragraph) -> str:
    r"""Render one paragraph (a plain str OR a list of inline units — the
    render_common inline model) to LaTeX.  A plain str keeps the exact
    _splice_urls path (bare-URL → breakable \url{}); an ext-link unit becomes an
    \href{url}{text} (hyperref, loaded in niehs.cls), text escaped; an unknown
    typed unit degrades to its escaped text."""
    if not paragraph_has_inline(paragraph):
        text = inline_plain_text(paragraph) if isinstance(paragraph, list) else paragraph
        return _splice_urls(text or "")
    out: list[str] = []
    for unit in normalize_inline(paragraph):
        if isinstance(unit, str):
            out.append(_splice_urls(unit))
        elif unit.get("type") == INLINE_EXT_LINK:
            href = unit.get("href", "")
            out.append(rf"\href{{{href}}}{{{_escape_latex(unit.get('text', ''))}}}")
        elif unit.get("type") in INLINE_STYLES:
            cmd = _LATEX_STYLE[unit["type"]]
            out.append(rf"\{cmd}{{{_escape_latex(unit.get('text', ''))}}}")
        else:
            out.append(_escape_latex(unit.get("text", "")))
    return "".join(out)


def _render_paragraphs(paragraphs: list) -> str:
    """
    Render a list of paragraphs as LaTeX, separated by blank lines (TeX paragraph
    breaks).  A paragraph is a plain string OR a list of inline units
    (render_common inline model); _render_inline escapes/links either.  Bare URLs
    in plain text still become breakable \\url{} (keeps long reference URLs off
    the margin).  Returns "" for empty input so callers can substitute a
    placeholder.
    """
    if not paragraphs:
        return ""
    return "\n\n".join(_render_inline(p) for p in paragraphs)


def _pending_placeholder(node_type: str) -> str:
    """
    Emit the visible "section pending" placeholder we use for unimplemented
    node_types in the tracer bullet.

    Per decision #8 (empty sections), the placeholder is intentionally
    human-readable: authors who open the exported .tex in Overleaf can
    grep for "[Section pending" and immediately see what's still TODO.
    """
    return (
        f"\\emph{{[Section pending: {_escape_latex(node_type)} "
        f"rendering not yet implemented in tracer-bullet.]}}"
    )


# ---------------------------------------------------------------------------
# Per-node-type render functions
# ---------------------------------------------------------------------------
# Each handler takes (node, data) and returns the LaTeX for that node alone
# (not its children — the walker handles children separately after calling
# the handler).  Returning "" means "this node contributes no output."
#
# Adding a new node_type means: write a _render_<type> function below and
# register it in _DISPATCH.  Anything not registered falls through to
# _render_unimplemented and emits a visible placeholder.


def _emit_narrative_body(rc: NarrativeContent) -> str:
    r"""EMIT the body of a resolved NarrativeContent as LaTeX — no heading, no
    pending fallback (those belong to the caller, since emptiness is per-surface).

    The content SOURCE was already chosen by render_common.resolve_narrative_
    content; this is the pure LaTeX EMIT for each kind:
      labeled    → bold run-in-label paragraphs (\textbf{Label.} ...);
      paragraphs → flat paragraph list;
      methods    → the same paragraph list plus, when present, the inline table
                   (Final Sample Counts under Transcriptomics → Sample Collection);
      none       → "" (caller substitutes its \emph{[... pending]} placeholder).
    The has_paragraph_content guard reproduces the old methods handler exactly
    (an inline-table-only section emits just the table)."""
    if rc.kind == "labeled":
        return _render_labeled_sections(rc.labeled_parts)
    if rc.kind in ("paragraphs", "methods"):
        body = _render_paragraphs(rc.paragraphs) if has_paragraph_content(rc.paragraphs) else ""
        if rc.kind == "methods" and rc.inline_table is not None:
            body = (body + "\n\n" + _render_inline_table(rc.inline_table)).strip()
        return body
    return ""


def _render_narrative_family(node: DocNode, data: dict, pending_word: str) -> str:
    r"""Heading + resolved narrative body, with the surface's pending fallback.

    The single LaTeX entry point for every narrative-family node type: resolve
    the content ONCE via the shared dispatch, emit it, and fall back to
    \emph{[<pending_word> pending: <title>]} when the body is empty.  Callers
    pass "Section" or "Narrative" to preserve the pre-refactor per-type wording."""
    rc = resolve_narrative_content(node, data)
    # An underscore in prose joins an identifier (a file name): it may break
    # there, or a long one runs off the page.
    body = _emit_narrative_body(rc).replace("\\_", "\\_\\allowbreak{}")
    if not body:
        body = f"\\emph{{[{pending_word} pending: {_escape_latex(node.title)}]}}"
    return f"{_section_heading(node)}\n\n{body}"


def _render_front_matter(node: DocNode, data: dict) -> str:
    """
    Front-matter section (foreword, about, peer review, publication
    details, acknowledgments, abstract).

    Renders as a heading plus the section's paragraphs.  The content-source
    decision now lives in the shared render_common.resolve_narrative_content
    dispatch; only the LaTeX markup and the format-dependent "empty body →
    pending" fallback are EMIT here (decision #8 keeps the structure visible).
    """
    return _render_narrative_family(node, data, "Section")


def _render_labeled_sections(parts: list[tuple[str, str]]) -> str:
    r"""
    EMIT normalised labeled-section parts as paragraphs with a bold run-in
    label (e.g. "\textbf{Background.} ...").  Input is the (label, text) list
    from render_common.front_matter_plan (already filtered to non-empty text);
    a "" label renders an unlabeled paragraph.
    """
    out: list[str] = []
    for label, text in parts:
        if label:
            out.append(
                f"\\noindent\\textbf{{{_escape_latex(label)}.}} {_cell_latex(text)}"
            )
        else:
            out.append(_cell_latex(text))
    return "\n\n".join(out)


def _render_narrative(node: DocNode, data: dict) -> str:
    """
    Plain narrative section (background, summary, references, and most M&M
    subsections).  Same shape as front-matter at the LaTeX level — page
    numbering switches (roman → arabic) happen in niehs.cls, not here.

    M&M subsections (methods_key) and plain prose both route through the shared
    resolve_narrative_content dispatch, which selects the right content source.
    """
    return _render_narrative_family(node, data, "Section")


def _render_inline_table(table: dict) -> str:
    """
    Render an inline table (used by M&M subsections like Sample Collection
    for the Final Sample Counts table — Table 1).

    Expected shape: {"caption": str, "headers": [str], "rows": [[cell]],
    "footnotes": [...]}.  Rendered as a niehstable env so it joins the
    \\listoftables.
    """
    caption = _escape_latex(table.get("caption", ""))
    headers = table.get("headers", [])
    rows = table.get("rows", [])
    footnotes = table.get("footnotes", [])
    if not headers and not rows:
        return ""

    # Column spec: left-align first column, center the rest.  Most M&M
    # tables are descriptive (text columns) — center alignment looks
    # right for the typical sample-counts shape.
    ncols = max(len(headers), max((len(r) for r in rows), default=0))
    colspec = "l" + "c" * (ncols - 1) if ncols > 1 else "l"

    body_lines = ["\\begin{tabular}{" + colspec + "}", "\\toprule"]
    if headers:
        body_lines.append(_emit_tabular_row([str(h) for h in headers]))
        body_lines.append("\\midrule")
    for row in rows:
        body_lines.append(_emit_tabular_row([str(c) for c in row]))
    body_lines.append("\\bottomrule")
    body_lines.append("\\end{tabular}")

    tabular = "\n".join(body_lines)
    notes = _emit_table_footnotes(footnotes)

    # Anonymous label — inline tables don't have a stable id from the
    # document tree, so we synthesize one from the caption hash.  This
    # is intentional: cross-references to inline tables aren't supported
    # in v1, only auto-numbering via \listoftables.
    label = "inline-" + str(abs(hash(caption)) % 10_000_000)
    return (
        f"\\begin{{niehstable}}{{{label}}}{{{caption}}}\n"
        f"{tabular}"
        f"{notes}\n"
        f"\\end{{niehstable}}"
    )


def _render_heading_only(node: DocNode, data: dict) -> str:
    """
    Structural heading whose actual content lives in this node's children
    (Materials and Methods, Results, sub-groups like Clinical Examinations
    and Sample Collection, Transcriptomics, Data Analysis).

    We emit only the heading.  The walker handles children separately
    after this returns (inside an appendix, unnumbered: _section_heading).
    """
    return _section_heading(node)


def _render_appendix(node: DocNode, data: dict) -> str:
    r"""
    Appendix node (Appendix A through F).

    Emits the heading and OPENS THE APPENDIX NUMBERING SCOPE (ADR-0025 §5):
    LaTeX's table / figure counters restart and their printed form becomes
    "<letter>-<n>", so a ``\ref{tab:...}`` to an appendix table resolves to
    "B-1" — the same label the tree's numbering pass put in the caption text.
    The body is the appendix's CHILD nodes (authored sections, the Appendix B
    roster data-table, figures, lists), rendered by the walker after this; an
    appendix with no children still emits the visible "[Appendix body pending]"
    line.
    """
    # "Appendix C. …" is its own number: unnumbered, or LaTeX prints "17 Appendix C."
    heading = (_unnumbered_heading(node.level, appendix_heading_text(node))
               if node.level > 0 and node.title else "")
    scope = ""
    if node.appendix_letter:
        letter = node.appendix_letter
        scope = (
            "\\setcounter{table}{0}\\renewcommand{\\thetable}{" + letter + "-\\arabic{table}}\n"
            "\\setcounter{figure}{0}\\renewcommand{\\thefigure}{" + letter + "-\\arabic{figure}}\n"
            # Appendix tables belong to the appendix's own Tables list, not the
            # front-matter \listoftables: niehs.cls's niehstable switches to
            # \caption[]{...} (no list entry) while this flag is set.
            "\\niehsunlistedtrue"
        )
    if node.children:
        return f"{heading}\n{scope}" if scope else heading
    body = f"\\emph{{[Appendix body pending: {_escape_latex(node.title)}]}}"
    return f"{heading}\n{scope}\n\n{body}" if scope else f"{heading}\n\n{body}"


def _matrix_colspec(built: dict, ncols: int, default: str) -> str:
    r"""Column spec for a matrix: ``default`` ("l c c …" style, one letter per
    column), except where the matrix gives ``col_widths`` — fractions of
    \linewidth, None for a natural-width column — which become wrapping
    ``p{}`` columns (a matrix with long cell text would otherwise run off the
    page)."""
    if not built.get("col_widths"):
        return default
    letters = default.split() if " " in default else list(default)
    widths = list(built["col_widths"])
    widths += [None] * (ncols - len(widths))
    return " ".join(
        f">{{\\raggedright\\arraybackslash}}p{{{w:g}\\linewidth}}" if w
        else letters[i] if i < len(letters) else "l"
        for i, w in enumerate(widths[:ncols])
    )


def _compact(built: dict, table: str) -> str:
    r"""A ``compact`` matrix (many wide columns) sets in \footnotesize with half
    the usual column gap, so it fits the text width."""
    if not built.get("compact"):
        return table
    return "{\\footnotesize\\setlength{\\tabcolsep}{3pt}\n" + table + "\n}"


# In the one table no type size holds otherwise (latex_table_fit's last
# resort), a no-break space is set as a space, so the cell can break there.
_BREAKING_SPACES = str.maketrans({ch: " " for ch in NO_BREAK_SPACES})


def _long_note_mark(fn: dict) -> str:
    """The letter of a lettered footnote, raised, before its text; nothing
    for a legend or a definition."""
    if fn.get("kind") == "lettered" and fn.get("letter"):
        return f"\\textsuperscript{{{_escape_latex(fn['letter'])}}}"
    return ""


def _emit_long_matrix(node: DocNode, built: dict, *, landscape: bool = False) -> str:
    r"""
    EMIT a ``breakable`` matrix (the Appendix B animal roster: hundreds of
    (animal x tissue) rows) as a page-breaking longtable — the niehstable float
    cannot break across pages.  ``\endhead`` repeats the column header on every
    page.  The caption goes through ``\caption`` (not ``\caption*``) so the
    table steps LaTeX's counter, gets a ``\label`` for ``\ref``, and appears
    in ``\listoftables`` — with niehs.cls's empty label format, only our
    "Table B-1. …" text prints.  Each cell is escaped exactly once (by
    _emit_tabular_row).

    A matrix that states no ``col_widths`` and whose cells do not fit the line
    (a published table with a column of prose, a table of many value columns)
    is laid out by rendering.latex_table_fit: wrapping columns that share the
    line, in a smaller type when that keeps its values whole.  With ``l``
    columns such a table ran off the page, and past TeX's largest dimension
    the compile stopped.  ``landscape`` says which line it is fitted to.

    A group row (``**Rats**`` in its first cell) is a bold heading across the
    table, as the float path sets it; it used to print with its asterisks.
    """
    head_rows = matrix_head_rows(built)
    rows = [[c if isinstance(c, list) else str(c) for c in r] for r in built.get("rows", [])]
    ncols = max(max((len(r) for r in head_rows), default=0),
                max((len(r) for r in rows), default=0), 1)
    caption, rich = matrix_caption(node, built if built.get("caption") else
                                   dict(built, caption=node.title or ""))
    caption = _render_inline(rich) if rich else caption
    fit = None if built.get("col_widths") else fit_columns(
        head_rows, rows, ncols, landscape=landscape)
    colspec = fitted_colspec(fit) if fit else _matrix_colspec(
        built, ncols, " ".join("l" for _ in range(ncols)))
    header_cells = " \\\\\n".join(" & ".join(_cell_latex(h) for h in r) for r in head_rows)
    if fit and fit["break_no_break_spaces"]:
        header_cells = header_cells.translate(_BREAKING_SPACES)
    col_head = "\\toprule\n" + header_cells + " \\\\\n\\midrule\n"
    # Inside an appendix the caption takes an empty short form so it stays out
    # of the front-matter \listoftables (the appendix's own list carries it).
    cap_cmd = "\\caption[]" if node.appendix_scope else "\\caption"
    head = (
        "\\begin{longtable}{" + colspec + "}\n"
        + cap_cmd + "{" + caption + "}\\label{tab:" + latex_label_key(node.id) + "}\\\\\n"
        + col_head + "\\endfirsthead\n"
        + col_head + "\\endhead\n"
    )
    size = fit["size"] if fit else ""
    body = "\n".join(
        _emit_tabular_row(r) if group_label(r) is None else
        f"\\multicolumn{{{ncols}}}{{l}}{{{size}\\textbf{{{_escape_latex(group_label(r))}}}}} \\\\"
        for r in rows)
    if built.get("col_widths") or fit:
        # Long identifiers (file and analysis names) may break after an
        # underscore inside a fixed-width column.
        body = body.replace("\\_", "\\_\\allowbreak{}")
    if fit and fit["break_no_break_spaces"]:
        body = body.translate(_BREAKING_SPACES)
    # A longtable has no threeparttable notes; footnotes follow it as small
    # text, a lettered one behind its letter (the mark the cells refer to).
    notes = "".join(
        "\n\n{\\footnotesize " + _long_note_mark(fn) + _cell_latex(fn.get("text") or "") + "\\par}"
        for fn in built.get("footnotes") or []
        if isinstance(fn, dict) and fn.get("text")
    )
    table = head + body + "\n\\bottomrule\n\\end{longtable}"
    if fit and fit["size"]:
        # The smaller type is in the column specification (the caption keeps
        # its size); only the narrower column gap is set around the table.
        table = f"{{\\setlength{{\\tabcolsep}}{{{fit['tabcolsep']:g}pt}}\n{table}\n}}"
    return _compact(built, table) + notes


def _render_tables_list(node: DocNode, data: dict) -> str:
    r"""
    Tables list in front matter.

    All table nodes render through the niehstable environment, which
    wraps a \begin{table} float with \caption.  That makes LaTeX's
    \listoftables enumerate them automatically with page numbers — no
    manual scaffolding needed.
    """
    if node.appendix_scope:
        return _scoped_list(node, data, "table_entries", "Table")
    return f"{_section_heading(node)}\n\n\\listoftables"


def _scoped_list(node: DocNode, data: dict, key: str, kind: str | None) -> str:
    r"""
    A per-appendix Contents / Tables / Figures list (ADR-0025 phase 4) as a
    plain itemized list of this scope's entries.  LaTeX's native
    \tableofcontents / \listoftables are whole-document lists with no
    appendix-local form (without the etoc package, which the offline bundle
    does not ship), so scoped lists are emitted from the shared entries; a
    table entry gets \pageref{tab:<id>} where the tree node carries a label.
    """
    entries = list_entries(node, data, key)
    heading = _section_heading(node)
    if not entries:
        return f"{heading}\n\n\\emph{{[List pending: {_escape_latex(node.title)}]}}"
    lines = [heading, "", "\\begin{itemize}"]
    for entry in entries:
        title = _escape_latex(entry.get("title", ""))
        label = entry.get("label")
        text = f"{kind} {label}. {title}" if (kind and label) else title
        lines.append(f"  \\item {text}")
    lines.append("\\end{itemize}")
    return "\n".join(lines)


def _render_toc(node: DocNode, data: dict) -> str:
    r"""
    Table of Contents — a generated front-matter component (ADR-0003),
    distinct from the navigation panel.

    Maps to LaTeX's native \tableofcontents, which auto-populates from the
    \section/\subsection commands the body emits and gets two-pass page
    numbers.  The component SELF-HEADS (\tableofcontents emits its own
    unnumbered "Contents" heading), so no \section is emitted here — which is
    why the catalog marks `toc` headingless.  This was previously hardcoded in
    the document skeleton; it is now driven by a `toc` node in the tree.
    """
    if node.appendix_scope:
        return _scoped_list(node, data, "toc_entries", None)
    return "\\tableofcontents"


# ---------------------------------------------------------------------------
# Table-rendering helpers
# ---------------------------------------------------------------------------
# Most NIEHS tables share a tabular core (header row, separator rows, data
# rows, lettered footnotes).  These helpers keep the per-type handlers
# focused on data shape, not LaTeX syntax.

def _emit_tabular_row(cells: list[str], *, raw: bool = False) -> str:
    r"""
    Format a single tabular row as "cell1 & cell2 & \dots & cellN \\".

    cells are LaTeX-escaped unless raw=True (used when cells already
    contain intentional LaTeX, e.g., \textbf{Male} for a sex separator).
    """
    if raw:
        body = " & ".join(cells)
    else:
        body = " & ".join(_cell_latex(c) for c in cells)
    return body + r" \\"


def _cell_latex(cell) -> str:
    """A table cell: a str escaped, an inline-unit list rendered as inline."""
    return _escape_latex(cell) if not isinstance(cell, list) else _render_inline(cell)


def _emit_table_footnotes(footnotes: list) -> str:
    r"""
    Emit a threeparttable \begin{tablenotes}...\end{tablenotes} block.

    footnotes is the typed list produced by table_builder_common's
    finalize_footnotes: each entry is a dict with kind ("lettered",
    "legend", "definition"), letter (for lettered records), and text.
    We render lettered notes as \item[<letter>] entries; legend and
    definition entries get \item (no marker).
    """
    if not footnotes:
        return ""
    items: list[str] = []
    for fn in footnotes:
        if not isinstance(fn, dict):
            continue
        kind = fn.get("kind", "")
        text = fn.get("text") or fn.get("body") or ""
        if not text:
            continue
        if kind == "lettered" and fn.get("letter"):
            items.append(
                f"\\item[{_escape_latex(fn['letter'])}] {_cell_latex(text)}"
            )
        else:
            items.append(f"\\item {_cell_latex(text)}")
    if not items:
        return ""
    return "\n\\begin{tablenotes}\n" + "\n".join(items) + "\n\\end{tablenotes}"


def _format_dose_label(dose, unit: str) -> str:
    """
    Format a dose value with its unit, using a non-breaking space so
    "0.15 mg/kg" stays on one line in the column header.
    """
    unit_part = _escape_latex(unit)
    if dose == 0 or dose == 0.0:
        return f"0~{unit_part}"
    # Numeric doses render with their natural string form; if the value
    # is an int-valued float we drop the trailing ".0" for readability.
    if isinstance(dose, float) and dose.is_integer():
        return f"{int(dose)}~{unit_part}"
    return f"{_escape_latex(str(dose))}~{unit_part}"


# _table_caption / _find_apical_section now live in render_common (ADR-0006 #4)
# and are imported above under their old private names, so every handler that
# calls them is unchanged.


# ---------------------------------------------------------------------------
# Apical / dose-response tables
# ---------------------------------------------------------------------------

def _render_apical_table(node: DocNode, data: dict) -> str:
    r"""
    Render a single apical dose-response table.

    Expected data shape (per apical_sections[i]):
      - platform:       "Body Weight" | "Clinical Chemistry" | ...
      - caption:        base caption text (Table N prefix added here)
      - dose_unit:      "mg/kg" by default
      - table_data:     {"Male": [row, ...], "Female": [row, ...]}
      - footnotes:      [{kind, letter, text}, ...]
      - first_col_header (optional): "Endpoint" | "Study Day"

    Each row dict has:
      - endpoint (or day_label): row label in the first column
      - doses: [dose values], same order across all rows
      - values: [str], parallel to doses
      - bmd, bmdl: strings (already formatted)

    Scaffold data has empty table_data; we emit a placeholder so the
    section is visible in the TOC and \listoftables.
    """
    plan = apical_table_plan(node, data)
    if plan is None:
        return _emit_table_placeholder(node)

    # The BMR the table's BMDs were fit at, as a subscript (none: no subscript).
    sub = f"\\textsubscript{{{_escape_latex(plan.bmr_tag)}}}" if plan.bmr_tag else ""
    headers = [_cell_latex(plan.first_col)] + [_format_dose_label(d, plan.dose_unit) for d in plan.doses] + ([
        f"BMD{sub} ({_escape_latex(plan.dose_unit)})",
        f"BMDL{sub} ({_escape_latex(plan.dose_unit)})",
    ] if plan.bmd_columns else [])
    colspec = "l" + "c" * (plan.ncols - 1)

    lines = [f"\\begin{{tabular}}{{{colspec}}}", "\\toprule",
             _emit_tabular_row(headers, raw=True), "\\midrule"]

    for block in plan.sex_blocks:
        # Bold separator row spanning all columns.
        lines.append(
            f"\\multicolumn{{{plan.ncols}}}{{l}}{{\\textbf{{{block.sex_label}}}}} \\\\"
        )
        for row in block.rows:
            if row.is_heading:
                lines.append(
                    f"\\multicolumn{{{plan.ncols}}}{{l}}{{\\textit{{{_escape_latex(row.cells[0])}}}}} \\\\"
                )
                continue
            # n-row distinction is HTML-only; LaTeX emits every row the same.
            lines.append(_emit_tabular_row(row.cells))

    lines.append("\\bottomrule")
    lines.append("\\end{tabular}")
    tabular = "\n".join(lines)

    notes = _emit_table_footnotes(plan.footnotes)
    caption = _render_inline(plan.caption_units) if plan.caption_units else plan.caption

    return (
        f"\\begin{{niehstable}}{{{latex_label_key(node.id)}}}{{{caption}}}\n"
        f"{tabular}"
        f"{notes}\n"
        f"\\end{{niehstable}}"
    )


def _emit_table_placeholder(node: DocNode) -> str:
    """
    Emit a minimal niehstable env with a "[data pending]" caption so the
    table still claims its number and appears in \\listoftables, but no
    rows render.  Used when the session hasn't generated data for this
    table yet.
    """
    caption = _table_caption(node, node.title or "")
    return (
        f"\\begin{{niehstable}}{{{latex_label_key(node.id)}}}{{{caption}}}\n"
        f"\\emph{{[Table data pending: {_escape_latex(node.title)}]}}\n"
        f"\\end{{niehstable}}"
    )


def _render_sample_counts_table(node: DocNode, data: dict) -> str:
    r"""
    Render the Methods "Final Sample Counts" matrix (Table 1) as a niehstable.

    The built matrix ({caption, headers, rows, footnotes}) comes from the shared
    sample_counts_table EXTRACT; its rows carry two conventions from the DOCX
    builder that we honor here (build_sample_counts_table / methods_report._add_methods_
    table): a sex-header row has its first cell wrapped in "**...**" and spans
    the table (a bold separator, like the apical sex blocks); organ rows carry
    two leading spaces on the first cell.  \small keeps the 11 dose columns on
    the page; the walker's landscape wrap handles the width (node is orientable +
    orientation: landscape in the template).
    """
    built = sample_counts_table(node, data)
    if built is None:
        return _emit_table_placeholder(node)
    landscape = landscape_requested(
        node.node_type, node.id, data.get("orientations"), default=node.orientation)
    if built.get("breakable"):
        # A long matrix (the animal roster) must paginate: longtable, not a float.
        return _emit_long_matrix(node, built, landscape=landscape)

    head_rows = matrix_head_rows(built)
    rows = built.get("rows", [])
    ncols = max(max((len(r) for r in head_rows), default=0),
                max((len(r) for r in rows), default=0))
    if not built.get("col_widths") and prose_shrunk_illegible(
            head_rows, rows, ncols, landscape=landscape):
        # A short table with a column of prose (a published table of gene-set
        # definitions): shrunk to the line as a float it is too small to read,
        # and wide enough it stops the compile.  Its columns wrap instead, and
        # wrapped it may be taller than a page, so it is set as the long form.
        return _emit_long_matrix(node, built, landscape=landscape)
    colspec = _matrix_colspec(built, ncols, "l" + "c" * (ncols - 1) if ncols > 1 else "l")

    lines = [f"\\begin{{tabular}}{{{colspec}}}", "\\toprule",
             *[_emit_tabular_row([c if isinstance(c, list) else str(c) for c in r])
               for r in head_rows], "\\midrule"]
    for row in rows:
        cells = [c if isinstance(c, list) else str(c) for c in row]
        first = cells[0] if cells and isinstance(cells[0], str) else ""
        if first.startswith("**") and first.endswith("**"):
            # Sex-header separator row — bold, spanning every column.
            label = first.strip("*").strip()
            lines.append(
                f"\\multicolumn{{{ncols}}}{{l}}{{\\textbf{{{_escape_latex(label)}}}}} \\\\"
            )
        else:
            if cells and isinstance(cells[0], str):
                cells[0] = cells[0].strip()
            lines.append(_emit_tabular_row(cells))
    lines.append("\\bottomrule")
    lines.append("\\end{tabular}")
    tabular = "{\\small\n" + "\n".join(lines) + "\n}"

    notes = _emit_table_footnotes(built.get("footnotes", []))
    caption, rich = matrix_caption(node, built)
    caption = _render_inline(rich) if rich else caption
    return (
        f"\\begin{{niehstable}}{{{latex_label_key(node.id)}}}{{{caption}}}\n"
        f"{tabular}"
        f"{notes}\n"
        f"\\end{{niehstable}}"
    )


# ---------------------------------------------------------------------------
# Narrative + tables group (Results subsections)
# ---------------------------------------------------------------------------

def _render_narrative_tables(node: DocNode, data: dict) -> str:
    """
    H2 group under Results (Animal Condition, Clinical Pathology, etc.).

    Emits the group heading plus the unified narrative paragraphs.  Child
    table nodes are walked separately by _walk_latex and render through
    _render_apical_table or _render_incidence_table.

    The narrative lives at data["unified_narratives"][node.narrative_key]
    when narrative_key is set.  Falls back to a placeholder when missing.

    The narrative-paragraph selection is the shared resolve_narrative_content
    dispatch; only the markup + the "Narrative pending" wording are LaTeX emit.
    """
    return _render_narrative_family(node, data, "Narrative")


# ---------------------------------------------------------------------------
# BMD summary table
# ---------------------------------------------------------------------------

def _render_bmd_summary(node: DocNode, data: dict) -> str:
    r"""
    Apical Endpoint Benchmark Dose Summary table.

    data["bmd_summary"] = {"paragraphs": [...], "endpoints": [...]}.
    Each endpoint dict has: sex, endpoint, bmd, bmdl, loel, noel, direction.
    """
    # ADR-0006 Amendment 1: prose, per-endpoint rows, and caption are the shared
    # render_common.bmd_summary_plan EXTRACT; this only EMITs the LaTeX (the
    # column-alignment spec stays here — it's presentation).
    plan = bmd_summary_plan(node, data)
    heading = _section_heading(node)
    prose = _render_paragraphs(plan.paragraphs)

    if plan.rows is None:
        body = prose or f"\\emph{{[BMD summary endpoints pending: {_escape_latex(node.title)}]}}"
        return f"{heading}\n\n{body}"

    colspec = "l l r r r r l"
    lines = [f"\\begin{{tabular}}{{{colspec}}}", "\\toprule",
             _emit_tabular_row(list(BMD_SUMMARY_HEADERS)), "\\midrule"]
    for cells in plan.rows:
        lines.append(_emit_tabular_row(cells))
    lines.append("\\bottomrule")
    lines.append("\\end{tabular}")
    tabular = "\n".join(lines)

    notes = _emit_table_footnotes(plan.footnotes)
    block = (
        f"\\begin{{niehstable}}{{{latex_label_key(node.id)}}}{{{plan.caption}}}\n"
        f"{tabular}{notes}\n"
        f"\\end{{niehstable}}"
    )
    return f"{heading}\n\n{prose}\n\n{block}".strip()


# ---------------------------------------------------------------------------
# Incidence (clinical observations) table
# ---------------------------------------------------------------------------

def _render_incidence_table(node: DocNode, data: dict) -> str:
    r"""
    Clinical Observations table.

    Different shape from the dose-response tables: each row is one
    observation, each column a dose group with an incidence count.
    Source data lives in apical_sections matched on platform; the
    section's "incidence_rows" key (when present) holds the matrix.

    Falls through to a placeholder when data is missing.
    """
    plan = incidence_table_plan(node, data)
    if plan is None:
        return _emit_table_placeholder(node)

    headers = ["Observation"] + [_format_dose_label(d, plan.dose_unit) for d in plan.doses]
    ncols = len(headers)
    colspec = "l" + "c" * (ncols - 1)

    lines = [f"\\begin{{tabular}}{{{colspec}}}", "\\toprule",
             _emit_tabular_row(headers, raw=True), "\\midrule"]
    for cells in plan.rows:
        lines.append(_emit_tabular_row(cells))
    lines.append("\\bottomrule")
    lines.append("\\end{tabular}")
    tabular = "\n".join(lines)

    notes = _emit_table_footnotes(plan.footnotes)
    return (
        f"\\begin{{niehstable}}{{{latex_label_key(node.id)}}}{{{plan.caption}}}\n"
        f"{tabular}"
        f"{notes}\n"
        f"\\end{{niehstable}}"
    )


# ---------------------------------------------------------------------------
# Genomics section (gene set + gene BMD)
# ---------------------------------------------------------------------------

def _render_genomics_section(node: DocNode, data: dict) -> str:
    """
    Gene Set BMD Analysis or Gene BMD Analysis section.

    data["genomics_sections"] is a flat list of per-(type, organ, sex)
    entries.  We filter to the ones matching this node's role (gene_set
    vs gene) and emit one H3 subsection per entry.

    Each entry's payload:
      - gene_sets[] (for gene_set type) or top_genes[] (for gene type)
      - go_descriptions[] or gene_descriptions[]
      - caption: per-organ-sex caption

    When the payload arrays are empty (scaffold), we emit a heading +
    placeholder for that organ-sex so the structure stays visible.
    """
    # ADR-0006 Amendment 1: role / intro / entries selection and the table rows
    # are the shared EXTRACT; the \subsubsection markup, the per-item loop, the
    # \includegraphics chart, the landscape wrap, and the ADR-0005 override +
    # anchor (transport) are LaTeX emit.
    role = genomics_role(node)
    heading = _section_heading(node)
    intro = _render_paragraphs(genomics_intro_paragraphs(node, data))

    resolved = resolve_content_items(node, data)
    if not resolved:
        # No content items at all (no authored items, no genomics data) — the
        # heading + intro, or a pending placeholder. (Authored items, if any,
        # keep this from firing even when genomics data is absent.)
        body = intro or f"\\emph{{[Genomics data pending: {_escape_latex(node.title)}]}}"
        return f"{heading}\n\n{body}"

    blocks: list[str] = [heading]
    if intro:
        blocks.append(intro)

    # One entry per organ (both sexes stacked in a single table — reference
    # Tables 9–12).  No per-sex subsection heading; the table's own Male /
    # Female separator rows delineate the sexes.
    #
    # ADR-0003 Part B: the entry×item nested loop is now the shared
    # resolve_content_items sequence (same order/identity, byte-identical). Each
    # organ block's items are sub-addressable: the table is independently
    # orientable, so a wide gene table can flip landscape on its own via the
    # composite "(component, content-item)" orientation key.
    for r in resolved:
        # ADR-0003 Part B: an item is either template-AUTHORED (static text/table)
        # or a data-derived genomics item; both share the sub-addressable
        # orientation + override + anchor treatment below.
        if r.source == "authored":
            chunk = _render_authored_item(r.content_item, data)
        else:
            chunk = _render_genomics_item(r.entry, r.role, r.item)
        if not chunk:
            continue
        if r.orientable and content_item_landscape_requested(
            r.component_id, r.item_id, data.get("orientations")
        ):
            chunk = "\\begin{landscape}\n" + chunk + "\n\\end{landscape}"
        # ADR-0003 Part B Feature 2: per-content-item page break. Gated by the
        # item's `breakable` flag + the composite-key break overlay (the item
        # grain the node-level styles.instances break channel cannot reach).
        # \clearpage at the item boundary, outside the landscape wrap.
        if r.breakable:
            _brk = data.get("breaks")
            if content_item_break_requested(r.component_id, r.item_id, _brk, "before"):
                chunk = "\\clearpage\n" + chunk
            if content_item_break_requested(r.component_id, r.item_id, _brk, "after"):
                chunk = chunk + "\n\\clearpage"
        # ADR-0005: sub-addressable item grain — key on the composite
        # "<node-id>::<item-id>" (the same key the orientation overlay uses)
        # so a single genomics narrative/table can be overridden + attributed
        # on its own.  Override first, then bracket in item sentinels.
        item_key = r.overlay_key
        chunk = _apply_override(chunk, data.get("overrides") or {}, item_key, data)
        chunk = _anchor("item", item_key, chunk)
        blocks.append(chunk)

    return "\n\n".join(b for b in blocks if b)


def _render_authored_item(ci, data: dict) -> str:
    """Render a template-authored ContentItem (ADR-0003 Part B) to LaTeX.

    `text` is fully wired (the production genomics-hybrid use is an authored
    intro paragraph). `table`/`chart`/`image` authored kinds are not yet wired to
    a per-surface renderer — they emit a visible pending marker so the gap is
    never silent (no report authors them today; wire when one does)."""
    paras = authored_item_paragraphs(ci, surface="latex")
    if paras is not None:
        return _render_paragraphs(paras) if paras else ""
    return f"\\emph{{[authored {_escape_latex(ci.kind)} item {_escape_latex(ci.id)} — rendering not yet wired]}}"


def _render_genomics_item(entry: dict, role: str, item: dict) -> str:
    """
    Render one content item of a genomics (organ, sex) block (see
    genomics_content.genomics_content_plan for the item shape).
    """
    part = item.get("part")
    if part == "narrative":
        return _render_paragraphs(entry.get("narrative") or [])
    if part == "table":
        return (
            _render_gene_set_table(entry) if role == "gene_set"
            else _render_gene_table(entry)
        )
    if part == "chart":
        return _render_genomics_chart(entry, item)
    if part == "descriptions":
        descriptions = (
            entry.get("go_descriptions") if role == "gene_set"
            else entry.get("gene_descriptions")
        ) or []
        return _render_description_list(descriptions)
    return ""


def _render_genomics_chart(entry: dict, item: dict) -> str:
    r"""
    Render one attached genomics chart as a centered \includegraphics with an
    italic caption.  The image file (figures/<filename>) is written into the
    bundle by latex_export.build_overleaf_bundle; the filename comes from the
    chart dict so the .tex reference and the written file always agree.
    """
    from genomics.genomics_charts import find_chart_for_item
    chart = find_chart_for_item(entry, item)
    if not chart or not chart.get("filename"):
        return ""
    # ADR-0004 amendment (e) — the "Figure N." caption text is the shared
    # genomics_chart_caption EXTRACT; here we only escape it for LaTeX.
    caption = _escape_latex(genomics_chart_caption(chart))
    return (
        "\\begin{center}\n"
        f"\\includegraphics[width=0.85\\linewidth]{{figures/{chart['filename']}}}\\\\\n"
        f"{{\\small\\itshape {caption}}}\n"
        "\\end{center}"
    )


def _render_figure(node: DocNode, data: dict) -> str:
    r"""A first-class figure node (ADR-0012) as a centered \includegraphics + an
    italic "Figure N." caption.  The artifact is a payload at data[data_key]
    (``{filename, caption}``); the image file figures/<filename> is written into
    the bundle by latex_export (same path genomics charts use), so the .tex
    reference and the written file agree.  A missing payload emits a visible
    pending note, never a silent gap."""
    payload = figure_payload(node, data) or {}
    text = node.caption or payload.get("caption") or node.title
    label = figure_prefix(node)
    caption = _escape_latex(f"{label}{text}") if text else ""
    filename = payload.get("filename")
    if not filename:
        return f"\\emph{{[Figure pending: {_escape_latex(node.title)}]}}"
    if not filename.lower().endswith((".png", ".jpg", ".jpeg", ".pdf")):
        # \includegraphics cannot place SVG/GIF; say so instead of a broken build.
        return f"\\emph{{[Figure pending: {_escape_latex(node.title)} — unsupported image format {_escape_latex(filename)}]}}"
    return (
        "\\begin{center}\n"
        f"\\includegraphics[width=0.85\\linewidth]{{figures/{filename}}}\\\\\n"
        f"{{\\small\\itshape {caption}}}\n"
        + "".join(f"\\\\[2pt]{{\\small {_cell_latex(n)}}}\n"
                  for n in payload.get("notes") or [])
        + "\\end{center}"
    )


def _genomics_caption_block(entry: dict) -> str:
    r"""
    The bold "Table N. ..." caption line above a genomics table.

    Text comes from the shared genomics_table_caption EXTRACT (data-driven,
    escaped here for LaTeX); the trailing blank line separates it from the
    tabular.  Empty when the entry has no caption text (shouldn't happen once
    numbers are assigned).
    """
    caption = genomics_table_caption(entry)
    if not caption:
        return ""
    return f"\\noindent\\textbf{{{_escape_latex(caption)}}}\n\n"


def _render_gene_set_table(entry: dict) -> str:
    """
    Render the top-gene-sets table for one organ (both sexes stacked) of a
    genomics section.  8 columns (reference Table 9/10); rows carry `**Male**` /
    `**Female**` separator rows (bold, full-width) between the sex blocks.
    """
    rows = gene_set_table_rows(entry)
    if rows is None:
        return f"\\emph{{[Top gene sets pending: {_escape_latex(entry.get('organ', ''))}]}}"

    ncols = len(gene_set_table_headers(entry))
    colspec = "p{0.24\\linewidth} l l p{0.20\\linewidth} r r r r"
    lines = [f"\\begin{{tabular}}{{{colspec}}}", "\\toprule",
             _emit_tabular_row(list(gene_set_table_headers(entry))), "\\midrule"]
    for cells in rows:
        first = cells[0] if cells else ""
        if first.startswith("**") and first.endswith("**"):
            label = first.strip("*").strip()
            lines.append(
                f"\\multicolumn{{{ncols}}}{{l}}{{\\textbf{{{_escape_latex(label)}}}}} \\\\"
            )
        else:
            lines.append(_emit_tabular_row(cells))
    lines.append("\\bottomrule")
    lines.append("\\end{tabular}")
    # Scale-to-fit: unlike apical tables (which float through the niehstable
    # environment and get its adjustbox wrap), these genomics gene/gene-set
    # tables are emitted inline inside the genomics section as a bare tabular.
    # Wrap the bare tabular in the same "max width=\linewidth" adjustbox so a
    # wide 7-column table shrinks to the text width instead of overflowing the
    # margin; a table that already fits is left at natural size.
    table = "\\adjustbox{max width=\\linewidth}{%\n" + "\n".join(lines) + "\n}"
    # Positional "Table N." caption (data-driven), emitted above the tabular in
    # the same bold style the appendix tables use.
    return _genomics_caption_block(entry) + table


def _render_gene_table(entry: dict) -> str:
    """
    Render the top-genes table for one organ (both sexes stacked) of a gene BMD
    section.  6 columns (reference Table 11/12); rows carry `**Male**` /
    `**Female**` separator rows (bold, full-width) between the sex blocks.
    """
    rows = gene_table_rows(entry)
    if rows is None:
        return f"\\emph{{[Top genes pending: {_escape_latex(entry.get('organ', ''))}]}}"

    ncols = len(gene_table_headers(entry))
    colspec = "l l l l r l"
    lines = [f"\\begin{{tabular}}{{{colspec}}}", "\\toprule",
             _emit_tabular_row(list(gene_table_headers(entry))), "\\midrule"]
    for cells in rows:
        first = cells[0] if cells else ""
        if first.startswith("**") and first.endswith("**"):
            label = first.strip("*").strip()
            lines.append(
                f"\\multicolumn{{{ncols}}}{{l}}{{\\textbf{{{_escape_latex(label)}}}}} \\\\"
            )
        else:
            lines.append(_emit_tabular_row(cells))
    lines.append("\\bottomrule")
    lines.append("\\end{tabular}")
    # Scale-to-fit: unlike apical tables (which float through the niehstable
    # environment and get its adjustbox wrap), these genomics gene/gene-set
    # tables are emitted inline inside the genomics section as a bare tabular.
    # Wrap the bare tabular in the same "max width=\linewidth" adjustbox so a
    # wide 7-column table shrinks to the text width instead of overflowing the
    # margin; a table that already fits is left at natural size.
    table = "\\adjustbox{max width=\\linewidth}{%\n" + "\n".join(lines) + "\n}"
    # Positional "Table N." caption (data-driven), emitted above the tabular in
    # the same bold style the appendix tables use.
    return _genomics_caption_block(entry) + table


def _render_description_list(descriptions: list) -> str:
    """
    Emit a description list (one paragraph per entry).

    descriptions is a list of dicts with at least {"label", "text"} or
    {"go_term", "description"} or {"gene", "description"}.  We try
    several common shapes.
    """
    items = [
        f"\\noindent\\textbf{{{_escape_latex(label)}}}: {_escape_latex(text)}"
        for label, text in genomics_description_items(descriptions)
    ]
    return "\n\n".join(items)


def _freeform_body_latex(node: DocNode) -> str:
    """Shared body for the two freeform handlers: the node's resolved LaTeX
    markup (emitted VERBATIM — authored LaTeX is the user's own content), or a
    pending note when this representation has no native LaTeX rendering (e.g. an
    `html` node with no dual-source latex)."""
    resolved = node.resolved_content or {}
    latex = resolved.get("latex")
    if latex:
        return latex
    rep = node.representation or "html"
    return f"\\emph{{{_escape_latex(_freeform_pending_note(rep, 'latex'))}}}"


def _render_freeform_page(node: DocNode, data: dict) -> str:
    r"""
    Freeform AUTHORED content that starts its own page.  Emits ``\clearpage``
    so the page is isolated, an optional heading (skipped when title is empty),
    then the resolved LaTeX content verbatim (or a pending note).
    """
    heading = _section_heading(node) if node.title else ""
    body = _freeform_body_latex(node)
    parts = ["\\clearpage"]
    if heading:
        parts.append(heading)
    parts.append(body)
    return "\n\n".join(parts)


def _render_freeform_block(node: DocNode, data: dict) -> str:
    """
    Freeform AUTHORED content rendered inline (no forced page break).  Optional
    heading + the resolved LaTeX content verbatim (or a pending note).
    """
    heading = _section_heading(node) if node.title else ""
    body = _freeform_body_latex(node)
    if heading:
        return f"{heading}\n\n{body}"
    return body


def _render_page_break(node: DocNode, data: dict) -> str:
    r"""
    An explicit author-placed page break.  Emits ``\clearpage`` (flush floats +
    start a new page), the same primitive freeform-page uses.  Carries no
    heading or content of its own.
    """
    return "\\clearpage"


def _cover_point(dx: float, dy: float, *, corner: str = "north west") -> str:
    r"""A tikz `current page` coordinate dx pt right / dy pt DOWN from a corner."""
    return f"([xshift={dx}pt, yshift={-dy}pt]current page.{corner})"


def _render_cover(node: DocNode, data: dict) -> str:
    r"""
    Full-bleed branded cover page (page 1), driven by the node's cover subtype.

    The layout — assets, palette, institution name, title lines, and all geometry
    — comes from cover_layouts.get_cover_layout(node.subtype); this handler is the
    generic emitter that turns that spec into a tikzpicture.  Built with
    `remember picture, overlay` anchored to `current page` so it ignores the 1in
    text block and covers the whole sheet; coordinates are measured DOWN from the
    top-left (metrics are origin-top-left points).  No running header / page
    number (\thispagestyle{empty}); a trailing \clearpage ends the page.  The
    layout's assets are shipped into the bundle root by latex_export.
    """
    layout = get_cover_layout(node.subtype)
    m = layout.metrics
    bg_img, logo_img = layout.assets[0], layout.assets[1]
    title_tex = " \\\\\n".join(_escape_latex(ln) for ln in layout.title_builder(data))
    institution_tex = "\\\\".join(_escape_latex(ln) for ln in layout.institution_lines)
    report_number = _escape_latex(data.get("report_number", ""))
    report_date = _escape_latex(data.get("report_date", ""))

    # Brand palette → \definecolor{cover<key>}{HTML}{...}; the nodes below
    # reference cover<title>/cover<meta>/etc.
    color_defs = "".join(
        f"  \\definecolor{{cover{k}}}{{HTML}}{{{v}}}\n"
        for k, v in layout.palette.items()
    )

    bg_top = m["bg_top"]
    band_h = m["band_height"]
    # Accent-bar polygons: dark block from explicit vertices; green block from its
    # two left vertices then the two page-east corners at the bar top/bottom.
    dark_pts = " -- ".join(_cover_point(x, y) for x, y in m["bar_dark"])
    green_left = " -- ".join(_cover_point(x, y) for x, y in m["bar_green_left"])
    green_pts = (
        f"{green_left} -- "
        f"{_cover_point(0, m['bar_bottom'], corner='north east')} -- "
        f"{_cover_point(0, m['bar_top'], corner='north east')}"
    )

    return (
        "% cover node — full-bleed branded cover (layout: " + layout.name + ")\n"
        "\\thispagestyle{empty}%\n"
        + color_defs
        + "\\begin{tikzpicture}[remember picture, overlay]\n"
        # Brand-color field from bg_top to the page bottom.
        f"  \\fill[coversage] {_cover_point(0, bg_top)} rectangle (current page.south east);\n"
        # Background image (hexagon pattern) across the same field.
        f"  \\node[anchor=north west, inner sep=0pt] at {_cover_point(0, bg_top)} "
        f"{{\\includegraphics[width=\\paperwidth, height=\\dimexpr\\paperheight-{bg_top}pt\\relax]{{{bg_img}}}}};\n"
        # White institution band across the top.
        f"  \\fill[white] (current page.north west) rectangle {_cover_point(0, band_h, corner='north east')};\n"
        # Logo badge, top-left of the band.
        f"  \\node[anchor=north west, inner sep=0pt] at {_cover_point(m['logo_x'], m['logo_y'])} "
        f"{{\\includegraphics[height={m['logo_height']}pt]{{{logo_img}}}}};\n"
        # Institution text, to the right of the badge.
        f"  \\node[anchor=north west, text=covertitle, font=\\sffamily\\bfseries\\fontsize{{{m['institution_size']}}}{{16}}\\selectfont, align=left] "
        f"at {_cover_point(m['institution_x'], m['institution_y'])} {{{institution_tex}}};\n"
        # Bicolor accent bar: two parallelograms with a slanted white gap between.
        f"  \\fill[coverdarkgray] {dark_pts} -- cycle;\n"
        f"  \\fill[covergreen] {green_pts} -- cycle;\n"
        # Title block.
        f"  \\node[anchor=north west, text=covertitle, font=\\sffamily\\bfseries\\fontsize{{{m['title_size']}}}{{{m['title_leading']}}}\\selectfont, align=left, text width={m['title_width_frac']}\\paperwidth] "
        f"at {_cover_point(m['title_x'], m['title_y'])} {{{title_tex}}};\n"
        # Report number + date under the title.
        f"  \\node[anchor=north west, text=covermeta, font=\\sffamily\\fontsize{{{m['meta_size']}}}{{14}}\\selectfont] "
        f"at {_cover_point(m['meta_x'], m['report_number_y'])} {{{report_number}}};\n"
        f"  \\node[anchor=north west, text=covermeta, font=\\sffamily\\fontsize{{{m['meta_size']}}}{{14}}\\selectfont] "
        f"at {_cover_point(m['meta_x'], m['report_date_y'])} {{{report_date}}};\n"
        "\\end{tikzpicture}%\n"
        "\\clearpage"
    )


def _render_title_page(node: DocNode, data: dict) -> str:
    r"""
    Inner title page (page 2) — centered title block, report number/date, and the
    publisher block, driven by the node's cover subtype (same layout the cover
    uses: shared title_builder + publisher_builder).  Mirrors
    html_generator._render_cover (the HTML surface folds the title block into its
    "cover" node).  Normal margins, no running header, no page number; a trailing
    \clearpage ends it before the front matter.
    """
    layout = get_cover_layout(node.subtype)
    title_tex = " \\\\\n".join(_escape_latex(ln) for ln in layout.title_builder(data))

    report_number = _escape_latex(data.get("report_number", ""))
    report_date = _escape_latex(data.get("report_date", ""))
    report_block = " \\\\\n".join(x for x in (report_number, report_date) if x)

    pub_block = " \\\\\n".join(
        _escape_latex(ln) for ln in layout.publisher_builder(data)
    )

    parts = [
        "% title-page node — centered inner title page (layout: " + layout.name + ")",
        "\\thispagestyle{empty}%",
        "\\begin{center}",
        "\\vspace*{1.4in}",
        "{\\sffamily\\bfseries\\large\n" + title_tex + "\\par}",
    ]
    if report_block:
        parts.append("\\vspace{2.5em}\n{" + report_block + "\\par}")
    parts.append("\\vspace{3em}\n{" + pub_block + "\\par}")
    parts.append("\\end{center}")
    parts.append("\\clearpage")
    return "\n".join(parts)


def _render_figures_list(node: DocNode, data: dict) -> str:
    r"""
    List of figures (ADR-0025) — the figure twin of _render_tables_list, built
    from data["figure_entries"] for this list's scope (see _scoped_list).
    """
    # Figures are placed as centered \includegraphics with caption TEXT (no
    # \caption), so \listoffigures would be empty; the list is emitted from
    # the shared figure entries in every scope.
    return _scoped_list(node, data, "figure_entries", "Figure")


def _render_authored_table(node: DocNode, data: dict) -> str:
    r"""
    An AUTHORED table (ADR-0025): a niehstable float carrying the positional
    "Table N." caption (so it is numbered, labelled and listed like every
    other table) whose body is the author's own LaTeX — resolved like the
    freeform types (verbatim, or a pending note when only HTML was supplied).
    """
    caption = _table_caption(node, node.title or "")
    resolved = node.resolved_content or {}
    if resolved.get("latex"):
        body = _freeform_body_latex(node)
    else:
        # No LaTeX source: an HTML <table> (if supplied) becomes a tabular via
        # the shared matrix extract; otherwise the usual pending note.
        built = authored_table_matrix(node)
        body = _emit_matrix_tabular(built) if built else _freeform_body_latex(node)
    return (
        f"\\begin{{niehstable}}{{{latex_label_key(node.id)}}}{{{caption}}}\n"
        f"{body}\n"
        f"\\end{{niehstable}}"
    )


def _emit_matrix_tabular(built: dict) -> str:
    r"""A plain booktabs tabular from a ``{headers, rows}`` matrix (the authored-
    table HTML fallback): header row, rule, body rows; cells escaped once."""
    headers = [str(h) for h in built.get("headers", [])]
    rows = [[str(c) for c in r] for r in built.get("rows", [])]
    ncols = max(len(headers), max((len(r) for r in rows), default=0), 1)
    colspec = "l" + "c" * (ncols - 1) if ncols > 1 else "l"
    lines = [f"\\begin{{tabular}}{{{colspec}}}", "\\toprule"]
    if headers:
        lines += [_emit_tabular_row(headers), "\\midrule"]
    lines += [_emit_tabular_row(r) for r in rows]
    lines += ["\\bottomrule", "\\end{tabular}"]
    return "{\\small\n" + "\n".join(lines) + "\n}"


def _render_supplementary_material(node: DocNode, data: dict) -> str:
    r"""
    One supplied data file (ADR-0025; BITS <supplementary-material>): a bold
    entry title, then the file name in monospace on its own line when given.
    """
    pending = supplied_files_pending(node, data)
    if pending:
        return f"\\noindent {_escape_latex(pending)}\\par\\medskip"
    out = []
    for f in supplied_files(node, data):
        lines = [f"\\noindent\\textbf{{{_escape_latex(f.caption)}}}"]
        if f.file:
            lines[0] += "\\\\"
            name = f"\\texttt{{{_escape_latex(f.file)}}}"
            url = f.url.replace("%", r"\%").replace("#", r"\#")   # hyperref's escapes
            lines.append(f"\\href{{{url}}}{{{name}}}" if f.url else name)
        lines.append("\\par\\medskip")
        out.append("\n".join(lines))
    return "\n".join(out)


def _render_unimplemented(node: DocNode, data: dict) -> str:
    """
    Catch-all for node_types not yet ported (table, bmd-summary,
    genomics-section, narrative+tables, incidence-table).

    Emits this node's heading (if it has one) plus a visible pending
    placeholder.  The .tex still compiles cleanly; the author sees the
    structural gap in Overleaf and knows what's outstanding.

    For level=0 nodes (cover, title-page, individual table nodes), there
    is no heading to anchor on, so we leave a comment with the node id so
    a future session can grep the output to verify the right placeholders
    appeared in the right places.
    """
    heading = _section_heading(node) if node.level > 0 else ""
    placeholder = _pending_placeholder(node.node_type)
    if heading:
        return f"{heading}\n\n{placeholder}"
    return (
        f"% {node.node_type} node {node.id} — pending implementation\n"
        f"{placeholder}"
    )


# Dispatch table — one entry per DocNode.node_type value.  Anything not
# listed here falls through to _render_unimplemented.
#
# cover / title-page ARE rendered here now (a full-bleed branded cover +
# centered inner title page, ported from the approved Typst layout) — the
# old decision-#6 \\maketitle path is retired (see _document_skeleton and the
# ADR note).  So LATEX_OMITS is empty and both types have real emitters.
_DISPATCH: dict[str, object] = {
    "cover":             _render_cover,
    "title-page":        _render_title_page,
    "front-matter":      _render_front_matter,
    "narrative":         _render_narrative,
    "reference-list":    _render_narrative,   # ADR-0028: laid out as the References narrative
    "heading-only":      _render_heading_only,
    "appendix":          _render_appendix,
    "tables-list":       _render_tables_list,
    "toc":               _render_toc,
    "narrative+tables":  _render_narrative_tables,
    "table":             _render_apical_table,
    "incidence-table":   _render_incidence_table,
    "figure":            _render_figure,
    "sample-counts-table": _render_sample_counts_table,
    "bmd-summary":       _render_bmd_summary,
    "genomics-section":  _render_genomics_section,
    "freeform-page":     _render_freeform_page,
    "freeform-block":    _render_freeform_block,
    "page-break":        _render_page_break,
    # ADR-0025 presets (data-table shares the sample-counts matrix emitter).
    "figures-list":      _render_figures_list,
    "data-table":        _render_sample_counts_table,
    "authored-table":    _render_authored_table,
    "supplementary-material": _render_supplementary_material,
}

# ADR-0006 #3: fail loudly at import if this table drifts from the canonical
# registry.  LaTeX omits cover/title-page (handled by \maketitle, decision #6),
# declared via LATEX_OMITS rather than left as a silent gap.
assert_dispatch_covers(_DISPATCH, renderer="LaTeX", allow_omit=LATEX_OMITS)


# ---------------------------------------------------------------------------
# Tree walk
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# ADR-0005 round-trip anchors + override overlay
# ---------------------------------------------------------------------------
# Every rendered node (and each sub-addressable genomics content item) is
# wrapped in a pair of sentinel COMMENTS keyed to its stable id, so the
# round-trip reconciler can map an edited .tex region back to the node it owns.
# The sentinel FORMAT lives in roundtrip.anchors (imported as `_anchor` at the
# top of this module) — owned there so writer (this generator) and reader (the
# reconciler) can't drift.  The override overlay below is app-side: it decides
# how a stored human edit replaces freshly generated content at render time.


def _apply_override(generated: str, overrides: dict, anchor_id: str, data: dict) -> str:
    """
    Replace a freshly generated region with its user-owned override, if any.

    The override's latex_region is emitted verbatim — the user owns this region
    (ADR-0005 "override wins, never silently recomputed").  When the override's
    base_hash no longer matches the freshly generated region, the underlying
    data has drifted since the human edited it: the override STILL wins (it is
    returned), but the anchor id is recorded under data["_override_stale"] so
    the app can flag it for review rather than silently masking the change.

    Returns the region to emit (the override when present, else `generated`).
    """
    override = overrides.get(anchor_id)
    if not override:
        return generated
    base = override.get("base_hash")
    if base and base != region_hash(generated):
        data.setdefault("_override_stale", []).append(anchor_id)
    return override.get("latex_region", generated)


# ADR-0014 step 5: the guarded-region wrapper is a pair of ZERO-argument
# commands (not a braced ``\cmd{...}`` argument) so a chunk containing blank-line
# paragraph breaks, floats, or tables wraps safely — the same reason the ADR-0005
# round-trip anchors are comment sentinels rather than a macro argument.  They
# default to the identity (draw nothing) via ``\providecommand`` in the preamble
# (see _protection_preamble); a class file may ``\renewcommand`` them to draw a
# real visual mark.  Injected ONLY when a protection map is present, so a report
# with no protection is byte-identical to before this feature.
_PROTECT_BEGIN_CMD = r"\rlmprotectedbegin"
_PROTECT_END_CMD = r"\rlmprotectedend"


def _protection_preamble(data: dict) -> str:
    r"""
    The ``\providecommand`` identity definitions for the protection wrapper, or
    "" when no protection map is present (the byte-identical default).

    Emitted once at the top of the body when ``data["protection"]`` is present so
    the zero-arg begin/end wrappers resolve; ``\providecommand`` keeps it inert if
    the class already defines a real visual mark.
    """
    if not data.get("protection"):
        return ""
    return (
        "%% ADR-0014 protection marks: identity by default; a class file may\n"
        "%% \\renewcommand these to draw a visual guard mark on protected regions.\n"
        f"\\providecommand{{{_PROTECT_BEGIN_CMD}}}{{}}\n"
        f"\\providecommand{{{_PROTECT_END_CMD}}}{{}}\n"
    )


def _apply_protection(chunk: str, node_id: str, data: dict) -> str:
    r"""
    Mark a guarded node's region with the ADR-0014 protection sentinel + wrapper.

    Mirrors _apply_override's layering: reads a pre-resolved per-node guard level
    off ``data["protection"]`` (via render_common.resolve_protection) and, only
    when it is >= GUARDED, brackets the chunk in a COMMENT sentinel (inert in the
    PDF, greppable in the .tex) plus the zero-arg ``\rlmprotectedbegin`` /
    ``\rlmprotectedend`` wrapper commands.  Those default to identity in the
    preamble (see _protection_preamble), so this compiles under ``tect`` whether
    or not the class file overrides them with a real visual mark.

    OPEN (no protection entry / absent map) returns the chunk UNCHANGED — the
    byte-identical default.  The comment carries the level NAME so a reader / the
    round-trip reconciler can see the intensity without re-deriving it.
    """
    level = resolve_protection(node_id, data)
    if not is_protected(level):
        return chunk
    marker = f"%% @protected node={node_id} level={level.name}"
    return f"{marker}\n{_PROTECT_BEGIN_CMD}\n{chunk}\n{_PROTECT_END_CMD}"


# ---------------------------------------------------------------------------
# Per-content-type layout styling (the LaTeX half of the abstract spec)
# ---------------------------------------------------------------------------
# resolve_layout_style (layout_style.py) merges the document's styles config
# down to ONE flat dict per node; _layout_to_latex translates that abstract
# spec into the surrounding LaTeX markup.  The HTML twin emits the SAME resolved
# spec as CSS rules (html_generator), so the two surfaces can't drift (ADR-0006).
# An empty spec ⇒ ("", "") ⇒ the chunk is untouched, so a document with no
# `styles` block compiles byte-identically to before this feature.

_FONT_FAMILY_CMD = {"serif": r"\rmfamily", "sans": r"\sffamily", "mono": r"\ttfamily"}
_ALIGN_CMD = {"left": r"\raggedright", "right": r"\raggedleft", "center": r"\centering"}
# justify is LaTeX's default (fully-justified) → no declaration emitted.


def _fmt_num(x: float) -> str:
    """Format a computed number without trailing-zero noise (15.40 → '15.4')."""
    s = f"{x:.4f}".rstrip("0").rstrip(".")
    return s or "0"


def _parse_length(value: str) -> "tuple[float, str] | None":
    """Split a validated length like '11pt' into (11.0, 'pt'); None if unparseable."""
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)(pt|mm|cm|in|em|ex)", value or "")
    if not m:
        return None
    return float(m.group(1)), m.group(2)


def _expand_hex(color: str) -> str:
    """'#abc' → 'AABBCC', '#aabbcc' → 'AABBCC' (xcolor HTML model wants 6 upper hex)."""
    h = color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return h.upper()


def _layout_to_latex(style: dict) -> "tuple[str, str]":
    r"""
    Translate one resolved abstract style spec into surrounding LaTeX markup.

    Returns ``(pre, post)`` such that ``pre + chunk + post`` renders the chunk
    with the requested typography and flow.  Font/color/alignment/indent are
    scoped in a group ``{ ... \par}`` (the trailing ``\par`` flushes the
    paragraph while the size/leading is still active — the standard LaTeX
    size-change gotcha); vertical space and page breaks sit OUTSIDE the group,
    and ``keep_together`` wraps everything in an unbreakable minipage.

    An empty / falsy spec returns ``("", "")`` — the no-op that keeps a
    style-less document byte-identical to the pre-feature output.
    """
    if not style:
        return "", ""

    # --- inside-the-group declarations (font, color, alignment, indent) ---
    decls: list[str] = []
    # Font precedence (see layout_style.LAYOUT_KEY_SCHEMA): an explicit `font`
    # (literal family name) wins via fontspec's \fontspec; otherwise the abstract
    # `font_family` maps to \rmfamily/\sffamily/\ttfamily.  The \fontspec call is
    # GUARDED by \ifdefined\fontspec so it is inert under pdflatex+lmodern (the
    # class's current engine — the true-branch tokens are skipped, not executed,
    # when fontspec is absent) and active under XeTeX/LuaTeX with fontspec loaded
    # (the `tect`/Overleaf path, where the named system font must be installed).
    font_name = (style.get("font") or "").strip()
    if font_name:
        decls.append(rf"\ifdefined\fontspec\fontspec{{{font_name}}}\fi")
    else:
        fam = _FONT_FAMILY_CMD.get(style.get("font_family"))
        if fam:
            decls.append(fam)

    size = style.get("font_size")
    line_height = style.get("line_height")
    if size:
        parsed = _parse_length(size)
        if parsed:
            num, unit = parsed
            lead = num * (line_height if isinstance(line_height, (int, float)) else 1.2)
            decls.append(rf"\fontsize{{{size}}}{{{_fmt_num(lead)}{unit}}}\selectfont")
    elif isinstance(line_height, (int, float)):
        # Leading multiplier with no explicit size → scale the current size.
        decls.append(rf"\linespread{{{_fmt_num(line_height)}}}\selectfont")

    if style.get("weight") == "bold":
        decls.append(r"\bfseries")
    if style.get("style") == "italic":
        decls.append(r"\itshape")

    color = style.get("color")
    if color:
        h = _expand_hex(color)
        name = "ctcolor" + h.lower()
        decls.append(rf"\definecolor{{{name}}}{{HTML}}{{{h}}}\color{{{name}}}")

    align = _ALIGN_CMD.get(style.get("align"))
    if align:
        decls.append(align)

    indent = style.get("first_line_indent")
    if indent and _parse_length(indent):
        decls.append(rf"\setlength\parindent{{{indent}}}")

    # letter_spacing → soul's \sodef defines a per-node tracking macro (\rlmls),
    # scoped INSIDE this declaration group so it never leaks.  soul spaces by a
    # FIXED width, so an em/ex value (no resolvable size here) is rejected — only
    # an absolute length drives it, matching the docx surface (w:spacing twips).
    # The word/outer inter-word spaces are soul's documented sensible defaults;
    # only the inter-LETTER space (2nd arg) carries the requested value.  The
    # \rlmls{...} WRAP is emitted below alongside \uppercase (both wrap the chunk).
    letter_spacing = style.get("letter_spacing")
    ls_abs = bool(letter_spacing and _parse_length(letter_spacing)
                  and not letter_spacing.endswith(("em", "ex")))
    if ls_abs:
        decls.append(
            rf"\sodef\rlmls{{}}{{{letter_spacing}}}"
            r"{.5em plus.1em minus.1em}{1em plus.1em minus.1em}"
        )

    # --- outside-the-group flow (space + page breaks) and keep-together box ---
    pre_parts: list[str] = []
    post_parts: list[str] = []

    if style.get("break_before") == "page":
        pre_parts.append("\\clearpage")
    sb = style.get("space_before")
    if sb and _parse_length(sb):
        pre_parts.append(rf"\vspace{{{sb}}}")
    keep = style.get("keep_together") is True
    if keep:
        pre_parts.append(r"\begin{minipage}{\linewidth}")

    if decls:
        pre_parts.append("{" + "".join(decls))
        post_parts.append(r"\par}")

    # text_transform: uppercase → the TeX primitive \uppercase wrapped INNERMOST
    # around the chunk, independent of the decls group so it applies with or
    # without other declarations.  We use the primitive, NOT \MakeUppercase:
    # \MakeUppercase is not \long, so a \par (blank line) inside its argument is a
    # hard error — and a node chunk is multi-paragraph (heading + body).
    # \uppercase reads a balanced group and tolerates \par (verified by a real
    # tect compile), uppercasing character tokens while leaving control sequences
    # (\section, \emph, \clearpage) intact.  Like CSS/Word it covers the whole
    # node's text (parity: the CSS div and docx run-loop both cover heading+body).
    # Caveat: \uppercase is ASCII-oriented (no LICR/accent handling) — fine for the
    # display title this targets.  Closes BEFORE \par} (the group flush).
    if style.get("text_transform") == "uppercase":
        pre_parts.append(r"\uppercase{")
        post_parts.insert(0, "}")

    # letter_spacing wrap: \rlmls{...} (defined by the \sodef decl above), nested
    # INNERMOST — inside \uppercase so soul receives already-cased character
    # tokens (\uppercase leaves the \rlmls control sequence intact; soul is
    # finicky with macros in its own argument, so it must be the inner one).
    if ls_abs:
        pre_parts.append(r"\rlmls{")
        post_parts.insert(0, "}")

    if keep:
        post_parts.append(r"\end{minipage}")
    sa = style.get("space_after")
    if sa and _parse_length(sa):
        post_parts.append(rf"\vspace{{{sa}}}")
    if style.get("break_after") == "page":
        post_parts.append("\\clearpage")

    pre = "\n".join(pre_parts)
    if pre:
        pre += "\n"
    post = "\n".join(post_parts)
    if post:
        post = "\n" + post
    return pre, post


def _walk_latex(node: DocNode, data: dict) -> list[str]:
    """
    Render a node and its descendants to a flat, document-ordered list of
    LaTeX chunks; the caller joins them with blank lines to produce the body.

    Thin wrapper over the shared render_common.walk_emit skeleton (ADR-0006):
    the traversal + accumulator are common, only the LaTeX-specific emit below
    is passed in.  Same skeleton as html_generator._walk_html.
    """
    layout_cfg = data.get("layout_style")

    def _wrap_style(n: DocNode, chunk: str) -> str:
        # Per-content-type typography/flow.  The DECISION (resolved spec) is
        # shared with HTML via data["layout_style"]; only this LaTeX WRAP is
        # surface-specific.  Empty cfg → resolve_layout_style returns {} →
        # _layout_to_latex returns ("", "") → chunk unchanged (byte-identical).
        pre, post = _layout_to_latex(
            resolve_layout_style(layout_cfg, n.node_type, n.id)
        )
        return pre + chunk + post

    def _wrap_post(n: DocNode, chunk: str) -> str:
        # ADR-0005: if a human owns this region (edited and reconciled into the
        # override store), emit their version verbatim instead of the generated
        # one.  Applied AFTER the orientation wrap so the override region matches
        # exactly what sits between the sentinels.
        chunk = _apply_override(chunk, data.get("overrides") or {}, n.id, data)
        # ADR-0014 step 5: mark the region when the node is guarded.  Applied
        # after the override (protection is a property of the NODE, independent
        # of whether a human owns the region) and INSIDE the round-trip anchors
        # (the anchor stays the outermost node boundary the reconciler keys on).
        # No protection entry → chunk unchanged → byte-identical.
        chunk = _apply_protection(chunk, n.id, data)
        # Then bracket the whole node block in begin/end sentinels keyed to
        # node.id, so the round-trip reconciler can attribute an edited region
        # back to this node.  Inert in the PDF.
        return _anchor("node", n.id, chunk)

    # wrap_post carries the override+anchor that HTML deliberately omits — the
    # ONE intentional surface divergence (HTML is the on-screen preview, LaTeX
    # the Overleaf round-trip surface).  See the divergence-#2 TODO in memory.
    return walk_emit(
        node, data,
        walk=walk_tree,
        dispatch=_DISPATCH,
        fallback=_render_unimplemented,
        # pdflscape rotates both the content and the PDF page, so Overleaf shows
        # it landscape.
        wrap_landscape=lambda chunk: "\\begin{landscape}\n" + chunk + "\n\\end{landscape}",
        wrap_style=_wrap_style,
        wrap_post=_wrap_post,
    )


# ---------------------------------------------------------------------------
# Document skeleton
# ---------------------------------------------------------------------------

def _document_skeleton(
    title: str, author: str, body: str, running_header: str = ""
) -> str:
    r"""
    Wrap a rendered body in the outer LaTeX document scaffolding for a
    full-report compile.

    The cover page and inner title page are now rendered as tree NODES (the
    first two `front`-region children → _render_cover / _render_title_page in
    `body`), not by \maketitle — so this skeleton no longer emits \maketitle or
    a \title/\author block.  The old decision-#6 \maketitle path is retired (see
    the ADR note).  The Table of Contents is likewise a `toc` node in the tree
    (ADR-0003), rendered as native \tableofcontents.

    The class file (niehs.cls) owns page geometry, fonts, the niehstable
    environment, and the fancyhdr running header — this function only
    emits the structural skeleton and feeds the header its text.

    Args:
        running_header: the per-page running-header title.  niehs.cls
            defines \niehsrunningheader empty; we \renewcommand it here so
            the header carries the full report title on every content page
            (the cover / title-page nodes set \thispagestyle{empty}, so no
            header shows there).  Must already be LaTeX-escaped.
    """
    # `title`/`author` are intentionally unused now that \maketitle is gone —
    # the cover/title-page nodes render the title from the data dict.  Kept in
    # the signature so callers (_doc_metadata unpacking) don't change.
    del title, author
    # Strings are concatenated rather than f-format'd to avoid the
    # double-brace escaping noise that .format() requires.  LaTeX is
    # already brace-heavy; readability wins.
    return (
        "\\documentclass{niehs}\n"
        "\n"
        "\\renewcommand{\\niehsrunningheader}{" + running_header + "}\n"
        "\n"
        "\\begin{document}\n"
        # Front matter is numbered in roman (NIEHS Report 10).  Set before the
        # body renders; the cover node's \thispagestyle{empty} keeps page i
        # unnumbered, and the body switches to arabic via \pagenumbering{arabic}
        # injected into `body` at the front-matter/body boundary (generate_latex).
        "\\pagenumbering{roman}\n"
        "\n"
        + body + "\n"
        "\n"
        "\\end{document}\n"
    )


def _fragment_skeleton(body: str) -> str:
    r"""
    Wrap a rendered body in the minimal LaTeX scaffolding needed to
    compile it as a stand-alone fragment (the preview path per decision
    #10).

    What's stripped vs the full document
    ------------------------------------
    A fragment compile is the path the web app hits when the user clicks
    "Preview Apical" or "Preview BMD Summary".  It does NOT need:

      - title page (\maketitle, no metadata block)
      - table of contents
      - front matter (foreword, abstract, peer review, etc.)
      - any other top-level body sections beyond the selected subtree

    The compile budget on Overleaf for a fragment is ~2-5 seconds vs
    ~20-30 for the full report; stripping everything outside the requested
    subtree is what makes the iteration loop tolerable.

    Why a tiny header is still required
    -----------------------------------
    LaTeX cannot compile bare body content — every fragment needs a
    \documentclass, a \begin{document} ... \end{document} pair, and any
    packages the body uses (niehstable env depends on threeparttable +
    table float, both of which niehs.cls loads).  So we still emit those.
    """
    return (
        "\\documentclass{niehs}\n"
        "\n"
        "\\begin{document}\n"
        + body + "\n"
        "\\end{document}\n"
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_latex(
    data: dict,
    section_filter: str | None = None,
    tree: "list | None" = None,
) -> str:
    """
    Walk the document tree + data and produce a complete report.tex source string.

    Args:
        data:           The same dict marshal_export_data builds for Typst.
                        Top-level keys are content blobs addressed by
                        DocNode.data_key (e.g., data["background"] holds
                        {"paragraphs": [...]}, data["abstract"] holds the
                        structured abstract sections, etc.).
        section_filter: For the fragment-compile preview path (decision
                        #10).  When set, only the subtree rooted at the
                        given node id renders.  Tracer-bullet ignores
                        this — full walk only.  Threaded through now so
                        the public signature is stable.
        tree:           Optional per-session document tree.  When None (the
                        default), the global DOCUMENT_TREE is used, so existing
                        callers are byte-identical.  The HTML twin threads the
                        same param — the two renderers stay in lockstep
                        (ADR-0006); ADR-0007 follow-on per-session structure.

    Returns:
        A self-contained .tex source string.  The caller is responsible
        for placing latex/niehs.cls alongside it before invoking pdflatex.
    """
    # The citations numbered as this report prints them (rendering.citations).
    from rendering.citations import numbered
    data = numbered(data, tree)
    # Install the render-scoped genomics-table xref index (ADR-0021 D2) so
    # [[xref:<component>::<organ>-<sex>-table]] tokens in narrative prose resolve
    # to the data-driven tables' positional numbers.  Cleared in the finally so
    # it never leaks into a later render pass.
    set_genomics_table_index(build_genomics_table_index(data.get("genomics_sections")))
    try:
        return _generate_latex_body(data, section_filter, tree)
    finally:
        set_genomics_table_index(None)


def _generate_latex_body(
    data: dict,
    section_filter: str | None,
    tree: "list | None",
) -> str:
    """The render body of generate_latex, run inside the genomics-index scope."""
    # ── Fragment-compile path (decision #10) ─────────────────────────
    # When section_filter is set, return a stand-alone .tex containing
    # only the subtree at that node id.  This is what the web app's
    # per-tab preview button hits.  Front matter, TOC, and \maketitle
    # are all stripped — see _fragment_skeleton's docstring for why.
    if section_filter:
        node = find_node(section_filter, tree)
        if node is None:
            # Unknown id → empty fragment with a comment so callers can
            # detect the miss without crashing.  No exception, because
            # the web app may pass user-controlled ids and we'd rather
            # show a blank preview than 500 the request.
            body = f"% No node found for section_filter={section_filter!r}\n"
            return _fragment_skeleton(body)
        body_chunks = _walk_latex(node, data)
        # ADR-0014 step 5: define the protection wrapper for the fragment too,
        # only when a protection map is present (else byte-identical).
        preamble = _protection_preamble(data)
        if preamble:
            body_chunks.insert(0, preamble.rstrip("\n"))
        return _fragment_skeleton("\n\n".join(body_chunks))

    # ── Full-report path ─────────────────────────────────────────────
    # Self-contained document = the same skeleton wrapped around the body.
    # Kept for tests, fragment previews, and any caller that wants one file.
    title, author, running_header = _doc_metadata(data)
    return _document_skeleton(
        title=title, author=author,
        body=generate_report_body(data, tree=tree), running_header=running_header,
    )


def _doc_metadata(data: dict) -> "tuple[str, str, str]":
    """
    (title, author, running_header) for the document skeleton, escaped.

    marshal_export_data fills these from the session test-article forms;
    scaffold_report_data supplies smoke-test defaults.  running_header is the
    dedicated never-abbreviated title form (same source the HTML preview uses,
    so both surfaces show an identical header), falling back to the title.
    """
    title = _escape_latex(data.get("title", "5dToxReport"))
    author = _escape_latex(
        data.get("author", "NIEHS Division of Translational Toxicology")
    )
    running_header = _escape_latex(
        data.get("running_header") or data.get("title", "5dToxReport")
    )
    return title, author, running_header


def generate_report_body(data: dict, tree: "list | None" = None) -> str:
    r"""
    Render just the report BODY — sections + round-trip anchors, no preamble.

    This is `report.tex` in the split (Option B) Overleaf bundle: `main.tex`
    holds the preamble and `\input{report}`s this.  Keeping the body in its own
    file makes the structure/prose boundary physical — the preamble (main.tex)
    is app-owned, the anchored body (report.tex) is what the committee edits and
    the reconciler diffs.

    Page numbering switches from roman (front matter) to arabic (body) at the
    body's first top-level node — the boundary the tree owns via
    first_body_node_id() (region == "body", ADR-0004 amendment d) so the LaTeX
    and HTML renderers can't drift on where the switch lands.  \clearpage
    flushes pending floats so the switch lands on the body's opening page.

    `tree` defaults to the global DOCUMENT_TREE; a per-session tree renders that
    session's own structure (ADR-0007 follow-on).
    """
    # The citations numbered as this report prints them (rendering.citations).
    from rendering.citations import numbered
    data = numbered(data, tree)
    from document_model.document_tree import render_nodes
    nodes = render_nodes(data, tree)
    body_first_id = first_body_node_id(nodes)
    body_chunks: list[str] = []
    # ADR-0014 step 5: the protection wrapper's identity definitions, only when a
    # protection map is present (else "" → byte-identical output).
    preamble = _protection_preamble(data)
    if preamble:
        body_chunks.append(preamble.rstrip("\n"))
    for top in nodes:
        if top.id == body_first_id:
            body_chunks.append("\\clearpage\n\\pagenumbering{arabic}")
        body_chunks.extend(_walk_latex(top, data))
    # Paragraph break between every chunk; LaTeX collapses consecutive blank
    # lines into one paragraph break, so this is safe even when chunks end in
    # newlines.
    return "\n\n".join(body_chunks)


def generate_main_tex(data: dict) -> str:
    r"""
    Render `main.tex` — the Overleaf entry document for the split bundle.

    Same preamble/skeleton as the self-contained generate_latex, but its body is
    just `\input{report}` (no extension → LaTeX reads report.tex).  This matches
    Overleaf's default main-document convention (main.tex), so no per-project
    "set main document" step is needed, and it keeps the editable, anchored body
    isolated in report.tex.
    """
    title, author, running_header = _doc_metadata(data)
    return _document_skeleton(
        title=title, author=author,
        body="\\input{report}", running_header=running_header,
    )
