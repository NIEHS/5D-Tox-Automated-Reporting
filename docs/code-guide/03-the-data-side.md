# 3. The data side

From study files to computed results: the file check, combining, the stated
facts, the method, and Process. [Back to the guide](README.md).

## The three tiers of a study's files

The same experimental data arrive at up to three stages of processing
(`bmdx_pipe.file_integrator`):

```
  .xlsx  the study team's workbooks      →   .txt / .csv  the layout BMDExpress imports   →   .bm2  BMDExpress's analysis
  (one per platform; the ground truth)       (derived from the workbooks)                      (derived from the tables)
```

Much of the data side exists because these three should agree and sometimes do
not. Also among a study's files: a study facts workbook, a report definition
workbook, an excluded-values file, synthetic-null analyses for the eFDR, and
PDFs that hold data deposited no other way.

## The file check

`workflow.steps.validate_step` runs it. The work is in `packages/bmdx-pipe`:

| Module | What it does |
|---|---|
| `bmdx_pipe.file_integrator` | The check itself. Fingerprints each file (platform, kind of data, animals, dose groups) and holds the files against each other: gaps in coverage, contradictions between tiers, duplicates. The largest file on the data side. |
| `bmdx_pipe.study_workbook` | Reads one NTP Individual Animal workbook, once, by column name. |
| `bmdx_pipe.study_structure` | Puts the workbooks together into "the study": its number and title, dose unit, dose groups, and every animal with its sex and dose. Every other file is checked against this (ADR-0032). The workbooks must agree with each other first. |
| `bmdx_pipe.sample_sheet` | Which animal each genomic sample came from. |
| `bmdx_pipe.excluded_values` | The values the package says were left out of the analysis, each with its reason (ADR-0037). |
| `bmdx_pipe.pdf_data` | Reads three kinds of PDF as data: the sample sheet, the inhaled dose table, the concentration summary. A PDF is read whole or not at all (ADR-0041). |
| `bmdx_pipe.study_facts`, `bmdx_pipe.report_definition` | The two workbooks by which a person states, in a file, what no data file records (ADR-0040). |
| `bmdx_pipe.bm2_contents`, `bmdx_pipe.bm2_cache` | What a BMDExpress project holds, analysis by analysis; a cache so a 250 MB project is read once. |
| `bmdx_pipe.animal_report` | The per-animal trace across all files that the data approval looks at. |

Around the check, in `pipeline/`:

| Module | What it does |
|---|---|
| `pipeline.intake` | Before a file joins the study: is its name usable, does its content match its ending, would it replace something. One verdict per file. |
| `pipeline.classifications`, `pipeline.classification_guess` | A person's statement of what a file is, kept and reapplied; a model's reading offered for confirmation. |
| `pipeline.file_kinds` | The one way to read the fingerprints (`fp_get`, `named_files`). |
| `pipeline.pool_state` | What a change to the files makes invalid, and removing it. "Pool" is the code's older word for a study's set of files. |
| `pipeline.pdf_data`, `pipeline.pdf_compare` | Keeps what the PDFs said; later holds the application's own tables against the laboratory's summaries. A difference blocks publishing. |
| `workflow.file_issues` | Every finding of the check in words a toxicologist reads. |

## Combining

`workflow.steps.integrate_step` calls `bmdx_pipe.pool_integrator`, which picks the
file that stands for each platform (respecting a person's choices in step 3) and
hands the merge to BMDExpress's own Java code (`IntegrateProject`). The result is
`integrated.json`: one BMDExpress project, as JSON, holding every platform.

Why Java: a `.bm2` file is Java's own serialization of BMDExpress's objects. Only
BMDExpress's classes can read it faithfully. So Python never parses a `.bm2`; it
starts a small Java program and reads JSON back (`bmdx_pipe.java_bridge`; the
Java sources are in `packages/bmdx-pipe/src/bmdx_pipe/java/`). The memory note
`expertise_java_interop.md` lists the traps.

Three more things happen at combining:

- **A team's own benchmark dose analyses** (a non-genomic BMDExpress project among
  the files) are attached to the study's endpoints as plain records
  (`bmdx_pipe.team_analyses`, `pipeline.bmd_analyses`; ADR-0042).
- **The basis is recorded** (`workflow.integration_basis`): which files, in which
  state, the dataset came from. A later file change makes the dataset read as out
  of date without anyone marking it.
- **The data approval is withdrawn**, and kept under `history/`.

`pipeline.integrated_io` is the only reader and writer of `integrated.json`, and
`pipeline.bmd_project_schema` declares its shape. A file that does not fit the
shape is refused at the door rather than failing somewhere inside a table.

## Stated facts and the method

**Study parameters** (`pipeline.study_parameters`). The report asserts the species
and strain, route and vehicle, duration, dosing days and dose unit. Each is
either *recorded* by the study's data or *stated* by a person in
`study_design.json`. There is no default. If neither gives a parameter, or the
data give two values, Process refuses and names the parameter (ADR-0035).

**The method profile** (`pipeline.method_profile`, the files in `profiles/`). How
the numbers are made is declared, not written into the code: which NTP test each
platform gets, the thresholds, how a benchmark dose is accepted, the internal
dose rules, how gene sets are ranked. A profile is a YAML file named for the era
of published reports it reproduces (`ntp-5day-2018`, `-2021`, `-2025`). The
schema is closed: an unknown or missing key fails loudly. A study pins one
profile by name and content hash (ADR-0027).

## Process

`workflow.steps.process_step` → `pipeline.process_integrated.run_process`. It is
the one long computation, in two parts that can also be run separately:

```
  run_data          the numbers: a pure function of the dataset and the method
     ├─ NTP statistics per endpoint
     ├─ benchmark doses (read from the .bm2; filled and cross-checked by ToxicR)
     ├─ the reviewer's decisions applied
     ├─ the section tables
     ├─ gene and gene set results, charts
     └─ the benchmark dose summary
  prepare_content   the text: draft narratives and the reference list, from the numbers
```

### The statistics

`bmdx_pipe.ntp_stats`, in Python. The NTP procedure as every 5-day report's
Materials and Methods state it:

- organ and body weights: Williams or Dunnett (parametric);
- clinical pathology: Shirley or Dunn (nonparametric);
- Jonckheere's trend test picks between them: the trend-sensitive test (Williams,
  Shirley) when the trend is significant at p ≤ 0.01, else Dunnett or Dunn;
- one asterisk for p ≤ 0.05, two for p ≤ 0.01; the control column's mark is the
  trend test.

`bmdx_pipe.apical_stats` holds the surrounding tests. Which test a platform gets
is read from the method profile, not decided in this file.

### The benchmark doses

Three sources, in this order of authority:

1. **The study's `.bm2`.** Where BMDExpress modeled an endpoint, its value is the
   one printed.
2. **ToxicR, through Java** (`tables.apical_bmds`, the helper `RunApicalBmds`).
   This is the same native engine BMDExpress uses, so its numbers are
   BMDExpress's numbers. Two uses: to *fill* endpoints the `.bm2` did not model,
   and to *cross-check* the ones it did. A cross-check that differs beyond
   tolerance stops Process.
3. **NTP's BMDS 2.7 package** (`pipeline.bmds27`), for the earliest era of
   reports. It is built and switched off, waiting for one Windows library
   (ADR-0030).

Then two filters decide what is printed:

- **Acceptance** (`bmdx_pipe.bmd_acceptance`): R² ≥ 0.6, BMD/BMDL ≤ 10, BMD no
  higher than the top dose; otherwise "NVM". A BMD below a third of the lowest
  dose prints as "<(lowest dose)/3".
- **Review** (`pipeline.bmd_review`): a BMD more than ten times below the lowest
  dose with an effect is flagged. A reviewer decides whether it is an unreliable
  estimate of potency. The decision holds only for that value; a reprocess that
  changes the value asks again (ADR-0033).

`pipeline.bmd_imputed` marks benchmark doses that rest on filled-in values, and
the record of the method that actually ran feeds the Methods text and the table
footnotes (ADR-0036; chapter 4).

### The genomics

The gene and gene set benchmark doses are BMDExpress's own, read from the
dataset: `genomics.bmdexpress_categories` reads its category analyses, and the
Java helper `ExportGenomics` exports the gene-level detail.
`pipeline.processing_helpers` applies the method's cutoffs. `genomics.efdr`
computes the empirical false discovery rate from the synthetic-null analyses
among the files. The figures are in `genomics.genomics_viz`, `genomics.pca_figure` and the
chart modules.

### The caches

Each part of Process saves its result as `_cache_<unit>_<hash>.json`
(`pipeline.cache_plumbing`). The hash is of the inputs that affect that part and
nothing else, so changing how a table is displayed does not refit the models.
This is why a second run takes a minute and not five. When a part's output
changes shape, a version number in that module is raised by hand so old caches
are not read.

## Where the largest files are, and why

| File | Lines | What makes it large |
|---|---|---|
| `bmdx_pipe.file_integrator` | ~3,000 | every kind of file and every cross-check |
| `pipeline/process_integrated.py` | ~2,050 | Process's sequence and its context |
| `pipeline/processing_helpers.py` | ~1,860 | the functions Process calls for each part |
| `bmdx_pipe.pool_integrator` | ~1,500 | choosing files per platform and merging |
| `tables/table_builder_common.py` | ~1,450 | what every results table shares |

These are the places where a change needs the most care, and where the tests are
thickest. `tests/integration/test_process_integrated_golden.py` compares
Process's whole output with a kept copy, byte for byte.
