# 4. The document side

From computed results to a report: how the structure is declared, how tables and
text are made, how the outputs are rendered. [Back to the guide](README.md).

## The idea

A report is described three times over, and the three are kept apart:

| | What it is | Where |
|---|---|---|
| **Structure** | which sections, in what order, under which headings | a tree, built from YAML definitions (`document_model/`, `templates/`) |
| **Content** | each section's table rows and text | the section files in the study's folder, made by `tables/`, `narrative/`, `genomics/` |
| **Appearance** | Word, LaTeX, HTML or Bookshelf XML | four emitters in `rendering/` that walk the same tree |

A change to what the report says is a content change. A change to which sections
it has is a definition change. A renderer is changed only when all reports
should look different. Keeping to this is most of what "coherent" means on this
side.

## The definition

`document_model.document_definition` (ADR-0029). A definition is a YAML file
under `templates/`:

```
templates/niehs-5day-report.yaml        the base grammar: every section a report of this kind can have
templates/eras/ntp-rr-2018.yaml         an era: the format the published reports of a period share
templates/eras/niehs-2022.yaml
templates/eras/niehs-2023.yaml
templates/eras/niehs-2026.yaml
templates/eras/niehs-proposed.yaml      the proposed standard, the default for a new report
templates/studies/<DTXSID>/document.yaml   one report: `extends:` an era, then how it differs
```

A definition that `extends` another states only its differences: a list of
`changes` (set a field on a node, remove a node, add one), and blocks merged
over the base's (`phrasing`, `book_meta`, `organ_descriptions`, `dose_terms`, the
knowledge base to read). Each era file also states its own names (`names:`).

Two rules follow, both the maintainer's:

- A difference between two published reports is expressed in a definition, never
  by a special case in a renderer.
- No fact about a report is written into the code. It comes from the data or
  from a definition.

A study pins its definition (`document_model.definition_pin`), as it pins its
method. A person can also make a definition for a study in the interface or
bring one in as a workbook (`document_model.session_definition`,
`pipeline.report_definition_file`).

## The tree

`document_model.document_template` reads a definition and builds the **document
tree**: a tree of `DocNode` objects (`document_model.document_node`), one per
part of the report, down to each table and figure.
`document_model.document_tree` holds the structure rules.

What the tree decides, and nothing else may:

- the heading hierarchy and the order of sections;
- table and figure numbers. They are positions in a walk of the tree, so
  removing a section renumbers what follows, in every output at once;
- which platform's data goes in which section.

`document_model.render_capabilities` is the **catalog of component types**: for
each kind of node, what it may contain, whether it may be turned sideways or
broken across pages, what role it plays in a Bookshelf book, and how its content
is produced (by code, by a model, authored by a person, or derived). The roles
and what may nest under what are copied from the BITS standard, not invented
(ADR-0025, ADR-0028).

Other modules here: `document_model.phrasing` (the wording a definition declares for sentences
code writes), `document_model.vocabulary` and `layout_style` (named styles and fonts),
`cover_layouts`, `document_model.filters` and `view_config` (a view of a report limited to
some organs, sexes or assays), `workflow.section_catalog` (the tree as the list
of sections a person reviews).

## Tables

One builder per kind of table, in `tables/`:

| Module | Table |
|---|---|
| `body_weight_table` | body weights |
| `organ_weight_table` | organ weights, absolute and relative |
| `clinical_pathology_table` | clinical chemistry, hematology, hormones |
| `tissue_concentration_table`, `blood_tissue_concentration_table` | internal concentrations |
| `sample_counts_table` | the counts in Materials and Methods |
| `tables.toxicokinetics` | the internal dose assessment |
| `table_builder_common` | what they share: reading the dataset, means and errors, the statistical marks, footnotes |
| `display_precision`, `tables.units` | how many decimals a row prints; units as the data record them |
| `row_sources` | for a printed row, the dataset endpoints it was built from. This is how a table value is followed back to its files |

A builder reads the dataset and the files beside it, never a raw study file. Its
output is rows of plain values; it knows nothing of Word or LaTeX. The benchmark
dose summary is assembled in `pipeline.processing_helpers`. The memory note
`expertise_ntp_statistics.md` has the business rules (which columns, which
footnotes, when a value is not reported).

## Text

Who writes what (`workflow.content_origin`):

| Section | Written by | Module |
|---|---|---|
| Apical results prose (one per platform) | **code**, from the table rows | `narrative.unified_narrative` |
| Gene set and gene results | **code**, in the books' own sentences | `rendering.genomics_results`, `genomics.gene_bodies` |
| Abstract paragraphs | **code**, from the results | `narrative.abstract_summary` and its `abstract_apical`, `abstract_genomics`, `abstract_methods`, `abstract_pk` |
| Materials and Methods | **code** for the subsections built from the data and from the record of the computation (`methods_design`, `methods_analysis`); a **model** for the rest (`methods_prompt`). Reviewed as model-written | `methods_design`, `methods_analysis`, `methods_prompt`, `methods_extract` |
| Background | a **model**, from the public documents an author consults, each kept as a source | `narrative.background_writer`, `agency_sources`, `source_fetch` |
| Summary | a **model** words facts that code chose | `narrative.report_summary`, `summary_llm` |
| Apical benchmark dose narrative | a **model** | `narrative.apical_bmd_llm` |
| Genomic interpretation, per organ and sex | a **model**, grounded in the knowledge base | `narrative.genomics_llm`, `narrative.interpret` |

The distinction matters after a reprocess. Code-written text follows the new
numbers by itself. Model-written text is rewritten, marked as changed, and must
be approved again before the report can be published.

Around the writers:

- `narrative.prompt_templates`, `prompt_workshop`, `pipeline.prompt_store`: a
  section's prompt is a versioned file a person can improve, and every run is
  kept with what the model was given.
- `narrative.model_policy`: which models may receive a study's data.
- `styling_export.llm_endpoints`, `llm_helpers`: the connection to the gateway.
- `narrative.chat_agent`, `chat_tools`: the chat about a study (ADR-0022).

## Sources and citations

ADR-0038, in three modules:

- `narrative.sources`: every source is a record with a stable short name (a
  *slug*). Text cites it as `[[cite:<slug>]]`, never as a number. Sources come
  from the knowledge base, from the public documents of the Background, from the
  definitions' library (`templates/sources.yaml`), or from a person.
- `rendering.citations`: the numbers and the reference list are worked out from
  the report as it is printed. A source nothing cites is not listed; a view with
  fewer sections has a shorter list. Same rule as table numbers.
- `rendering.citations_validate`: the citation check. `narrative.source_lookup`
  asks the DOI system and the sources' addresses whether each is real.

Then the part no check can make: `rendering.reference_verdicts` keeps a person's
verdict on each reference and each sentence citing it (ADR-0043). A source
gathered for the Background, or added by a person, is also searched for the
names of the test article (`rendering.reference_chemical`: its entry and the
text the writer was given of it); one that names it nowhere carries a third
verdict, whether it is rightly cited for this chemical. A model can be asked to
read the citing sentences against the source (`narrative.citation_reading`);
what it says is shown as its reading and is no verdict (ADR-0045).

Last, the sections against each other. `narrative.coherence_check` gives a model
the report as it prints (`rendering.printed_text`: the text cut at its headings,
tables and references left out) and asks for pairs of statements that cannot
both be true. A pair is kept only when both quotes are in the text word for
word. A person answers each: the text is changed and the check run again, or
the statements stand as written, with the reason (ADR-0046).

## Rendering

```
  the study's folder ──▶ load_session_data ──▶ report data ─┐
                         (rendering.latex_export)           │
                                                            ▼
  the definition ──▶ document tree ──▶ render_common (WHAT to print, no markup)
                                              │
              ┌──────────────┬────────────────┼──────────────────┐
              ▼              ▼                ▼                  ▼
       html_generator  latex_generator  docx_generator    jats_generator
          (preview)      (Overleaf)        (Word)        (Bookshelf XML)
```

- `rendering.report_data`, `report_data_overlays`, `report_data_toc` and
  `latex_export.load_session_data` gather a study's content into one dictionary.
  Whatever a study lacks stays as a visible "[pending]" line, so a gap shows on
  the page.
- `rendering.render_common` decides, for each node, what is printed: which rows,
  which paragraphs, which footnotes. It produces no markup. This is the shared
  half; it exists so the four outputs cannot drift apart.
- The four emitters turn that into their format. They differ in markup only.
- `rendering.preview_surface.render_preview(id, surface)` is the one door a front
  end uses. `rendering.kept_render` keeps a rendering until anything it was made
  from changes.
- `rendering.report_compose` puts several studies into one report.

The Bookshelf output has more behind it, because it is the deliverable:
`bits_book` (the report as a BITS `<book>`), `bits_bundle` (as the Bookshelf holds
it), `rendering.bookshelf_preview` and `bookshelf_landing` (a faithful picture of how the
Bookshelf will show it), `jats_stylecheck` (the publisher's own checker, offline).

Comparing a generated report with the published one: `rendering.bits_compare`,
`bits_compare_tables`, `rendering.published_clone`; and `tooling/report_compare.py`.

## The largest files here

| File | Lines |
|---|---|
| `rendering/docx_generator.py` | ~2,750 |
| `rendering/render_common.py` | ~2,370 |
| `rendering/latex_generator.py` | ~2,220 |
| `narrative/unified_narrative.py` | ~1,850 |
| `rendering/html_generator.py` | ~1,820 |
| `document_model/document_template.py` | ~1,780 |

The emitters are long because each output format has many small rules. They are
long in a plain way: one function per kind of node.
