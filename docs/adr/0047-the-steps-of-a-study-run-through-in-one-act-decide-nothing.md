# ADR-0047: The steps of a study run through in one act decide nothing

Date: 2026-12-14. Status: Accepted as built (the maintainer's direction of
2026-12-09: "one button from a complete, well-defined data package to the report,
then human review"; how far the button may go alone is his to confirm, under "Open").

## Context

The interface has a page for every step, because its purpose is idiot-proofing: at
each step a person sees what was found and what comes next. For a study whose
package is complete (its files, the workbook of study facts, a method a person
chose) those pages ask nothing: the person clicks Check, Combine, Process, and
waits three times. The customer's wish is the same from the other side: "turn the
crank, same result every time, nobody in the loop until review".

The risk of one button is that it passes what a page would have stopped at.

## Decision

1. **One act takes each next step in turn** (`ui_api/run_through.py`, the card "Run
   the steps through" on a study's page): the file check (with the model's guess of
   what each file is, as the Files page does), combining the files and accounting
   for every animal, then Process with the results sections and the Summary.
2. **It decides nothing.** Every step is the guarded step the page uses
   (`safeguards.guarded`), and the run goes on until one refuses. That refusal, in
   its own words and with its own page to clear it, is where the run stops:
   problems the check found, a method no person chose, a study fact neither recorded
   nor stated. What ran before stays done; a run started again takes up from there.
   The run has no rule of its own about what may pass.
3. **It gives no person's word.** Confirming what each file was read as is a
   person's word, and nothing in the workflow waits for it, so the run does not
   give it; the plan says how many files are not confirmed. The method is never
   chosen by the run. Nothing the run makes is approved by it.
4. **The plan is derived** (`plan`): which steps a run would take from the study as
   it stands, and what is known now to stop it. Nothing is stored (invariant 3).
5. **It ends where review begins.** The data review, the results sections, the
   flagged benchmark doses, the written sections and the citations are read by
   people, on their pages, as before.

## Open (the maintainer's to confirm)

- **A study, not a report.** The run is a study's. For a report over several
  studies each study is run on its own page; the Background (a model, with its
  sources) and the renders are not part of it. One run over a whole report, to the
  Word file, is the natural next step and was left out on purpose: it would write
  model text nobody had asked for on that report.
- **Found while building it:** the Files page's "confirm all" is refused on the
  NIEHS-13 package. The check reads the BMDExpress genomic text exports as gene
  expression; the rule on what a person may state (`pipeline.classifications`)
  says a table cannot be gene expression. Which of the two is wrong is a question
  of the domain. Nothing waits for the confirmation, so studies are processed with
  every file unconfirmed.

## Consequences

- A complete package goes from files to results in one click and one wait (155 s
  on the NIEHS-13 rat study).
- The safeguards are the only gate, so a hole in a safeguard is a hole in the run:
  the run adds no second check, on purpose, so that there is one place to fix.
