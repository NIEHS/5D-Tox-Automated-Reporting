# ADR-0046: Statements of a report that contradict each other are found by a model and answered by a person

Date: 2026-12-14, amended 2026-12-15. Status: Accepted as a first step (built on the
maintainer's "proceed with everything"; he decided the gating on 2026-12-15).

## Context

The customer asked for "an overall integrity / coherence check when people are done"
(2026-12-09): several people edit a report, a person's change overrides what a model
wrote, and one section can come to say what another denies (the findings against the
discussion, the Summary against the results).

The checks that existed hold each sentence against the data (the writing rules) and
each citation against its source (ADR-0038, 0043, 0045). None holds one section
against another. Whether two sentences contradict each other is a question of
meaning: no rule decides it. `docs/plans/correctness-of-text-prep.md` describes the
full treatment (claims extracted, assertions by a person); this decision is a scoped
first step toward it, not that effort.

## Decision

1. **What is read** (`rendering/printed_text.py`). The report as it prints: the
   rendered text, cut at its headings into sections. Tables and the reference list
   are left out: the tables are held against the data by other checks, and a
   reference list states nothing. A report that cannot be shown yet (a study of it
   not processed) is not checked, by the citation check's own rule
   (`coherence_no_report_yet`).
2. **A model proposes** (`narrative/coherence_check.py`). One call, through the
   model policy (unpublished data go only to the gateway). It is asked for pairs of
   statements that cannot both be true, each with the section it is in and the words
   quoted. **A quote that is not word for word in its section is dropped**, so
   nothing is shown that the report does not say. What is kept is a *finding*.
3. **The record keeps what it was made on** (`coherence_check.json`): a hash of the
   text read. Whether the check still holds is derived on every read: `not_checked`,
   `out_of_date` (the text changed since), `agrees` (no finding), `disagrees`.
4. **A person answers each finding** (`coherence_answers.json`). Either the text is
   changed and the check run again, or the person records that the two statements
   stand as written, with the reason. An answer is kept under the finding's own
   identity (the two quotes), so it survives a later run that finds the same pair.
   An answer can be taken back.
5. **Publishing waits for the check, and for an answer to each finding**
   (`workflow.publish_checks`, check `coherence`). A report never checked
   (`coherence_not_checked`) or changed since its check (`coherence_out_of_date`)
   is not published, as with the citation check; a check that holds blocks while a
   finding has no answer (`contradictions_unanswered`). The check is the report's: a
   study of a report over several studies has none of its own. The model's finding
   is never a verdict: it is a question put to a person, as in ADR-0045.
6. **Where**: the Review page, above publishing (`ui_api/coherence.py`,
   `ui/src/modules/d1/Coherence.tsx`).

## Open (the maintainer's to confirm)

- Decided 2026-12-15 (the maintainer): publishing waits for the check to have been
  run on the report as it stands. What was given up: a model call is now a
  condition of every publication, so a gateway that is down stops a report from
  being published as final (it can still be rendered as a draft).
- **The model** is named in `narrative.coherence_check.MODEL`. Run once against the
  live gateway on the demo report (DTXSID1020431, 72 sections, 44 s): five findings,
  every quote in the text; three of substance (the Summary's lowest lung gene-set
  BMD against the Results' and the Abstract's), two a matter of counting (three
  gene sets named against four; six concentrations against seven with the control).
  How many false findings it raises over many reports is not known.

## Consequences

- A finding the model does not raise is not found: the check lowers the chance of a
  contradiction in print, it does not exclude one. The page says so.
- One call reads the whole report; a very long report may need to be read in parts.
- Two more record files in a report's folder, both outside what the report prints.
