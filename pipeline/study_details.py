"""
pipeline.study_details — what the Materials and Methods say that no data file
records, stated by a person in the study facts workbook.

Where the animals came from, the test article's lot and purity, why these
doses, how blood was collected: the Materials and Methods print them, and none
of a study's data files holds them.  The report never invents them: each one
missing prints as a visible "[Placeholder: … not in the study data]" note,
which holds publishing.

They are stated the way the other study facts are (``pipeline.study_facts``):
as rows of the study facts workbook, which belongs to the study's files, is
checked with them and is changed only by being replaced.  A detail's Value is
the sentence (or sentences) the Methods print, as written; the application
places it and changes no word of it.

    DETAILS            what can be stated: key, label, where it prints, and
                       the words its placeholder uses
    errors(details)    why stated details cannot be taken
    stated(dtxsid)     the study's stated details (study_design.json "details")
    place(…)           a subsection's stated sentences and what is still missing
    fill(text, …)      a written subsection with its placeholders replaced
    named_in(marker)   the details a placeholder asks for
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: Where study_design.json keeps them, beside its "fields".
KEY = "details"

#: The longest a stated detail may be: a paragraph, not a document.
MAX_LENGTH = 3000


@dataclass(frozen=True)
class Detail:
    key: str          # the workbook's Key, and the key in study_design.json
    label: str        # how it is named to a person
    section: str      # the Methods subsection that prints it
    phrase: str       # how its placeholder names it ("… is not in the study data")
    help: str = ""    # what to enter, beyond "the sentences the Methods print"


#: The details a person may state, in the order the workbook lists them (the
#: order the Materials and Methods print them).
DETAILS: tuple[Detail, ...] = (
    Detail("animalSource", "Animal source", "study_design", "the animal source",
           "Where the animals were obtained."),
    Detail("ageAtReceipt", "Age at receipt", "study_design", "age at receipt",
           "How old the animals were when received, and at the start of the study."),
    Detail("quarantine", "Quarantine", "study_design", "quarantine",
           "How long the animals were quarantined or acclimated, and how they were housed."),
    Detail("randomization", "Randomization procedure", "study_design",
           "the randomization procedure",
           "How the animals were assigned to the groups."),
    Detail("doseRationale", "Dose selection rationale", "dose_selection",
           "the rationale for the top dose, the lowest dose and the dose spacing",
           "Why the top dose, the lowest dose and the spacing were chosen."),
    Detail("articleSourceLot", "Test article source and lot", "chemistry",
           "the test article source and lot",
           "Who supplied the test article, and its lot."),
    Detail("identityPurity", "Identity and purity analyses", "chemistry",
           "identity and purity analyses",
           "How the test article's identity and purity were determined, and the purity."),
    Detail("storageConditions", "Storage conditions", "chemistry", "storage conditions",
           "How the test article was stored."),
    Detail("exposureGeneration", "Exposure generation and monitoring", "chemistry",
           "exposure generation and chamber concentration monitoring",
           "For an inhalation study: how the atmosphere was generated and the chamber "
           "concentration monitored. Leave empty otherwise."),
    Detail("formulationAnalyses", "Dose formulation analyses", "chemistry",
           "dose formulation analyses",
           "For a study with dose formulations: how they were analyzed. Leave empty "
           "for an inhalation study."),
    Detail("clinicalObservationSchedule", "Clinical observation schedule", "clinical_obs",
           "the clinical observation schedule",
           "How often the animals were observed, and what was assessed."),
    Detail("bloodCollection", "Blood collection and analyzers", "clinical_pathology",
           "the blood collection method and analyzers",
           "How blood was collected and processed, and the analyzers used."),
    Detail("internalDoseMethod", "Internal dose sample handling and analysis", "internal_dose",
           "the internal dose sample handling and analytical method",
           "How the samples were handled and stored, and the analytical method."),
    Detail("transcriptomicSamples", "Transcriptomic sample collection and storage",
           "txomics_sample", "the transcriptomic sample collection and storage",
           "How the tissue samples were collected, preserved and stored."),
    Detail("sequencingQuality", "Sequencing quality checks", "txomics_qc",
           "the sequencing quality checks and outlier criteria",
           "The quality checks made on the sequencing data and how outliers were decided."),
    Detail("arrayNormalization", "Array normalization", "txomics_normalization",
           "the array normalization method",
           "For a microarray study: how the arrays were normalized."),
    Detail("expressionProcessing", "Expression data processing", "txomics_seq_processing",
           "the expression data processing",
           "Only when the data do not identify the assay: how the expression data "
           "were processed."),
    Detail("expressionNormalization", "Expression data normalization", "txomics_normalization",
           "the normalization method",
           "Only when the data do not identify the assay: how the expression data "
           "were normalized."),
    Detail("dataAccession", "Data deposit", "data_accessibility",
           "the data deposit's DOI or accession number",
           "Where the study's data are deposited: the DOI or accession number."),
)

BY_KEY = {d.key: d for d in DETAILS}
LABELS = {d.key: d.label for d in DETAILS}
KEYS = tuple(BY_KEY)

#: What the workbook says to enter for every detail.
HOW = "Full sentences, printed in the Materials and Methods as written."

_MARKER = re.compile(r"\[Placeholder:[^\]]*\]")


def placeholder(phrases: list[str]) -> str:
    """The visible note for what is not stated: "[Placeholder: a, b, and c are
    not in the study data]"."""
    from narrative.narrative_helpers import _join_oxford

    return (f"[Placeholder: {_join_oxford(phrases)} "
            f"{'is' if len(phrases) == 1 else 'are'} not in the study data]")


def marker(key: str) -> str:
    """The placeholder of one detail, as a written subsection is told to print it."""
    return placeholder([BY_KEY[key].phrase])


def errors(details: dict) -> list[str]:
    """Why stated details cannot be taken, in words a person reads."""
    out = []
    for key, value in details.items():
        label = LABELS.get(key, key)
        if key not in BY_KEY:
            out.append(f"{key!r} is not a detail this application knows")
        elif not isinstance(value, str) or not re.search(r"[A-Za-z]{2}", value):
            out.append(f"{label}: {value!r} is not a sentence. Enter the sentences the "
                       f"Materials and Methods are to print.")
        elif len(value) > MAX_LENGTH:
            out.append(f"{label}: the text is {len(value)} characters long; the most a "
                       f"detail may be is {MAX_LENGTH}.")
        elif "[" in value and _MARKER.search(value) or "pending]" in value:
            out.append(f"{label}: the text itself holds a placeholder. State the detail, "
                       f"or leave the Value empty.")
    return out


def _clean(details) -> dict[str, str]:
    return ({k: v.strip() for k, v in details.items()
             if k in BY_KEY and isinstance(v, str) and v.strip()}
            if isinstance(details, dict) else {})


def stated(dtxsid: str, store=None) -> dict[str, str]:
    """The study's stated details (study_design.json "details"; {} when none)."""
    from pipeline.study_design import DESIGN_FILE

    if store is not None:
        doc = store.read_json(dtxsid, DESIGN_FILE)
    else:
        from common.session_files import read_session_json
        doc = read_session_json(dtxsid, DESIGN_FILE)
    return _clean(doc.get(KEY) if isinstance(doc, dict) else None)


def _sentence(text: str) -> str:
    text = " ".join(text.split())
    return text if text[-1:] in ".!?" else text + "."


def place(details: dict | None, keys: list[str]) -> tuple[list[str], list[str]]:
    """For a data-built subsection: the stated sentences of ``keys`` (in that
    order, each ending as a sentence) and the phrases of those not stated."""
    details = _clean(details)
    said = [_sentence(details[k]) for k in keys if k in details]
    missing = [BY_KEY[k].phrase for k in keys if k not in details]
    return said, missing


def named_in(text: str) -> list[str]:
    """The details a placeholder (or any text holding placeholders) asks for,
    in the workbook's order.  A phrase that is part of a longer one ("the
    normalization method" in "the array normalization method") counts only
    where it stands on its own."""
    found = []
    for note in _MARKER.findall(text or ""):
        rest = note
        for d in sorted(DETAILS, key=lambda d: -len(d.phrase)):
            if d.phrase in rest:
                rest = rest.replace(d.phrase, " ")
                found.append(d.key)
    return [k for k in KEYS if k in found]


def fill(text: str, details: dict | None) -> str:
    """A written subsection with each placeholder a stated detail answers
    replaced by the stated sentences.  A placeholder asking for several
    details is replaced when all are stated; else the stated ones are printed
    and the placeholder keeps what is still missing."""
    details = _clean(details)
    if not details or "[Placeholder:" not in (text or ""):
        return text

    def answer(match: re.Match) -> str:
        keys = named_in(match.group(0))
        if not keys or not any(k in details for k in keys):
            return match.group(0)
        said, missing = place(details, keys)
        return " ".join(said + ([placeholder(missing)] if missing else []))

    out = _MARKER.sub(answer, text)
    # A placeholder stood inside a sentence that then ended: "… [Placeholder …]."
    return re.sub(r"([.!?])\s*\.(?=\s|$)", r"\1", out)
