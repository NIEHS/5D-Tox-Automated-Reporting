# A reader's guide to the code

Written 2026-12-11 from the code as it stands on `main` (and, for the interface,
on `ui-redesign`). For an engineer who knows the domain and knows how application
projects run, and who wants to find their way in this code without reading all of
it. Every name in the guide is a real folder, file or function; a name in
`code type` can be searched for.

The guide is for people. Agents have their own instructions (`CLAUDE.md`) and
their own index of the code (`rlm-code`); neither is needed to read this.

## The chapters

| | Chapter | Read it to learn |
|---|---|---|
| 1 | [A study, step by step](01-a-study-step-by-step.md) | what happens between a folder of data files and a report, and which function does each step |
| 2 | [The study on disk](02-the-study-on-disk.md) | what every file in a study's folder is, and which step writes it |
| 3 | [The data side](03-the-data-side.md) | the file check, combining, the statistics and benchmark doses, Process |
| 4 | [The document side](04-the-document-side.md) | how the report's structure is declared, how tables and text are made, how the four outputs are rendered |
| 5 | [State, safeguards and people](05-state-safeguards-people.md) | how the application knows where a study stands, what it refuses and why, who did what |
| 6 | [The knowledge base](06-the-knowledge-base.md) | how the literature is crawled into a database, and how the genomic interpretation reads it |
| 7 | [Working on the code](07-working-on-the-code.md) | running it, testing it, following a number in the report back to the code that made it |
| 8 | [The interface](../ui-redesign/CODE-GUIDE.md) | each page, its backend module, its routes. The chapter is on the `ui-redesign` branch, with the interface |
| 9 | [The formulas](09-the-formulas.md) | every calculation the application does itself, written out as mathematics for the statistician: the NTP tests, what the tables print, which benchmark doses are printed, the reviewer screen, the eFDR. Not BMDExpress's own calculations |
| 10 | [From results to a printed table](10-the-tables.md) | how a table is made from the statistics, when a cell holds a word (ND, NVM, NA, BD…) instead of a number, and where each footnote comes from |

Chapter 1 is the one to read first. The others can be read in any order.

## The picture in one page

The application turns the data files of a 5-day study into a biological potency
report. It has two halves, and the seam between them is one file.

```
   study files                    integrated.json                       the report
 (.xlsx .bm2 .txt .csv .pdf)     (the one dataset)             (Word, LaTeX, HTML, Bookshelf XML)

  ┌───────────────────────┐      ┌──────────────┐      ┌───────────────────────────────────┐
  │ DATA                  │      │              │      │ DOCUMENT                          │
  │ bring in → check →    │ ───▶ │  everything  │ ───▶ │ definition → document tree →      │
  │ classify → combine    │      │  reads this  │      │ tables + text → four renderings   │
  │ → state facts →       │      │              │      │                                   │
  │ approve → Process     │      └──────────────┘      └───────────────────────────────────┘
  └───────────────────────┘
        packages/bmdx-pipe, pipeline/                     document_model/, tables/, narrative/,
                                                          genomics/, rendering/
```

Around the two halves:

- **`workflow/`** is the list of steps and the rules for where a study stands. It
  calls into both halves. It stores no status: where a study stands is worked out
  each time from which files exist in its folder.
- **`safeguards/`** stands between a person and the steps. It refuses an act that
  would go wrong (out of order, over a person's approved text, with a value outside
  the vocabulary) and says why in plain words.
- **Front ends** call the safeguards: the web routes (`web_routes/`), the command
  line (`tooling/generate_report.py`) and the new interface (`ui/` and `ui_api/`,
  on the `ui-redesign` branch). The **notebook** (`notebooks/`) calls the steps
  directly, with no safeguards, to show the workflow bare.
- **`knowledge_base/`** builds the literature database the genomic interpretation
  is grounded in. It is a separate production line with its own inputs.

## The folders

A folder at the top of the repository is a *package*: a group of Python files
(*modules*) with one concern. A module is named `package.module` in the code, so
`pipeline/intake.py` is `pipeline.intake`.

| Folder | Its concern, in a sentence | Chapter |
|---|---|---|
| `packages/bmdx-pipe/` | Reads study files: what each file is, whether the files agree, and combining them into the one dataset. Also the NTP statistics and the Java bridge to BMDExpress. | 3 |
| `pipeline/` | Everything about one study's data after the files are read: intake, what a person says a file is, the study's stated facts, the method profile, Process and its caches. | 3 |
| `tables/` | Builds each results table of the report from the dataset. Runs the benchmark dose modeling for apical endpoints. | 3, 4 |
| `genomics/` | The gene and gene set results: reading BMDExpress's category analyses, the figures, the eFDR. | 3, 4 |
| `document_model/` | The report's structure as data: the document tree, the definitions (eras and alterations), the catalog of component types, phrasing. | 4 |
| `narrative/` | The report's text: which sections code writes and which a language model writes, the prompts, the sources and citations. | 4 |
| `rendering/` | Turns the document tree and its content into Word, LaTeX, HTML and Bookshelf XML. The citation check and the comparison with a published book are here too. | 4 |
| `styling_export/` | Reading styles from a Word template; the connection to the language-model gateway; Overleaf and GitHub addressing. | 4 |
| `workflow/` | The steps, the derived state (phase, readiness, what publishing waits for), the gate every section write passes, people and assignments. | 1, 5 |
| `safeguards/` | The idiot-proofing: every refusal and its words. | 5 |
| `knowledge_base/` | Crawl queries, the crawl, extraction, the database, its readers. | 6 |
| `common/` | Small shared things with no dependencies: where sessions live, the clock, reading and writing a study's records. | 2 |
| `web_routes/` | The HTTP addresses. Each route is thin: read the request, call a guarded step, send the answer. | 5, 8 |
| `ui_api/`, `ui/` | (branch `ui-redesign`) The new interface: its backend, one module per page, and its React front end. | 8 |
| `tooling/` | Scripts run by hand: the command-line driver, building the published reports, comparisons, workspaces. | 7 |
| `notebooks/` | The workflow one step per cell, each explained. | 1 |
| `templates/`, `profiles/`, `vocab/`, `crawl_queries/` | Not code: the declarations the code reads (report definitions, method profiles, vocabularies, crawl queries). | 3, 4, 6 |
| `tests/` | The tests. Their names say what they pin. | 7 |
| `sessions/` | Not code and not in git: the studies themselves, one folder each. | 2 |

Folders not in this table (`wizard-ui/`, `web_wizard/`, `web/`) are the earlier
front ends. They are being replaced and the guide does not describe them.

## Three rules that explain most of the design

1. **One dataset.** Every table, figure and sentence of the report is made from
   `integrated.json` and the small files beside it. Nothing reads the raw study
   files again after they are combined. If the report lacks something, the fix is
   in combining, not in a shortcut around it.
2. **Structure is declared.** The order of sections, the headings and the table
   numbers come from a tree built out of YAML definitions. No renderer contains
   "Table 3 is organ weights".
3. **State is derived.** There is no stored "status" for a study or a section.
   Each time it is asked, the code looks at what exists and works the answer out.
   This is why a status can never be wrong about the files: it *is* the files.

## How to read a module

Open the file and read its first paragraph. Almost every module starts with a
description of what it is for, written in sentences, and many functions do too.
That description is the fastest way to decide whether the file is the one wanted.

Useful habits:

- **Search for a word from the page.** A refusal's words, a heading, a footnote:
  searching the repository for the exact words finds where they are made.
- **Start from the step.** Chapter 1's table names the function of each step.
  Reading down from that function is reading the application in the order it runs.
- **Read the test.** `tests/unit/test_<module>.py` shows the module used on small
  examples, and each test's name is a sentence about what must hold.
- **Run the notebook.** `notebooks/workflow_walkthrough.ipynb` runs each step on a
  real study and prints what it produced.

## Where to look when…

| The question | Where |
|---|---|
| Where does this study stand, and why? | `workflow/phases.py` `derive_phase`; `workflow/engine.py` `WorkflowEngine.state` |
| Why was this refused? | search the words in `safeguards/refusals.py`; the check is in `safeguards/acts.py` or its neighbors |
| What did the file check find in this file? | `bmdx_pipe.file_integrator` (the check); `workflow/file_issues.py` (the findings in plain words) |
| Why is this value in the table? | `tables/<name>_table.py` builds the table; `tables/row_sources.py` names the dataset endpoints a row is built from |
| Which statistical test gave this asterisk? | `bmdx_pipe.ntp_stats`; the choice per platform is in the method profile (`profiles/*.yaml`, `pipeline/method_profile.py`) |
| Where does this benchmark dose come from? | the study's `.bm2` if it holds one, else `tables/apical_bmds.py`; acceptance in `bmdx_pipe/bmd_acceptance.py`; a reviewer's decision in `pipeline/bmd_review.py` |
| Who wrote this paragraph, code or a model? | `workflow/content_origin.py`; chapter 4 has the list |
| Why is this section in the report, in this place? | the definition: `templates/eras/*.yaml` and `templates/studies/<id>/document.yaml`; `document_model/document_definition.py` |
| Why can the report not be published? | `workflow/publish_checks.py` (the list); `workflow/publish_gate.py` (each check) |
| What is this file in the study's folder? | chapter 2 |
| Which words does the glossary use? | `CONTEXT.md` at the top of the repository |
| Why was it decided this way? | `docs/adr/`, one decision per file; `CONTEXT.md` lists them with a line each |
