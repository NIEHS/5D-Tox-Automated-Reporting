"""A text export of the genomic BMDExpress project is a document, not read
(the maintainer's decision, 2026-12-15).

The check reads such a file as gene expression from its name; combining never
reads it; and the rule on what a person may state says a table cannot be gene
expression.  So "confirm all" stated what the rule forbids, and was refused
on every package that carries these exports (NIEHS-13: thirteen of them)."""

from __future__ import annotations

from pathlib import Path


def test_a_table_read_as_gene_expression_comes_to_a_document():
    from pipeline.classifications import READ_FOR_ITSELF, problem, read_as

    assert read_as("table", "gene_expression") == "document"
    assert "document" in READ_FOR_ITSELF
    # the project file itself is gene expression, and is confirmed as such
    assert read_as("bm2", "gene_expression") == "gene_expression"
    assert read_as("table", "tox_study") == "tox_study"
    assert read_as("table", None) is None
    # the rule the confirmation ran into still stands: nobody states it
    assert problem(None, "gene_expression", "table")


def test_the_files_page_asks_nobody_to_confirm_a_genomic_export(tmp_path):
    from ui_api.files import _classification

    fp = {"filename": "108020004_BMDExpress_Expression_Data_Heart_Rats.txt",
          "file_type": "txt", "platform": None, "data_type": "gene_expression"}
    got = _classification(Path(tmp_path), fp["filename"], fp, "table", {}, {}, True)
    assert got["status"] == "read_for_itself" and got["data_type"] == "document"
    assert got["say"] == "a table, figure or text made from the data; not read"
    assert got["detected"]["say"].startswith("Gene expression exported as text")
    assert got["detected"]["basis"] == "file_name"
    # the project it was exported from still waits for a person's word
    project = {"filename": "108020004_4D_Genomic_Rats.bm2", "file_type": "bm2",
               "platform": None, "data_type": "gene_expression"}
    got = _classification(Path(tmp_path), project["filename"], project, "bm2", {}, {}, True)
    assert got["status"] == "unconfirmed" and got["data_type"] == "gene_expression"
