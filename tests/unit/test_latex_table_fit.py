r"""
The LaTeX surface lays a table out within the page, and prints every character.

Two faults of the LaTeX PDF of a published book's content (NIEHS-12's, the
session ``DTXSID6020430_published``):

  * its Table E-7 ("Gene Identifiers and Definitions": a symbol, two
    identifiers and a definition of several sentences, 40-odd rows) was set
    with four ``l`` columns, every definition on one line: an alignment
    16,847pt too wide, past TeX's largest dimension — "Dimension too large",
    no PDF.  Its Tables E-1..E-5 (the same, 22 rows) were floats shrunk to the
    line: a few points of type;
  * the GREEK QUESTION MARK (U+037E) the book's gene lists use for a semicolon,
    with four more characters, has no glyph in the report's font and was
    dropped from the PDF.

The tables are built here in the shape the published clone gives them
(``head_rows`` / ``rows`` of text or inline units, ``breakable`` past 25 rows).
"""

import shutil
import subprocess

import pytest

from document_model.document_node import DocNode
from rendering.latex_generator import (
    _escape_latex,
    _render_sample_counts_table as latex_matrix,
)
from rendering.latex_table_fit import LINE_PT, fit_columns, prose_shrunk_illegible

_DEFINITION = (
    "Human Uniprot function (Human CDK2): Serine/threonine-protein kinase involved in "
    "the control of the cell cycle; essential for meiosis, but dispensable for mitosis. "
    "Phosphorylates CTNNB1, USP37, p53/TP53, NPM1, CDK7, RB1, BRCA2, MYC, NPAT, EZH2. "
) * 6


def _gene_table(n_rows: int) -> tuple[DocNode, dict]:
    """A gene-definitions table of ``n_rows`` rows, as the clone reads one."""
    matrix = {
        "caption": "Gene Identifiers and Definitions",
        "head_rows": [["Gene Symbol", "Entrez Gene IDs", "Probe IDs", "Definition"]],
        "rows": [[f"Cdk{i}", str(12566 + i), f"Cdk{i}_3144{i % 10}", _DEFINITION]
                 for i in range(n_rows)],
        "footnotes": [{"kind": "lettered", "letter": "a", "text": "Adapted from UniprotKB."}],
    }
    if n_rows > 25:
        matrix["breakable"] = True
    node = DocNode(id="clone-t-E-7", title="", level=0, node_type="data-table",
                   data_key="m")
    return node, {"m": matrix}


def _shares(tex: str) -> list[float]:
    """The shares of the line in a fitted column specification."""
    spec = tex.split("\\begin{longtable}{", 1)[1].split("\n", 1)[0]
    return [float(part.split("\\linewidth")[0]) for part in spec.split("p{\\dimexpr ")[1:]]


# ---------------------------------------------------------------------------
# The table shape
# ---------------------------------------------------------------------------

def test_a_long_table_with_a_column_of_prose_wraps_within_the_line():
    """Before: ``\\begin{longtable}{l l l l}`` — one line per definition."""
    node, data = _gene_table(40)
    tex = latex_matrix(node, data)
    assert "\\begin{longtable}{l l l l}" not in tex
    shares = _shares(tex)
    assert len(shares) == 4
    # The columns share the line and no more than the line …
    assert 0.99 < sum(shares) <= 1.0
    # … and the prose has most of it; the identifiers keep what they need.
    assert shares[3] > 0.4 and shares[3] == max(shares)
    assert "\\raggedright" in tex


def test_a_short_table_with_a_column_of_prose_wraps_instead_of_shrinking():
    """Before: a float (22 rows), shrunk whole to the line by adjustbox — type
    of a few points, and wide enough, the same "Dimension too large"."""
    node, data = _gene_table(22)
    tex = latex_matrix(node, data)
    assert "\\begin{niehstable}" not in tex
    assert "\\begin{longtable}" in tex and 0.99 < sum(_shares(tex)) <= 1.0
    # The long form keeps the footnote's letter (the mark the cells refer to).
    assert "\\textsuperscript{a}Adapted from UniprotKB." in tex


def test_a_table_that_fits_is_set_as_before():
    """The generated tables that already render keep their column letters."""
    rows = [["101", "Male", "0", "Kidney", "Plate5-101"]] * 30
    head = [["Animal", "Sex", "Dose", "Tissue", "FASTQ File ID"]]
    assert fit_columns(head, rows, 5) is None
    node = DocNode(id="t", title="Roster", level=0, node_type="data-table", data_key="m")
    tex = latex_matrix(node, {"m": {"headers": head[0], "rows": rows, "breakable": True}})
    assert "\\begin{longtable}{l l l l l}" in tex


def test_a_table_of_many_value_columns_is_still_shrunk_as_a_float():
    """Ten columns of "204.2 ± 3.3" have nothing to wrap: the float path keeps
    its shrink-to-the-line, as for the generated apical tables."""
    head = [["Endpoint"] + [f"{d} ppm" for d in (0, 1, 10, 30, 100, 250, 500)]
            + ["BMD1Std (ppm)", "BMDL1Std (ppm)"]]
    rows = [[f"Study Day {i}"] + ["204.2 ± 3.3**"] * 7 + ["298.0", "137.9"] for i in range(12)]
    assert prose_shrunk_illegible(head, rows, 10) is False
    node = DocNode(id="t", title="Body Weights", level=0, node_type="data-table", data_key="m")
    tex = latex_matrix(node, {"m": {"head_rows": head, "rows": rows}})
    assert "\\begin{niehstable}" in tex and "longtable" not in tex


def test_short_values_stay_whole_in_a_smaller_type_before_they_break():
    """Seven columns that do not fit in the text size: a smaller type keeps
    "Vehicle Control" and the like on one line."""
    head = [["Animal Number", "Selection", "Group", "Exposure Concentration (ppm)",
             "Survived to Study Termination", "Tissue", "FASTQ File ID"]]
    rows = [["1", "Core Animals", "Vehicle Control", "0", "Yes", "Heart",
             "2DR1F1HE_S78_R1_001.fastq.gz"]] * 30
    fit = fit_columns(head, rows, 7)
    assert fit and fit["size"] in ("\\footnotesize", "\\scriptsize")
    assert not fit["break_no_break_spaces"]
    assert sum(fit["fractions"]) == pytest.approx(1.0)


def test_values_break_at_their_no_break_spaces_only_as_the_last_resort():
    """Seven columns of "213,000 ± 45,200" (no-break spaces, as the books set
    them) fit an upright page in no type size: the values may then break,
    rather than print over each other."""
    value = "213,000\u00a0±\u00a045,200"
    head = [["Endpoint"] + [f"{d}\u00a0ppm" for d in (0, 1, 10, 30, 100, 250, 500)]]
    rows = [["Normalized blood concentration [(ng/mL)/(mg/kg/day)]"] + [value] * 7] * 30
    fit = fit_columns(head, rows, 8)
    assert fit["size"] == "\\tiny" and fit["break_no_break_spaces"]
    node = DocNode(id="t", title="Concentrations", level=0, node_type="data-table",
                   data_key="m")
    tex = latex_matrix(node, {"m": {"head_rows": head, "rows": rows, "breakable": True}})
    assert "\u00a0" not in tex.split("\\endhead", 1)[1]
    # On a landscape page the same table has room (a wider line to share).
    wide = fit_columns(head, rows, 8, landscape=True)
    assert wide and not wide["break_no_break_spaces"]
    assert LINE_PT[True] > LINE_PT[False]


def test_a_group_row_of_a_long_table_is_a_bold_heading_not_asterisks():
    rows = [["**Rats**", "", ""]] + [["GO:0070301 cellular response", "5/57", "x"]] * 30
    node = DocNode(id="t", title="Gene sets", level=0, node_type="data-table", data_key="m")
    tex = latex_matrix(node, {"m": {"headers": ["Category", "Genes", "Def"], "rows": rows,
                                    "breakable": True}})
    assert "**Rats**" not in tex
    assert "\\multicolumn{3}{l}{\\textbf{Rats}}" in tex


@pytest.mark.skipif(shutil.which("tect") is None, reason="the offline LaTeX engine is absent")
def test_the_prose_table_compiles(tmp_path):
    """The compile itself: with ``l`` columns this table stops TeX
    ("Dimension too large"); fitted, it is typeset with no overfull alignment."""
    node, data = _gene_table(40)
    table = latex_matrix(node, data)
    (tmp_path / "main.tex").write_text(
        "\\documentclass[11pt]{article}\n"
        "\\usepackage[letterpaper,margin=1in]{geometry}\n"
        "\\usepackage{longtable,booktabs,array}\n"
        "\\begin{document}\n" + table + "\n\\end{document}\n")
    proc = subprocess.run(["tect", "main.tex"], cwd=str(tmp_path), capture_output=True,
                          text=True, timeout=300)
    log = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0 and (tmp_path / "main.pdf").is_file(), log[-2000:]
    assert "Dimension too large" not in log
    assert "in alignment" not in log, log[-2000:]


# ---------------------------------------------------------------------------
# The characters
# ---------------------------------------------------------------------------

def test_the_greek_question_mark_prints_as_the_semicolon_it_denotes():
    """U+037E in a published gene list ("Cyp1a1; Cyp1b1" in the book's own
    characters) was dropped from the PDF: the font has no glyph for it."""
    out = _escape_latex("Cyp1a1\u037e Cyp1b1")
    assert "\u037e" not in out
    assert out == "Cyp1a1; Cyp1b1"


def test_the_other_characters_the_font_lacks_are_printed():
    """Each was a "Missing character" line of a NIEHS-12 compile (the published
    content or the generated report)."""
    out = _escape_latex("NF-κB, 5 μg/kg, Na⁺\u200e.")
    for ch in "κμ⁺\u200e":
        assert ch not in out
    assert "\\ensuremath{\\kappa}" in out
    assert "\\textmu{}" in out
    assert "\\textsuperscript{+}" in out
    # The left-to-right mark has no glyph in any font: it prints as nothing.
    assert out.endswith("Na\\textsuperscript{+}.")
    # Found in the other published books' compiles: lambda, prime, em space.
    assert _escape_latex("λ 3\u2032\u2003x") == "\\ensuremath{\\lambda} 3\\ensuremath{'}\\hspace{1em}x"
