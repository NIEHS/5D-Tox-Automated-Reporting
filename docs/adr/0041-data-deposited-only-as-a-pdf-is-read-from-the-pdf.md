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
- Not done here: the internal concentration table's dose-normalized rows
  reading the inhaled dose, and the comparison of the computed table with the
  PA48 summary. Both now have their input.
- Not decided: whether the other PDFs (the laboratory's statistical tables,
  the "-BMD" summaries, the top-ten gene tables) are read as references to
  verify the application's computations against.
- The reader depends on the text layer as these packages print it. A package
  that lays the same data out otherwise is not read whole, and blocks, until
  the reader knows its form.
