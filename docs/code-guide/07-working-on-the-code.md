# 7. Working on the code

Running it, testing it, finding things, and the house rules.
[Back to the guide](README.md).

## Two checkouts, two branches

| Folder | Branch | What is done there |
|---|---|---|
| `/workspace/rlm-bmdx` | `main` | everything in chapters 1–6: the core |
| `/workspace/rlm-bmdx-ui` | `ui-redesign` | only the new interface: `ui/`, `ui_api/`, the `web_routes/v2_*` routes, their tests, `docs/ui-redesign/` |

A change to the core is made on `main` and then merged into `ui-redesign`. The
interface checkout shares the studies, the outputs and the Python environment
with the main one (they are linked in, not copied). Nothing is pushed from the
sandbox; pushing is done from the host.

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

Python is always `.venv/bin/python` (there is no bare `python`). Packages are
managed with `uv`. The server picks up a code change only when restarted.

A scratch store keeps experiments away from the real studies:

```
SESSIONS_DIR=/tmp/try/s OUTPUT_DIR=/tmp/try/o ./run-server.sh --port 9455 --host 127.0.0.1
```

## The tests

Three suites:

| Suite | Where | Command | Takes |
|---|---|---|---|
| core | `/workspace/rlm-bmdx` | `.claude/skills/bmdx-tests/run-tests.sh full` | about 8 minutes |
| interface backend | `/workspace/rlm-bmdx-ui` | `.venv/bin/python -m pytest -p no:cacheprovider` | about 10 minutes |
| front end | `/workspace/rlm-bmdx-ui/ui` | `npm run lint`, `npx tsc -b`, `npm run test -- --run`, `npm run build` | a few minutes |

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
| `docs/adr/` | one decision per file, 0001 to 0044: what was decided, why, what was given up |
| `docs/ui-redesign/` | the interface: `HANDOFF.md` (why), `MODULES.md` (the pages), `BOARD.md` (state), `WALL.md` |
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
| `workspace.sh`, `port_alias.py`, `test_instance.sh` | workspaces, ports, the test instance |
| `bookshelf_harvest.py`, `bookshelf_breakdown.py`, `cebs_to_pool.py` | fetching published books and packages, and turning a package into a study's files |
| `ntp_stats_conformance.py`, `bmds27_conformance.py` | checking the statistics and the BMDS engine against published values |

A script whose name starts with `_` is a one-off kept for the record.
