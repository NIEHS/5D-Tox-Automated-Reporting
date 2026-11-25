# 0040: What no data file records arrives as a file

- **Status:** Accepted (2026-11-25).
- **Deciders:** Dan Svoboda
- **Related:**
  - ADR-0035 (study parameters are recorded or stated, never assumed),
    ADR-0037 (excluded values are data), ADR-0032 (the study workbooks drive
    the data);
  - `packages/bmdx-pipe/src/bmdx_pipe/study_facts.py`, `pipeline/study_facts.py`
    (the study facts workbook);
  - `bmdx_pipe.file_integrator.is_synthetic_null`, `pipeline/efdr_files.py`,
    `genomics/efdr.py` (the synthetic-null analyses and the eFDR);
  - `workflow.steps.validate_step`, `process_step`;
  - `tests/unit/test_study_facts.py`, `tests/unit/test_efdr_files.py`.

## Context

Two inputs of a report could be supplied only from the notebook or the
command line, so a study could not be taken from nothing to its report in the
interface:

- **The study facts no data file records** — the route, the vehicle, the
  number of dosing days, the dosing schedule (ADR-0035). They were written
  into `study_design.json` by `record_study_design`.
- **The empirical false discovery rate** (NIEHS-12 and 13, Appendix D.2). Its
  source is one BMDExpress project per species and tissue, a synthetic-null
  analysis, deposited with the book in a zip. `genomics.efdr.record_efdr`
  read the zips and wrote the report's `efdr.json`.

The maintainer had already ruled that a stated study fact is data
(2026-11-19). Data is changed in one way only: by replacing a file.

## Decision

Both arrive as **files among the study's files** (the maintainer, 2026-11-25:
study facts "by file", in "a small workbook the application hands out"; the
eFDR analyses "as study files"). The file check is where each is taken in.

1. **The study facts workbook.** An `.xlsx` with a `Study facts` sheet (Fact,
   Value, What to enter, Key) and the allowed values as drop-downs. The
   application hands it out filled with what is known; a person fills it in
   and brings it back. It is recognized by its sheet, never by its name. The
   file check reads it; a readable one becomes the study's statement
   (`study_design.json`, with the workbook's name as its source); a value
   outside its list, an unknown fact or two workbooks block, and then nothing
   is taken (half a statement is not a statement). Removing the workbook
   withdraws what it stated.
2. **The synthetic-null analyses.** Each project is brought into the study of
   its species. It is recognized by what it holds (every experiment is named
   `Imputed-Data_<n>`), never by its name: read as gene expression, which it
   looks like, it would displace the study's own genomic project in the
   combined dataset. It has its own kind (`efdr_null`), takes no place in the
   coverage matrix or the dataset's basis, and is not checked against the
   animals (it holds none). The species and the tissue are in its name alone,
   so a name without them, an analysis of another species than the study's,
   and two of one tissue block. **Process** computes the eFDR from them, under
   the study's method (`genomics.go_display` decides which gene sets count),
   and keeps it with the files' content hashes: unchanged files are not
   counted again, and files that are gone take their result with them.
3. **A report over several studies reads its studies' eFDR**
   (`genomics.efdr.load_efdr`): each study holds its own species' analyses.

What was recorded the older way stays readable: a `study_design.json` or an
`efdr.json` with no source is left as it is for a study that has no such file.

## Consequences

- A study goes from nothing to its report with nothing done outside the
  interface: every input is a file a person brought in, and what each file
  did is in the file check's findings.
- Measured on NIEHS-12's rat study: the five synthetic-null projects are
  recognized, the study's genomic project keeps its place, a mouse project
  among them blocks, and the eFDR computed from the files equals the one
  recorded before, tissue by tissue (13 s).
- A workbook value that contradicts what the study's own files record is
  shown and does not block; the files' record stands.

## Not decided

- Whether the older ways (`record_study_design`, `record_efdr`) are retired.
- The species of a synthetic-null analysis is read from its file name; a
  study on its own, with no species stated yet, is not checked for it.
