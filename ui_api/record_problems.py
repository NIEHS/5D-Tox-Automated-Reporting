"""
ui_api.record_problems — a study's records that were found damaged and are
read from the version before their last save.

The small records a person's work is kept in (the verdicts on the references,
who is assigned each step, what each file was said to be, …) are saved so
that the version a save replaces is kept beside it (common.session_files).
A record that cannot be read is then read from that version instead of as
empty.  That is a loss, however small, and a person is told: the study's
state lists each such record, in words, and the study's header shows them.

Derived from what is on disk on every read; nothing is stored.
"""

from __future__ import annotations

from pathlib import Path

#: What each record holds, as a person knows it.  A record not listed here is
#: named by its file.
HOLDS = {
    "reference_verdicts.json": "the verdicts on the references",
    "reference_readings.json": "a model's readings of the citing sentences",
    "coherence_check.json": "the check that the sections agree with each other",
    "coherence_answers.json": "the answers to what that check found",
    "responsibilities.json": "who is assigned each step",
    "classifications.json": "what each file was said to be",
    "classification_guesses.json": "the model's reading of what each file is",
    "citations_placed.json": "the citations placed by hand",
    "sources.json": "the sources added by hand",
    "front_matter.json": "the report's authors, contributors and publication details",
    "citations_check.json": "the record of the citation check",
    "bmd_analyses.json": "which study the team's benchmark dose analyses are of",
    "pdf_data.json": "what was read from the study's PDFs",
    "pdf_comparison.json": "the comparison with the laboratory's own summaries",
    "knowledge_base.json": "the record of the knowledge base the text was written from",
}

_SAY = ("{holds} could not be read ({file}): the record was damaged, by a save that did "
        "not finish or by a change made outside the application. The version from before "
        "its last save is in use, so what that save recorded is not there. Saving again "
        "replaces the damaged record.")


def record_problems(session: Path) -> list[dict]:
    """``[{file, holds, previous_saved_at, say}]``: each record of the session
    that is read from its earlier version."""
    from common.session_files import fallbacks_in_use

    out = []
    for found in fallbacks_in_use(session):
        holds = HOLDS.get(found["file"], f"the record {found['file']}")
        out.append({**found, "holds": holds,
                    "say": _SAY.format(holds=holds[:1].upper() + holds[1:], file=found["file"])})
    return out
