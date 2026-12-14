"""The internal concentration table's statistics written out
(tables.worked_statistic over tables.blood_tissue_concentration_table): the
table and the written-out calculation read one account of how a group is
prepared, so the calculation shown, with its values below the limit, its
outlier test and its groups below detection, is the one the published tables
of NIEHS-13 reproduce from."""

import json
import re

import pytest

from pipeline.method_profile import resolve
from tables.table_builder_common import find_sidecar_paths, load_sidecar
from tables.tissue_concentration_table import build_tissue_concentration_table_from_sidecar


def _build(reference_session, species):
    from tables.blood_tissue_concentration_table import Rules, concentration_endpoints
    from tests.conftest import REFERENCE_DIR

    session = reference_session("NIEHS-13", "DTXSID_REF", study="108020004")
    if species == "mouse":
        # The lab workbook holds both species; convert its mouse sheet
        # (as tests/unit/test_reference_internal_concentration.py does).
        from bmdx_pipe import tox_study_csv_to_pivot_txt
        from tooling.cebs_to_pool import convert_workbook

        files = session / "files"
        for f in files.glob("tissue_conc_truth_*"):
            f.unlink()
        xlsx = next((REFERENCE_DIR / "NIEHS-13").glob("108020004_*Concentration_Data.xlsx"))
        assert convert_workbook(str(xlsx), str(files), "mouse", as_csv=True)["status"] == "ok"
        csv = files / "tissue_conc_truth_female.csv"
        tox_study_csv_to_pivot_txt(str(csv), str(files), "Tissue Concentration", "tox_study",
                                   units=json.loads(csv.with_suffix(".units.json").read_text()))
    method = resolve("ntp-5day-2025")
    paths = find_sidecar_paths(str(session), "Tissue Concentration")
    built = build_tissue_concentration_table_from_sidecar(
        paths, "X", "ppm", {"species": species}, method=method)
    table = {"platform": "Tissue Concentration", "title": "Tissue Concentration",
             "tables_json": built["table_data"]}
    rules = Rules.from_method(method)
    concentrations = {sex: {"endpoints": concentration_endpoints(load_sidecar(path), rules),
                            "rules": rules} for sex, path in paths.items()}
    return table, concentrations, method


@pytest.fixture
def study(reference_session):
    """NIEHS-13's rat study: its concentration table as built, in the stored
    section's shape, and the samples as the table takes them."""
    return _build(reference_session, "rat")


@pytest.fixture
def mouse(reference_session):
    """NIEHS-13's mouse study, whose table has a value left out as an outlier
    and groups below detection (published Table 20)."""
    return _build(reference_session, "mouse")


def _work(study, place, **more):
    from tables.worked_statistic import work_row

    table, concentrations, method = study
    row = table["tables_json"]["Female"][place]
    return work_row([], {}, method.internal_dose_stats_method(), table, "Female", row["label"],
                    index=place, concentrations=concentrations, **more)


def _places(table, wanted):
    return [i for i, r in enumerate(table["tables_json"]["Female"])
            if wanted(r) and not r.get("is_heading") and not r.get("is_n_row")]


def test_every_row_of_the_published_table_agrees_with_what_is_computed_now(study):
    from tables.worked_statistic import check_tables

    table, concentrations, method = study
    out = check_tables([], {}, method.internal_dose_stats_method(),
                       {"bm2_tissue-concentration": table}, concentrations)
    assert out["agrees"] and out["differing"] == [] and out["not_followed"] == []
    # one concentration row per matrix and study day; the normalized rows carry no statistic
    plain = _places(table, lambda r: not r["label"].startswith("Normalized"))
    assert out["rows_checked"] == len(plain) >= 4
    assert out["cells_checked"] == len(plain) * len(table["tables_json"]["Female"][plain[0]]["doses"])


def test_two_rows_of_one_label_are_told_apart_by_their_place(study):
    table = study[0]
    rows = table["tables_json"]["Female"]
    blood = _places(table, lambda r: r["label"].startswith("Blood concentration"))
    assert len(blood) == 2 and rows[blood[0]]["label"] == rows[blood[1]]["label"]
    first, second = _work(study, blood[0]), _work(study, blood[1])
    assert (first["experiment"], second["experiment"]) == ("Study day 4", "Study day 5")
    assert first["agrees"] and second["agrees"]
    with pytest.raises(KeyError):                      # a place that holds another row
        _work(study, blood[0] + 1) if rows[blood[0] + 1]["label"] != rows[blood[0]]["label"] \
            else None
        from tables.worked_statistic import work_row
        work_row([], {}, None, table, "Female", rows[blood[0]]["label"], index=0,
                 concentrations=study[1])


def test_the_preparation_is_written_out_before_the_tests(study):
    table = study[0]
    place = _places(table, lambda r: r["label"].startswith("Blood concentration"))[0]
    worked = _work(study, place)
    headings = [s["heading"] for s in worked["steps"]]
    assert headings[:3] == ["The samples as recorded, and the values below the limit",
                            "Outliers: Dixon's test", "Groups below detection"]
    assert "The trend: Jonckheere's test" in headings
    assert worked["test"] in ("Shirley's test", "Dunn's test")
    outliers = worked["steps"][1]["lines"]
    assert any("r(high)" in (line["formula"] or "") for line in outliers)
    text = json.dumps(worked["steps"], ensure_ascii=False)
    assert not re.search(r"\b(you|your)\b", text, re.I)


def test_an_outlier_left_out_and_a_group_below_detection_are_said(mouse):
    study = mouse
    """Every value Dixon's test left out and every group printed BD is named
    in the written-out calculation, as many as the table's groups hold."""
    table, concentrations, _ = study
    left_out = below = 0
    for place in _places(table, lambda r: not r["label"].startswith("Normalized")):
        worked = _work(study, place)
        lines = [line for step in worked["steps"] for line in step["lines"]]
        left_out += sum("is left out: its ratio exceeds" in (line["result"] or "") for line in lines)
        below += sum((line["result"] or "").startswith("BD:") for line in lines)
        for cell in worked["cells"]:
            if cell["printed"].strip() == "BD":
                assert cell["computed_text"] == "BD" and cell["differs"] == []
    groups = [g for per_sex in concentrations.values() for e in per_sex["endpoints"]
              for g in e["groups"].values() if g is not None]
    assert left_out == sum(g.outliers for g in groups)
    assert below == sum(g.below_detection for g in groups)
    assert left_out > 0 and below > 0


def test_the_mouse_table_agrees_too_with_its_outlier_and_its_groups_below_detection(mouse):
    from tables.worked_statistic import check_tables

    table, concentrations, method = mouse
    out = check_tables([], {}, method.internal_dose_stats_method(),
                       {"bm2_tissue-concentration": table}, concentrations)
    assert out["agrees"] and out["rows_checked"] >= 4


def test_a_normalized_row_says_it_carries_no_statistic(study):
    place = _places(study[0], lambda r: r["label"].startswith("Normalized"))[0]
    worked = _work(study, place)
    assert (worked["followed"], worked["why"]) == (False, "normalized")


def test_a_changed_cell_is_named(study):
    from tables.worked_statistic import check_tables

    table, concentrations, method = study
    place = _places(table, lambda r: r["label"].startswith("Blood concentration"))[0]
    row = table["tables_json"]["Female"][place]
    dose = next(k for k, v in row["values"].items() if "±" in v and k != "0")
    row["values"][dose] = "BD"
    out = check_tables([], {}, method.internal_dose_stats_method(),
                       {"bm2_tissue-concentration": table}, concentrations)
    assert [(d["label"], d["dose"]) for d in out["differing"]] == [(row["label"], float(dose))]
    assert "mean" in out["differing"][0]["differs"]


def test_the_table_and_the_calculation_read_one_account_of_a_group():
    """The values a group's mean is made from are prepare_group's, for both."""
    from tables.blood_tissue_concentration_table import Rules, _group_values, prepare_group

    rules = Rules.from_method(resolve("ntp-5day-2025"))
    samples = [(10.0, "0.5"), (11.0, "0.5"), (None, "0.5"), (12.0, "0.5"), (400.0, "0.5")]
    group = prepare_group(samples, rules)
    assert _group_values(samples, rules) == (group.values, group.outliers)
    assert group.filled == [10.0, 11.0, 0.25, 12.0, 400.0]
    assert group.outlier == 4 and group.dixon["high"] == pytest.approx((400 - 12) / (400 - 0.25))
    assert group.values == [10.0, 11.0, 0.25, 12.0]
    undetected = prepare_group([(None, "0.5")] * 4 + [(3.0, "0.5")], rules)
    assert undetected.below_detection and (undetected.detected_kept, undetected.kept) in ((1, 5), (0, 4))
