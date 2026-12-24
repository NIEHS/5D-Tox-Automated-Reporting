# 7. Working on the code

Running it, testing it, finding things, and the house rules.
[Back to the guide](README.md).

## One checkout, one branch

Everything is on `main`, in `/workspace/rlm-bmdx`: the core, the interface and
its backend. The app on port 9000 runs from there.

Until 2026-12-11 the interface was built on a branch of its own
(`ui-redesign`, in a second folder, `/workspace/rlm-bmdx-ui`), kept apart from
an earlier interface it was not to be modeled on. That branch was merged into
`main` and the earlier interface retired; the second folder was removed three
days later.

Nothing is pushed from the sandbox; pushing is done from the host.

## Running it

| To | Command | Notes |
|---|---|---|
| start the application | `./run-server.sh` | port 9000. It sets up Java, the model gateway and the certificate bundle before starting `web_routes.background_server` |
| run anything with that environment | `./run-server.sh --run <command>` | for a script that needs Java or the gateway |
| drive a whole study from the command line | `python -m tooling.generate_report <id> --files … --surfaces docx,html,bits` | manual: `docs/headless-report-generation.md` |
| rebuild the twelve published studies | `python -m tooling.build_published_reports` | |
| run a crawl | `python -m tooling.run_crawl <query> --as <name>` | chapter 6 |
| give another person their own studies and ports | `tooling/workspace.sh <name>` | |
| open the notebook | JupyterLab on port 9200 | `notebooks/workflow_walkthrough.ipynb` |
| make a report again from its files and compare every table and figure | `python -m tooling.reproducibility run <report> --work <empty folder>` | a few minutes; writes `reproducibility.md`. One step per cell: `notebooks/reproducibility.ipynb` (below) |

Python is always `.venv/bin/python` (there is no bare `python`). Packages are
managed with `uv`. The server picks up a code change only when restarted.

A scratch store keeps experiments away from the real studies:

```
SESSIONS_DIR=/tmp/try/s OUTPUT_DIR=/tmp/try/o ./run-server.sh --port 9455 --host 127.0.0.1
```

## The tests

Two suites:

| Suite | Where | Command | Takes |
|---|---|---|---|
| Python: the core and the interface's backend | `/workspace/rlm-bmdx` | `.claude/skills/bmdx-tests/run-tests.sh full` | about 10 minutes |
| front end | `/workspace/rlm-bmdx/ui` | `npm run lint`, `npx tsc -b`, `npm run test -- --run`, `npm run build` | a few minutes |

One file: `.venv/bin/python -m pytest tests/unit/test_people.py`. One test: add
`-k "part of its name"`.

How the tests are laid out:

- `tests/unit/`: one module at a time, on small made-up inputs. Most tests are
  here. A test's name is a sentence about what must hold
  (`test_a_refusal_prints_the_message_and_the_plain_words`).
- `tests/integration/`: several modules together, through the HTTP routes or
  through Process.
- `tests/fixtures/`: the data tests run on. `reference/` holds parts of published
  packages with their published tables, so a test can say "this must match the
  book". `regression/` and `golden/` hold kept outputs, so a test can say "this
  must not change by accident".
- `tests/conftest.py`: what every test gets without asking. Each test has its own
  empty store. Java, the network and the language models are replaced by
  stand-ins, so the suite runs offline and touches no real study.

Kinds of test worth recognizing:

| Kind | Example | What it protects |
|---|---|---|
| a rule | `test_refusals.py`: no refusal says "you" | a house rule, mechanically |
| a layering | `test_safeguards_layering.py` | which package may import which |
| a golden copy | `test_process_integrated_golden.py` | Process's whole output, byte for byte. If a change is intended, the copy is regenerated on purpose and the difference read |
| a reference | tests on `fixtures/reference/` | agreement with a published report |
| a characterization | `test_workflow_phase_characterization.py` | behavior recorded as it is, so a rewrite can be shown to preserve it |

When a test fails, read its name first, then its last few lines. The name says
what was promised.

## Following a number back

The most useful skill in this code. For a value printed in a results table:

1. **Which table.** The table's section is a file in the study's folder,
   `bm2_<platform>.json`. Its rows are there as plain values.
2. **Which builder.** `tables/<platform>_table.py` made the rows.
3. **Which endpoints.** `tables.row_sources` names the dataset endpoints a row
   was built from.
4. **Which dataset entry.** Those endpoints are in `integrated.json`.
5. **Which file.** `integration_basis.json` and `_fingerprints.json` say which
   study file each platform came from, and the file's `.sidecar.json` holds the
   per-animal values.
6. **Which test.** The mark beside the value came from `bmdx_pipe.ntp_stats`,
   under the method in `method_profile.json`.

The interface's Combined data page does this walk on screen (`ui_api.dataset`).
`session.duckdb` in the study's folder holds the same data as tables, for
questions in SQL.

For a sentence: search the repository for a few of its fixed words. A sentence
code wrote will be found in `narrative/` or in a definition's `phrasing`. A
sentence a model wrote will be found in the study's `narrative_runs/`, with the
prompt that produced it.

## Is it reproducible?

`tooling/reproducibility.py` answers one question of a report: made again from
the same files and the same stated choices, does it print the same tables and
figures?

1. The report and its studies are copied into a work folder; the real store is
   not touched again.
2. An empty store is given only what a person brought or stated: the files
   brought in (not the tables converted from them), the study facts, the method,
   the definition. And the text a model wrote, because a model does not write
   the same words twice.
3. Every step is run again there, by the core steps: check, confirm, combine,
   the animal report, Process.
4. Both reports are rendered and every table (caption, cells, footnotes) and
   figure (caption, image) is read off the page (`rendering.printed_items`) and
   compared. The combined datasets are compared value by value, and the
   statistics check is run on the tables made again.
5. `reproducibility.md` says what it was made from (each file's SHA-256 digest,
   the method, the code's commit, the library versions) and, item by item,
   whether it came out the same.

`notebooks/reproducibility.ipynb` runs the same steps one cell at a time and
shows every table and figure. It shows that the tables and figures follow from
the files, the stated facts and the method alone. It does not show that a
number is right: that is the statistics check, the comparison with the
laboratory's summaries, and the conformance tests.

## Shared code: use it

A review in December 2026 found a few things written out many times. Each now
has one home:

| For | Use |
|---|---|
| reading or writing one of a study's JSON records | `common.session_files` |
| a study's folder | `common.session_files.session_folder` |
| the file check's fingerprints | `pipeline.file_kinds` |
| the marks of a citation in text | `narrative.sources` |
| the time now | `common.clock` |
| saying no | a code in `safeguards.refusals`, raised as `StudyRefusal` |

## The house rules

These are the maintainer's standing decisions. Each has caught a real mistake.

**About the design**

- One dataset: report content reads `integrated.json` and the files beside it.
- Structure comes from the document tree; numbers are positions.
- State is derived; nothing stores a status.
- No fact about a report in the code: from the data, or from a definition.
- No default for a study parameter: recorded, stated, or refused.
- A difference between reports is a definition, not a renderer change.
- A mismatch with a published report is an error, stated at its real size.

**About the code**

- A file stays under about 1,200 lines; split it when it grows past that.
- A route is thin; the work is in the core.
- Core packages never import `safeguards`; `common` imports no other package.
- A new route gets an entry in `web_routes/api_guide.yaml`.

**About words**

- Text a person on the study team reads never says "you"; it is in American
  spelling; the interface is never called a "wizard".

**About data**

- Unpublished study data go only to the NIEHS gateway, never to a public model.
- `output/session_exports/` is never committed.
- The real store is not used for experiments.

## Where decisions are written down

| | What it holds |
|---|---|
| `CONTEXT.md` | the purpose, the glossary (use its words), the invariants, a line for each decision |
| `docs/adr/` | one decision per file, 0001 to 0047: what was decided, why, what was given up |
| `docs/ui-redesign/` | the interface's design record: `HANDOFF.md` (why), `MODULES.md` (the pages), `BOARD.md` (state) |
| `docs/headless-report-generation.md` | the command-line manual |
| `docs/writing-rules-inventory.md` | what decides the report's wording, rule by rule |
| `CLAUDE.md` | instructions for the agents working on the code |

## The tooling folder

`tooling/` holds scripts run by hand. Most are single-purpose and many are
records of one investigation. The ones in regular use:

| Script | For |
|---|---|
| `generate_report.py` | the command-line driver of the whole workflow |
| `build_published_reports.py` | every published study, built again |
| `report_compare.py`, `report_qc.py` | a generated report against the published one |
| `run_crawl.py` | a crawl |
| `reproducibility.py` | a report made again from its files, every table and figure compared |
| `workspace.sh`, `port_alias.py`, `test_instance.sh` | workspaces, ports, the test instance |
| `bookshelf_harvest.py`, `bookshelf_breakdown.py`, `cebs_to_pool.py` | fetching published books and packages, and turning a package into a study's files |
| `ntp_stats_conformance.py`, `bmds27_conformance.py` | checking the statistics and the BMDS engine against published values |
| `tggates/normalize_all.sh`, `tggates/normalize_cel.R`, `tggates/organize.py` | the Open TG-GATEs archive (`/data/open-tggates-archive`) made ready for benchmark dose analysis: its arrays normalized in R, and one BMDExpress input file per test, time point and kind of data, into `assets/open-tggates/` |
| `tggates/pathology_catreg.py`, `tggates/pathology_catreg.sh`, `tggates/catreg_run.R` | the Open TG-GATEs histopathology fitted with EPA's CatReg 3.1.0.7 (categorical regression: severity against dose and time), run from its R scripts without the Windows program; results in `assets/open-tggates/index/catreg_*.csv` |
| `tggates/webapp/` (`server.py`, `catreg_app.py`, `explore_app.py`, `build_explore_store.py`) | pages for looking at the Open TG-GATEs work, on a server of their own (`.venv/bin/python -m uvicorn tooling.tggates.webapp.server:app --host 0.0.0.0 --port 9100`): `/catreg/` shows the CatReg fits (at a glance, all findings, one fit in depth), `/explore/` the data itself (compounds, endpoints, findings, genes); `build_explore_store.py` makes the store the second reads, in `assets/open-tggates/explorer/` |
| `tggates/pathology_loel.py` | a lowest effect level for each Open TG-GATEs histopathology finding from incidence alone (each dosed group against the control of its time point, Fisher's exact test, one-sided, p < 0.05), for the findings CatReg could not give a curve; `assets/open-tggates/index/pathology_{pairwise,loel}.csv` |
| `tggates/clinpath_bmd.py`, `tggates/clinpath_bmd.sh` | the Open TG-GATEs clinical chemistry, hematology and organ weights through BMDExpress (Williams trend test then ToxicR model averaging at one standard deviation, the settings the study director gave on 2026-12-18); one run per test, time point and kind of data, into `assets/open-tggates/clinpath/` with `index/clinpath_*.csv`. Needs the BMDExpress jar and `libDRBMD.so` (`BMDX_JAR`, `BMDX_DEPS`, `BMDX_NATIVE`) |
| `tggates/clinpath_loel.py` | a lowest effect level for each Open TG-GATEs clinical pathology and organ weight endpoint by this project's own NTP pairwise procedure (`bmdx_pipe.ntp_stats`: Jonckheere, then Shirley/Dunn or Williams/Dunnett by the kind of data), for the endpoints the benchmark dose does not reach; `assets/open-tggates/index/clinpath_{pairwise,loel}.csv` |
| `tggates/clinpath_effect_levels.py` | one lowest effect level per responding endpoint, and it is BMDExpress's own (its LOTEL: the first dose level whose Dunnett's p is below 0.05; the engine's fold gate for it, `foldChangeLotel`, defaults to a doubling and is set to 0 for this data, see `clinpath_bmd.lotel`). The NTP pairwise procedure of `clinpath_loel.py` is carried beside it for comparison under `NTP_BIOSTATS_*` columns and decides nothing. An endpoint with no level says why. `index/clinpath_effect_levels.csv` |
| `tggates/clinpath_categories.py`, `tggates/java/CategoryOnBm2.java` | the defined category analysis of those same runs, using the mapping the study director gave (`tggates/categories/clinpath_categories.tsv`, one category per endpoint; the `probes` mode derives `clinpath_probes.tsv` and `clinpath_categories.used.tsv` from it, the file the engine is given, in which the kidney category has three components: left, right and total weight). The projects are NOT modeled again: BMDExpress's command line can only categorize at the end of a fresh run, so `CategoryOnBm2.java` opens a saved `.bm2`, runs `CategoryAnalysisService` on it and writes a new project and a JSON. `collect` writes `index/clinpath_categories.csv` with a `NOTE` where the mapping and the archive disagree. Histopathology is not in it and cannot be: its doses come from CatReg, not BMDExpress |
| `tggates/java/ProjectTables.java`, `tggates/webapp/bmdexpress/` | **BMD Express UI Layout**, a set of pages of its own (`/bmdexpress/`, a card on the landing page): a facsimile of the BMDExpress 3 desktop program, made after captures of the program itself run under a virtual display on one of these projects. `ProjectTables.java` gives a saved project as the tables BMDExpress would show: every analysis with the engine's own column headings and rows, the category analysis run in memory, and every fitted model's curve sampled from the engine. The pages ask it for a run the first time the run is opened and keep the answer in `assets/open-tggates/clinpath_tables/<run>/`: a description, each table's rows in a compressed file read only when the analysis is checked, and for a large project one probe's curves at a time. The gene expression runs that have finished are experiments of the same project (their saved projects are only read; they have no category analysis until a category mapping is given). The charts are the program's chart views by name and order, drawn by the page; what would make or change a project is there and grayed |
| `tggates/expression_bmd_host.sh`, `tggates/export_jdk.sh` | the same gene expression batch run FROM THE HOST, so a sandbox restart does not kill it: pure bash, no Python and no virtual environment, since the host starts it in a second container of its own on the same `/workspace` volume, at the same paths, where a sandbox restart cannot reach it. `export_jdk.sh` puts a copy of the sandbox Java at `tooling/jdk21` (not in git) so the host needs nothing installed; afterwards `expression_bmd.py reparse <rma|gcrma>` reads what the host runs left and writes the per-probe tables |

A script whose name starts with `_` is a one-off kept for the record.
