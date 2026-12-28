"""
bmdx_pipe.metadata_authority — which source of an experiment's metadata wins.

ADR-0019 says every metadata field has a provenance, and the provenance sets the
authority.  ADR-0032 settled the order for the study workbooks: what the study's
own record states stands, a person's statement is laid over the rest, and
inference fills only what is left.  The integration applies that order to its own
sources (experiment_metadata.apply_described, pool_integrator).

This module states the same order once, for any source, so an application that
has no study workbook (BMDExpress Web Edition: a data file's metadata header, a
platform the person chose, the person's own entries) is held to it too
(ADR-0048, served by ``metadata_service``).

Three levels of authority, highest first:

  recorded   the study's own record: a study workbook ("workbook"), a data
             file's metadata header ("file"), a fact the data's content fixes
             ("derived")
  stated     a person's word: "stated", "approved"
  inferred   a guess: "llm", "inferred", "consensus"

A field with no recorded source ("unknown": a project made before provenance
was kept) has the least authority: anything may be laid over it.

The rules (``lay_over``):

  - a higher or equal authority replaces the value and becomes its source;
  - two records that state different values contradict each other;
  - a person's statement that differs from a record contradicts it;
  - a guess never replaces a statement or a record: the value is kept;
  - only a person's statement clears a value, and never a recorded one;
  - a statement with a contradiction changes nothing at all.

Pure functions over plain dicts: no file, no session, no network.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .experiment_metadata import VOCABULARIES, _get_allowed_values, _resolve_vocab_value

RECORDED, STATED, INFERRED, UNKNOWN = 3, 2, 1, 0

# Every source a field's provenance may name, with its authority.
SOURCES: dict[str, int] = {
    "workbook": RECORDED,
    "file": RECORDED,
    "derived": RECORDED,
    "stated": STATED,
    "approved": STATED,
    "llm": INFERRED,
    "inferred": INFERRED,
    "consensus": INFERRED,
}

LEVEL_NAMES = {RECORDED: "recorded", STATED: "stated", INFERRED: "inferred", UNKNOWN: "unknown"}

# How a refusal names a recorded source.
_RECORD_WORDS = {
    "workbook": "the study workbooks state",
    "file": "the data file's header states",
    "derived": "the data itself gives",
}

# The fields of an ExperimentDescription that are not bound to a vocabulary.
FREE_FIELDS = ("cellLine", "testArticle")


def authority(source: str | None) -> int:
    """The authority of a provenance value; none, or one this module does not
    know, has the least."""
    return SOURCES.get(source or "", UNKNOWN)


def level(source: str | None) -> str:
    """"recorded", "stated", "inferred" or "unknown"."""
    return LEVEL_NAMES[authority(source)]


def _empty(value) -> bool:
    return value is None or value == "" or value == {}


@dataclass
class Outcome:
    """What laying fields over a description did.

    ``description`` and ``provenance`` are new dicts; when ``contradictions``
    is not empty they equal what was given (nothing was applied)."""

    description: dict
    provenance: dict
    changed: list[str] = field(default_factory=list)     # fields whose value or source changed
    kept: list[str] = field(default_factory=list)        # fields a lower authority did not replace
    contradictions: list[str] = field(default_factory=list)

    @property
    def refused(self) -> bool:
        return bool(self.contradictions)


def lay_over(description: dict | None, provenance: dict | None,
             fields: dict, source: str) -> Outcome:
    """Lay ``fields`` ({field: value}) from ``source`` over one experiment's
    ``description``, whose fields' sources are ``provenance`` ({field: source}).

    Raises ValueError for a source SOURCES does not name."""
    if source not in SOURCES:
        raise ValueError(f"unknown metadata source {source!r}; use one of {sorted(SOURCES)}")
    rank = SOURCES[source]
    desc = dict(description or {})
    prov = {k: v for k, v in (provenance or {}).items() if v}
    out = Outcome(dict(desc), dict(prov))

    for key, value in (fields or {}).items():
        current = desc.get(key)
        held_by = prov.get(key)
        held = authority(held_by) if not _empty(current) else UNKNOWN

        if _empty(value):
            # Nothing stated.  Only a person's word clears a value.
            if _empty(current) or rank != STATED:
                continue
            if held == RECORDED:
                out.contradictions.append(
                    f"{key} cannot be cleared: {_RECORD_WORDS.get(held_by, 'the record states')} "
                    f"{current!r}")
                continue
            desc.pop(key, None)
            prov.pop(key, None)
            out.changed.append(key)
            continue

        if value == current:
            # The same value from a higher authority: the higher source is now its source.
            if rank > held:
                prov[key] = source
                out.changed.append(key)
            continue

        if _empty(current) or rank > held:
            desc[key] = value
            prov[key] = source
            out.changed.append(key)
        elif rank == held:
            if rank == RECORDED:
                out.contradictions.append(
                    f"{key}={value!r} ({source}), but {_RECORD_WORDS.get(held_by, 'the record states')} "
                    f"{current!r}")
            else:
                desc[key] = value
                prov[key] = source
                out.changed.append(key)
        elif held == RECORDED and rank == STATED:
            out.contradictions.append(
                f"{key}={value!r}, but {_RECORD_WORDS.get(held_by, 'the record states')} {current!r}")
        else:
            out.kept.append(key)

    if out.contradictions:
        return Outcome(out.description, out.provenance, [], out.kept, out.contradictions)
    out.description, out.provenance = desc, prov
    return out


def canonical_fields(fields: dict, current: dict | None = None,
                     vocabularies: dict | None = None) -> tuple[dict, list[str]]:
    """``fields`` with each vocabulary value in the vocabulary's own spelling,
    and why any of them can't be stated.

    A field must be one the vocabulary names or a free one (FREE_FIELDS).  A new
    value of a vocabulary field must be one of its terms (compared ignoring
    case); a strain is checked against the strains of the species the
    description will have.  A value the description already carries is not a
    new statement and passes as it is (safeguards.inputs holds the same rule)."""
    vocabularies = VOCABULARIES if vocabularies is None else vocabularies
    current = current or {}
    after = {**current, **{k: v for k, v in (fields or {}).items()}}
    out, errors = {}, []
    for key, value in (fields or {}).items():
        if key not in vocabularies and key not in FREE_FIELDS:
            errors.append(f"{key} is not a field of an experiment's description")
            continue
        if _empty(value) or key not in vocabularies or value == current.get(key):
            out[key] = value
            continue
        if not isinstance(value, str):
            errors.append(f"{key} must be text")
            continue
        allowed = _get_allowed_values(key, vocabularies[key], after)
        resolved = _resolve_vocab_value(value.strip(), allowed)
        if resolved is None:
            where = f" for {after.get('species')}" if key == "strain" and after.get("species") else ""
            errors.append(f"{key}={value!r} is not in the vocabulary{where}")
            continue
        out[key] = resolved
    return out, errors
