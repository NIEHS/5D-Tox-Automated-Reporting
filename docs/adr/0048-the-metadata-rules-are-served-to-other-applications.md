# ADR-0048: The metadata rules are served to other applications

Date: 2026-12-28. Status: Accepted as built (the maintainer's direction of 2026-12-28: BMDExpress
Web Edition is to use this project's metadata system, as a Python service that is "a separate
subset of the rlm-bmdx service", kept in this repository; validation and authority, no inference).

- **Related:** [ADR-0019](0019-metadata-vocabulary-policy.md) (metadata classifies data: a
  vocabulary, and per field a provenance that sets its authority),
  [ADR-0032](0032-study-workbooks-drive-the-data.md) (the study workbooks first; a contradiction
  is refused), `bmdx_pipe.metadata_authority`, `metadata_service/`, `ui_api/vocabularies.py`.

## Context

BMDExpress Web Edition (a Java application) lets a person describe an experiment when its data
is brought in, and change the description later. It had its own rules: the vocabulary file of
the BMDExpress library, which has drifted from this project's (31 organs, "in silico", the
inhalation means, two mouse strains), free text where this project allows only a vocabulary's
terms, no record of where a value came from, and the last edit winning.

This project's rules were the reference, but they could not be called from outside: the
vocabulary is a Python table, the authority order was written into the integration of a study's
files (workbook, then a person's approval, then the model), and every route that touches
metadata is about a study session.

## Decision

1. **The authority order is stated once, for any source** (`bmdx_pipe.metadata_authority`).
   Three levels: *recorded* (a study workbook, a data file's metadata header, a fact the data's
   content fixes), *stated* (a person's word), *inferred* (a guess). A higher or equal authority
   replaces a value and becomes its source; a statement that differs from a record is refused;
   two records that differ contradict each other; a guess never replaces a statement or a
   record; only a person's statement clears a value, and never a recorded one; a refused
   statement changes nothing. A field of no known source has the least authority.
2. **A service with no study behind it serves the rules** (`metadata_service`,
   `python -m metadata_service --port 9400`): the vocabularies and identifier formats exactly as
   the interface's fields get them, and one call that checks fields from a source and lays them
   over a description. It keeps nothing. Its refusals are this project's (`facts_invalid`, and
   `facts_contradict_record`, which is `facts_contradict_workbook` for any record).
3. **Nothing is copied.** The service calls the functions this project uses. An application
   that calls it keeps no vocabulary and no rule of its own; when the service cannot be reached,
   it does not fall back to a weaker rule: describing an experiment waits.
4. **No inference is served.** A caller that wants a guess makes it itself and sends it as
   "inferred"; the order then holds it below every statement and record.

## Consequences

- The Web Edition's vocabulary is this project's, by reading it; the two can't drift.
- Provenance has to be kept by the caller with the description. The Web Edition keeps it in the
  `.bm2`, on the experiment's description (a field added to the BMDExpress library's class).
  This project keeps it in `integrated.json` (`_meta.metadata_provenance`).

## Open

- **The integration does not yet call `metadata_authority`.** Its own steps
  (`apply_described`, `_apply_approved_metadata`, `pipeline.study_design.apply_design_fields`,
  `safeguards.inputs.workbook_contradictions`) hold the same order for the workbook; they were
  left as they are, so nothing a study's report depends on changed with this ADR. Moving them
  onto the one function is the next step.
- **Two homes for provenance.** A `.bm2` the Web Edition wrote carries its provenance on each
  description; this project does not read it into `_meta.metadata_provenance` yet.
- **The BMDExpress library's own vocabulary file** still differs from this project's. The Web
  Edition no longer reads it for a person's entries, but the library's reader of a data file's
  header does.
