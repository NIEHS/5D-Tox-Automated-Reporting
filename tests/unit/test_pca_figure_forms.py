"""The PCA figures in the form a report's definition declares
(genomics.pca_figure; ``pca_figure:``): the 2023 books' one figure of rows, the
2026 books' figure per tissue (NIEHS-12 Figures D-1 … D-10)."""

import numpy as np
import pytest

from genomics import pca_figure as pf


def _experiment(organ, sex="female", n=12, probes=30, seed=0):
    rng = np.random.default_rng(seed)
    doses = [0, 0, 0, 1, 1, 1, 10, 10, 10, 100, 100, 100][:n]
    return {"name": f"{organ}_No0",
            "experimentDescription": {"dataType": "gene_expression", "organ": organ, "sex": sex},
            "treatments": [{"name": f"a{i}", "dose": d} for i, d in enumerate(doses)],
            "probeResponses": [{"responses": list(rng.normal(size=n))} for _ in range(probes)]}


PROJECT = {"doseResponseExperiments": [_experiment("liver", seed=1), _experiment("heart", seed=2)]}
CORNER = {"style": "corner", "legend_title": "Exposure Concentrations (${unit})",
          "notes": ["A note."]}


def test_the_default_form_is_one_figure_for_the_study():
    out = pf.build_pca_figure(PROJECT, "mg/kg")
    assert set(out) == {"png_b64", "filename", "caption"}


def test_the_2026_form_is_a_figure_per_tissue_with_the_definitions_note():
    out = pf.build_pca_figure(PROJECT, "ppm", spec=CORNER)
    assert sorted(out["by_tissue"]) == ["heart|female", "liver|female"]
    one = out["by_tissue"]["heart|female"]
    assert one["notes"] == ["A note."] and one["filename"] == "pca-heart-female.png"
    assert one["png_b64"]


def test_the_two_forms_orient_the_components_their_own_way():
    x = np.random.default_rng(3).normal(size=(10, 40))
    flipped, pct = pf.pca_scores(x)
    raw, pct2 = pf.pca_scores(x, orient="decomposition")
    assert np.allclose(pct, pct2)
    assert np.allclose(np.abs(flipped), np.abs(raw))
    # The 2023 form: each component's largest score is positive.
    assert all(flipped[np.argmax(np.abs(flipped[:, k])), k] > 0 for k in range(3))
    u, s, _ = np.linalg.svd(x - x.mean(axis=0), full_matrices=False)
    assert np.allclose(raw, (u * s)[:, :3])
    with pytest.raises(ValueError):
        pf.pca_scores(x, orient="up")


def test_percentages_print_as_the_book_prints_them():
    """NIEHS-12: "20%", "73%", and a title that sums the printed parts
    (48.9 + 7.3 + 5.7 = 61.9, where the unrounded sum is 61.8)."""
    assert [pf.percent(v) for v in (26.884, 19.979, 10.046, 58.504)] == ["26.9", "20", "10", "58.5"]
    assert pf.total_percent([48.855, 7.281, 5.709]) == "61.9"
    assert pf.total_percent([58.504, 9.158, 5.286]) == "73"


def test_a_single_studys_figures_are_keyed_by_tissue_and_sex():
    data = {"appendix_pca_figure": pf.build_pca_figure(PROJECT, "ppm", spec=CORNER),
            "genomics_sections": [{"organ": "Heart", "type": "gene_set", "sexes": [{"sex": "Female"}]},
                                  {"organ": "Liver", "type": "gene_set", "sexes": [{"sex": "Female"}]},
                                  {"organ": "Liver", "type": "gene"}]}
    pf.scope_by_analysis(data)
    assert sorted(data["appendix_pca_figure"]["by_analysis"]) == ["heart-female", "liver-female"]


def test_a_report_over_several_studies_takes_each_studys_figures():
    def study(key, seed):
        project = {"doseResponseExperiments": [_experiment("heart", seed=seed)]}
        return {"key": key, "data": {"appendix_pca_figure":
                                     pf.build_pca_figure(project, "ppm", spec=CORNER)}}
    data = {"studies": [study("rat", 1), study("mouse", 2)],
            "genomics_sections": [{"organ": "heart", "type": "gene_set", "sexes": [
                {"sex": "Rats", "study": "rat"}, {"sex": "Mice", "study": "mouse"}]}]}
    pf.scope_by_analysis(data)
    keyed = data["appendix_pca_figure"]["by_analysis"]
    assert sorted(keyed) == ["heart-mouse-mice", "heart-rat-rats"]
    assert keyed["heart-rat-rats"]["png_b64"] != keyed["heart-mouse-mice"]["png_b64"]


def test_the_one_figure_form_is_left_as_it_is():
    data = {"appendix_pca_figure": {"png_b64": "x", "filename": "f", "caption": "c"},
            "genomics_sections": [{"organ": "heart", "sexes": [{"sex": "female"}]}]}
    pf.scope_by_analysis(data)
    assert data["appendix_pca_figure"]["png_b64"] == "x"


def test_the_2026_format_declares_the_figures_study_by_study():
    from document_model.document_template import load_pca_figure
    from document_model.document_tree import repeat_items
    spec = load_pca_figure("eras/niehs-2026")
    assert spec["style"] == "corner" and "${unit}" in spec["legend_title"] and len(spec["notes"]) == 1
    assert load_pca_figure("eras/niehs-2023")["style"] == "rows"
    facts = {"studies": [{"key": "rat", "title": "Rats", "data": {}},
                         {"key": "mouse", "title": "Mice", "data": {}}],
             "genomics_sections": [
                 {"organ": o, "type": "gene_set", "sexes": [{"sex": "Rats", "study": "rat"},
                                                            {"sex": "Mice", "study": "mouse"}]}
                 for o in ("heart", "kidney")]}
    items = repeat_items(facts)
    assert [i["key"] for i in items["genomic_analyses"]] == [
        "heart-rat-rats", "heart-mouse-mice", "kidney-rat-rats", "kidney-mouse-mice"]
    assert [i["key"] for i in items["study_analyses"]] == [
        "heart-rat-rats", "kidney-rat-rats", "heart-mouse-mice", "kidney-mouse-mice"]


def test_each_figure_of_the_2026_format_is_captioned_with_its_tissue_and_animals():
    """The Bookshelf surface prints a figure's caption, not its title: with
    none declared, the ten figures were told apart by nothing."""
    import yaml
    from document_model.document_template import TEMPLATES_DIR
    raw = yaml.safe_load((TEMPLATES_DIR / "eras" / "niehs-2026.yaml").read_text())
    [node] = [n for change in raw["changes"] for n in (change.get("insert") or [])
              if n.get("id") == "figure-pca"]
    assert node["caption"] == node["title"]
    assert "${organ}" in node["caption"] and "${subject}" in node["caption"]
