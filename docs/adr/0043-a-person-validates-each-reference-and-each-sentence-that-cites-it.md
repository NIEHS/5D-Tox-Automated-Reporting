# ADR-0043: A person validates each reference and each sentence that cites it

Date: 2026-12-08. Status: Accepted (the maintainer chose: a real step with its own
page; a verdict on the reference and on each citing sentence; it holds publishing).

## Context

The citation check (ADR-0038) settles what a machine can: every citation names a
recorded source, every entry is complete, every DOI is registered or address answers.
Its record says what it does not judge, among them whether a registered DOI belongs
to the work its entry describes, and whether a source supports the sentence that
cites it. Nothing recorded that a person had looked. Approving a section was the only
trace, and it does not say which reference was read against which sentence.

## Decision

1. **Two verdicts, each a person's.** Of a reference: the entry describes the work its
   DOI or address leads to. Of each sentence that cites it: the source supports the
   sentence. A verdict is `validated` or `rejected`; a rejection says why.
2. **The work is derived from the citation check that holds.** The references the
   report lists and the sentences citing each come from the check's record, as
   printed. No check that holds, no work. The record keeps every citing sentence
   (the cap of 40 per source is gone).
3. **Verdicts are statements kept with what they were made on**
   (`reference_verdicts.json`, `rendering/reference_verdicts.py`). Whether one still
   holds is derived: a reference's while its entry reads the same; a sentence's while
   that sentence is still printed citing that source. A sentence written again in
   other words has no verdict. A change of the report removes nothing.
4. **Publishing waits** (`workflow.publish_checks` `references`, after `citations`):
   `references_rejected`, `references_not_validated`. A published book kept as a
   session is exempt, as it is from the other further checks.
5. **A verdict is not an approval and does not change one.** It changes no text.

## Consequences

- A report that was publishable is not, until its references are validated. NIEHS-12
  lists 30.
- A verdict on a model-written sentence survives a re-write only if the sentence is
  written the same; that is intended.
- Who gave a verdict is recorded as given by the front end; there is no login yet
  (the user system, not built).
- Not done: a verdict on a sentence that cites nothing ("should it cite a source"),
  which the check also does not judge.
