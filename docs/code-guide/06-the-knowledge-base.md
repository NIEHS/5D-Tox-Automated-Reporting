# 6. The knowledge base

How the literature becomes a database, and how the genomic interpretation reads
it. [Back to the guide](README.md).

## Why it exists

A language model asked to interpret a list of genes will write something
plausible whether or not the literature supports it. So the model that writes
the genomic interpretation is given a catalog of papers and claims drawn from a
database, and told to cite nothing outside it. The database is the **knowledge
base**. It is a separate production line from a study: it is built from the
literature, not from study data, and one knowledge base serves many reports.

## The pieces

```
  crawl_queries/<name>.yaml          the recipe, as text a person edits
            │
            ▼   knowledge_base.run_crawl   (python -m tooling.run_crawl <query> --as <name>)
  knowledge_bases/<name>/
      crawl/                         papers, citation edges, extractions, consensus, annotations
      kb.duckdb                      the database
      manifest.json                  what made it, whether every stage ran, what it can answer
            │
            ▼   knowledge_base.registry.kb_for(study)
  the genomic interpretation, the session chat, the references
```

- A **crawl query** (`knowledge_base.crawl_queries`) is the whole recipe: what to
  search for, how to judge a paper's relevance, what to extract from each paper,
  what to count, what to crawl next, what to annotate. Nothing in the code knows
  the topic. `crawl_queries/baseline.yaml` is the toxicogenomics query behind the
  knowledge base of May 2026, written out in full. Saving over a query archives
  the old text first.
- A **knowledge base** (`knowledge_base.registry`) is what one run of one query
  produced. It has a name, it is never changed once finished, and its name is
  never reused. Its manifest records the query's text and hash, each stage's
  outcome, and its *capabilities*: what it can answer (papers, claims, genes,
  organs, GO, pathways), worked out from the tables it actually holds.
- `knowledge_bases/DEFAULT` names the one a report reads when its definition
  names none.

## The stages of a crawl

`knowledge_base.run_crawl`. Each stage reads its own section of the query; a
stage whose section is absent is skipped.

| Stage | Module | What it does |
|---|---|---|
| crawl | `knowledge_base.citegraph` | Starts from seed papers and searches, follows citations through Semantic Scholar, scores each paper's relevance, and stops when new papers stop adding anything or the budget is spent. |
| fulltext | `knowledge_base.fulltext` | Fetches open full text where it can be had. |
| extract | `knowledge_base.extract` | A model reads each paper (abstract, or full text) and fills the fields the query asks for: genes, organs, claims. |
| consensus | (in `knowledge_base.run_crawl`) | Counts one field across all papers, so the genes most often reported stand out. |
| follow-on | `entity_crawl` | A second crawl seeded from what the consensus found, then fulltext, extract and consensus again. |
| annotate | `knowledge_base.annotate` | GO terms and pathways for the genes. |
| build | `build_db` | Writes the database. |

The manifest marks each stage as ran, skipped, could not run (and why), failed,
or not run. A knowledge base is *complete* only when every stage the query asks
for ran.

## The readers

- `knowledge_base.registry.kb_for` is the one way to find which knowledge base a
  study reads: the definition's `knowledge_base:`, else the default. Nothing in
  the code names a database path.
- `knowledge_base.toxkb.ToxKBQuerier` is the set of typed questions asked of the
  database (papers for a gene, claims for an organ…). Its tables are a contract:
  other code depends on their columns. The memory note
  `expertise_knowledge_base.md` has the schema.
- `knowledge_base.browse`, `knowledge_base.bibliography`: reading a finished knowledge base to
  look at it. The interface's knowledge base pages use these.
- `knowledge_base.enrichment_stats`: the over-representation statistics.

## How the interpretation uses it

`narrative.genomics_llm`, for one organ and sex:

1. `narrative.interpret` runs the deterministic part: it ranks the gene sets and
   genes and draws a numbered catalog of papers from the knowledge base;
2. the prompt gives the model that catalog and forbids citing outside it;
3. the model writes. Whether a citation a model wrote points at a source it was
   given is decided in one place, `narrative.citation_check`, which the
   reference builder and the other writers use;
4. the result is kept in the study's folder, with the record of what the model
   was given.

`pipeline.kb_currency` handles a change of knowledge base: the interpretations
written from the old one are set aside under `history/` (not deleted) and their
sections are marked out of date, so Process writes them again and a person
approves them again.

## Two safeguards particular to this

`safeguards.knowledge`:

- A report may only be assigned a knowledge base that is finished and that can
  ground the interpretation. One built from a query that extracts no genes
  cannot, and assigning it is refused with what it lacks.
- A crawl's searches go to a public service. A search about a gene says nothing
  of a study; a search naming a test article beside genes would tie the two
  together. So a crawl names no test article, and a test-article crawl names no
  gene. A query that breaks this is refused when saved and when run.

## What is old here

`knowledge_base/retired/` holds the crawl scripts that built the May 2026
knowledge base before queries were named files. They are kept as the record of
how the baseline was made and are not run. `enrichr_client` and
`enrichr_analysis` talk to an outside enrichment service that is switched off,
because it would send study genes to a public server.
