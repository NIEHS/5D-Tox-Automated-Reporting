# 8. The interface

Each page of the interface, its backend module and its routes.
[Back to the guide](README.md).

## What the interface is

A set of pages, one per step or group of steps of the workflow (chapter 1), whose
first purpose is to keep a person who is not a programmer from going wrong. It
adds no workflow of its own. Every page does two things:

- **reads** the study's derived state and shows it;
- **acts** by asking the backend to run a guarded step, and shows the answer or
  the refusal.

It never works out a status itself, and it never remembers one.

## The three layers

```
  the browser         ui/                 React + Ant Design, served at /app
                        │   fetch  /api/v2/…
  the routes          web_routes/v2_*     thin: read the request, call ui_api, answer
                        │
  the page's backend  ui_api/<page>.py    reads: gather what the page shows
                        │                 acts: call safeguards.guarded.<step>
  the core            safeguards/ → workflow/ → pipeline/, rendering/, …   (chapters 1–6)
```

`ui_api/` is the interface's own backend. Nothing below it imports it (a test
checks), so the core does not know the interface exists.

## Each page, and its code

`ui/src/kit/modules.ts` is the list of pages: each one's id, its address under
`/app/studies/<id>/`, its title and its one-line purpose. The ids (M1, D2…) are
the names the team's documents use.

| Page | Address | Front end | Backend | Routes |
|---|---|---|---|---|
| Landing | `/app` | `ui/src/modules/home/` | – | – |
| **M1** Studies: create, open, delete | `/studies`, `/studies/new` | `ui/src/modules/m1/` | `ui_api.studies`, `ui_api.study_steps`, `ui_api.study_creation`, `ui_api.chemical_lookup`, `ui_api.session_relations` | `web_routes.studies_routes` |
| **M4** Study facts | `…/facts` | `ui/src/modules/m4/` | `ui_api.facts` | `web_routes.v2_facts_routes` |
| **M7** Report definition | `…/definition` | `ui/src/modules/m5/` (`DefinitionChoice`) | `ui_api.pins`, `ui_api.report_format` | `web_routes.v2_pins_routes` |
| **M2** Study files: bring in, check, say what each is | `…/files` | `ui/src/modules/m2/` | `ui_api.files`, `ui_api.files_acts` | `web_routes.v2_files_routes` |
| **M3** Combined data | `…/dataset` | `ui/src/modules/m3/` | `ui_api.dataset`; `ui_api.calculation` (a row's statistic written out, the check of every table) | `web_routes.v2_data_routes` |
| **M5** Analysis method | `…/pins` | `ui/src/modules/m5/` (`MethodChoice`) | `ui_api.pins` | `web_routes.v2_pins_routes` |
| **M6** Data review | `…/data-review` | `ui/src/modules/m6/` | `ui_api.data_review` | `web_routes.v2_review_data_routes` |
| **P1** Process | `…/process` | `ui/src/modules/p1/` | `ui_api.process_run`, `ui_api.long_acts`, `ui_api.runs` | `web_routes.v2_data_routes` |
| **P2** What a change affects | `…/impact` | `ui/src/modules/p2/` | `ui_api.impact` | `web_routes.v2_impact_routes` |
| **D2** Written sections, with its Citations tab | `…/writing` | `ui/src/modules/d2/` | `ui_api.writing`, `ui_api.writing_acts`, `ui_api.writing_references`, `ui_api.writing_tables` | `web_routes.v2_writing_routes` |
| **D7** Validate the references | `…/references` | `ui/src/modules/d7/` | `ui_api.reference_validation` | `web_routes.v2_writing_routes` |
| **D5** Report setup | `…/setup` | `ui/src/modules/d5/` | `ui_api.setup` | `web_routes.v2_setup_routes` |
| **D1** Review the report | `…/review` | `ui/src/modules/d1/` | `ui_api.review` | `web_routes.v2_review_routes`, `web_routes.v2_section_routes` |
| **D3** Preview and downloads | `…/preview` | `ui/src/modules/d3/` | `ui_api.preview`, `ui_api.report_readiness` | `web_routes.v2_preview_routes` |
| **D4** Word and Overleaf | `…/handoff` | `ui/src/modules/d4/` | `ui_api.handoff`, `ui_api.report_readiness` | `web_routes.v2_handoff_routes` |
| **D6** Bookshelf | `…/bookshelf` | `ui/src/modules/d6/` | `ui_api.bookshelf_page` | `web_routes.v2_bookshelf_page_routes` |
| People, who does what, and the page that manages the people (a name corrected, set aside, removed when no record names it) | `/people`, `…/people`, `/admin` | `ui/src/modules/people/` | `ui_api.people` (the roles: `workflow.roles`; a request for a role and its message: `workflow.role_requests`) | `web_routes.v2_people_routes` |
| Crawl queries and knowledge bases | `/crawl-queries`, `/knowledge-bases/<name>` | `ui/src/modules/kb/` | `ui_api.crawl`, `ui_api.kb_browse` | `web_routes.v2_crawl_routes` |
| The guided tour and "How it works" | `/how` | `ui/src/modules/tour/` | – | – |
| A finished report and its live copy | – | (in `ui/src/modules/m3/`) | `ui_api.demo` | `web_routes.demo_routes` |

So to change a page: its screen is `ui/src/modules/<id>/`, what it is told is
`ui_api/<page>.py`, and what it may do is in the guarded step that module calls.

## The backend's shared pieces

| Module | What it is |
|---|---|
| `ui_api.read_model` | **A study's state in one read**: `study_state(id)` gathers the phase, the legal acts, the next step, the pins, every section with its readiness and approval, what publishing waits for, and any damaged record. Served at `GET /api/v2/studies/{id}/state`. Most pages start from this. It reads through a store that cannot write, so reading a study can never change it. |
| `ui_api.sessions` | Finding the folder a page is asked about, or refusing: `existing_session`, `data_session` (a study with data of its own). |
| `ui_api.refusals` | The safeguards' refusals in the interface's terms: each refusal's `fix` (a place in the workflow) becomes the id of the page that clears it. |
| `ui_api.run_through` | "Run the steps through" on a study's or a report's page: the file check, combining and Process, then the report's own steps (the Background where none is written, the two checks made last, the Word file as a draft), taken one after another by the acts the pages use. It decides nothing and stops at the first refusal (ADR-0047) |
| (no `ui_api` module) the "Ask" panel | Questions about the open study, from the header (`ui/src/modules/chat/`). It calls the chat's own routes (`web_routes.chat_routes`, `/api/chat/…`; `narrative.chat_agent`, ADR-0022): a model answers by looking things up in the study's tables, the report's sections and the knowledge base. A conversation is kept in the study's `chat/` folder with who asked; the model policy decides which model the study's data may go to |
| `ui_api.long_acts` | An act that takes minutes (Process, writing the Background), run to its end and reported step by step as it goes, so the page can show progress. `ui_api.runs` records which study such an act is running on. |
| `ui_api.report_readiness` | The one rule for whether a report is a draft, used by every page that shows or hands out the report. |
| `ui_api.record_problems` | Records found damaged and read from the version before their last save, in words for the top of the study. |
| `ui_api.vocabularies` | The controlled vocabularies the fields are bound to, so a person picks a value rather than typing one. |

## The front end

`ui/` is a React application in TypeScript, built with Vite. Its component
library is Ant Design.

```
ui/src/
  api/        one file per page: the functions that call the backend, and the types of the answers
    mocks/    pretend answers, shaped like the backend's real ones, for tests
  kit/        the shared parts every page uses
  shell/      the frame: the menu, the study's header, the list of addresses (routes.tsx)
  modules/    the pages, one folder each
  test/       shared test helpers; wording.ts checks the words
```

Inside a page's folder the files follow one pattern:

| File | Holds |
|---|---|
| `<Name>Page.tsx` | the page |
| other `.tsx` | its parts (a table, a dialog) |
| `queries.ts` | what it asks the backend for, and what it invalidates after an act |
| `words.ts` | **every word the page shows.** Wording is changed here, not in the components |
| `index.ts` | what the folder offers to the rest of the application |
| `*.test.tsx` | its tests |

The kit, by what a page needs:

| Need | Kit piece |
|---|---|
| the study's state | `useStudyState` |
| run an act, then refresh what it changed | `useAct`, `useStudyMutation` |
| show a refusal, with a link to the page that clears it | `Refusal`, `modules.fixTarget` |
| ask before an act that cannot be undone, saying what it will do | `ConfirmAct` (the backend's dry run supplies the words) |
| show waiting, with what is being waited for | `Wait`, `Pending` |
| a field bound to a vocabulary | `VocabField`, `useVocabularies` |
| a study identifier | `IdField`, `checkId` |
| dates and counts | `format.ts` (one locale, en-US) |
| what stops publishing | `PublishReadiness` |
| a section's status mark | `SectionStatus`, `sectionMark` |

Two habits of the front end follow from "state is derived":

- After any act, the page throws away what it knew about the study and asks
  again. It does not adjust its own copy.
- While a long act runs, the state is asked for every few seconds.

## One act, all the way through

Combining the files, from the click to the disk:

1. `ui/src/modules/m3/`: the Combined data page and its button
   (`CombinedData.tsx`, `CombineAct.tsx`). The click calls a function in
   `ui/src/api/`.
2. `web_routes/v2_data_routes.py` `api_v2_integrate`: the route receives the
   request and calls `ui_api.dataset.start_integrate`.
3. `ui_api/dataset.py` `start_integrate`: finds the study (`ui_api.sessions`) and
   runs one long act (`ui_api.long_acts`): combine the files, then account for
   the animals, each through `safeguards.guarded`.
4. `safeguards/guarded.py`: asks `safeguards.acts` whether combining is legal in
   the study's phase. If not, it raises a refusal before anything is touched.
5. `workflow/steps.py` `integrate_step`: the work (chapter 3).
6. Back up: because the act takes a while, the answer is a stream of events,
   one per step as it finishes, ending with the result or with the refusal as
   `{code, say, fix}`. The page shows progress, then the outcome, or the
   `Refusal` with a link to the page named by `fix`.
7. The study's state is invalidated; every part of the page that depends on it
   asks again and redraws.

Meanwhile the server's middleware has recorded the act: who, when, which step
(`web_routes.act_recording`, chapter 5).

## The words

Text the study team reads has three rules, and tests hold all three:

- it addresses nobody (no "you", no "your");
- American spelling;
- the interface is never called a "wizard".

Front end: each module's `wording.test.ts` hands its source files to the rules
in `ui/src/test/wording.ts`. Backend:
`tests/unit/test_interface_wording.py` reads what `ui_api` serves.

## Tests

- `ui/src/**/*.test.ts(x)`: the front end, run with `npm run test -- --run` in
  `ui/`. The pretend answers in `api/mocks/` are checked against the backend's
  real ones (`docs/ui-redesign/contracts/`), so a page cannot be tested against
  an answer the backend would never give.
- `tests/unit/test_<ui_api module>.py` and `tests/integration/test_v2_*.py`: the
  backend and its routes.
- `tests/unit/test_ui_api_layering.py`: nothing below the interface imports it.

## The interface's design record, in `docs/ui-redesign/`

| | What it is |
|---|---|
| `HANDOFF.md` | why the interface exists and what the workflow guarantees; written before it was built, with a note of what changed since |
| `MODULES.md` | the pages as designed, and the folders each owns |
| `BOARD.md` | the state of the work |
| `WALL.md` | the record of the wall around the earlier interface while this one was designed, lifted 2026-12-11 |
| `modules/<id>/spec.md`, `contract.md` | a page's design, and the exact shape of what its backend answers |
| `WORKFLOW-AND-SAFEGUARDS.md` | a longer account of the core, the safeguards and the first page built (2026-10-24). Its Part 6 is out of date; this chapter replaces it |
| `http-api.md` | the routes that existed before the interface |
