# ADR-0042: A study team's benchmark dose analyses are combined when they are brought in

Date: 2026-12-03. Status: Accepted (the maintainer: "a study is a study. the user
decides which data to use for writing a report, based on which files they bring in").

## Context

A data package may hold the study team's own BMDExpress project of the non-genomic
endpoints (`…_NonGenomic_….bm2`). It holds, per endpoint the team modeled, the
benchmark dose BMDExpress gave, the settings it ran with, and the values it ran on:
the *modeling input*, in which a missing value of an animal is filled with the dose
group's mean so that a curve can be fitted (ADR-0017).

The prototype combined such a project: its benchmark doses were printed, imputed
values were footnoted, and the application's own fit filled what the project did not
model and was compared with what it did (ADR-0036). That path took one file per assay
and sex. The NIEHS-12 and NIEHS-13 projects are one experiment over several assays,
and one file over four studies, so the path could not take them; the NIEHS-12 and
NIEHS-13 studies were computed by the application alone, and on 2026-12-03 such a
project was (wrongly) made "kept for comparison, never combined".

## Decision

1. **The files brought in decide what the report is written from.** An old study is
   processed as a new one. No behavior depends on which published report a study
   reproduces.
2. **A non-genomic project among a study's files is combined.** Its analyses of this
   study (by study number: the study's workbooks, else a person's statement; unsettled
   is an error of the file check) are attached to the study's own endpoints —
   matched by the animals they share and the endpoint's name — as plain records in
   `integrated["_meta"]["team_analyses"]` (`bmdx_pipe.team_analyses`). The project
   file is not merged as a BMDExpress project.
3. **Everything that reads a project's analyses reads these too**: the benchmark dose
   lookup of the tables and the BMD summary (the team's value is printed, source
   `bm2`), the record of the method (ADR-0036: `recorded`), the cross-check against
   the application's fit and its hard stop, the fill of what the team did not model.
4. **Imputation is measured, not assumed.** A value the project holds for an animal
   whose value the study's data leaves missing is counted per dose group into
   `_meta.imputed_cells` (the existing footnote); a value both hold and that differs
   is counted per endpoint. This runs whenever such a project is brought in, whether
   or not the published report mentions imputation.
5. Without such a file the application's own fit on the study's data stands, with a
   missing value left out of the fit.

## Consequences

- The choice of study number is recorded with the file check and is part of the
  dataset's basis: changing it makes the dataset out of date.
- `integrated.bm2` (the convenience export) does not hold the team's analyses.
- Not done: analyses that mix both sexes in one experiment are not attached (kept in
  the record's `unmatched`, with why); the imputation footnote prints on the clinical
  pathology tables only, as before; values that differ are recorded, not yet shown.
