# 1. A study, step by step

What happens between a folder of data files and a report, in the order it
happens, with the function that does each step. [Back to the guide](README.md).

## Three words first

- A **study** is one folder under `sessions/`. Its name is the chemical's DTXSID,
  optionally followed by a suffix (`DTXSID1020431_rat`). The code calls the folder
  a *session* and the name its `dtxsid`. Chapter 2 lists what is in it.
- A **report** over several studies (rat and mouse, say) is a folder of its own
  that names its member studies in `studies.json`. Each member is built as a
  study first; the report composes them (`rendering/report_compose.py`).
- A **step** is one function that reads some files of the study and writes others.
  The steps are in `workflow/steps.py` and `workflow/file_steps.py`. Each has a
  guarded twin of the same name in `safeguards/guarded.py`, which checks whether
  the act may run now and then calls the step.

## The steps

"Guarded" below means: a front end calls `safeguards.guarded.<name>`; the notebook
calls the plain step. Chapter 5 says what the guard checks.

### Data

| # | Step, in a person's words | Function | Writes |
|---|---|---|---|
| 1 | **Bring in files.** A batch waits in a scratch folder; each file is looked at before it joins the study. An empty file, a file whose content does not match its ending, a file that would replace one already there: each is a verdict on that file, and nothing moves until a person has answered what needs an answer. | `workflow.file_steps.bring_in_step`; the rules are `pipeline.intake.plan` | `files/` |
| 2 | **Check the files.** Each file is fingerprinted: its platform (body weight, hematology, gene expression…), its kind of data, its animals and doses. Then the files are held against each other and against the study the workbooks describe. Disagreements are issues. | `workflow.steps.validate_step` → `bmdx_pipe.file_integrator` | `_fingerprints.json`, `validation_report.json` |
| 3 | **Settle a conflict.** Where two files give the same data differently, a person picks which stands. | `workflow.steps.resolve_step` | `precedence.json` |
| 4 | **Say what a file is.** The check reads platform and kind from the file's name and content; where it is wrong a person corrects it, and the correction is kept and applied on every later check. A language model may offer a reading; a person confirms. | `workflow.file_steps.confirm_metadata_step`, `guess_classifications_step`; kept by `pipeline.classifications` | `classifications.json`, `_fingerprints.json` |
| 5 | **Combine.** The checked files become one dataset. A study team's own benchmark dose analyses, if among the files, are attached to the study's endpoints (ADR-0042). Combining again withdraws the data approval. | `workflow.steps.integrate_step` → `bmdx_pipe.pool_integrator` and the Java `IntegrateProject` | `integrated.json` (the dataset), `integrated.bm2`, `genomics.sidecar.json`, `integration_basis.json` |
| 6 | **State the facts no file records.** Species and strain, route, vehicle, duration, and the details the Materials and Methods print. They arrive as a study facts workbook among the files, or a person fills them in. A parameter the computation needs is recorded in the data or stated here; it is never assumed (ADR-0035). | `workflow.steps.state_study_facts_step`, `record_study_design`; `pipeline.study_facts`, `pipeline.study_parameters` | `study_design.json` (its `fields` and `details`) |
| 7 | **Choose the method and the report definition.** The analysis method is a named profile (which test per platform, thresholds, how a benchmark dose is accepted). The report definition says which sections the report has. Both are pinned to the study by name and content, so a later change to the profile file cannot silently change a finished study. | `safeguards.guarded.choose_method` → `pipeline.method_profile`; `pin_definition` → `document_model.definition_pin` | `method_profile.json`, `document_definition.json` and `.yaml` |
| 8 | **Approve the data.** Every animal is traced across every file: which files it appears in, which assays hold data for it. A person looks and approves. | `workflow.steps.generate_animal_report_step` → `bmdx_pipe.animal_report` | `animal_report.json` |

### Computation

| # | Step | Function | Writes |
|---|---|---|---|
| 9 | **Process.** The statistics, the benchmark doses, the gene and gene set results, the charts; then the content of each section (tables and draft text). It takes minutes the first time and reuses what has not changed afterwards. | `workflow.steps.process_step` → `pipeline.process_integrated.run_process`; then `materialize_result_sections` | `_cache_*.json`, the section files (`bm2_<platform>.json` and the genomic sections), `bmd_flags.json`, `references.json`, `session.duckdb` |
| 9b | **Prepare the text again** without recomputing the data (after a change to wording, not to numbers). | `workflow.steps.document_step` → `run_document` | section files |
| 9c | **Review flagged benchmark doses.** A dose far below the lowest dose with an effect is flagged; a reviewer records "unreliable" or "reliable" with a reason. Process applies the decision. | `safeguards.guarded.review_bmds` → `pipeline.bmd_review` | `bmd_reviews.json` |

### Document

| # | Step | Function | Writes |
|---|---|---|---|
| 10 | **Write the Background and the Summary.** The Background is written by a language model from the public documents an author would consult, each kept as a source. The Summary is worded by a model from facts that code chose. | `narrative.background_writer`, `narrative.agency_sources`; `workflow.steps.materialize_summary`, `narrative.summary_llm` | `background.json`, `summary.json`, `sources.json` |
| 11 | **Read and approve the sections.** Approving a section locks it: a machine may no longer overwrite it. Reopening it takes a reason. Every version is kept. | `workflow.steps.accept_section_step`, `release_section_step`, `restore_section_step`, `discard_section_step`; every write passes `workflow.section_writes` | the section files, `history/` |
| 12 | **Check the citations.** The report is read as it will be printed: every citation names a source, every source is complete and real. | `rendering.citations_validate.validate` | `citations_check.json` |
| 13 | **Validate the references.** A person says, for each reference, that it is the work its entry describes, and for each sentence citing it, that the source supports the sentence (ADR-0043). | `rendering.reference_verdicts` | `reference_verdicts.json` |
| 14 | **The publish gate.** Not a step a person runs: a question the code answers. It lists what publishing still waits for. A report that passes is final; one that does not can only go out marked as a draft. | `workflow.engine.WorkflowEngine.publish_readiness` → `workflow.publish_gate` | nothing |
| 15 | **Render.** Word, LaTeX (for Overleaf), HTML and the Bookshelf XML are made on request from the same tree and content. A rendering is kept until what it was made from changes. | `rendering.preview_surface.render_preview`; `rendering.kept_render` | under `output/` |

## Where a study stands: the phase

The data steps have an order, and the code works out how far a study has come by
looking at its folder (`workflow.phases.derive_phase`):

| Phase | Means | What is in the folder |
|---|---|---|
| `EMPTY` | nothing yet | no files |
| `UPLOADED` | files, not checked | files, no `validation_report.json` |
| `VALIDATION_ERRORS` | checked, with errors | the report lists errors |
| `VALIDATED` | checked, clean | a clean report, no `integrated.json` |
| `INTEGRATED` | combined | `integrated.json`, no `animal_report.json` |
| `APPROVED` | data approved | all of the above |

Each phase has a set of acts that are legal in it (`LEGAL_ACTIONS` in the same
file) and one act that moves it forward (`NEXT_STEP`). Bringing in a new file
after the check removes the check's result, so the folder itself says the study
is back at `UPLOADED`. Nobody sets a phase.

After `APPROVED` there is no further phase. Whether Process has run, whether each
section is ready, whether the report can be published: each is its own derived
answer (chapter 5).

## The same walk, three ways

- **The notebook**, `notebooks/workflow_walkthrough.ipynb`: one step per cell,
  numbered close to the table above, each with an explanation, the function it
  calls, what it reads and writes, and how it fails. The cells' text is in
  `notebooks/_nb_cells_data.py` and `_nb_cells_report.py`; the notebook file is
  built from them by `_build_workflow_notebook.py`.
- **The command line**, `tooling/generate_report.py`: its `main()` runs every step
  in order through the safeguards. `docs/headless-report-generation.md` is its
  manual.
- **The interface** (`ui/`, chapter 8): one page per step or group of steps.
  The page asks its backend module in `ui_api/`, which calls the guarded step.

All three call the same step functions. A difference in behavior between them is
a defect, not a feature.

A second notebook, `notebooks/reproducibility.ipynb`, makes a report again from
its files and holds every table and figure against the kept report (chapter 7).

## What takes time, and what calls outside

| | Runs | Notes |
|---|---|---|
| Java | steps 2, 5, 9 | BMDExpress's own code reads `.bm2` files, combines projects and fits benchmark dose models. Python starts it as a separate program (`bmdx_pipe.java_bridge`). |
| A language model | steps 4 (optional), 9, 10 | Through the NIEHS gateway (`styling_export.llm_endpoints`). `narrative.model_policy` decides which models may receive a study's data: unpublished data never go to a public model. |
| The internet | steps 10, 12 | Public documents for the Background; the DOI system and the sources' addresses for the citation check. |
| Minutes | step 9 | Three to five on a first run; about one when the caches hold. |
