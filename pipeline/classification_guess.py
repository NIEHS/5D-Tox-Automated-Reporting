"""
pipeline.classification_guess — a language model's reading of what each study
file is, offered to the person who says what it is.

The file check reads a file's assay and kind of data from its NAME
(``bmdx_pipe.file_integrator.detect_platform_and_type``).  This module asks a
language model for a second reading, from the name AND from what the file
measures, and keeps it beside the check's:

    sessions/<id>/classification_guesses.json
    {"hormones_truth_male.txt": {
        "platform": "Hormones", "data_type": "tox_study",
        "why": "The measurements are thyroid hormones (T3, T4, TSH).",
        "model": "claude-haiku-4-5", "at": "2026-11-25T12:10:03+00:00",
        "seen": {"size": 6387, "modified_at": "2026-11-20T15:44:19+00:00"}}}

**A guess is never a classification.**  Nothing reads this file but the page
that shows it: the fingerprints, the check and the dataset are untouched.  A
person confirms the guess or corrects it, and only that statement
(``pipeline.classifications``) changes what a file is taken to be.

**What is sent.**  Per file: its name, its kind, the names of what it measures
(a sample), the names of a BMDExpress project's experiments, its sexes and how
many dose groups it has.  No value, no animal, no dose.  It goes only to a
model the study's data may go to (``narrative.model_policy``), through the
configured gateway.

**What is kept.**  Only an answer the kind of file can hold
(``pipeline.classifications.problem``); an answer outside the vocabulary is
recorded as no guess, with the reason, rather than shown as one.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

FILE_NAME = "classification_guesses.json"

#: The model asked.  Canonical id; the endpoint puts it in its own convention.
MODEL = "claude-haiku-4-5"

#: How many measurement names of one file are shown to the model.
_SAMPLE = 25

#: What the reading rests on, as the page says it.
BASIS = "the file's name and the names of what it measures"

_SYSTEM = (
    "You classify the data files of a short-term rodent toxicology study. "
    "For each file you are given its name, the kind of file it is, and the "
    "names of what it measures. Answer ONLY with JSON."
)


class GuessUnavailable(RuntimeError):
    """The model could not be asked, or did not answer usably."""


# ---------------------------------------------------------------------------
# Reading and writing
# ---------------------------------------------------------------------------

def path_of(session_dir) -> Path:
    return Path(session_dir) / FILE_NAME


def read(session_dir) -> dict[str, dict]:
    """Every guess of this study, by file name; {} when there is none."""
    try:
        data = json.loads(path_of(session_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(session_dir, guesses: dict[str, dict]) -> None:
    path_of(session_dir).write_text(
        json.dumps(guesses, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def clear(session_dir, name: str) -> bool:
    """Drop the guess about this file.  False when there was none."""
    guesses = read(session_dir)
    if name not in guesses:
        return False
    del guesses[name]
    _write(session_dir, guesses)
    return True


# ---------------------------------------------------------------------------
# What is asked
# ---------------------------------------------------------------------------

def _get(fp, key: str, default=None):
    return getattr(fp, key, default) if not isinstance(fp, dict) else fp.get(key, default)


def describe(fp) -> dict:
    """What the model is shown of one file: names only, never a value."""
    from pipeline.classifications import kind_of

    measured = [str(n) for n in (_get(fp, "endpoint_names") or [])]
    experiments = [str(n) for n in (_get(fp, "experiment_names") or [])]
    kind = kind_of(str(_get(fp, "file_type") or ""))
    return {
        "name": _get(fp, "filename") or "",
        "kind": {"workbook": "study workbook (.xlsx)",
                 "table": "study table (.txt/.csv)",
                 "bm2": "BMDExpress project (.bm2)"}[kind],
        "measures": measured[:_SAMPLE],
        "measures_in_all": len(measured),
        "experiments": experiments[:_SAMPLE],
        "sexes": list(_get(fp, "sexes") or []),
        "dose_groups": len(_get(fp, "dose_groups") or []),
        "genes": _get(fp, "gene_count"),
    }


def _prompt(files: list[dict]) -> str:
    from pipeline.classifications import BY_KIND, DATA_TYPES, platforms

    kinds = "\n".join(
        f"  - a {label}: {', '.join(repr(d) for d in BY_KIND[kind])}"
        for kind, label in (("workbook", "study workbook"), ("table", "study table"),
                            ("bm2", "BMDExpress project")))
    meanings = "\n".join(f"  - {key!r}: {words}" for key, words in DATA_TYPES.items())
    return (
        "For each file below, say which assay it measures and which kind of "
        "data it holds.\n\n"
        f"Assays (use one of these exactly): {platforms()}\n\n"
        f"Kinds of data:\n{meanings}\n\n"
        f"Which kinds each kind of file can hold:\n{kinds}\n\n"
        "Rules:\n"
        "- 'gene_expression' has no assay: give \"platform\": null.\n"
        "- Every other kind of data needs its assay.\n"
        "- A file with 'truth' in its name holds the study's own measurements; "
        "one with 'inferred' or 'imputed' holds gap-filled data.\n"
        "- Judge by what the file measures as well as by its name. When the two "
        "disagree, go by what it measures and say so.\n"
        "- When it cannot be told, give \"data_type\": null and say why.\n\n"
        "Reply with ONLY this JSON:\n"
        '{"files": [{"name": "<the file name, exactly>", "platform": "<assay or null>", '
        '"data_type": "<kind of data or null>", "why": "<one short sentence>"}]}\n\n'
        f"The files:\n{json.dumps(files, indent=1)}"
    )


def _ask(dtxsid: str, prompt: str) -> object:
    """One call to the model the study's data may go to; the parsed JSON."""
    from narrative import model_policy
    from styling_export.llm_helpers import llm_generate_json

    model_policy.check(dtxsid, [MODEL])
    return llm_generate_json("classification_guess", prompt, _SYSTEM,
                             model=MODEL, max_tokens=4096, temperature=0.0)


# ---------------------------------------------------------------------------
# The guess
# ---------------------------------------------------------------------------

def guess(dtxsid: str, session_dir, fingerprints: dict) -> dict:
    """Ask the model what each data file is, and keep its answers.

    ``fingerprints``: what the file check found, by any key.  Files the
    application reads for itself (a sample sheet, the removal reasons, the
    values left out) are not asked about: nobody states those.

    Returns ``{asked, guessed, no_guess, model}``.  Raises GuessUnavailable
    when the model could not be asked or its answer could not be read; the
    guesses already kept are left as they were.
    """
    from pipeline.classifications import READ_FOR_ITSELF, kind_of, problem, seen_of

    session_dir = Path(session_dir)
    asked: dict[str, object] = {}
    for fp in fingerprints.values():
        name = _get(fp, "filename")
        if not name or _get(fp, "data_type") in READ_FOR_ITSELF:
            continue
        if _get(fp, "detected_data_type") in READ_FOR_ITSELF:
            continue
        asked[name] = fp
    if not asked:
        return {"asked": 0, "guessed": 0, "no_guess": 0, "model": MODEL}

    try:
        answer = _ask(dtxsid, _prompt([describe(fp) for fp in asked.values()]))
    except Exception as exc:
        raise GuessUnavailable(str(exc) or type(exc).__name__) from exc
    rows = answer.get("files") if isinstance(answer, dict) else answer
    if not isinstance(rows, list):
        raise GuessUnavailable("the model's answer was not a list of files")

    now = datetime.now(tz=timezone.utc).isoformat()
    kept = read(session_dir)
    guessed = no_guess = 0
    for row in rows:
        if not isinstance(row, dict) or row.get("name") not in asked:
            continue          # an answer about a file that was not asked about
        name = row["name"]
        fp = asked[name]
        platform = row.get("platform") if isinstance(row.get("platform"), str) else None
        data_type = row.get("data_type") if isinstance(row.get("data_type"), str) else None
        why = str(row.get("why") or "").strip()[:400]
        record = {"platform": None, "data_type": None, "why": why, "model": MODEL,
                  "at": now, "seen": seen_of(session_dir, name), "refused": None}
        if data_type:
            wrong = problem(platform or None, data_type,
                            kind_of(str(_get(fp, "file_type") or "")))
            if wrong:
                # Not something this kind of file can be: kept as no guess,
                # with the reason, never shown as a reading.
                record["refused"] = wrong
            else:
                record["platform"], record["data_type"] = platform or None, data_type
        kept[name] = record
        if record["data_type"]:
            guessed += 1
        else:
            no_guess += 1

    _write(session_dir, kept)
    logger.info("%s: %d files guessed, %d without a guess", dtxsid, guessed, no_guess)
    return {"asked": len(asked), "guessed": guessed, "no_guess": no_guess, "model": MODEL}
