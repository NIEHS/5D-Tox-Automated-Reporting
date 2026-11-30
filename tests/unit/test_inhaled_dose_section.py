"""An inhaled study's "Theoretical Inhaled Dose" section is the inhaled dose
document among the study's files: its prose, its table, its references
(rendering.inhaled_dose; ADR-0041)."""

import json

import pytest

from rendering import inhaled_dose as section

DOC = {"kind": "inhaled_dose", "content_hash": "h", "header": {"test_article": "Testane"},
       "data": {
           "caption": "Table 1. Theoretical Inhaled Daily Dose (mg/kg/day) of Testane Following "
                      "Six-hour Whole-Body Inhalation Exposure",
           "unit": "mg/kg/day", "group_unit": "ppm", "dose_groups": [0.0, 1.0, 500.0],
           "by_species": {"rat": {"0": 0.0, "1": 1.62, "500": 808.75},
                          "mouse": {"0": 0.0, "1": 2.48, "500": None}},
           "printed": {"rat": {"0": "0", "1": "1.62", "500": "808.75"},
                       "mouse": {"0": "0", "1": "2.48"}},
           "blocks": [
               {"kind": "paragraph", "text": "A dose was calculated, shown in Table 1."},
               {"kind": "bullet", "text": "Minute volume was estimated.[[ref:1]]"},
               {"kind": "indented", "text": "C (mg/m³) = 0.0409 × C (ppm)[[ref:1]][[ref:2]]"}],
           "notes": ["Calculations were performed separately.", "NA = not applicable."],
           "references": {"1": "USEPA. Methods. 1994. [Accessed: October 21, 2025]. https://epa.gov/a",
                          "2": "USEPA. Recommendations. 1988. https://epa.gov/b"}}}


def test_a_report_over_two_studies_has_a_row_for_each_species():
    content = section.inhaled_dose_content([("rat", "d.pdf", DOC), ("mouse", "d.pdf", DOC)])
    m = content["matrix"]
    assert m["caption"] == ("Theoretical Inhaled Daily Dose (mg/kg/day) of Testane Following "
                            "Six-hour Whole-Body Inhalation Exposure")
    assert m["headers"] == ["", "0 ppm", "1 ppm", "500 ppm"]
    # Each value as the document prints it; a group a species lacks, its sign.
    assert m["rows"] == [["Rat", "0", "1.62", "808.75"], ["Mouse", "0", "2.48", "NA"]]
    assert [f["text"] for f in m["footnotes"]] == DOC["data"]["notes"]
    assert content["paragraphs"][1].startswith("• Minute volume")


def test_a_study_alone_has_its_own_row_and_its_own_groups():
    m = section.inhaled_dose_content([("mouse", "d.pdf", DOC)])["matrix"]
    assert m["headers"] == ["", "0 ppm", "1 ppm"]
    assert m["rows"] == [["Mouse", "0", "2.48"]]
    # Nothing is "NA" in it, so the note that explains NA is not printed.
    assert [f["text"] for f in m["footnotes"]] == ["Calculations were performed separately."]


def test_no_document_or_none_for_the_species_gives_nothing():
    assert section.inhaled_dose_content([]) is None
    assert section.inhaled_dose_content([("dog", "d.pdf", DOC)]) is None


@pytest.fixture
def study(sessions_dir):
    d = sessions_dir / "DTXSID9000077"
    d.mkdir(parents=True)
    (d / "study_design.json").write_text(json.dumps({"fields": {"species": "rat"}}))
    (d / "pdf_data.json").write_text(json.dumps({"files": {"dose.pdf": DOC}}))
    return d


def test_the_section_is_filled_with_the_documents_prose_table_and_references(study):
    from narrative.sources import cited_slugs

    data = {"sources": {}}
    section.attach_inhaled_dose(data, "DTXSID9000077")

    assert data[section.DATA_KEY]["rows"] == [["Rat", "0", "1.62", "808.75"]]
    paragraphs = data["unified_narratives"][section.NARRATIVE_KEY]["paragraphs"]
    # The document's "Table 1" is the report's table, whatever its number.
    assert paragraphs[0] == "A dose was calculated, shown in [[xref:table-inhaled-dose]]."
    # Its reference numbers are citations of two source records.
    first, both = cited_slugs(paragraphs[1]), cited_slugs(paragraphs[2])
    assert len(first) == 1 and len(both) == 2 and both[0] == first[0]
    assert "[[ref:" not in "".join(paragraphs)
    record = data["sources"][first[0]]
    assert record["origin"] == {"from": "study_file"} and record["url"] == "https://epa.gov/a"
    assert record["text"].startswith("USEPA. Methods. 1994.")


def test_prose_a_person_wrote_for_the_section_stands(study):
    data = {"unified_narratives": {section.NARRATIVE_KEY: {"paragraphs": ["Written by hand."]}}}
    section.attach_inhaled_dose(data, "DTXSID9000077")
    assert data["unified_narratives"][section.NARRATIVE_KEY]["paragraphs"] == ["Written by hand."]
    assert data[section.DATA_KEY]["rows"]          # the table is still the document's
    assert "sources" not in data


def test_a_study_without_the_document_is_left_as_it_was(sessions_dir):
    (sessions_dir / "DTXSID9000078").mkdir(parents=True)
    data = {}
    section.attach_inhaled_dose(data, "DTXSID9000078")
    section.attach_inhaled_dose(data, None)
    assert data == {}


def test_the_2026_definition_places_the_table_in_the_section():
    from document_model.document_definition import load_definition
    nodes = load_definition("eras/niehs-2026")
    nodes = nodes.get("document") if isinstance(nodes, dict) else nodes

    def find(items, node_id):
        for n in items or []:
            if n.get("id") == node_id:
                return n
            hit = find(n.get("children"), node_id)
            if hit:
                return hit

    node = find(nodes, "theoretical-inhaled-dose")
    assert node["requires_route"] == "inhaled"
    assert node["narrative_key"] == section.NARRATIVE_KEY
    [table] = node["children"]
    assert (table["id"], table["type"], table["data_key"]) == (
        section.TABLE_NODE, "data-table", section.DATA_KEY)


def test_a_table_reference_reads_as_words_in_the_word_file():
    from document_model.document_node import DocNode
    from document_model.document_tree import rendering_tree
    from rendering.cross_references import resolve_xrefs_text

    table = DocNode(id="table-inhaled-dose", node_type="data-table", title="T")
    table.table_number = 17
    with rendering_tree([table]):
        assert resolve_xrefs_text("shown in [[xref:table-inhaled-dose]].") == "shown in Table 17."
        assert "??" in resolve_xrefs_text("[[xref:no-such-table]]")
