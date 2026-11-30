"""The internal concentration tables of NIEHS-12 and -13 reproduce from the
lab's results workbook (Bookshelf bundle) through the real ingest path.

Published: NIEHS-12 Tables 18 (rats) and 19 (mice), NIEHS-13 Tables 19 (rats)
and 20 (mice) — tests/fixtures/reference/NIEHS-1x/bookshelf_Table_*.json
(tooling.bookshelf_breakdown).  Each table's study-day, matrix and n rows,
every concentration cell (mean ± SE, BD, significance markers — including the
groups NTP left an outlier out of) and the ppm-normalized rows are compared.

The rows normalized by the theoretical inhaled dose (mg/kg/day) are built
when the study has an inhaled dose table (ADR-0041), and compared in their own
test below.  Known differences: NIEHS-12
Table 19 prints three SEs at two significant figures ("0.80", "0.12",
"0.0067") where its own convention, and every other cell, has three.
"""

import json
import re

import pytest

from pipeline.method_profile import resolve
from tables.table_builder_common import find_sidecar_paths
from tables.tissue_concentration_table import build_tissue_concentration_table_from_sidecar
from tests.conftest import REFERENCE_DIR

CASES = [
    # report, study (its lab workbook holds both species), species, published table
    ("NIEHS-13", "108020004", "rat", "bookshelf_Table_19.json"),
    ("NIEHS-13", "108020004", "mouse", "bookshelf_Table_20.json"),
    ("NIEHS-12", "108020006", "rat", "bookshelf_Table_18.json"),
    ("NIEHS-12", "108020006", "mouse", "bookshelf_Table_19.json"),
]

# (table, row label, dose) → published cell, where the publication departs
# from its own printed precision.
KNOWN = {
    ("bookshelf_Table_19.json", "Liver concentration (ng/g)", "1"): "12.9 ± 0.80",
    ("bookshelf_Table_19.json", "Normalized liver concentration [(ng/g)/ppm]", "1"): "12.9 ± 0.80",
    ("bookshelf_Table_19.json", "Lung concentration (ng/g)", "1"): "7.86 ± 0.12",
    ("bookshelf_Table_19.json", "Normalized lung concentration [(ng/g)/ppm]", "1"): "7.86 ± 0.12",
    ("bookshelf_Table_19.json", "Normalized lung concentration [(ng/g)/ppm]", "250"): "0.0300 ± 0.0067",
}


def _clean(cell: str) -> str:
    cell = re.sub(r"<sup>.*?</sup>", "", cell)
    return cell.replace(",", "").replace("\\*", "*").replace(" ", " ").strip()


@pytest.mark.parametrize("report,study,species,table", CASES)
def test_concentration_table_matches_published(reference_session, report, study, species, table):
    session = reference_session(report, "DTXSID_REF", study=study)
    if species == "mouse":
        # The lab workbook holds both species; convert its mouse sheet.
        from bmdx_pipe import tox_study_csv_to_pivot_txt
        from tooling.cebs_to_pool import convert_workbook

        files = session / "files"
        for f in files.glob("tissue_conc_truth_*"):
            f.unlink()
        xlsx = next((REFERENCE_DIR / report).glob(f"{study}_*Concentration_Data.xlsx"))
        assert convert_workbook(str(xlsx), str(files), "mouse", as_csv=True)["status"] == "ok"
        csv = files / "tissue_conc_truth_female.csv"
        tox_study_csv_to_pivot_txt(str(csv), str(files), "Tissue Concentration", "tox_study",
                                   units=json.loads(csv.with_suffix(".units.json").read_text()))

    built = build_tissue_concentration_table_from_sidecar(
        find_sidecar_paths(str(session), "Tissue Concentration"), "X", "ppm",
        {"species": species}, method=resolve("ntp-5day-2025"))
    rows = built["table_data"]["Female"]
    published = json.loads((REFERENCE_DIR / report / table).read_text())
    doses = [h.split()[0] for h in published["header"][0][1:]]
    pub_rows = [r for r in published["rows"] if "mg/kg" not in r[0]]

    assert [_clean(r["label"]).lower() for r in rows] == [_clean(r[0]).lower() for r in pub_rows]
    differ = {}
    for ours, pub in zip(rows, pub_rows):
        if ours.get("is_heading"):
            continue
        for dose, cell in zip(doses, pub[1:]):
            mine = ours["values"].get(dose, "").replace(" ", " ")
            if mine != _clean(cell):
                differ[(table, ours["label"], dose)] = _clean(cell)
    expected = {k: v for k, v in KNOWN.items() if k[0] == table} if report == "NIEHS-12" else {}
    assert differ == expected


def test_converter_reads_the_detection_limits_and_sampling():
    """The LOD comes from the sheet's own footnote; an early death is unsampled."""
    import openpyxl

    from tooling import cebs_lab_concentration as lab

    xlsx = next((REFERENCE_DIR / "NIEHS-13").glob("*Concentration_Data.xlsx"))
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    sheets = {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    assert lab.species_sheet(sheets, "rat") == "Rat Sample Results"
    header, body, units, _ = lab.to_key_data(sheets["Rat Sample Results"], "108020004")
    assert header[6:8] == ["Blood 1,4-DCB Concentration", "Blood 1,4-DCB LOD"]
    assert units["Lung 1,4-DCB Concentration"] == "ng/g"
    by_id = {(r[2], r[5]): r for r in body}
    assert by_id[("106", "4")][6:8] == ["173", "0.0960"]       # Subject ID 2F106
    assert by_id[("608", "4")][6:] == [""] * 6                  # early death, no samples
    mouse = lab.to_key_data(sheets["Mouse Sample Results"], "108020005")[1]
    assert {(r[2], r[5]): r for r in mouse}[("11", "4")][6:8] == ["BLOD", "0.0960"]


# --- the rows normalized by the theoretical inhaled dose ----------------------

# How many cells of each published table print one unit of a last figure away
# from ours (15 of the 156).  The books' authors divided by an inhaled dose of
# more figures than the two decimals the package states ("1.64", "2.46"); the
# stated dose is what the study's files hold, so its rounding shows — in the
# lowest groups, where it is largest.
INHALED_DIFFER = {
    ("NIEHS-13", "bookshelf_Table_19.json"): 7, ("NIEHS-13", "bookshelf_Table_20.json"): 4,
    ("NIEHS-12", "bookshelf_Table_18.json"): 1, ("NIEHS-12", "bookshelf_Table_19.json"): 3,
}
# The most a cell may be off: a dose stated to two decimals is within 0.005 of
# the one divided by, 0.3% of the lowest (1.62), and a cell is printed at three
# significant figures.
_ROUNDING = 0.006


def _mean_se(cell: str) -> tuple[float, float]:
    mean, se = (float(x) for x in re.findall(r"\d+(?:\.\d+)?", cell.replace(",", ""))[:2])
    return mean, se


def _published_inhaled_dose(published: dict) -> tuple[dict, str]:
    """The inhaled dose a published table's footnote states, in the shape the
    study's inhaled dose table is handed to the builder in, and the footnote."""
    note = next(f["text"] for f in published["footnotes"]
                if f["text"].startswith("Theoretical inhaled doses"))
    m = re.match(r"Theoretical inhaled doses estimated for the (.+?) ppm groups are (.+?) "
                 r"mg/kg/day", note)
    groups, doses = (re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", t) for t in m.groups())
    return {"unit": "mg/kg/day",
            "doses": {float(g): float(d.replace(",", "")) for g, d in zip(groups, doses)},
            "printed": {float(g): d for g, d in zip(groups, doses)}}, note


@pytest.mark.parametrize("report,study,species,table", CASES)
def test_the_rows_normalized_by_the_inhaled_dose_match_published(
        reference_session, report, study, species, table):
    session = reference_session(report, "DTXSID_REF", study=study)
    if species == "mouse":
        from bmdx_pipe import tox_study_csv_to_pivot_txt
        from tooling.cebs_to_pool import convert_workbook

        files = session / "files"
        for f in files.glob("tissue_conc_truth_*"):
            f.unlink()
        xlsx = next((REFERENCE_DIR / report).glob(f"{study}_*Concentration_Data.xlsx"))
        assert convert_workbook(str(xlsx), str(files), "mouse", as_csv=True)["status"] == "ok"
        csv = files / "tissue_conc_truth_female.csv"
        tox_study_csv_to_pivot_txt(str(csv), str(files), "Tissue Concentration", "tox_study",
                                   units=json.loads(csv.with_suffix(".units.json").read_text()))
    published = json.loads((REFERENCE_DIR / report / table).read_text())
    inhaled, note = _published_inhaled_dose(published)

    built = build_tissue_concentration_table_from_sidecar(
        find_sidecar_paths(str(session), "Tissue Concentration"), "X", "ppm",
        {"species": species}, method=resolve("ntp-5day-2025"), inhaled_dose=inhaled)
    rows = built["table_data"]["Female"]
    doses = [h.split()[0] for h in published["header"][0][1:]]

    # Every row of the published table now, the mg/kg/day rows above the ppm rows.
    assert [_clean(r["label"]).lower() for r in rows] == [
        _clean(r[0]).lower() for r in published["rows"]]
    differ, day, cells, rows_by = {}, None, 0, {}
    for ours, pub in zip(rows, published["rows"]):
        if ours.get("is_heading"):
            day = int(pub[0].split()[-1]) if pub[0].startswith("Study Day") else day
            continue
        if "mg/kg/day" not in ours["label"]:
            continue
        rows_by[(ours["label"], day)] = ours
        for dose, cell in zip(doses, pub[1:]):
            cells += 1
            mine = ours["values"].get(dose, "").replace("\u00a0", " ")
            if mine != _clean(cell):
                differ[(table, ours["label"], dose, day)] = _clean(cell)
    assert cells == 6 * len(doses)
    assert len(differ) == INHALED_DIFFER[(report, table)]
    for (_, label, dose, on_day), theirs in differ.items():
        ours = rows_by[(label, on_day)]["values"][dose].replace("\u00a0", " ")
        for mine, pub in zip(_mean_se(ours), _mean_se(theirs)):
            assert abs(mine - pub) <= _ROUNDING * pub, (label, dose, on_day, ours, theirs)
        assert float(dose) <= 10, (label, dose, on_day)

    # The footnotes the published table carries for them, in its words (the
    # books differ among themselves only in the serial comma).
    texts = [f["text"] for f in built["footnotes"]]
    assert note.replace(" and ", ", and ").replace(",, and", ", and") in texts
    assert next(f["text"] for f in published["footnotes"]
                if f["text"].startswith("Normalized concentrations")) in texts
