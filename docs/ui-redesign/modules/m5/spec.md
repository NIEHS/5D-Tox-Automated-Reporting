# M5 Method and report definition — what was built (2026-11-25)

**Purpose.** The two choices a study is computed and written under.

- **The analysis method** (a method profile, `profiles/*.yaml`, ADR-0027). The
  application proposes one and never applies it (C1 D1 = B): a person chooses,
  and Process is refused (`method_not_chosen`) until then. Before this page the
  choice could be made only from the notebook or the command line.
- **The report definition** (ADR-0029). Which definition a study has is given
  by the study (its own, its report's, or the format for new studies). A person
  chooses only whether the study follows it as it is revised (`track`) or stays
  on it as it is now (`fixed`).

## What the page shows (`GET /api/v2/studies/{id}/pins`, `ui_api/pins.py`)

- whether a method is chosen, which, and whether the study is fixed on it or
  follows the newest of its series;
- the proposal and its reason (`pipeline.method_profile.suggest_profile`),
  only while nothing is chosen;
- every method of the series, newest first: what it describes, the book it is
  reproduced against, and in how many places it differs from the analysis
  settings the study's own .bm2 files record (known once the files are
  combined);
- for a chosen method, each recorded analysis that differs from it;
- for a processed study, what another choice means: nothing computed changes
  until Process runs again;
- the definition's name, where it comes from, its mode, and its drift when a
  fixed study's definition has been revised since.

## The two acts

| act | route | core |
|---|---|---|
| choose the method (a name fixes; `newest` follows) | `POST …/pins/method {name}` | `safeguards.guarded.choose_method` → `pipeline.method_profile.pin_profile(by="user")` |
| fix the definition or let it follow | `POST …/pins/definition {mode}` | `safeguards.guarded.pin_definition` → `document_model.definition_pin.pin_definition` |

Each choice is confirmed in a small dialog that says what it means. A name
that is no method is refused (`method_unknown`); a report over several studies
and a published companion have no method of their own (R6).

## Known and open

- The page is not offered for a report over several studies (the study's
  frame says so), so a report's own definition cannot be fixed from the
  interface yet; it follows its definition (the default).
- The method profiles' descriptions are shown as they are written, and they
  use "analysed". A profile is immutable (pinned by content hash), so the
  word cannot be changed in place.
- What a re-pin makes out of date is said in one sentence, not derived item
  by item (P2 "What a change affects" is not built).
- No record of who chose (the user system is not built).
