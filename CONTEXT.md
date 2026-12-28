# 5dToxReport — Context

The single-context domain document for this repository (see
`docs/agents/domain.md`). It explains **what the application is for** and **how
that purpose drives the architecture** — the *why* behind the structure, not a
module-by-module catalog (the README has the operational view; `docs/adr/` has
the decision records this document points to).

---

## Purpose

The U.S. National Toxicology Program (NTP) runs a short, high-information assay
called the **5-Day Genomic Dose Response study in Sprague-Dawley rats**: a test
chemical is dosed at several levels for five days, and the response is measured
two ways at once —

- **apical endpoints** — the classic toxicology readouts (body weight, organ
  weights, clinical chemistry, hematology, hormones, tissue concentration), and
- **transcriptomics** — genome-wide gene-expression dose-response, reduced to a
  **benchmark dose (BMD)** per gene.

For each study, a toxicologist must turn that data into a **NIEHS biological
potency report** — a long, highly conventional document (the gold-standard
layout reference is *NIEHS Report 10*) with NTP-style statistical tables,
prose narrative sections (background, methods, per-organ findings,
interpretation, summary), and a transcriptomic interpretation that connects the
gene-level signals to the apical findings.

Writing one by hand is slow and error-prone, and the conventions (table
formats, footnote schemes, BMD classification rules, naming conventions) are
strict. **This application automates that report.** It accepts the raw analysis
artifacts — BMDExpress output files (`.bm2`) for apical endpoints and a
gene-level BMD CSV for transcriptomics — and produces a structured,
review-and-approve report a human edits and signs off on, section by section.

The intended user is a **toxicologist/report author**, not a programmer: the
system generates a draft, the author reviews/edits/approves each section, and
the result is exported for publication.

---

> **Module paths (2026-08-12, ADR-0013):** the code is organized into concern
> packages (`web_routes/`, `pipeline/`, `document_model/`, `rendering/`, `tables/`,
> `narrative/`, `genomics/`, `knowledge_base/`, `styling_export/`, `tooling/`).
> Bare module names below (e.g. `render_common.py`, `document_template.py`,
> `html_generator.py`) are package-qualified in code — see the package table in
> `CLAUDE.md` for which package each lives in. Imports are
> `from <package>.<module> import ...`; the app entrypoint is
> `python -m web_routes.background_server`.

## Domain glossary

Use these terms (and only these) when naming concepts in code, issues, tests,
and proposals. If a concept you need isn't here, that's a signal — either
you're inventing language the project doesn't use, or there's a real gap.

| Term | Meaning |
|------|---------|
| **Apical endpoint** | A whole-organism toxicology readout (body/organ weight, clinical chemistry, hematology, hormones, tissue concentration). Distinct from gene-level signals. |
| **BMD / BMDL** | Benchmark dose / its lower confidence bound — the dose producing a defined effect size. The report's central quantity, computed per apical endpoint and per gene. |
| **`.bm2`** | BMDExpress 3's Java-serialized project file. Carries apical dose-response results; parsed only through the Java layer. |
| **integrated.json** | The single, canonical dataset for one session, in BMDProject format. All report content reads from here (plus sidecar JSONs). See invariant 1. |
| **Sidecar** | A per-session JSON alongside integrated.json preserving per-animal metadata the pivot discards (Selection core-vs-biosampling, Observation Day, Terminal Flag, raw per-animal values). |
| **Excluded value** | A single apical value a study's package says was left out of the analysis, with its reason (ADR-0037). Named in an excluded-values file of the pool; left out of the pivot at conversion and kept, marked, in the sidecar. |
| **Source** | One record of something a report may cite (ADR-0038): a paper of the knowledge base, a public source of the Background, a boilerplate source of the definitions' library (`templates/sources.yaml`), or a source a person added. Identity is its DOI, else its address, else its words. |
| **Citation** | A place in text that cites a source by its record (`[[cite:<slug>]]`), never by a number. The numbers and the reference list are derived from what a presented report prints. How it is written (a superscript after the punctuation, as the books print them, or a bracketed number) is the definition's `citation_style`, for the document and per section. |
| **Citation check** | The act that reads a report as presented and records whether every citation names a source, every entry is complete and real, and nothing is cited by a typed number (ADR-0038). The publish gate waits for a check that holds and passed. |
| **Document tree** | The `DocNode` tree — the single source of truth for report structure: heading hierarchy, section order, positional table/figure numbering, platform→section mapping. See invariant 2. |
| **Component catalog** | The registry of document-component *types* (`render_capabilities.py`) — each type's capabilities (orientable, breakable, editable…), allowed children, required bindings, and content kinds. |
| **Template** | A YAML file in `templates/` that *authors* a report: which components, in what order, with what bindings. Instantiated into a `DocNode` tree at load time. |
| **Platform** | A data domain within a study (e.g. "Body Weight", "Clinical Chemistry", "Tissue Concentration", "Gene Expression"). Maps to one or more report sections via the tree. |
| **Apical vs Genomics** | The two halves of the report. Apical = programmatic tables from integrated.json. Genomics = KB-grounded, LLM-written transcriptomic interpretation. |
| **Knowledge base (KB)** | A named toxicogenomics database (genes, GO terms, pathways, papers, claims) built by a named **crawl query** (ADR-0034) and kept under `knowledge_bases/<name>/`. It *grounds* the genomics narrative in literature rather than model training data. A reader finds a study's knowledge base through `knowledge_base.registry.kb_for`, never by a path. |
| **Crawl query** | A YAML file in `crawl_queries/` that states what a crawl of the literature looks for; it drives every stage of the crawl and names the knowledge base that results. |
| **Pool** | The set of uploaded files for a session as they move through fingerprint → validate → integrate → process. The UI's phase is derived from what pool artifacts exist. |
| **Study parameter** | A fact of the study the computation needs (species, dose unit, duration…). Recorded in the data or stated in `study_design.json`; never assumed (ADR-0035). |
| **Method profile** | A versioned, immutable statement of the analysis settings of a published era (`profiles/`), pinned per study (ADR-0027). |
| **Era / document definition** | An era (`templates/eras/*.yaml`) is the format the published reports of a period share; a report's document definition is an era plus that report's alterations (ADR-0029). |
| **Safeguard / refusal** | A safeguard checks an act before the core step runs (`safeguards/`, ADR-0031). A refusal is its explained "no": a code in `safeguards.refusals`, raised as `StudyRefusal`, in words that address nobody. |
| **Person / assignment / act** | A person is a name on the list; a step of a study is assigned to a person; every changing request is recorded as an act of somebody (ADR-0044). Nothing is refused on account of who asks. |
| **Verdict** | A person's recorded decision on a reference, on a sentence that cites it (ADR-0043), or on the use for this chemical of a source that does not name it (ADR-0045), or on an unreliable estimate of potency (ADR-0033). Publishing waits for verdicts. |
| **Published companion** | A session named `<study>_published` that holds a published book's content, for comparing a generated report with the published one. Read-only to the workflow's acts. |
| **Narrative** | Prose for a section. Some narratives are LLM-generated (background, methods, genomics interpretation), some are programmatic/deterministic. A narrative the user has edited is **user-owned** and never silently recomputed. |
| **Render surface** | An output projection of the document tree. Four emitters exist, all over the shared IR (`render_common`): the in-app **HTML preview** and the **Overleaf LaTeX bundle** (both live HTTP endpoints), plus a **Word/OOXML `.docx`** deliverable (ADR-0008) and **BITS/JATS** XML for PMC/Bookshelf submission (ADR-0004); the latter two are built emitters, invoked offline rather than wired to a route. |

---

## How purpose shapes the architecture

Each architectural choice traces back to a property of the problem.

### The report is conventional and structural → the structure is data, not code

Because the report's organization is fixed by NIEHS convention (and must stay
faithful to it while we *intentionally* diverge in places), structure is
modeled explicitly as a **document tree** rather than scattered through the
renderers. A **template** (YAML) authors the tree against a **component
catalog**; an **instantiator** (`document_template.py`) builds the `DocNode`
tree and validates the template at load time (unknown type, illegal
containment, missing required binding → loud failure). Anything structural —
heading levels, section order, table/figure numbers — is *derived from the tree*
(numbers are positional, assigned by a tree walk), never hand-coded into a
renderer. This is the **document-component model** (ADR-0003).

Consequence: composing or customizing a report is **editing files** (a YAML
template + the catalog), not writing renderer code — there is deliberately no
separate admin-authoring tool.

### The data has one true form → one source of truth, never bypassed

A study's data arrives in several raw formats (`.bm2`, CSV, txt, xlsx) with
known pitfalls (a pivot that drops per-animal metadata). To keep every report
section consistent, all content reads from **integrated.json** (plus sidecars
for the metadata the pivot loses). Reading a raw file directly is forbidden; if
data is missing, the fix belongs in the integration step, not a bypass. (See
ADR-0001: the BMDProject schema acts as a *load barrier* — bad data fails at the
boundary, not deep in a table builder.)

### Many audiences, one document → N render surfaces over one model

Different audiences need the same report in different forms: the author needs a
fast in-browser **HTML preview**; the committee-review artifact is an
**Overleaf-ready LaTeX bundle** (`report.tex` + class file + `figures/`);
Word-driven reviewers need a **`.docx`** they can track-change; PMC/NCBI
Bookshelf needs **BITS/JATS** XML. Every one of these is a *projection of the
same `DocNode` tree*. The emitters (`html_generator.py`, `latex_generator.py`,
`docx_generator.py`, `jats_generator.py`) are thin **emit** layers over a shared
semantic **IR** (`render_common.py`): one tree walk (`walk_tree`, owned by
`document_tree`) and a markup-free *plan* per node type that decides *what* to
render; each emitter decides only *how* (its markup and escaping). This is the
**ADR-0006** thesis, generalized in its Amendment 1: the surfaces are not just
deduplicated, they are *provably describing the same study* because they read one
description — drift between them would be a **semantic inconsistency**, not a
code smell.

Parity is enforced structurally, not by convention. A node-type registry
(`RENDERABLE_NODE_TYPES`) fails at **import** if a registered type lacks an
emitter on the HTML, LaTeX, or Word surface (`assert_dispatch_covers`), and a
cross-surface semantic-parity test asserts the surfaces *and* the IR agree on the
same facts (table/figure numbers, BMD endpoints). Underneath, assembly parity
still holds — content is assembled into the data dict the same way for both the
web/preview path (`marshal_export_data`) and the session-export path
(`load_session_data`).

The four surfaces differ in **how far into the pipeline they sit**, not in what
they read:

- **HTML** (`html_generator.py`) and **LaTeX** (`latex_generator.py`) are **live
  HTTP endpoints** — `/api/preview-latex-html` and `/api/export-overleaf-bundle`
  (plus `/api/compile-pdf`, which compiles the LaTeX bundle locally with `tect`
  for an in-app truth-check, ADR-0007).
- **Word/OOXML** (`docx_generator.py`, **ADR-0008**) is a native third emitter
  and a one-way OUTPUT surface — Word is never a source of truth for structure.
  It shares the same IR and import-time parity coverage but is invoked offline
  (regeneration script + tests), not yet wired to an export route. Its one
  deliberate divergence is mechanical, not semantic: Word is an object model, so
  handlers *mutate* a python-docx `Document` rather than accumulate markup
  strings.
- **BITS/JATS** XML (`jats_generator.py`, **ADR-0004**) is the fourth projection,
  for PMC/Bookshelf submission — a *projection only*, the model already carries
  what it needs. As of 2026-08-10 it targets a **BITS `<book>`** (the reports are
  books on NCBI Bookshelf, not journal articles); the article-`<article>` path is
  kept alongside it. Validation is offline — a vendored NLM/PMC **StyleChecker**
  transform and a vendored **BITS DTD** gate, run in-process — because a BITS book
  goes through NCBI's manual Bookshelf QA rather than the article Previewer.

### The transcriptomic interpretation must be credible → it is KB-grounded

A genomics narrative that hallucinated pathway claims would be worse than
useless. So the interpretation step queries the study's **knowledge base**
(a named one, resolved by `registry.kb_for`) — pathway/GO enrichment, organ signatures, paper-derived claims —
and feeds that structured, literature-grounded context to the LLM. The KB schema
is a cross-project contract. Apical narratives, by contrast, are largely
deterministic; knowing **which sections are LLM vs programmatic** is essential
before changing any of them.

### The author is the authority → generated content is a draft, edits are owned

Every section follows **generate → review → edit → approve**. Once a user edits
a narrative, it becomes **user-owned**: it is never silently recomputed when
upstream inputs drift (e.g. a re-analysis changes a gene hash). Regeneration is
an explicit, opt-in action that clears the user's override. Approved content is
persisted and restored across reloads.

### `.bm2` is a Java format → a subprocess boundary, not a port

BMDExpress 3's serialization and its Williams/Dunnett statistics live in Java.
Rather than reimplement them, the app invokes pre-compiled Java helpers
headlessly via subprocess. This boundary has its own traps (serialization
ordering, transient vs persisted fields) documented for anyone who crosses it.

---

## Invariants (apply to all work)

These three rules hold regardless of what you're changing. They are the load-
bearing version of the sections above.

1. **integrated.json is the single source of truth.** All report content reads
   from integrated.json + sidecars. Never bypass to read raw `.bm2`/`.txt`/
   `.csv`/`.xlsx`. Missing data → fix the integration step.

2. **The document tree drives all structure.** Heading hierarchy, section order,
   table/figure numbering (positional, never user-provided), and platform→
   section mapping all come from the `DocNode` tree. Nothing structural is
   hardcoded in a renderer.

3. **UI phase is derived, never imperatively set.**
   `workflow.phases.derive_phase(artifacts)` examines which artifacts exist and
   returns the phase; `workflow.engine.WorkflowEngine(dtxsid).state()` serves it
   with the legal actions, and code dispatches on the result. The rule covers
   every derived state: section readiness, guards, currency, the publish gate.
   (A transient "in progress" state belongs to a front end alone.)

---

## Decision records

Read the ADR that touches the area you're about to work in. If your change
contradicts one, surface it explicitly rather than silently overriding.

| ADR | Decision |
|-----|----------|
| [0001](docs/adr/0001-bmdproject-schema-as-load-barrier.md) | The BMDProject schema is a load barrier — validate at the data boundary. |
| [0002](docs/adr/0002-decompose-api-process-integrated.md) | Decompose the `api_process_integrated` god function into labeled layers. |
| [0003](docs/adr/0003-document-component-model.md) | Composable document-component model — catalog + data-driven template + instantiated tree + sub-addressable content. |
| [0004](docs/adr/0004-bits-jats-export-surface.md) | BITS/JATS as a third export surface for PMC/Bookshelf — a projection of the model, not a parallel one. |
| [0005](docs/adr/0005-overleaf-round-trip-content-sync.md) | Overleaf round-trip: committee edits in Overleaf reconcile back into the content model via stable per-node anchors, with the author in the middle. |
| [0006](docs/adr/0006-unify-html-latex-renderers.md) | Unify the HTML/LaTeX renderers behind one semantic IR (`render_common`) + a shared `walk_tree`; both surfaces are thin projections, with parity enforced by a node-type registry and a cross-surface parity test. |
| [0007](docs/adr/0007-in-app-html-and-pdf-preview.md) | In-app preview: a live HTML view + an on-demand PDF view compiled locally from our own LaTeX (`tect`), side-by-side with a reference PDF — fewer Overleaf round trips, no new renderer. |
| [0008](docs/adr/0008-docx-render-surface.md) | Word/OOXML `.docx` as a third emitter over the shared IR — a one-way OUTPUT surface (Word is never a source of truth), with import-time parity coverage. |
| [0009](docs/adr/0009-complete-the-layout-style-vocabulary.md) | Complete the shared `layout_style` vocabulary so a Word/`.dotx` template can drive per-block typography on every surface. *(Proposed.)* |
| [0010](docs/adr/0010-semantic-type-vocabulary-system.md) | A descriptive semantic-type vocabulary reconciling the component catalog with Word named-styles/`basedOn`. *(Proposed; Phase 0 landed.)* |
| [0011](docs/adr/0011-lossless-canonical-dotx-layer.md) | A lossless canonical `.dotx` styling layer — a conservation law with hard-fail, so styling round-trips without silent loss. *(Proposed.)* |
| [0012](docs/adr/0012-semantic-figure-content-type.md) | A first-class semantic `figure` content type. *(Proposed; implemented alongside the vocabulary work.)* |
| [0013](docs/adr/0013-package-layout.md) | Restructure the flat module root into 10 concern packages. *(Accepted; implemented 2026-08-12.)* |
| [0014](docs/adr/0014-ui-agnostic-workflow-engine.md) | Extract a UI-agnostic `workflow/` engine (derived phase, legal actions, steps) so every front-end is a thin driver. *(Implemented 2026-08-16; authoring-stance framing amended by ADR-0018; version model ratified by ADR-0020.)* |
| [0015](docs/adr/0015-label-and-guard-model.md) | Label + guard model: facts humans assert, consequences the system derives (open label set, protection guard, currency). *(Accepted 2026-08-16; content-store convergence deferred.)* |
| [0016](docs/adr/0016-canonical-query-substrate.md) | A canonical per-session `session.duckdb` query substrate + read-only SQL, with rendering domains as the north star. *(Proposed; version framing narrowed by ADR-0020 — substrate + domain seam kept, coexisting-versions dropped.)* |
| [0017](docs/adr/0017-content-provenance-data-classification.md) | Classify a file's dataType by content + provenance (the xlsx is the anchor), not by filename. *(Accepted; increments 1 + D done in bmdx-pipe.)* |
| [0018](docs/adr/0018-app-is-not-an-editor.md) | The app is not an editor: generate, preview, provisionally approve, round-trip; human authoring is external (Word/Overleaf). *(Accepted 2026-09-11; governing model.)* |
| [0019](docs/adr/0019-metadata-vocabulary-policy.md) | Metadata is the classifier of data: an explicit vocabulary + per-field provenance→authority policy, read from the data where present, inference as declared fallback. *(Proposed.)* |
| [0020](docs/adr/0020-one-evolving-report-not-a-version-tree.md) | One evolving report with history, not a tree of coexisting versions — settles ADR-0014 vs ADR-0016; keeps 0016's substrate + rendering-domain seam, drops "a version is a rendering domain." *(Accepted.)* |
| [0021](docs/adr/0021-three-concerns-data-content-rendering.md) | Three concerns — processing, content preparation, rendering — with content prep as an eager, separated step; the content→surface IR interface declined (YAGNI). *(Accepted.)* |
| [0022](docs/adr/0022-session-interpretation-chat.md) | Session interpretation chat: a tool-using, knowledge-graph-grounded assistant over one session's data and report; citations verified post-answer; exploratory only (ADR-0018). *(Accepted 2026-09-21.)* |
| [0023](docs/adr/0023-figure-provenance-boundary.md) | Figure provenance boundary: data-figures MUST be constructed from study data (no upload path), authored-figures (diagram/artwork) are supplied via the freeform channel; enforced by disjoint source channels, not inspection; a future AI-artwork tool stays on the authored side. *(Proposed 2026-09-23.)* |
| [0024](docs/adr/0024-data-definitions-as-declarative-artifacts.md) | Data definitions become first-class declarative artifacts (fields/units/identity/validation/metadata), not hardcoded `_PLATFORM_PATTERNS`; novel data flows into the one `integrated.json`; sequenced format → pipeline consumption → UI (admin route behind the existing obscurity gate, last). Prerequisite for the annotated-chart tool (ADR-0023). *(Proposed 2026-09-23.)* |
| [0025](docs/adr/0025-bits-profile-as-structural-grammar.md) | The document grammar is a BITS profile; provenance is a binding attribute of a node, not a separate structure. |
| [0026](docs/adr/0026-typed-claim-graph-checked-against-ontologies.md) | The literature's claims become a typed graph, and narratives are checked against it. |
| [0027](docs/adr/0027-pinned-method-profiles.md) | Analysis methods are versioned, immutable **method profiles** (closed list of settings that differ between published eras, registered implementations, no code), pinned per study; resolved defaults → profile → study overlay with per-value source; footnotes/methods text rendered from resolved values; `.bm2` `analysisInfo` checked against the profile at ingest; each profile validated by a published reference report; correctness fixes are never profile settings. *(Proposed 2026-10-02.)* |
| [0028](docs/adr/0028-yaml-is-a-bits-profile-one-to-one.md) | The structure YAML corresponds one-to-one with the published BITS book: each element of a book has one YAML counterpart. |
| [0029](docs/adr/0029-report-document-definitions.md) | Each report has a **document definition**: an era base (`templates/eras/`) plus that report's alterations (`studies/<DTXSID>/document.yaml`). A difference between reports is a definition, never a renderer change. |
| [0030](docs/adr/0030-bmds-2-7-engine-under-wine.md) | The BMDS-era apical engine is NTP's own BMDS 2.7 package, run under Wine. *(Engine off until the real `msvcrt.dll` is supplied.)* |
| [0031](docs/adr/0031-safeguards-idiot-proofing-as-a-layer.md) | **Safeguards**: the idiot-proofing is a layer of its own (`safeguards/`). Front ends call `safeguards.guarded`, which checks the act and then calls the core step; a refusal is explained. Core packages never import it; the notebook calls the core unguarded. |
| [0032](docs/adr/0032-study-workbooks-drive-the-data.md) | The study workbooks (`.xlsx`) drive the data: they are primary for metadata and structure, and a contradiction with another file is a finding of the file check. |
| [0033](docs/adr/0033-urep-is-a-reviewers-decision.md) | An unreliable estimate of potency (UREP) is a reviewer's decision: the screen flags a BMD far below the lowest dose, a person decides, and publishing waits for the decision. |
| [0034](docs/adr/0034-named-crawl-queries-and-knowledge-bases.md) | Named crawl queries make named knowledge bases: the query YAML (`crawl_queries/`) drives every stage of a crawl, and every reader resolves its knowledge base through `knowledge_base.registry.kb_for`. |
| [0035](docs/adr/0035-study-parameters-are-recorded-or-stated.md) | Every study parameter is recorded in the data or stated in `study_design.json`; none is assumed. A parameter neither recorded nor stated is a refusal, not a default. |
| [0036](docs/adr/0036-the-report-states-the-computation-that-ran.md) | The report states the computation that ran: one record of the apical BMD method feeds the Methods text and the tables' footnotes. |
| [0037](docs/adr/0037-excluded-values-are-data.md) | The values left out of the apical analysis are data: the package names each value and why (`measurement problem`, `unrelated illness`, `as published`), the conversion leaves it out and marks it in the sidecar, the table and the Methods say so. No outlier test decides a value. Body weights by study day are listed in the BMD summary. *(Accepted 2026-11-20.)* |
| [0038](docs/adr/0038-citations-are-records-and-the-list-is-derived.md) | Sources are records and text cites them by record; the numbers and the reference list are derived from what a presented report prints (so only cited sources are listed, each once); boilerplate sources live in the definitions' library; the citation check is an act with a record and the publish gate waits for it. *(Accepted 2026-11-20.)* |
| [0039](docs/adr/0039-the-background-is-written-from-the-documents-an-author-consults.md) | The Background is written from the documents an author consults (the public sources named for the chemical), each kept as a source record. |
| [0040](docs/adr/0040-what-no-data-file-records-arrives-as-a-file.md) | What no data file records arrives as a file: a study fact or a report definition is brought in like any other file and read by the file check. |
| [0041](docs/adr/0041-data-deposited-only-as-a-pdf-is-read-from-the-pdf.md) | Data deposited only as a PDF is read from the PDF, by the file check, and compared with the other files of the package. |
| [0042](docs/adr/0042-a-study-teams-benchmark-dose-analyses-are-combined-when-brought-in.md) | A study team's benchmark dose analyses (a non-genomic BMDExpress project among the study's files) are combined when brought in: attached to the study's own endpoints, and read by everything that reads an analysis. The files brought in decide what a report is written from; an old study is processed as a new one. |
| [0043](docs/adr/0043-a-person-validates-each-reference-and-each-sentence-that-cites-it.md) | A person validates each reference and each sentence that cites it; the verdicts are records, and publishing waits for them. |
| [0044](docs/adr/0044-people-are-named-steps-are-assigned-acts-are-recorded.md) | People are named, steps are assigned, acts are recorded; nobody is refused. There is no access control: a name is picked, and the record says who did what. |
| [0045](docs/adr/0045-a-source-that-does-not-name-the-test-article-is-asked-about.md) | A source gathered for the Background, or added by a person, that names the test article nowhere carries a third verdict (rightly cited for this chemical, with the reason); a model's reading of the citing sentences against the source is a suggestion, never a verdict. |
| [0046](docs/adr/0046-statements-that-contradict-each-other-are-found-by-a-model-and-answered-by-a-person.md) | Statements of a report that contradict each other across sections are found by a model, shown only when quoted word for word, and answered by a person (changed, or standing as written with the reason); publishing waits for the check to hold on the report as it stands and for an answer to each finding. |
| [0047](docs/adr/0047-the-steps-of-a-study-run-through-in-one-act-decide-nothing.md) | The steps of a study and of its report can be run through in one act (check, combine, Process; then the Background where none is written, the citation check, the check of the sections against each other, the Word file as a draft): each is the act its page uses, the run stops at the first refusal, and it gives no person's word. |
| [0048](docs/adr/0048-the-metadata-rules-are-served-to-other-applications.md) | The metadata rules (vocabularies, identifier formats, the authority order between a record, a statement and a guess) are stated once (`bmdx_pipe.metadata_authority`) and served with no study behind them (`metadata_service`), for BMDExpress Web Edition. |

> **Note (2026-05):** the report's output pivoted from Typst/PDF to
> **LaTeX/Overleaf** + the HTML preview; Typst/PDF is no longer a surface. A
> vestigial `report.typ` remains on disk as a historical artifact but is dead —
> no live code compiles it.
>
> **Note (2026-08):** there are now **four** render surfaces (HTML, LaTeX, Word,
> BITS/JATS), all projections of the one `DocNode` tree via the `render_common`
> IR. The BITS surface targets a NCBI Bookshelf **`<book>`** (ADR-0004), and the
> newer ADRs (0007–0012) extend the model with a local-compile preview, the Word
> surface, and a semantic styling vocabulary.
