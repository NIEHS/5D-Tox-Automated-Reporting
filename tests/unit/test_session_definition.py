"""A report's definition is created by a person and kept with the study
(document_model.session_definition; the maintainer, 2026-12-02): the basic
layout, and which sections it has. Nothing is taken from the chemical."""
import json

import pytest

from document_model import session_definition as sd


def test_the_catalog_lists_what_a_report_may_have_and_what_the_basic_layout_has():
    catalog = sd.catalog()
    by_id = {s["id"]: s for s in catalog}
    assert len(by_id) == len(catalog)
    assert {s["group"] for s in catalog} == {"front", "results", "appendix"}
    # the basic layout: the parts of the Results every generation has had, and nothing else
    assert sd.basic_sections() == ["apical-analysis", "animal-condition", "clinical-path",
                                   "bmd-summary", "gene-sets", "gene-bmd", "internal-dose"]
    assert not any(s["basic"] for s in catalog if s["group"] in ("front", "appendix"))
    assert by_id["clinical-path"]["parent"] == "apical-analysis"
    assert by_id["gene-set-map"]["basic"] is False                 # proposed, not basic
    assert by_id["appendix-chamber"]["note"] == "Printed for an inhalation study."
    assert all(s["title"] and "${" not in s["title"] for s in catalog)


def test_a_statement_makes_the_layout_minus_what_is_left_out():
    from document_model.document_definition import apply_change, load_definition

    raw = sd.raw({"sections": sd.basic_sections() + ["appendix-b"]})
    assert raw["extends"] == sd.layout_name()
    removed = [c["remove"] for c in raw["changes"]]
    assert "appendix-b" not in removed and "appendix-f" in removed and "foreword" in removed
    # a part within a section left out is not removed a second time
    none = [c["remove"] for c in sd.raw({"sections": []})["changes"]]
    assert "apical-analysis" in none and "clinical-path" not in none
    document = load_definition(sd.layout_name())["document"]
    for change in sd.raw({"sections": []})["changes"]:
        apply_change(document, change)                              # every id is there to remove


@pytest.mark.parametrize("sections, said", [
    (["nope"], "not a section a report can have: nope"),
    (["appendix-b", "appendix-b"], "named twice"),
    (["clinical-path"], "without the section it is within"),
    ("appendix-b", "a list of section ids"),
])
def test_what_cannot_be_a_definition(sections, said):
    with pytest.raises(sd.InvalidDefinition) as bad:
        sd.check(sections)
    assert said in str(bad.value)


def test_a_stated_definition_comes_before_anything_keyed_to_the_chemical(sessions_dir):
    from document_model.definition_pin import current_definition
    from document_model.document_definition import current_definition_name

    published = "DTXSID1020431"                        # NIEHS-13: has a definition of its own
    for sid in (published, f"{published}_rat"):
        (sessions_dir / sid).mkdir(parents=True)
    (sessions_dir / published / "studies.json").write_text(json.dumps({"rat": f"{published}_rat"}))
    assert current_definition_name(published) == f"studies/{published}/document"

    statement = sd.record(published, ["appendix-b", "apical-analysis", "bmd-summary"])
    assert statement["sections"] == ["apical-analysis", "bmd-summary", "appendix-b"]   # the layout's order
    assert current_definition_name(published) == f"sessions/{published}"
    assert current_definition_name(f"{published}_rat") == f"sessions/{published}"      # the report's
    name, raw = current_definition(published)
    back = [n["id"] for region in raw["document"] if region.get("region") == "back"
            for n in region["children"]]
    assert back == ["appendix-b"]
    results = [n["id"] for n in sd._children(raw["document"], "results")]
    assert results == ["apical-analysis"]


def test_the_guard_states_it_for_a_report_or_a_study_of_its_own(sessions_dir):
    from document_model import definition_pin as dp
    from safeguards import guarded
    from safeguards.refusals import Refused

    for sid in ("DTXSID9000501", "DTXSID9000502", "DTXSID9000502_rat", "DTXSID9000503_published"):
        (sessions_dir / sid).mkdir(parents=True)
    (sessions_dir / "DTXSID9000502" / "studies.json").write_text(
        json.dumps({"rat": "DTXSID9000502_rat"}))
    (sessions_dir / "DTXSID9000503_published" / "published_clone.json").write_text("{}")

    out = guarded.state_report_definition("DTXSID9000501", sd.basic_sections())
    assert out["sections"] == sd.basic_sections() and out["by"] == "person"
    guarded.state_report_definition("DTXSID9000502", [])
    for sid, code in (("DTXSID9000502_rat", "definition_is_the_reports"),
                      ("DTXSID9000503_published", "read_only_session")):
        with pytest.raises(Refused) as refused:
            guarded.state_report_definition(sid, [])
        assert refused.value.code == code
    with pytest.raises(Refused) as bad:
        guarded.state_report_definition("DTXSID9000501", ["nope"])
    assert bad.value.code == "report_definition_invalid"
    assert sd.stated("DTXSID9000501")["sections"] == sd.basic_sections()   # nothing changed

    # a report that follows its definition follows the new one; a fixed one is not changed
    dp.pin_definition("DTXSID9000501", dp.TRACK)
    guarded.state_report_definition("DTXSID9000501", ["appendix-b"])
    assert dp.drift("DTXSID9000501") is None
    dp.pin_definition("DTXSID9000501", dp.FIXED)
    with pytest.raises(Refused) as fixed:
        guarded.state_report_definition("DTXSID9000501", [])
    assert fixed.value.code == "definition_fixed"
    assert sd.stated("DTXSID9000501")["sections"] == ["appendix-b"]
