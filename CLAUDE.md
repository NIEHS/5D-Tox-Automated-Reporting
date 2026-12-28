# rlm-bmdx

## ★ The interface, and where work is done

The application's interface is the one in `ui/` (React, **Ant Design**), with its
backend in `ui_api/` and its routes in `web_routes/v2_*`. Its **most important
purpose is idiot-proofing**. Every workflow step has a page in it, from an empty
study to the Word file ("alpha release", 2026-12). `docs/ui-redesign/HANDOFF.md`
is its rationale: the workflow, its checkpoints, the users' requirements. What is
being worked on right now is in the memory index's STATE block, not here.

**One checkout, one branch.** All work is on `main` in `/workspace/rlm-bmdx`; the
app on 9000 runs from it. Until 2026-12-11 the interface was built on a branch of
its own (`ui-redesign`, in `/workspace/rlm-bmdx-ui`) behind a wall around an
earlier interface. On that day the maintainer merged the branch into `main` and
retired the earlier interface (`docs/ui-redesign/WALL.md` is the record; the tag
`before-ui-merge-2026-12-11` marks where `main` stood). Nothing in the repository
is off limits now. The second checkout, its branch and the build team's worktrees
were removed on 2026-12-14; the test instance (`tooling/test_instance.sh`) is
promoted from `main`.

Two things were always in scope and still are: the **Bookshelf**, which is kept,
and the **Jupyter notebook** (`notebooks/`), the direct view of the workflow and
its code.

## Package layout (read first)

The codebase is organized into **concern packages** (restructured 2026-08-12, ADR-0013).
First-party modules are NOT at the repo root — they live in these packages, and
imports are package-qualified (`from rendering.render_common import ...`,
`from pipeline.process_integrated import ...`, `from document_model.document_tree import ...`):

| package | concern |
|---------|---------|
| `common/` | dependency-free leaf, imports NO other first-party package: `paths` (SESSIONS_DIR), `clock` (`now_iso`, `now_z`), `dtxsid` (id validation), `session_files` (the one reader and writer of a session's JSON records), `actor` (who is acting, for the length of a request), `provenance` |
| `web_routes/` | FastAPI app + HTTP routes (entrypoint: `python -m web_routes.background_server`); `pool_routes`, `integrated_routes`, `genomics_routes` own the routers formerly defined in `pipeline/`/`genomics/`; `api_guide` (+ `.yaml`: the API page by workflow step; every new route needs an entry); `act_recording` (a changing request as an act of somebody, ADR-0044); the `v2_*` routes of the interface; `guide_routes` + `guide_code` (the reader's guide to the code as pages, `/guide`) |
| `pipeline/` | pool lifecycle + processing; `process_integrated`, `session_store`, `bmd_project_schema`, `integrated_io`, `cache_plumbing`, `pool_*`, `section_serializers`; the files of a study: `intake` (bringing a batch in), `file_kinds` (reading the check's fingerprints), `classifications` (+ `classification_guess`), and the kinds read for themselves (`study_facts`, `report_definition_file`, `excluded_values`, `bmd_analyses`, `efdr_files`, `pdf_data` + `pdf_compare`); `study_parameters` (stated or refused, ADR-0035), `method_profile`; HTTP-free (no FastAPI) since 2026-09-18 |
| `workflow/` | the workflow as code, HTTP-free: `phases` + `engine` (the phase and every other state DERIVED, invariant 3), `steps` and `file_steps` (the core steps), `publish_gate` + `publish_checks` (what publishing waits for), `section_*` (catalog, readiness, writes), `file_issues` (the check's findings in plain words), `people` (names, assignments, the record of acts) |
| `document_model/` | `document_tree`/`document_node`/`document_template`/`document_config`, `render_capabilities`, `vocabulary`, `cover_layouts`, `layout_style` |
| `rendering/` | shared IR `render_common` + the 4 emitters (`html_generator`, `latex_generator`, `docx_generator`, `jats_generator`) + `report_data*`, `latex_export`, `cross_references`, `jats_stylecheck`; `printed_text` (the report's text by section, as it prints), `printed_items` (every table and figure as printed, and two readings compared: the reproducibility run, `tooling/reproducibility.py`); `reference_verdicts` + `reference_chemical` (a person's verdicts on the references; whether a source names the test article, ADR-0043/0045) |
| `tables/` | `table_builder_common`, `*_table`, `apical_bmds`, `sample_counts_table`; `worked_statistic` + `worked_steps` (a row's statistic computed again, written out, and held against the table as printed); `worked_study` (that check for a whole study, gathered from its folder: the interface and the reproducibility run both ask it) |
| `narrative/` | `interpret*`, `methods_*`, `abstract_*`, `background_writer`, `data_gatherer`, `unified_narrative`, LLM generators `apical_bmd_llm` + `genomics_llm`, prompt workshop `prompt_templates` + `summary_llm` + `prompt_workshop`, `citation_check`, `coherence_check` (a model's finding of statements that contradict each other across sections, answered by a person, ADR-0046), `citation_reading` (a model's reading of a citing sentence against its source: a suggestion, ADR-0045), session chat `chat_tools` + `chat_agent` (ADR-0022) |
| `genomics/` | `genomics_*`, `gene_bodies`, `chart_registry`, `chart_style` |
| `knowledge_base/` | named crawl queries → named knowledge bases (ADR-0034): `crawl_queries`, `query_agent`, `run_crawl`, `citegraph`, `entity_crawl`, `extract`, `fulltext`, `annotate`, `build_db`, `registry` (`kb_for`: the one resolver), `toxkb`, `corpus_curation`, `enrichr_*`, `enrichment_stats`; old crawl modules in `retired/` |
| `styling_export/` | `docx_style_extract`, `freeform_content`, `export_sessions`, `*_provision`, `llm_endpoints`, `llm_helpers` |
| `safeguards/` | the idiot-proofing, as a layer (ADR-0031): front ends (web routes, CLI) call `safeguards.guarded`, which checks the act (`acts`: R6, phase, method chosen; `sections`: ownership, reasons; `inputs`; `sources`; `publish`) then calls the core step; refusals explained (`refusals`). Core packages never import it; the notebook calls the core unguarded |
| `tooling/` | dev/scratch/build scripts |
| `metadata_service/` | the experiment-metadata rules served to other applications, with no study behind them (ADR-0048): the vocabularies and identifier formats of `ui_api.vocabularies`, and the authority order of `bmdx_pipe.metadata_authority` (`python -m metadata_service --port 9400`); a call is a function this project uses, never a second copy |
| `ui_api/`, `ui/` | the interface's backend (`ui_api/`) and its React front end (`ui/`): one module per page (reads, and acts through `safeguards.guarded`), `read_model` (a study's state), `sessions` (finding the session a page is asked about), `long_acts` (an act that takes minutes, told as it goes), `refusals` |
| `packages/bmdx-pipe/` | the file-processing library (a uv workspace member, installed editable): fingerprinting, conversion, integration; edit it here |

`roundtrip/` and `pdf_text/` are pre-existing packages. Resolution is the
repo-root-on-`sys.path` (cwd) model — no `pip install` needed. Known accepted
debt: cross-package import cycles the flat layout had masked (see ADR-0013).

### Shared code: use it, do not write another copy

A code review in 2026-12 found the same few things written out many times. Each now
has one home:

- a session's JSON record: `common.session_files` (`read_session_json` refuses a damaged file; `read_json_or` / `read_dict_or` read leniently and fall back to the version before the last save; `write_json_file` saves in one step and keeps that version);
- a session's folder: `common.session_files.session_folder`; in the interface, `ui_api.sessions`;
- a fingerprint of the file check: `pipeline.file_kinds` (`fp_get`, `named_files`);
- the marks of a citation in text: `narrative.sources` (`TOKEN_RE`, `NUMBERED_RE`, `POOLED_RE`, `expand_numbers`);
- a timestamp: `common.clock`;
- a refusal: a code in `safeguards.refusals` (or registered by the interface), raised as `StudyRefusal`; its words address nobody.

Text a person on the study team reads (the interface, refusals, slides) never says
"you" and is in American spelling; tests enforce it.

## Work Type Constraints

Before making changes, identify which type of work this session involves and load the corresponding constraint profile from memory. Each profile defines what's in-scope and what's off-limits.

| Work type | Constraint profile | Core scope |
|-----------|-------------------|------------|
| **Table builders** | `constraints_table_builders.md` | `tables/` — `*_table.py`, `table_builder_common.py`, `apical_bmds.py`; consume integrated.json only |
| **UI / sessions** | `docs/ui-redesign/HANDOFF.md`; `docs/code-guide/08-the-interface.md` | `ui/`, `ui_api/`, `workflow/`, `web_routes/`, `pipeline/session_store.py` — state derivation never imperative |
| **LLM narratives** | `constraints_llm_narratives.md` | `narrative/` (`background_writer.py`, `interpret.py`, `unified_narrative.py`) + `web_routes/llm_routes.py` — know which sections are LLM vs programmatic |
| **Knowledge base** | `constraints_knowledge_base.md` | `knowledge_base/`, `crawl_queries/`, `knowledge_bases/` — the query drives every stage; readers resolve through `registry.kb_for`; the toxkb tables are a contract |
| **Cross-cutting refactor** | `constraints_cross_cutting_refactor.md` | May touch anything, but must map blast radius first and test full flow |

If work spans multiple types, say so explicitly and follow the stricter constraints of each. When uncertain whether something is in-scope, err toward not touching it.

## Architectural Invariants

Three rules that apply to all work types, no exceptions:

### 1. Integrated dataset is the single source of truth

All report content reads from `integrated.json` (BMDProject format) + sidecar JSON files. Never bypass to read raw .bm2, .txt, .csv, or .xlsx files. If data is missing, fix the integration step — don't add a bypass.

Sidecars preserve per-animal metadata the pivot discards: Selection (core vs biosampling), Observation Day, Terminal Flag, raw per-animal values. See `expertise_data_pipeline.md` for the full source-of-truth hierarchy and the known pivot data loss problem.

### 2. Document tree drives all structure

The `DocNode` tree in `document_model/document_tree.py` is the single source of truth for report organization — heading hierarchy, section ordering, table numbering, platform-to-section mappings. Nothing structural is hardcoded. Table numbers are positional (auto-assigned by tree walk), never user-provided. See `expertise_document_tree.md` for node types, the four-surface render IR (Typst is dead — see `project_render_surfaces`), and how to add new sections.

### 3. UI phase is derived, never imperatively set

The phase is derived from what artifacts exist: `workflow.phases.derive_phase(artifacts)`, served by `workflow.engine.WorkflowEngine(dtxsid).state()` with the legal actions (`derivePoolPhase` is its old front-end name). All code dispatches the result — never guess or store the phase. Transient "in progress" states belong to a front-end alone. The rule extends to every derived state: section readiness, guards, currency, the publish gate. See `docs/ui-redesign/HANDOFF.md` §4.

## Domain Expertise and TODOs

Consult these memory files when working in unfamiliar areas:

- `expertise_java_interop.md` — .bm2 serialization traps, subprocess patterns, transient vs persisted fields
- `expertise_ntp_statistics.md` — Python/Java test split, responsive flag logic, BMD classification, table business rules, footnote scheme
- `expertise_data_pipeline.md` — source-of-truth hierarchy, pivot data loss, integration lifecycle, bmdx-pipe dependency
- `expertise_knowledge_base.md` — named knowledge bases (ADR-0034), toxkb schema, ToxKBQuerier
- `expertise_document_tree.md` — DocNode structure, four-surface render IR (Typst dead), NIEHS fidelity gap
- `docs/ui-redesign/HANDOFF.md` — the workflow, its checkpoints and the requirements the interface was built to
- `docs/code-guide/` — the reader's guide to the code, written for a person (2026-12-11): the steps, the study on disk, the data and document sides, state and safeguards, the knowledge base, working on the code, the interface (8), the formulas for the statistician (9), how tables and footnotes are made (10); served at `/guide`. Keep it true when a module it names is moved or renamed
- `todo.md` — an older prioritized list (last revised 2026-09); check an item's date before acting on it. Current work is in the memory index's STATE block

## Agent skills

### Issue tracker

GitHub Issues at NIEHS/5D-Tox-Automated-Reporting via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Five canonical triage roles using their default label strings (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `CONTEXT.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

## Code Navigation — prefer rlm-code MCP tools

This project is indexed by the **rlm-code** MCP server (tools: `mcp__rlm-code__*`).
For understanding code structure, **use these tools before falling back to raw
grep/read** — they answer from a call-graph + symbol index that plain text search
can't:

- **`symbol_info`** — definition, signature, and callers/callees of a symbol.
  Use instead of grepping for `def foo`/`class Foo`.
- **`trace_flow`** — execution/call path between two symbols. Use for "how does X
  reach Y" / impact analysis.
- **`find_related`** — symbols structurally related to a given one.
- **`hot_paths`** — high-importance symbols by PageRank. Use to orient in an
  unfamiliar area.
- **`module_summary` / `project_overview` / `detect_patterns_tool`** — architecture
  overviews before diving in.

Guidance: for **structural questions** (what calls this? what breaks if I change
it? where is this concept implemented? how is the code organized?) reach for
rlm-code first. Plain `grep`/`read` remain fine for **literal string lookups**
(a specific error message, a config key, a TODO). If the index seems stale after
code changes, run `reindex` in the project root to rebuild it.

