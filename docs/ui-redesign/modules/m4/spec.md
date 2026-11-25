# M4 Study facts — what was built (2026-11-25)

**Purpose.** What the report says about the study itself — species, strain,
route, vehicle, duration, dosing days, dosing schedule, dose unit — is recorded
by the study's files or stated by a person; none is assumed (ADR-0035). This
page shows each fact with where it comes from, and is the way a person states
one.

**The maintainer's two decisions (2026-11-25).**

1. *By file, as decided.* A stated fact is data (2026-11-19), so it is not
   typed into the application. It arrives in a file that belongs to the
   study's files, is checked with them, and is changed only by being replaced.
2. *A small workbook the application hands out.* The **study facts workbook**:
   an `.xlsx` with a `Study facts` sheet (Fact, Value, What to enter, Key) and
   an `Allowed values` sheet; each Value cell with a list carries it as a
   drop-down. It is recognized by its sheet, never by its name.

## The path

| step | where | code |
|---|---|---|
| the workbook is handed out, filled with what is known | this page, Download | `ui_api.facts.facts_workbook` → `pipeline.study_facts.template` |
| it is filled in | Excel | — |
| it is brought in | this page or Study files (the same intake) | `bring_in_step` |
| the file check reads it and takes it as the study's statement | this page or Study files | `validate_step` → `pipeline.study_facts.check` + `apply` → `study_design.json` with `source.file` |

Everything downstream reads `study_design.json` as before
(`pipeline.study_parameters`).

## What the page shows

- `GET /api/v2/studies/{id}/facts` (`ui_api/facts.py`): per fact its value,
  its status (recorded by the files, stated in the workbook, read by a
  language model, missing, the files disagree, does not apply) and a sentence
  on its source; the workbook taken in and what it states; whether the files
  changed since the check (`pending`); contradictions; the next step.
- `GET …/facts/workbook`: the workbook as it stands (the study's own once
  there is one, under its own name), else a new one.
- Both only read. The page has no field for a fact.

## Rules the check enforces (each blocks combining)

- `several_study_facts_files` — two workbooks: only one can be the statement.
- `study_facts_unreadable` — a value outside its list, an unknown key, a row
  that cannot be followed. A workbook with any problem states nothing: half a
  statement is not taken.
- Removing the workbook withdraws what it stated.

## Known and open

- A workbook value that contradicts what the study's files record is shown
  (the files' record stands) but does **not block**; it is knowable only after
  the files are combined.
- Before the files are combined, facts the workbooks would record read as
  "missing"; the page says they are known once the files are combined.
- A statement recorded the older way (command line, notebook:
  `record_study_design`) is left as it is for a study with no facts workbook.
- A report over several studies and a published companion state no facts here.
- No record of who stated what (the user system is not built).
