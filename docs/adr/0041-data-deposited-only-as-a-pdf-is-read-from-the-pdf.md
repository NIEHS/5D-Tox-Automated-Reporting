# 0041: Data deposited only as a PDF is read from the PDF, by the file check

- **Status:** Accepted (2026-11-30).
- **Deciders:** Dan Svoboda
- **Related:**
  - ADR-0040 (what no data file records arrives as a file), ADR-0032 (the
    study workbooks drive the data), ADR-0035 (stated or refused, never
    assumed);
  - `packages/bmdx-pipe/src/bmdx_pipe/pdf_data.py` (the reader),
    `bmdx_pipe.sample_sheet`, `bmdx_pipe.file_integrator.fingerprint_pdf`;
  - `pipeline/pdf_data.py` (the check and what is kept),
    `workflow.steps.validate_step`, `pipeline/intake.py`;
  - `packages/bmdx-pipe/tests/test_pdf_data.py`, `tests/unit/test_pdf_files.py`.

## Context

The 2026 packages (NIEHS-12, NIEHS-13) hold some sixty PDFs each. Nearly all
are report components made from the data: summary tables, the laboratory's
statistical tables, the PCA figures, the Materials and Methods. Three kinds
state something no workbook or text file of the package states:

- **the animal and FASTQ metadata** — which animal, group and tissue each
  genomic sample came from. Without it the file check could not trace a
  genomic sample to its animal (NIEHS-12's rat study carried the warning
  "198 samples not traced to an animal");
- **the theoretical inhaled dose** — mg/kg/day per exposure group and
  species; the internal concentration table's dose-normalized rows are
  divided by it, and were not printed for want of it;
- **the PA48 summary of blood and tissue concentrations** — group mean ± SEM
  [N] with its normalized rows. The individual-animal values are in the
  laboratory's results workbook, so this restates what the application can
  compute.

The intake refused a PDF.

## Decision

1. **A PDF is a study file.** It is brought in, checked, replaced and removed
   as any other. What it is, is read from what it says, never from its name.
2. **Three kinds are read; every other PDF is a document and is not.** The
   check names the documents as not read.
3. **Read whole or not at all.** A table row that cannot be read is a
   problem, and a file with a problem gives nothing and blocks. Nothing of a
   PDF is taken on a partial reading.
4. **What is read is held against the study** before it is used: the test
   article, the study number and the species the file states; its exposure
   groups; the sample sheet's animals and groups against the workbooks'; a
   concentration summary's normalized rows against its own measured rows; and
   its inhaled dose against the inhaled dose table.
5. **The sample sheet is a sample sheet.** It joins the study structure where
   the workbook sample sheets do, so the existing check traces every genomic
   sample with it.
6. **The inhaled dose and the concentration summary are kept in
   `pdf_data.json`**, written by the check from the files and withdrawn with
   them. The concentration summary is kept to be compared with what the
   application computes; it is not combined into the study's data.

## Consequences

- A package's PDFs can be brought in with the rest; a foreign one (another
  test article, study or species) blocks with one finding.
- **The inhaled dose is used where the definition declares it** (added the
  same day):
  - the 2026 definition's "Theoretical Inhaled Dose" section, gated on the
    inhaled route, is the inhaled dose document: its prose, its table (a
    `data-table` node, a row per species of the report), its two references
    as source records (`rendering/inhaled_dose.py`). The prose is read from
    the document's layout — paragraphs, the bulleted list, the formula, the
    superscripts — and nothing is written by a model;
  - the study-day concentration table has a row per matrix normalized by the
    inhaled dose, above the row normalized by the exposure, and the footnote
    stating the doses (`tables/blood_tissue_concentration_table.py`).
- **The inhaled dose is computed, and the document is what it is checked
  against** (the maintainer, 2026-11-30: "compute the inhaled dose from the
  body weights"). The document prints each dose to two decimals; the books
  divided by more figures. `pipeline.pdf_data.compute_inhaled_dose` computes
  each group's dose the way the document says it was made: from the
  study-day-0 body weights of the core animals and of the internal
  concentration animals, by the document's formula, the two averaged. Every
  number of the formula (0.0409, 1,000, 360 minutes, the coefficients of each
  species) is read from the document's text.
  - **The molecular weight is stated in no file.** It is solved: the value
    under which the computed dose is the document's, to its printed decimals,
    in every group. For both dichlorobenzenes that is 147.01, uniquely. If no
    value fits, the check says the stated doses could not be reproduced
    (worth a look) and the stated doses are used.
  - **Found, not stated:** each set's mean body weight is taken to two
    decimals of a gram. With that, all 22 doses of the two books are the
    documents'; with unrounded means 21 are.
  - The concentration table divides by the computed doses; its footnote and
    the section's table print the document's values.
  With the computed doses, all 156 cells of the new rows in the four
  published tables (NIEHS-12 Tables 18, 19; NIEHS-13 Tables 19, 20) are the
  book's. (With the stated two-decimal doses 141 were.)
- A table reference in prose (`[[xref:id]]`) now takes its number from the
  nodes the report renders, in the HTML and the Word file; the Word file
  printed the token itself before, and the HTML the number of another tree.
- **The computed concentration table is compared with the PA48 summary**
  (`pipeline/pdf_compare.py`, 2026-12-01): every cell's printed mean ±
  standard error, significance mark and number of animals. Process makes the
  comparison and keeps it in `pdf_comparison.json`, with the file it was made
  against. A cell is the same, printed otherwise (the same numbers with other
  figures), or a difference, which is named with its kind. Across NIEHS-12 and
  NIEHS-13, rat and mouse, 468 cells: no difference; 5 cells of NIEHS-12's
  mouse summary print a standard error with one figure fewer.
  **A difference blocks publishing** (decided by the maintainer,
  2026-12-01: "show it on both. a real difference blocks publishing"):
  `WorkflowEngine.publish_readiness` lists it (`comparison:<what>`, for a
  report `comparison:<member session>:<what>`; reason `comparison_differs`)
  and `safeguards.publish` refuses with it. A cell printed otherwise is not
  a difference and blocks nothing. A comparison not made yet (the summary
  came after the last Process, or was replaced since) blocks nothing either:
  nothing is known to differ. A difference is settled only by replacing the
  file that is wrong and running Process again; no person overrides it.
  The new interface shows it in three places: the Process page (each
  difference in a sentence), the summary's row on Study files, and the
  publish checklist.
- Not derived: whether a processed study is out of date because an inhaled
  dose document arrived after Process. The rows appear at the next Process.
- Not decided: whether the other PDFs (the laboratory's statistical tables,
  the "-BMD" summaries, the top-ten gene tables) are read as references to
  verify the application's computations against.
- The reader depends on the text layer as these packages print it. A package
  that lays the same data out otherwise is not read whole, and blocks, until
  the reader knows its form.
