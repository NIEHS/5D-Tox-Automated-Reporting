"""
ui_api.study_creation — what a person is shown before a study is created:
whether the id is free, what the report over it would cover, the facts that
can be stated at once, the sections a definition can be made of, and the
format the id brings (``creation_check``).

Reads only; the act of creating is ``ui_api.study_steps.create_study_step``.
Re-exported by ``ui_api.studies``.
"""

from __future__ import annotations

import logging

from ui_api.report_format import format_brings, format_hash, format_summary
from ui_api.session_relations import (
    StoreIndex, member_key, published_record, report_of, require_study_id,
    session_exists, session_kind,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Before creating: is the id free, and which format would it bring
# ---------------------------------------------------------------------------

_RELATED_SAY = {"companion": "The published book's content",
                "other": "Orphaned study",
                "report": "A report over several studies",
                "study": "A study"}


def _repeats_per_study(node) -> bool:
    """Whether a composed definition has a section it repeats for each study
    of a report over several studies (``repeat: study_species``)."""
    if isinstance(node, dict):
        return node.get("repeat") == "study_species" or any(
            _repeats_per_study(v) for v in node.values())
    if isinstance(node, list):
        return any(_repeats_per_study(v) for v in node)
    return False


def coverage_choices(dtxsid: str) -> dict:
    """What a new report may cover, chosen at creation (the maintainer,
    2026-11-25): one study, or one member study per species. ``expects``
    names the choice the chemical's own report definition is written for, when
    it has one that repeats sections per study; else None, and the person
    chooses unprompted. Reads only."""
    from pipeline.deposit import SPECIES_TITLES

    # Only a definition written for this chemical says what its report covers:
    # the shared formats repeat their sections over however many studies there are.
    several = False
    try:
        from document_model.definition_pin import current_definition
        name, raw = current_definition(dtxsid)
        several = str(name).startswith("studies/") and _repeats_per_study(raw)
    except Exception as exc:  # noqa: BLE001 — the format card reports an unreadable definition
        logger.warning("%s: the definition could not be read for its coverage: %s", dtxsid, exc)
    keys = [k for k in ("rat", "mouse") if k in SPECIES_TITLES]
    members = [f"{dtxsid}_{k}" for k in keys]
    return {
        # Nothing is chosen for the person (the maintainer, 2026-12-02): what
        # the report covers is the species stated with the study facts. What
        # the chemical's own definition is written for is said, never applied.
        "expects": None,
        "written_for": "several" if several else None,
        "expects_say": (
            "The report definition written for this chemical repeats its sections for each "
            "study, as a report over a rat study and a mouse study does." if several else None),
        "choices": [
            {"key": "one", "covers": None, "label": "One study",
             "say": "One set of animals and one set of files. The study is the report.",
             "members": []},
            {"key": "several", "covers": keys,
             "label": "A rat study and a mouse study",
             "say": ("Two studies of the one chemical, reported together. Each has its own "
                     f"files and is prepared on its own pages ({' and '.join(members)}); "
                     "the report is written from both."),
             "members": members},
        ],
    }


#: The facts stated when a study is created, beside the species and each
#: species' strain: what a report's studies share.
_SHARED_AT_CREATION = ("articleRoute", "administrationMeans", "articleVehicle", "studyDuration",
                       "doseUnit", "dosingDays", "dosingSchedule")


def creation_facts() -> dict:
    """What the New study page asks about the study itself (the maintainer,
    2026-12-02: the study facts come first, and the species stated there are
    what the report covers): the species a report may cover, each with its
    strains, and the facts its studies share, with their allowed values.
    Only the species are required; the rest can be filled in later on the
    Study facts page, and what the study's own files record stands."""
    from bmdx_pipe import VOCABULARIES
    from pipeline.deposit import SPECIES_TITLES
    from pipeline.study_facts import FACTS, allowed_values

    from pipeline.study_design import STRAIN_DESIGNATIONS, designated_strain

    allowed = allowed_values()
    strains = VOCABULARIES.get("strain") or {}
    by_key = {key: (label, help_text) for key, label, help_text in FACTS}

    def choices(species: str) -> list[dict]:
        """A species' strains as a report names them: each strain with a
        supplier designation the published reports print first, in full
        ("Sprague Dawley (Hsd:Sprague Dawley® SD®)", "B6D2F1/Crl"), then every
        strain on its own. Choosing one states the strain and its designation."""
        named = [{"label": designated_strain(s, d), "strain": s, "designation": d}
                 for s in strains.get(species) or [] for d in STRAIN_DESIGNATIONS.get(s, ())]
        plain = [{"label": designated_strain(s), "strain": s, "designation": None}
                 for s in strains.get(species) or []]
        return named + plain

    return {
        "species": [{"key": k, "label": k.capitalize(), "strains": choices(k)}
                    for k in ("rat", "mouse") if k in SPECIES_TITLES],
        "species_say": ("The species the report covers. One species is one study; two are a "
                        "report over two studies, one per species, each with its own files."),
        "fields": [{"key": key, "label": by_key[key][0], "help": by_key[key][1],
                    "kind": ("choice" if key in allowed else
                             "number" if key == "dosingDays" else "text"),
                    "allowed": allowed.get(key)}
                   for key in _SHARED_AT_CREATION],
        "fields_say": ("What no data file of the study records. Each may be left empty now "
                       "and filled in later on the Study facts page."),
    }


_GROUP_TITLES = (("results", "The Results"), ("appendix", "Appendices"),
                 ("front", "Front matter"))


def definition_choices(chosen: list[str] | None = None) -> dict:
    """What a person decides when a report's definition is created (the
    maintainer, 2026-12-02): which sections it has. The basic layout is every
    report's; the sections a report may have or leave out are listed by where
    they print, each marked ``chosen`` (``chosen`` given: a report's
    statement; else the basic layout's own). Order and titles are the
    layout's. Reads only."""
    from document_model import session_definition as sd

    picked = set(sd.basic_sections() if chosen is None else chosen)
    offered = sd.catalog()
    return {
        "layout_say": ("Every report has the basic layout: the title page and contents, the "
                       "authors, contributors and publication details, the Abstract, the "
                       "Background, the Materials and Methods, the Results, the Summary and "
                       "the References."),
        "choose_say": ("Tick the sections this report has. A section whose data never "
                       "arrives is left out of the report. The order and the headings are "
                       "the layout's."),
        "groups": [{"key": key, "title": title,
                    "sections": [{"id": s["id"], "title": s["title"], "parent": s["parent"],
                                  "basic": s["basic"], "note": s["note"],
                                  "chosen": s["id"] in picked}
                                 for s in offered if s["group"] == key]}
                   for key, title in _GROUP_TITLES],
    }


def creation_check(dtxsid: str) -> dict:
    """Whether a study can be created under this DTXSID, and which format it
    would be written in (the M1 contract §2.4). Side-effect-free, no network."""
    require_study_id(dtxsid)
    index = StoreIndex()
    exists = session_exists(dtxsid)
    related = []
    for sid in index.by_chemical(dtxsid):
        if sid == dtxsid:
            continue
        kind = session_kind(sid, index=index)["kind"]
        if kind == "member":
            parent, key = member_key(sid, index) or ("", "")
            say = f"The {key} study of the report {parent}"
        else:
            say = _RELATED_SAY.get(kind, kind)
        related.append({"id": sid, "kind": kind, "say": say})
    published = published_record(report_of(dtxsid)[0])
    fmt = format_summary(dtxsid, "study", {}, published, prospective=True)
    fmt["brings"] = format_brings(dtxsid)
    fmt["hash"] = format_hash(dtxsid)
    return {"dtxsid": dtxsid, "exists": exists,
            "existing": {"id": dtxsid, "kind": session_kind(dtxsid, index=index)["kind"]}
            if exists else None,
            "related_sessions": related, "format": fmt, "published": published,
            "coverage": coverage_choices(dtxsid), "facts": creation_facts(),
            "definition": definition_choices()}
