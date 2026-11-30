"""The study data a package deposits only as a PDF is read from the PDF
(bmdx_pipe.pdf_data): recognised by what it says, and read whole or not at
all.  The text here is what pypdf's layout mode gives of the 2026 packages'
files, one table row per line."""

import glob
from pathlib import Path

import pytest

from bmdx_pipe import pdf_data
from bmdx_pipe.sample_sheet import read_sample_sheet, resolve_sample

SHEET = """\
Animal Numbers and FASTQ Data File Names
DTTID: 108-020-004-000-5 Test Compound: 1,4-Dichlorobenzene 7/8/2025
Study Number: 108020004 CAS Number: 106-46-7 3:03 PM
Study Type: 5-Day Toxicity DTXSID: DTXSID1020431
Species/Strain: Rat HSD:Sprague Dawley SD
Female
Animal Selection Group Dose Survived to Study Tissue FASTQ File Name
Number (ppm) Termination
1 Core Animals Vehicle Control 0 Yes Heart 4DR1F1HE_S118_R1_001.fastq.gz
1 Core Animals Vehicle Control 0 Yes Liver 4DR1F1LI_S127_R1_001.fastq.gz
11 Biosample Animals Vehicle Control 0 Yes None NA
105 Core Animals 1,4-Dichlorobenzene 1 Yes Kidney NA
105 Core Animals 1,4-Dichlorobenzene 1 Yes Liver 4DR2F5LI_S12_R1_001.fastq.gz
606 Biosample Animals 1,4-Dichlorobenzene 800 No None NA
1"""

DOSE = """\
1,4-Dichlorobenzene
Theoretical Inhaled Dose
The inhaled dose over a 6-hour exposure period was calculated as:
Dose (mg/kg/day) = C [(mg/m3)/1,000)] × Mv (L/min) × 360 min/day
Table 1. Theoretical Inhaled Daily Dose (mg/kg/day) of 1,4-Dichlorobenzene Following Six-hour
Whole-Body Inhalation Exposure
0 ppm 1 ppm 10 ppm 800 ppm
Rat 0 1.64 16.36 1,305.97
Mouse 0 2.46 24.58 NA
Within each exposure group and species, calculations were performed separately.
NA = not applicable."""

CONC_1 = """\
PA48: Blood and Tissue Concentration
Study Number: 108020004 Test Compound: 1,4-Dichlorobenzene Date: 10 Oct 2025
Test Type: 5-Day Toxicity CAS Number: 106-46-7 Time: 9:53:57 AM
Route: Whole-Body Inhalation DTXSID: DTXSID1020431
Species/Strain: Rat/Harlan Sprague Dawley
Female SD 4
Treatment Group (ppm)
0 1 10
Blood
Blood Concentration (ng/mL) BD 152 ± 11.0[3]* 1400 ± 70.2[3]**
Normalized Blood Concentration ((ng/mL)/(mg/kg)) NA 92.8 ± 6.70[3] 85.6 ± 4.29[3]
Normalized Blood Concentration ((ng/mL)/ppm) NA 152 ± 11.0[3] 140 ± 7.02[3]
1"""

CONC_LEGEND = """\
PA48: Blood and Tissue Concentration
Study Number: 108020004 Test Compound: 1,4-Dichlorobenzene Date: 10 Oct 2025
Species/Strain: Rat/Harlan Sprague Dawley
LEGEND
Theoretical doses estimated for 1 and 10 ppm exposure concentration are 1.64 and 16.36 mg/kg respectively.
Data are displayed as mean ± SEM (N) unless otherwise noted.
BD - Group did not have over 20% of its values above the limit of detection.
** END OF REPORT **
2"""


@pytest.fixture
def pdf(tmp_path, monkeypatch):
    """A file the reader is given this text for, page by page."""
    def make(*pages, name="a.pdf"):
        path = tmp_path / name
        path.write_bytes(b"%PDF-1.7 " + name.encode() + str(len(pages)).encode())
        lines = [[ln for ln in page.splitlines() if ln.strip()] for page in pages]
        monkeypatch.setattr(pdf_data, "page_lines",
                            lambda p, first=None: lines[:first])
        # The prose around the inhaled dose table is read from positions in
        # the file itself; these stand-in files have none.
        monkeypatch.setattr(pdf_data, "_inhaled_dose_text", lambda p: ({}, []))
        pdf_data._read.cache_clear()
        return str(path)
    return make


def test_the_animal_and_fastq_metadata_is_a_sample_sheet(pdf):
    got = pdf_data.read(pdf(SHEET))
    assert got.kind == pdf_data.SAMPLE_SHEET and got.ok
    assert got.header == {"test_article": "1,4-Dichlorobenzene", "study_number": "108020004",
                          "cas": "106-46-7", "dtxsid": "DTXSID1020431",
                          "strain": "Rat HSD:Sprague Dawley SD", "species": "rat"}
    rows = got.data["rows"]
    assert len(rows) == 6 and got.data["sexes"] == ["Female"]
    assert got.data["dose_unit"] == "ppm" and got.data["dose_groups"] == [0.0, 1.0, 800.0]
    assert rows[0] == {"animal": "1", "selection": "Core Animals", "group": "Vehicle Control",
                       "dose": 0.0, "survived": True, "tissue": "Heart",
                       "fastq": "4DR1F1HE_S118_R1_001.fastq.gz"}
    # An animal nothing was sequenced of, and a tissue that gave no file.
    assert (rows[2]["tissue"], rows[2]["fastq"]) == (None, None)
    assert (rows[3]["tissue"], rows[3]["fastq"]) == ("Kidney", None)
    assert rows[5]["survived"] is False


def test_the_sample_sheet_reader_takes_it_and_samples_resolve(pdf):
    samples = read_sample_sheet(pdf(SHEET))
    assert len(samples) == 3
    # A project names its samples as the FASTQ files, without the ending.
    assert resolve_sample("4DR2F5LI_S12_R1_001", samples, {"105"}) == {
        "animal_id": "105", "tissue": "Liver"}


def test_a_row_that_cannot_be_read_gives_nothing_of_the_file(pdf):
    path = pdf(SHEET.replace("1 Core Animals Vehicle Control 0 Yes Liver",
                             "1 Core Animals Vehicle Control 0 Maybe Liver"))
    got = pdf_data.read(path)
    assert not got.ok and "could not be read" in got.problems[0]
    assert read_sample_sheet(path) == {}


def test_an_animal_in_two_groups_is_a_problem(pdf):
    got = pdf_data.read(pdf(SHEET.replace("1 Core Animals Vehicle Control 0 Yes Liver",
                                          "1 Core Animals 1,4-Dichlorobenzene 10 Yes Liver")))
    assert got.problems == ["animal 1 is in two groups"]


def test_the_theoretical_inhaled_dose(pdf):
    got = pdf_data.read(pdf(DOSE))
    assert got.kind == pdf_data.INHALED_DOSE and got.ok
    assert got.header == {"test_article": "1,4-Dichlorobenzene"}
    assert got.data["unit"] == "mg/kg/day" and got.data["group_unit"] == "ppm"
    assert got.data["by_species"] == {
        "rat": {0.0: 0.0, 1.0: 1.64, 10.0: 16.36, 800.0: 1305.97},
        "mouse": {0.0: 0.0, 1.0: 2.46, 10.0: 24.58, 800.0: None}}
    assert got.data["text"][0] == "Theoretical Inhaled Dose"


def test_an_inhaled_dose_row_short_of_a_value_is_a_problem(pdf):
    got = pdf_data.read(pdf(DOSE.replace("Rat 0 1.64 16.36 1,305.97", "Rat 0 1.64 16.36")))
    assert not got.ok and "3 values for 4 exposure groups" in got.problems[0]


def test_the_concentration_summary(pdf):
    got = pdf_data.read(pdf(CONC_1, CONC_LEGEND))
    assert got.kind == pdf_data.TISSUE_CONCENTRATION and got.ok
    assert got.header["species"] == "rat" and got.header["dtxsid"] == "DTXSID1020431"
    [table] = got.data["tables"]
    assert (table["sex"], table["study_day"], table["dose_groups"]) == ("Female", 4, [0.0, 1.0, 10.0])
    measured, per_dose, per_ppm = table["rows"]
    assert [r["basis"] for r in table["rows"]] == ["measured", "per_dose", "per_concentration"]
    assert measured["matrix"] == "Blood" and measured["unit"] == "ng/mL"
    assert measured["cells"][0] == {"code": "BD"}
    assert measured["cells"][2] == {"mean": 1400.0, "sem": 70.2, "n": 3, "sig": "**",
                                    "text": "1400 ± 70.2"}
    assert per_dose["cells"][1]["text"] == "92.8 ± 6.70"      # as printed
    assert got.data["inhaled_dose"] == {1.0: 1.64, 10.0: 16.36}
    assert got.data["group_unit"] == "ppm" and got.data["matrices"] == ["Blood"]
    assert any(n.startswith("BD - ") for n in got.data["notes"])
    assert pdf_data.arithmetic(got.data) == []


def test_a_normalized_value_that_is_not_the_quotient_is_named(pdf):
    got = pdf_data.read(pdf(CONC_1.replace("140 ± 7.02[3]", "410 ± 7.02[3]"), CONC_LEGEND))
    [wrong] = pdf_data.arithmetic(got.data)
    assert "group 10: prints 410 where 1400 ÷ 10 is 140" in wrong


def test_a_concentration_row_with_a_cell_unread_gives_nothing(pdf):
    got = pdf_data.read(pdf(CONC_1.replace("152 ± 11.0[3]* 1400", "152 ± 11.0[3]* about 1400"),
                            CONC_LEGEND))
    assert not got.ok and "could not be read" in got.problems[0]
    got = pdf_data.read(pdf(CONC_1.replace(" 1400 ± 70.2[3]**", ""), CONC_LEGEND))
    assert not got.ok and "2 values for 3 groups" in got.problems[0]


def test_any_other_pdf_is_a_document_and_is_not_read(pdf):
    got = pdf_data.read(pdf("PA06: Organ Weights Summary\nStudy Number: 108020004\n"
                            "Species/Strain: Rat/Harlan Sprague Dawley\nHeart 0.86 ± 0.03 (10)"))
    assert got.kind == pdf_data.DOCUMENT and not got.ok and got.problems == []
    assert got.header["study_number"] == "108020004" and got.data == {}


def test_a_file_that_is_no_pdf_is_a_document_with_a_problem(tmp_path):
    path = tmp_path / "not.pdf"
    path.write_text("plain text")
    pdf_data._read.cache_clear()
    got = pdf_data.read(str(path))
    assert got.kind == pdf_data.DOCUMENT and "cannot be opened" in got.problems[0]


# --- the published packages, where they are on this machine ------------------

PACKAGES = Path(__file__).resolve().parents[3] / "assets" / "cebs"
REAL = sorted(glob.glob(str(PACKAGES / "NIEHS-1[23]" / "*.pdf")))


@pytest.mark.skipif(not REAL, reason="the published packages are not on this machine")
def test_the_2026_packages_are_read_whole():
    pdf_data._read.cache_clear()
    kinds: dict[str, int] = {}
    for path in REAL:
        got = pdf_data.read(path)
        kinds[got.kind] = kinds.get(got.kind, 0) + 1
        assert got.problems == [], path
        if got.kind == pdf_data.TISSUE_CONCENTRATION:
            assert pdf_data.arithmetic(got.data) == [], path
            assert len(got.data["tables"]) == 2 and got.data["inhaled_dose"]
        if got.kind == pdf_data.SAMPLE_SHEET:
            assert len(read_sample_sheet(path)) >= 175
            # Every line of the document that names a set of animals is a row.
            lines = [ln for page in pdf_data.page_lines(path) for ln in page]
            assert sum(" Animals " in ln for ln in lines) == len(got.data["rows"])
        if got.kind == pdf_data.INHALED_DOSE:
            _the_inhaled_dose_document_is_read_as_it_is_laid_out(got.data)
    assert (kinds[pdf_data.SAMPLE_SHEET], kinds[pdf_data.TISSUE_CONCENTRATION],
            kinds[pdf_data.INHALED_DOSE]) == (4, 4, 2)


def _the_inhaled_dose_document_is_read_as_it_is_laid_out(data):
    """Paragraphs, the bulleted list, the indented formula and its terms; the
    superscripts set apart (a reference number, an exponent); the notes under
    the table; the references."""
    kinds = [b["kind"] for b in data["blocks"]]
    assert kinds == ["paragraph", "bullet", "bullet", "bullet", "paragraph",
                     "indented", "paragraph", "indented", "indented"]
    text = [b["text"] for b in data["blocks"]]
    assert text[0].startswith("To provide information relevant for route-to-route")
    assert text[0].endswith("theoretical inhaled doses shown in Table 1.")
    assert "Inhalation Dosimetry[[ref:1]] as well as" in text[1]
    assert text[1].endswith("Risk Assessment.[[ref:2]]")
    assert text[4] == "The inhaled dose over a 6-hour exposure period was calculated as:"
    assert text[5] == ("Dose (mg/kg/day) = C [(mg/m³)/1,000)] × Mv (L/min) × 360 min/day "
                       "exposure ÷ BW (kg)")
    assert text[6] == "where"
    assert text[7] == "C (mg/m³) = 0.0409 × C (ppm) × molecular weight of test article"
    assert text[8].endswith("for mice, respectively.[[ref:1]][[ref:2]]")
    assert len(data["notes"]) == 2 and data["notes"][1] == "NA = not applicable."
    assert data["notes"][0].startswith("Within each exposure group and species")
    assert sorted(data["references"]) == ["1", "2"]
    assert data["references"]["1"].startswith("U.S. Environmental Protection Agency (USEPA). Methods")
    assert data["references"]["1"].endswith("application-inhalation-dosimetry")
    assert "EPA/600/6-87/008" in data["references"]["2"]
    assert data["printed"]["rat"][0.0] == "0" and "NA" not in data["printed"]["mouse"].values()


def test_an_animal_whose_number_carries_a_letter_is_read(pdf):
    """NIEHS-12's mouse study has a replacement animal, "506R": its five rows
    were left out unread, and its samples went untraced."""
    got = pdf_data.read(pdf(SHEET.replace(
        "606 Biosample Animals 1,4-Dichlorobenzene 800 No None NA",
        "506R Core Animals 1,4-Dichlorobenzene 800 Yes Heart 4DR6F506RHE_S12_R1_001.fastq.gz")))
    assert got.ok and got.data["rows"][-1]["animal"] == "506R"
    assert got.data["rows"][-1]["fastq"] == "4DR6F506RHE_S12_R1_001.fastq.gz"


def test_a_line_naming_a_set_of_animals_that_is_not_read_is_a_problem(pdf):
    got = pdf_data.read(pdf(SHEET.replace("606 Biosample Animals", "A/606 Biosample Animals")))
    assert not got.ok and "could not be read" in got.problems[0]
