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
#
# From the package alone: the inhaled dose document (its formula and its
# numbers), the study's day-0 body weights, and the concentrations.  The doses
# are computed (pipeline.pdf_data.compute_inhaled_dose); the document's own,
# stated to two decimals, are what they are checked against and what the
# footnote prints.

# report → (rat study, mouse study): each species' body weights are its study's.
STUDIES = {"NIEHS-13": {"rat": "108020004", "mouse": "108020005"},
           "NIEHS-12": {"rat": "108020006", "mouse": "108020007"}}


def _inhaled_dose(reference_session, report: str, species: str) -> dict:
    from bmdx_pipe import pdf_data as reader
    from pipeline.pdf_data import compute_inhaled_dose

    doc = reader.read(str(REFERENCE_DIR / report / "Theoretical_Inhaled_Dose.pdf"))
    assert doc.ok, doc.problems
    weights = reference_session(report, "DTXSID_BW", study=STUDIES[report][species])
    done = compute_inhaled_dose(weights, species, doc.data)
    assert done["status"] == "computed", done
    # The molecular weight no file states: the one value of two decimals under
    # which every group's dose is the document's.
    assert done["molecular_weight"] == 147.01
    assert done["sets"] == {"Biosample Animals": 3, "Core Animals": 5}
    stated = {g: v for g, v in doc.data["by_species"][species].items() if v is not None}
    assert {g: round(v, 2) for g, v in done["doses"].items()} == stated
    return {"unit": doc.data["unit"], "doses": done["doses"],
            "printed": doc.data["printed"][species]}


@pytest.mark.parametrize("report,study,species,table", CASES)
def test_the_rows_normalized_by_the_inhaled_dose_match_published(
        reference_session, report, study, species, table):
    inhaled = _inhaled_dose(reference_session, report, species)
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

    built = build_tissue_concentration_table_from_sidecar(
        find_sidecar_paths(str(session), "Tissue Concentration"), "X", "ppm",
        {"species": species}, method=resolve("ntp-5day-2025"), inhaled_dose=inhaled)
    rows = built["table_data"]["Female"]
    doses = [h.split()[0] for h in published["header"][0][1:]]

    # Every row of the published table, the mg/kg/day rows above the ppm rows.
    assert [_clean(r["label"]).lower() for r in rows] == [
        _clean(r[0]).lower() for r in published["rows"]]
    differ, day, cells = {}, None, 0
    for ours, pub in zip(rows, published["rows"]):
        if ours.get("is_heading"):
            day = int(pub[0].split()[-1]) if pub[0].startswith("Study Day") else day
            continue
        if "mg/kg/day" not in ours["label"]:
            continue
        for dose, cell in zip(doses, pub[1:]):
            cells += 1
            mine = ours["values"].get(dose, "").replace("\u00a0", " ")
            if mine != _clean(cell):
                differ[(ours["label"], dose, day)] = (mine, _clean(cell))
    assert cells == 6 * len(doses)
    assert differ == {}

    # The laboratory's own summary of the same concentrations (the PA48 PDF of
    # the package): every cell of it — value, significance mark, animals — is
    # the computed table's.  NIEHS-12's mouse summary prints five standard
    # errors with one figure fewer ("0.80" for "0.800"), as its book does.
    from bmdx_pipe import pdf_data as reader
    from pipeline.pdf_compare import compare_concentration

    summary = reader.read(str(REFERENCE_DIR / report / (
        f"{STUDIES[report][species]}_PA48_Blood_and_Tissue_Concentration.pdf")))
    assert summary.ok, summary.problems
    compared = compare_concentration(built["table_data"], summary.data)
    assert compared["differences"] == []
    assert compared["cells"] == 18 * len(doses)
    otherwise = 5 if (report, species) == ("NIEHS-12", "mouse") else 0
    assert len(compared["printed_otherwise"]) == otherwise
    assert compared["same"] == compared["cells"] - otherwise

    # The footnotes the published table carries for them, in its words (the
    # books differ among themselves only in the serial comma).
    note = next(f["text"] for f in published["footnotes"]
                if f["text"].startswith("Theoretical inhaled doses"))
    texts = [f["text"] for f in built["footnotes"]]
    assert note.replace(" and ", ", and ").replace(",, and", ", and") in texts
    assert next(f["text"] for f in published["footnotes"]
                if f["text"].startswith("Normalized concentrations")) in texts
