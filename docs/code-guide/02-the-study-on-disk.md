# 2. The study on disk

A study is a folder, and the folder is the whole truth about the study. There is
no database beside it that holds a status. [Back to the guide](README.md).

## Where

`sessions/<id>/`, where `<id>` is `DTXSID` and digits, optionally followed by
letters, digits, `_` or `-` (`common.dtxsid`). The list of studies is the list of
folders. Where `sessions/` itself is comes from the `SESSIONS_DIR` environment
variable (`common.paths`), which is how a test or a second person's workspace
gets a store of its own.

`sessions/` is not in git. It is data, and it is kept.

## The files, by what they are

### What came in

| File | What it is | Written by |
|---|---|---|
| `files/` | the study's data files as brought in | step 1 |
| `files/*.sidecar.json` | beside a converted file: the per-animal detail the conversion would lose (which cohort an animal is in, its observation day, its raw values) | step 2 |
| `_originals/` | the original of a file the check converted to the layout it reads | step 2 |
| `_removed/` | files a person removed or replaced, kept with what was said about them | removing a file |

### What the check found, and what people said about the files

| File | What it is | Written by |
|---|---|---|
| `_fingerprints.json` | per file: platform, kind of data, animals, doses. Read through `pipeline.file_kinds` | steps 2, 4 |
| `validation_report.json` | the issues (each with a severity) and the coverage matrix: which platform has data for which sex and dose | step 2 |
| `precedence.json` | a person's choice between conflicting files | step 3 |
| `classifications.json` | what a person said a file is, with the file's size and time when it was said | step 4 |
| `classification_guesses.json` | a language model's reading of what each file is, offered for confirmation | step 4 |
| `bmd_analyses.json` | which study a team's benchmark dose project is an analysis of | step 4 |
| `pdf_data.json`, `pdf_comparison.json` | what was read from a package's PDFs, and how the application's own tables compare with the laboratory's summaries | steps 2, 9 |

### The dataset

| File | What it is | Written by |
|---|---|---|
| `integrated.json` | **the dataset.** In BMDExpress's project format. Every table and sentence is made from this. Read and written only through `pipeline.integrated_io`; its shape is declared in `pipeline.bmd_project_schema` | step 5 |
| `integrated.bm2` | the same project as BMDExpress's own file, for the Java side | step 5 |
| `genomics.sidecar.json`, `_category_lookup.json` | the gene-level detail and the gene set categories | step 5 |
| `integration_basis.json` | which files, in which state, the dataset was built from. This is how the code knows the dataset is out of date after a file changes | step 5 |
| `identity.json` | the test article: name, CASRN, DTXSID, abbreviation | creating the study, step 5 |

### What people stated and chose

| File | What it is | Written by |
|---|---|---|
| `study_design.json` | the study facts: `fields` (species, route, duration…) and `details` (what the Materials and Methods print) | step 6 |
| `metadata_approved.json` | experiment descriptions a person approved | step 6 |
| `method_profile.json` | the analysis method chosen: its name and a hash of its content | step 7 |
| `document_definition.json`, `.yaml` | the report definition pinned to the study | step 7 |
| `report_definition.json` | (a report) a definition a person made for it | the Report definition page |
| `front_matter.json` | authors, contributors, publication details | Report setup |
| `deposit.json`, `efdr.json` | the supplemental files deposited with the report; the empirical false discovery rate | step 6 |
| `knowledge_base.json` | which knowledge base the genomic text was written from | step 9 |
| `animal_report.json` | **the data approval**: every animal traced across the files | step 8 |

### What was computed and written

| File | What it is | Written by |
|---|---|---|
| `_cache_<unit>_<hash>.json` | one unit of Process's work, named by a hash of its inputs. Same inputs, same name, so nothing is recomputed | step 9 |
| `bm2_<platform>.json` | **a results section**: its table rows, its text, and whether it is approved or out of date | step 9, 11 |
| the genomic sections, `summary.json`, `background.json` | the other sections, same shape | steps 9, 10 |
| `bmd_flags.json`, `bmd_reviews.json` | the benchmark doses the screen flagged; a reviewer's decision on each | step 9, 9c |
| `references.json` | the papers the genomic interpretation cites, as gathered at Process | step 9 |
| `sources.json`, `citations_placed.json` | sources and citations a person added by hand | Written sections |
| `citations_check.json` | the record of the last citation check | step 12 |
| `reference_verdicts.json` | a person's verdict on each reference and each citing sentence, and on the use for this chemical of a source that does not name it | step 13 |
| `reference_readings.json` | a model's reading of citing sentences against their source: a suggestion shown to the person validating, no verdict | step 13, when a person asks |
| `coherence_check.json`, `coherence_answers.json` | the last check of the report's sections against each other (what a model found, and the text it read), and a person's answer to each finding | Review, when a person asks |
| `chat/` | the conversations of the "Ask" panel about this study: each question with who asked it, each answer with what it cites | when a person asks |
| `narrative_runs/` | each run of a language model for a section: what it was given and what it wrote | steps 9, 10 |
| `session.duckdb`, `session_parquet/` | the study as database tables, for read-only questions in SQL | step 9 |

### History and people

| File | What it is |
|---|---|
| `history/<section>/` | every earlier version of a section, with why it was replaced. Also the withdrawn data approvals and earlier pins |
| `responsibilities.json` | which person is assigned each step of this study |
| `acts.jsonl` | one line per changing act that came through a front end: when, who, which step, about what |
| `meta.json` | settings of this study (which model writes which section, for instance) |
| `studies.json` | (a report) its member studies |
| `published_clone.json`, `published_content.json` | (a `_published` companion) a published book's content, held as a study so a generated report can be compared with it |

### Beside the studies

| | What it is |
|---|---|
| `sessions/_people.json` | the people of this installation |
| `sessions/_prompts/` | the prompt templates for model-written sections, versioned |
| `sessions/_partitions.json` | named groups of studies on the Bookshelf's shelf (a group and the studies in it) |
| `output/<id>/` | renderings and downloads. Made from the study, never read back as data |

## How a record is read and written

Every JSON record goes through one module, `common.session_files`:

- `write_json_file` writes the new content to `<name>.writing` and then swaps it
  into place in one move, so a save that is interrupted leaves the old file
  whole. The version before the save is kept as `<name>.previous`.
- `read_json_or` and `read_dict_or` read a record and, if it is damaged, fall
  back to `<name>.previous` and note that they did. The interface shows that note
  at the top of the study (`ui_api.record_problems`).
- `read_session_json` is the strict reader: a damaged file is an error.

So a file ending in `.previous` or `.writing` in a study's folder is the safety
copy of the record of the same name, not a record of its own.

## Three things worth knowing

- **Deleting a file changes the state.** Because state is derived, removing
  `animal_report.json` withdraws the data approval; removing
  `validation_report.json` sends the study back to "not checked". The steps do
  exactly this when an earlier step is redone. It also means a folder should not
  be tidied by hand.
- **The section files are where review lives.** Approval is a field in the section
  file, not a list kept elsewhere. Every write to a section file goes through
  `workflow.section_writes`, which refuses a machine's write over a section a
  person owns and files the replaced version under `history/`.
- **The caches can always be deleted.** `_cache_*` files are results that can be
  made again from the dataset. Nothing else in the folder can.
