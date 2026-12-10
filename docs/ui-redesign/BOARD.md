# The board

The state of every module of the new interface (see `TEAM.md`). Kept by the
orchestrator.

## Where it stands (2026-12-10)

Every workflow step has a page: a study goes from nothing to its Word file in the
new interface ("alpha release", reached 2026-11-25 and filled in since). The table
under **Modules** at the end of this file is the state of each page. The sections
between here and there are the record of how it got there, in order, and are of
their day: where one says "not started" or "next" about something the table calls
built, the table is right.

2026-12-09/10, a code review and cleanup of everything written since the last one
(nothing a person sees changed except as listed): shared helpers in place of copies
(`ui_api/sessions.py`, `ui_api/long_acts.py` for every long act, `kit/format.ts`,
`kit/useAct.ts`, `src/test/wording.ts`), `ui_api/studies.py` and nine long pages split,
and five decisions by the maintainer: a damaged record falls back to the version
before its last save and the study's header says so; one locale, American; one
long-act runner; one rule for "is this report a draft" (`ui_api/report_readiness.py`);
each format's names in its era file. The refusals of M1 were reworded so that none
addresses its reader; `modules/m1/spec.md`, the contract fixtures and
`WORKFLOW-AND-SAFEGUARDS` were brought in line.

Not built, and known: C3 to C8 as specified (parts exist under other names: reads
have no side effects, long acts are guarded and told as they go, readiness is
derived); a draft mark inside the files themselves; text editing in the application
(ADR-0018 stands); any check of who a person is.

## Gate 0: the module map and the contracts

In progress (2026-10-14). Stage 1: three workflow analysts, in parallel:

| Step group | Analysis | On it |
|---|---|---|
| Data preparation (steps 1–8) | `modules/gate0-data/analysis.md` | done 2026-10-14 (two key findings re-checked by the orchestrator) |
| Process (step 9) | `modules/gate0-process/analysis.md` | done 2026-10-14 (pin-before-refusal re-checked by the orchestrator) |
| Document (steps 10–13) | `modules/gate0-document/analysis.md` | done 2026-10-14 (two key findings re-checked by the orchestrator) |

Stage 2: `MODULES.md` drafted 2026-10-14 (modules, shared kit, shared contracts,
skeleton, core track, 18 merged questions). **Signed 2026-10-14** (decisions in `MODULES.md` §8; still open: §9).

## Data-integrity findings (outside any one module)

- **FIXED 2026-10-17 (bmdx-pipe a32498d, on its `master`, not pushed):** a study table
  with empty cells was silently left out of the combined dataset. The workbook
  converter wrote a missing value as an empty cell; BMDExpress's parser refuses an
  empty cell and the Java helper then skipped the whole table with a warning. Now
  the converter writes NaN (as the CSV converter already did), and the Java helper
  stops with an error on any table it can't read. NIEHS-10's six workbooks alone now
  give all 12 experiments (before: 7). No session in the store holds a workbook in
  `files/`, so no existing dataset was affected.
- **FIXED 2026-10-17 (rlm-bmdx 0dec6e3, merged e8b9816):** integration could fail
  after writing, leaving "integrated, current" over a dataset no read accepts. The
  merged dataset is now checked against the schema before anything is recorded, and
  a failure puts the old dataset back. Reproduced and verified on a scratch NIEHS-10.
- **Open:** the `.bm2` read cache (LMDB, 1 GB map) cannot hold a 251 MB project
  (`MDB_MAP_FULL` on an empty cache), so that project is re-read at every check.

## Core track: the safeguards (2026-10-23)

- **C1, C2 and R6 now live in the content branch's `safeguards/` layer** (ADR-0031),
  merged here with content winning everywhere (`git diff
  package-layout-workflow-engine ui-redesign` outside the interface's paths shows
  only the additions below). The core steps no longer guard themselves. The
  interface acts through `safeguards.guarded`; the v2 section routes do.
- **The interface's backend is `ui_api/`** (moved from `workflow/`: `read_model`,
  `studies`, `study_steps`, `vocabularies`). It is a front end: it may import
  `safeguards`, and nothing below it imports it (`tests/unit/test_ui_api_layering.py`).
- **Refusals:** `ui_api.refusals` registers the M1 codes into the shared catalog and
  translates `fix` (a workflow place) into the module (`PLACE_MODULE`). The §4.2
  envelope and the TypeScript are unchanged.
- **Kind-2 additions to core files, still open for the maintainer's ruling:**
  - `document_definition`: `ERA_TITLES` (now with `eras/niehs-proposed`, words not
    signed), `ALTERATION_WORDS`, `era_title`, `definition_outline`;
  - `chem_resolver`: the lookup additions;
  - `pool_globals`: `_csv_uploads`, `forget_session`;
  - `background_server`: the v2, studies and app routers.
- **Lost in the merge (content wins):**
  - (Fixed 2026-10-24, content b2916e4.) The old full reset briefly refused only
    R6. Deleting a session now has one rule for every route,
    `safeguards.acts.require_deletable`: never a companion, never a member of a
    report; a report session may go. `ui_api.studies.delete_verdict` uses it and
    adds the run in flight. `reset_session_step` is gone (nothing called it).
  - The bookshelf and prompt-workshop relation predicates are the content's
    again; `ui_api.studies` keeps its own strict readers.

## Picked up again (2026-11-18)

No interface work since 2026-10-24. The content branch moved on meanwhile; `main`
(through `9b28fa3`) was merged here on 2026-11-18 with no conflict and no change
to `ui/` or `ui_api/` (tag `pre-merge-main-2026-11-18` is the state before). The
app runs from this worktree on 9000; 9100 opens the interface and 9300 the
Bookshelf (`tooling/port_alias.py`); the notebook is on 9200. The port list in
`TEAM.md` is out of date on this point.

What the content branch added that the plan below does not yet cover:

- **Two workflow places have no module** (`safeguards.refusals.PLACES` gained
  `bmd_review` and `knowledge_base`; `ui_api.refusals.PLACE_MODULE` has neither).
  `tests/unit/test_ui_api_layering.py::test_every_place_has_a_module` fails on it.
  - BMD review: a reviewer rejects a flagged apical BMD (UREP); the publish gate
    waits on a pending flag (ADR-0033).
  - Knowledge base: which named knowledge base a study's interpretation reads
    (ADR-0034).
  - **Open for the maintainer:** a module each, or folded into D1 and M5.
  - **2026-12-04, the crawl queries have pages** (branch `ui-kb-build`, at the
    maintainer's request): `/crawl-queries` and `/crawl-queries/<name>`, outside
    any study (`ui_api/crawl.py`, `web_routes/v2_crawl_routes.py`,
    `ui/src/modules/kb/`). A query's text is edited by hand or from the query
    agent's proposal, checked and saved; a crawl of the saved text is started
    into a named knowledge base and watched; a finished knowledge base is made
    the default. Which knowledge base ONE study's report reads is still not
    in the interface: the question above stays open for that part.
- **Study parameters are recorded or stated, never assumed** (ADR-0035). Process
  is refused (`study_parameters_incomplete`, fix: the facts place, so M4) until
  species, strain, route, vehicle, duration, dosing days, dosing schedule and dose
  unit are each recorded by the data or stated. The engine derives them
  (`GET /api/workflow/{id}/study-parameters`); stating merges, and null withdraws
  (`workflow.steps.record_study_design`). Since 2026-11-25 M4 has its page: a fact
  is stated in the study facts workbook, brought in as a file (`modules/m4/spec.md`). BPAF and Triclosan are
  stopped on dosing days and schedule.
- **The read model does not know about them.** `stands.next` for BPAF reads
  "Review the report's sections" while its report is refused and two facts are
  missing.
- **A report states the computation that ran** (ADR-0036); a study processed
  before it is refused until processed again. The Bookshelf shows the reason.
- `tests/unit/test_read_model.py::test_a_broken_snapshot_is_reported_and_the_sections_still_list`
  fails: the engine's knowledge-base check raises on a broken definition pin
  before the read model can report it.
- The C3, C4 and M2 specs were written on 2026-10-15/16 against the code of that
  day. ADR-0031, 0032 and 0035 have since done part of C3 (design saves merge and
  are checked against the vocabulary). **Each needs a re-check against today's
  code before it is signed.**

## Pinned 2026-11-19 (tags `pin-2026-11-19-demo-pages` on `main`, `pin-2026-11-19-demo-pages-ui` on this branch)

The maintainer put a pin in the demo path to prepare the planning of a **user
system** (who works on what, who approves what, only a person's own
responsibilities editable, everything visible). Preparation, nothing decided or
built: `docs/plans/user-system-prep.md`.

Where the demo path stands at the pin:
- all five pages (S1 to S5) are merged and run in the real app on 9000; the
  whole live path was run through them on both studies of NIEHS-12, and the live
  copy was put back to its start state;
- the front end passes typecheck, lint, 354 tests and the build; the backend
  suite has the two failures listed below and no other;
- **to do when the path is taken up again:** the adversarial pass over the whole
  path; the timed rehearsals; the open points of `modules/demo/spec.md` §9
  (items 9 to 12); then, if time is left, Scott's extras.

## The demo path (2026-11-18): the two weeks to about 2026-12-02

The maintainer's goal: a **demo of this interface** to the study team on NIEHS-12
(1,2-dichlorobenzene), data brought in and checked beforehand. Decided by the
maintainer on 2026-11-18:

- one **demo path spec** stands in for the per-module specs and sign-offs:
  `modules/demo/spec.md` (the maintainer said "proceed" on 2026-11-18; built, see below);
- two setups to switch between, a finished report and a live copy; the live copy
  is **in the same store under another id**, and the pair is set apart in the
  Studies list as **"Demo"**;
- the review page follows the maintainer's idea (the Bookshelf view with controls
  beside it, and a "make the Word document" button): **yes, but not started yet**;
- source files and code paths are shown on the API page (`/docs`, by workflow
  step and in plain words since main `54de38d`; this branch adds
  `web_routes/api_guide_v2.yaml`, `1be3f31`) and in the notebook.

**Built and merged on 2026-11-18** (the maintainer said "proceed"):

| Part | State |
|---|---|
| The live copy (`tooling/demo_copy.py`, on `main`) | in the real store: `DTXSID6020430_live`, `_live_rat`, `_live_mouse`, at its start state |
| The Demo block, the switch link, the reset | merged (`1ab7cd7`, `3f9963a`) |
| S1 Combined data, S2 Process (`ui/src/modules/m3`, `p1`; `ui_api/dataset.py`, `process_run.py`, `long_acts.py`) | merged (`ef672ca`); one live run through the real app: Combine 34 s, Process 189 s |
| S3 Written sections, S4 Citations (`ui/src/modules/d2`; `ui_api/writing*.py`) | merged; the Background written live once on the real live copy (48 s) |
| S5 Review with the Bookshelf and Word (`ui/src/modules/d1`; `ui_api/review.py`) | merged 2026-11-19 (approve and reopen only); the whole live path run through the real app, both studies, then approve, reopen, Word (54 s) and PDF |
| "Show only this block" on the Demo block; the stage reads "Animals accounted for"; the Bookshelf page, Word and PDF kept until the report changes (`main` `977a9f7`) | merged 2026-11-19 |
| The adversarial pass over the whole path, the rehearsals | not done |

`ui_api/runs.py` records the long act under way on a study in this process (it
stands in for C5's run lock); the state serves `run` and, for the pair, `demo`.
The built pages are mapped in `ui/src/shell/modulePages.ts`.

Open, from the build (for the maintainer; details in `modules/demo/spec.md` §9):
- fixed 2026-11-19 (`modules/demo/spec.md` §9): the rows of a results table are
  followed to their endpoints (`tables/row_sources.py`), Clinical Observations to
  its file, the stage and next-step words, the shelf reduced to the Demo
  reports, a report's Background releasing its studies' Summary;
- fixed 2026-11-20 (`main` `8b0cc04`, ADR-0037): the finished report's apical
  benchmark doses now equal the book's (22 of 22 summary rows, each within 2%).
  The two values the book left out are stated in a file of each study's
  package; the Combined data page lists them (`left_out` in GET …/dataset), the
  tables note the cells and the Methods state them. A study's files table names
  the new kind of file ("Values left out of the analysis");
- built 2026-11-20 (`main` `64cb7cf`, ADR-0038): the citations. A source is a
  record; text cites it by its record; the numbers and the reference list are
  derived from what the report prints, so only cited sources are listed, each
  once. The Citations tab shows where the check of the report stands (not
  checked, out of date, failed, passed), what it found and what it does not
  judge; "Check the citations" runs it (`POST …/citations/check`, about a
  minute) and records the result; the list shown is the one the last check
  derived; the recorded sources the report does not list are shown with the
  reason. The publish checklist names the check (`citations.check`, cleared on
  the Citations tab); a study of a report and a published book's content are
  never asked for one. The finished NIEHS-12 lists 12 references (it listed 81
  and cited 5). Any change of the report after a check, an approval included,
  shows the check out of date: the check is the last step before publishing;
- the Background's public sources (ATSDR) answer only some of the time from here;
- (fixed 2026-11-19) `test_read_model::test_a_broken_snapshot…` and
  `test_ui_api_layering::test_every_place_has_a_module` pass: the suite has no known failure.

A route added from now on needs an entry in `web_routes/api_guide*.yaml`
(`tests/unit/test_api_guide.py` refuses one without).

The module table below is the long plan; for these two weeks the demo path
outranks it.

## Modules

| Module | Stage | On it | Spec signed | Done signed | Blocked by |
|---|---|---|---|---|---|
| Kit + skeleton | **merged** into `ui-redesign` (ddab30c, 2026-10-15) | | Gate 0 (MODULES §4–5) | orchestrator-verified; no maintainer demo yet | |
| C1 legal actions enforced | **merged** into `ui-redesign` (623f003, wave 1); **enforced by `safeguards` since 2026-10-23** | – | 2026-10-15 (D1 = B) | orchestrator-verified (full suite: only the known docx failure; guard 11/11); maintainer demo pending | |
| C2 owned content protected | **merged** (623f003, wave 1); **policy in `safeguards.sections` since 2026-10-23**; its section tests now seed INTEGRATED studies (C1 refuses Process before integration) | – | 2026-10-15 | orchestrator-verified; maintainer demo pending | |
| C3 saves merge and check | spec ready (`modules/c3/`), **awaiting the maintainer** (D1–D9) | – | | | |
| C4 side-effect-free reads | spec ready (`modules/c4/`), **awaiting the maintainer** (D1–D7) | | | | C1 merged ✓ |
| C5 Process guarded, observable | not started | | | | Q11, Q12 |
| C6 derived readiness | not started | | | | Q2–Q5 |
| C7 currency covers every input | not started | | | | Q2, Q5 |
| C8 dry-run and undo | not started | | | | Q9 |
| M1 Studies | **merged with its fix round** (2e3bfcd): test (`modules/m1/test.md`) and review (`modules/m1/review.md`) findings fixed; a missing CAS number is asked for (2026-10-16); demo on 9200 | – | 2026-10-15 | **awaiting the maintainer's done sign-off**; open: delete during Process (C5 or stopgap) | |
| M2 Study files | the READ and TWO ACTS are **built and released** 2026-11-24 (`ui_api/files.py` + `files_acts.py`, `ui/src/modules/m2/`, `GET/POST …/files`, `POST …/check`): a study goes from nothing to checked in the new interface. Removing a file is built too, and the three gaps the check let through are CLOSED (2026-11-25, main `d866e93`): the same file twice, a project of two test articles, and a file whose contents belong to another assay now BLOCK, measured at zero false positives on all 20 real studies. Saying what a file is is built too (2026-11-25), so the WHOLE working path of the first workflow step is in the new interface; starting the files over is built too, so the step is COMPLETE: bring in, check, say what each file is, remove one, start over. That act surfaced three bugs in `confirm_metadata_step`, all fixed on main — worst: a statement made after a server restart wiped `_fingerprints.json`. Durable classifications landed on `main` (`pipeline/classifications.py`), so part of C3 is done. See `modules/m2/spec.md` §"What was built". Still awaiting the maintainer on Q-M2-3a, 12–15 | – | | | part of C3 done; C4, C8 still open |
| M3 Combined data (`ui/src/modules/m3`; `ui_api/dataset.py`) | **built** 2026-11-18 as the demo path's first page, since extended: the dataset as combined, the files behind each table, the team's benchmark dose analyses, the values left out, the accounting of animals; the act Combine as a long act told as it goes. Not re-verified since: **carry:** `integrate_step` overwrites a confirmed `identity.json` with the request body (`workflow/steps.py:432`, M1 review 4) | | | | |
| M4 Study facts | **built** 2026-11-25 (`ui_api/facts.py`, `ui/src/modules/m4/`, `GET …/facts`, `GET …/facts/workbook`; core on main `cd354f8`): facts arrive BY FILE, in the study facts workbook the page hands out; the file check takes it as the study's statement; nothing is typed. See `modules/m4/spec.md`. Open: a workbook value contradicting the files' record does not block | – | | | |
| M5 Method and document pins | **built** 2026-11-25 (`ui_api/pins.py`, `ui/src/modules/m5/`, `GET …/pins`, `POST …/pins/method`, `POST …/pins/definition`; guarded acts on main `870dafb`): a person chooses the analysis method in the interface (proposed, never applied); the definition is fixed or followed. See `modules/m5/spec.md`. Open: not offered for a report over several studies; P2 not built | – | | | |
| M6 Data review (`ui/src/modules/m6`; `ui_api/data_review.py`) | built 2026-12-01 as a page that INFORMS and stops nothing (Q3): the study's animals (the workbooks') kept apart from the gene expression samples, which the animal accounting on record counts as animals; the groups; each assay's animals with data by group and by set; an animal the files give two sexes or doses; the values the package left out; a checklist of what the earlier steps settled, each linking to its page. No act. NOT built: a recorded approval by a person, expected-coverage rules per assay | | | | |
| P1 Process (`ui/src/modules/p1`; `ui_api/process_run.py`) | **built** 2026-11-18: the study's parameters and what Process waits for, the method and definition it runs under, the knowledge base, the comparison with the laboratory's summaries, and the run itself told as it goes. Not re-verified since: **carry:** a pending identity becomes "Test Compound" in Process (`pipeline/process_integrated.py:1554-1562`); must be "[name pending]", never a silent default | | | | |
| P2 What a change affects (`ui/src/modules/p2`; `ui_api/impact.py`) | FIRST VERSION built 2026-12-02, read-only: for the study as it stands, what each kind of change (a file, the files started over, a study fact, the method, the definition, Process again, delete) would clear, redo, keep, and whether it can be undone, each read from the act's own derivation. NOT built: the effect of one named file; the effect on the report of a study's data change; which numbers or sentences a change alters | | | | |
| D1 Review the report (`ui/src/modules/d1`; `ui_api/review.py`) | **built** 2026-11-19 (released by the maintainer that day: approve and reopen only): the report read section by section, each approved or reopened with a reason, its history and versions, what stops publishing | | | | |
| D2 Written sections (`ui/src/modules/d2`; `ui_api/writing.py`, `writing_acts.py`, `writing_references.py`) | **built** 2026-11-18, extended through 2026-12: the Background and the Summary written as long acts, how each was written (prompt, model, sources), sources added and citations placed by hand, and the citation check with its findings (ADR-0038) | | | | |
| D3 Preview and downloads (`ui/src/modules/d3`; `ui_api/preview.py`) | FIRST VERSION built 2026-12-02: seven deliverables (Word, its PDF shown in the page, LaTeX PDF, Bookshelf page, content view, BITS XML, Bookshelf bundle), each kept-or-rendered-on-request, all labeled draft/final in the page and the file name. NOT built: a draft mark inside the files; a render that streams its steps; the page on a published book's content (the frame offers it no page); **carry:** a pending identity previews as "Test Article" / "000-00-0" (`rendering/preview_surface.py:139-140`); must be "[… pending]" | | | | |
| D4 Word and Overleaf (`ui/src/modules/d4`; `ui_api/handoff.py`) | FIRST VERSION built 2026-12-02: hand out as Word or as the LaTeX project for Overleaf, each recorded (`history/_handouts`); a returned `report.tex` / Overleaf archive compared part by part with what was handed out (`roundtrip.reconcile`), nothing written. NOT built: reading a returned Word document (nothing in the backend reads one, ADR-0018's gap); bringing a version in; the changelog; the automatic Overleaf exchange (needs a GitHub repository and sign-in, absent here) | | | | |
| D5 Report setup (`ui/src/modules/d5`; `ui_api/setup.py`; core `pipeline/report_details.py`) | FIRST VERSION built 2026-12-01: who wrote the report and how it is published (authors, contributors, report number, DOI, date, strain designation), typed on the page by the maintainer's decision (details of the report, not of the data); a report over several studies states the people and the publication, each of its studies its strain designation. NOT built: the report's structure, layout styles, saved views, the deposited files | | | | |
| D6 Bookshelf, the study's page (`ui/src/modules/d6`; `ui_api/bookshelf_page.py`) | built 2026-12-02: the Bookshelf view in a frame, a draft notice with what stops publishing, the approval count, the downloads, the published book's content beside it. The Compare link of the Bookshelf's own page is taken out of the frame. NOT built: a draft mark on the view and files themselves; the page on a published book's content (the frame offers it no page) | | | | Q17 |
| D7 Validate the references (`ui/src/modules/d7`; `ui_api/reference_validation.py`) | **built** 2026-12-08 (ADR-0043): a person's verdict on each listed reference and on each sentence that cites it; holds publishing until every one is validated and none rejected | | | | |
| People (`ui/src/modules/people`; `ui_api/people.py`) | **built** 2026-12-08 (ADR-0044), always on: a name is picked, steps are assigned, every changing act is recorded with who did it and what it was about; each page shows its step's assignment and history. It keeps track; it protects nothing | | | | |
| Tour and How it works (`ui/src/modules/tour`) | **built** 2026-12-05 to 12-08: a walk through every page in workflow order with one control explained at a time, a digression on validating a reference, and the explanations it links to | | | | |
| Landing page (`ui/src/modules/home`) | first version 2026-11-19: the purpose, the entry points, the studies by stage, the steps | | | | |
| Crawl queries and knowledge bases (`ui/src/modules/kb`; `ui_api/crawl.py`, `kb_browse.py`) | **built** 2026-12-04: a named crawl query edited and run, its knowledge base browsed (papers, claims, values, the GO map, comparison) | | | | |
