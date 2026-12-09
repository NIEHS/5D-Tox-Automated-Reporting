"""
document_definition.py — a report's document definition as an era base plus
alterations (ADR-0029).

A *definition* is a template file (templates/<name>.yaml).  It is either a full
template (a ``document:`` list and its sibling blocks), or it ``extends``
another definition and states only how it differs:

    extends: eras/niehs-2023          # a name under templates/; chains allowed
    packaging: single-file            # chunked (default) | single-file
    object_position: {back: float}    # tables/figures float or anchor, per region
    book_meta: {...}                  # deep-merged over the base's
    phrasing: {...}                   # the generated prose's wording, deep-merged
                                      # likewise (document_model.phrasing)
    foreword: [...]                   # the series' Foreword, replacing the base's
    organ_descriptions: {organ: text} # the organ-weight appendix's texts, merged
    organ_description_order: [...]    # the order it describes organs in
    dose_terms: {route: {...}}        # the words headings name the dose by, per
                                      # route (${dose_term}), deep-merged
    knowledge_base: <name>            # the literature knowledge base its genomics
                                      # interpretation reads (knowledge_base.registry)
    changes:                          # applied in order
      - set: appendix-d               # replace fields on a node (null removes one)
        title: New title
      - remove: appendix-a            # drop a node with its subtree
      - insert: [ {node entry}, ... ] # add nodes after | before a node, or
        after: appendix-c             # into a node / region (at: first | last)
      - move: mm-a                    # reorder a node: after | before | into
        before: mm-b

Composition happens on the raw YAML entries, before instantiation, so the
template validator checks the composed document exactly as it checks an
authored one.  An unknown id, a cycle or an unknown key fails loudly.

The levels (ADR-0029): ``niehs-5day-report`` is the shared base grammar;
``eras/<era>`` reproduce the published report generations; a published
study's ``studies/<DTXSID>/document`` extends its era.  A new study — one with
no definition of its own — is written to the proposed standard
(DEFAULT_DEFINITION: the 2026 books plus the sections proposed beyond them,
eras/niehs-proposed).

Import graph: document_template and this module import each other lazily
(inside functions), so neither import-time order matters.
"""

from __future__ import annotations

import copy
import pickle
import threading
import time
from pathlib import Path

import yaml

from common.dtxsid import validate_dtxsid

PACKAGINGS = ("chunked", "single-file")
_DEFINITION_KEYS = frozenset({"extends", "packaging", "object_position", "book_meta",
                              "phrasing", "tissue_order", "abstract_genes", "foreword",
                              "dose_terms", "organ_descriptions", "organ_description_order",
                              "knowledge_base", "table_notes", "citation_style", "pca_figure",
                              "changes"})
_OPS = ("set", "remove", "insert", "move")
_PLACES = ("after", "before", "into")


def templates_dir() -> Path:
    # document_template's, read at call time so a test that points the
    # templates root elsewhere points both modules there.
    from document_model import document_template
    return document_template.TEMPLATES_DIR


# What was parsed or composed from files, kept while those files are as they
# were: {key: (((path, stamp), …), the value pickled)}.
_kept: dict = {}
_kept_guard = threading.Lock()
# A file written this recently can be written again without its modification
# time moving (the clock a file system stamps with is coarser than a write):
# what was read from it is not kept yet.
_SETTLED_NS = 2_000_000_000


def _file_stamp(path: Path) -> tuple[int, int] | None:
    """A file as it stands (modification time, size); None when it is absent."""
    try:
        st = path.stat()
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def kept_while_unchanged(key, build):
    """``build(read)``, kept while every file it read is as it was.

    A report's render asks for its definition hundreds of times (each
    study-level fact, each tree build), and parsing the YAML of a definition
    and of every definition it extends took most of a render.  ``build``
    appends each ``(path, _file_stamp(path))`` to ``read`` BEFORE it reads the
    file; the value is served again only while each of those files has the
    stamp it had, so an edited, replaced or removed file is read again at the
    next call.  Every caller gets its own copy: nothing a caller does to the
    value reaches another.  A ``build`` that raises keeps nothing, and so does
    one that read a file written within the last two seconds (_SETTLED_NS)."""
    with _kept_guard:
        entry = _kept.get(key)
    if entry is not None and all(_file_stamp(path) == stamp for path, stamp in entry[0]):
        return pickle.loads(entry[1])
    read: list = []
    value = build(read)
    settled = time.time_ns() - _SETTLED_NS
    with _kept_guard:
        if all(stamp is not None and stamp[0] < settled for _path, stamp in read):
            _kept[key] = (tuple(read), pickle.dumps(value, pickle.HIGHEST_PROTOCOL))
        else:
            _kept.pop(key, None)
    return value


def _read(name: str, read: list | None = None):
    # A definition a person created for a study is kept with the study
    # (document_model.session_definition): the layout minus what it leaves out.
    from document_model import session_definition
    if name.startswith(session_definition.PREFIX):
        path = session_definition.path_of(name)
        if read is not None:
            read.append((path, _file_stamp(path)))
        return session_definition.read(name)
    path = templates_dir() / f"{name}.yaml"
    if read is not None:
        read.append((path, _file_stamp(path)))
    if not path.exists():
        raise FileNotFoundError(f"no template named {name!r} at {path}")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def is_extension(raw) -> bool:
    """True when a template's raw mapping is a definition that extends another."""
    return isinstance(raw, dict) and "extends" in raw


def load_definition(name: str, _seen: tuple[str, ...] = ()) -> dict | list:
    """The raw template mapping for `name` with every ``extends`` resolved: the
    base's mapping (all its sibling blocks), its ``document`` altered by
    ``changes``, ``book_meta``, ``phrasing`` and ``dose_terms`` deep-merged and
    ``packaging`` / ``tissue_order`` / ``foreword`` overridden.  A full
    template comes back as read.  Composed once and kept while the files of
    the chain are unchanged (kept_while_unchanged); each call returns its own
    copy."""
    # A definition created for a study is kept in the study store: the store
    # is part of what names it (another store may hold the same study id).
    import common.paths
    return kept_while_unchanged(
        ("definition", str(templates_dir()), str(common.paths.SESSIONS_DIR), name, _seen),
        lambda read: _compose(name, _seen, read))


def _compose(name: str, _seen: tuple[str, ...], read: list) -> dict | list:
    if name in _seen:
        raise ValueError(f"definition {name!r}: extends cycle {' -> '.join((*_seen, name))}")
    raw = _read(name, read)
    if not is_extension(raw):
        return raw
    unknown = set(raw) - _DEFINITION_KEYS
    if unknown:
        raise ValueError(f"definition {name!r}: unknown key(s) {sorted(unknown)} "
                         f"(an extending definition states only {sorted(_DEFINITION_KEYS)})")
    base = _compose(str(raw["extends"]), (*_seen, name), read)
    if not (isinstance(base, dict) and isinstance(base.get("document"), list)):
        raise ValueError(f"definition {name!r}: base {raw['extends']!r} has no document list")
    out = copy.deepcopy(base)
    if "packaging" in raw:
        if raw["packaging"] not in PACKAGINGS:
            raise ValueError(f"definition {name!r}: packaging must be one of {PACKAGINGS}")
        out["packaging"] = raw["packaging"]
    if "tissue_order" in raw:
        out["tissue_order"] = raw["tissue_order"]
    if "abstract_genes" in raw:
        out["abstract_genes"] = raw["abstract_genes"]
    if "citation_style" in raw:
        out["citation_style"] = raw["citation_style"]
    if "pca_figure" in raw:
        out["pca_figure"] = raw["pca_figure"]
    if "foreword" in raw:
        out["foreword"] = raw["foreword"]
    if "knowledge_base" in raw:
        out["knowledge_base"] = raw["knowledge_base"]
    if "organ_description_order" in raw:
        out["organ_description_order"] = raw["organ_description_order"]
    if raw.get("organ_descriptions"):
        out["organ_descriptions"] = {**(out.get("organ_descriptions") or {}),
                                     **raw["organ_descriptions"]}
    if raw.get("object_position"):
        out["object_position"] = {**(out.get("object_position") or {}), **raw["object_position"]}
    if raw.get("book_meta"):
        out["book_meta"] = _deep_merge(out.get("book_meta") or {}, raw["book_meta"])
    if raw.get("phrasing"):
        out["phrasing"] = _deep_merge(out.get("phrasing") or {}, raw["phrasing"])
    if raw.get("dose_terms"):
        out["dose_terms"] = _deep_merge(out.get("dose_terms") or {}, raw["dose_terms"])
    if raw.get("table_notes"):
        out["table_notes"] = {**(out.get("table_notes") or {}), **raw["table_notes"]}
    for i, change in enumerate(raw.get("changes") or []):
        try:
            apply_change(out["document"], change)
        except (KeyError, ValueError) as e:
            raise ValueError(f"definition {name!r}: change {i + 1}: {e}") from None
    return out


def _deep_merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


# ---------------------------------------------------------------------------
# Changes
# ---------------------------------------------------------------------------

def _children_lists(document: list):
    """Every (container, list) pair in the document: the top list, each region
    container's children and each node's children."""
    stack = [(None, document)]
    while stack:
        owner, lst = stack.pop()
        yield owner, lst
        for entry in lst:
            if isinstance(entry, dict) and isinstance(entry.get("children"), list):
                stack.append((entry, entry["children"]))


def _locate(document: list, node_id: str) -> tuple[list, int]:
    """(the list holding node `node_id`, its index)."""
    for _owner, lst in _children_lists(document):
        for i, entry in enumerate(lst):
            if isinstance(entry, dict) and entry.get("id") == node_id:
                return lst, i
    raise KeyError(f"no node {node_id!r}")


def _container(document: list, target: str) -> list:
    """The children list of node `target`, or of the region container named so."""
    for entry in document:
        if isinstance(entry, dict) and entry.get("region") == target and "id" not in entry:
            return entry.setdefault("children", [])
    lst, i = _locate(document, target)
    return lst[i].setdefault("children", [])


def _place(document: list, entries: list, change: dict) -> None:
    places = [p for p in _PLACES if p in change]
    if len(places) != 1:
        raise ValueError(f"name exactly one of {_PLACES}, got {places or 'none'}")
    where = places[0]
    if where == "into":
        lst = _container(document, change["into"])
        at = change.get("at", "last")
        if at not in ("first", "last"):
            raise ValueError(f"at must be first or last, got {at!r}")
        lst[0 if at == "first" else len(lst):0 if at == "first" else len(lst)] = entries
    else:
        lst, i = _locate(document, change[where])
        j = i + 1 if where == "after" else i
        lst[j:j] = entries


def apply_change(document: list, change: dict) -> None:
    """Apply one change (see the module docstring) to a raw document in place."""
    if not isinstance(change, dict):
        raise ValueError(f"a change must be a mapping, got {type(change).__name__}")
    ops = [op for op in _OPS if op in change]
    if len(ops) != 1:
        raise ValueError(f"a change names exactly one of {_OPS}, got {ops or 'none'}")
    op = ops[0]
    if op == "set":
        fields = {k: v for k, v in change.items() if k != "set"}
        if not fields or {"id", "children"} & set(fields):
            raise ValueError("set changes a node's fields (not its id or children)")
        lst, i = _locate(document, change["set"])
        for k, v in fields.items():
            if v is None:
                lst[i].pop(k, None)
            else:
                lst[i][k] = copy.deepcopy(v)
    elif op == "remove":
        lst, i = _locate(document, change["remove"])
        del lst[i]
    elif op == "insert":
        entries = change["insert"]
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            raise ValueError("insert takes a list of node entries")
        _place(document, copy.deepcopy(entries), change)
    elif op == "move":
        lst, i = _locate(document, change["move"])
        entry = lst.pop(i)
        _place(document, [entry], change)


# ---------------------------------------------------------------------------
# A study's definition
# ---------------------------------------------------------------------------

# The definition of a study with none of its own: the proposed standard — the
# latest published generation (NIEHS-12, 13, April 2026) plus the sections
# proposed beyond it (the user's decision, 2026-10-21).
DEFAULT_DEFINITION = "eras/niehs-proposed"


def study_definition_name(dtxsid: str) -> str | None:
    """``studies/<DTXSID>/document`` when the study has its own definition."""
    name = f"studies/{validate_dtxsid(dtxsid)}/document"
    return name if (templates_dir() / f"{name}.yaml").exists() else None


def report_of_member(dtxsid: str) -> str | None:
    """The report session whose ``studies.json`` lists this session as one of
    its studies (rendering.report_compose: NIEHS-12/13's ``<id>_rat`` /
    ``<id>_mouse``); None for a session no report composes."""
    import json
    from common.paths import SESSIONS_DIR
    for path in sorted(SESSIONS_DIR.glob("*/studies.json")):
        try:
            stated = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(stated, dict) and dtxsid in stated.values():
            return path.parent.name
    return None


def current_definition_name(dtxsid: str) -> str:
    """The definition the files give a study.  The one a person created for
    it (document_model.session_definition), or for the report that composes
    it, comes before anything keyed to its chemical; then its own
    (``studies/<DTXSID>``); else, for a study a report composes, its report's
    (a member's data is written for it, and alone it renders as that report's
    part); else DEFAULT_DEFINITION."""
    from document_model import session_definition

    if session_definition.stated(dtxsid) is not None:
        return session_definition.name_of(dtxsid)
    report = report_of_member(dtxsid)
    if report and report != dtxsid and session_definition.stated(report) is not None:
        return session_definition.name_of(report)
    own = study_definition_name(dtxsid)
    if own:
        return own
    if report and report != dtxsid:
        return study_definition_name(report) or DEFAULT_DEFINITION
    return DEFAULT_DEFINITION


def definition_name(dtxsid: str) -> str:
    """The definition a study renders from: its pinned snapshot when the
    session FIXES its definition (document_model.definition_pin), else the
    current one."""
    from document_model.definition_pin import pinned_name
    return pinned_name(dtxsid) or current_definition_name(dtxsid)


def packaging_of(raw) -> str:
    """A composed definition's packaging (chunked when it declares none)."""
    return (raw.get("packaging") if isinstance(raw, dict) else None) or "chunked"


# ---------------------------------------------------------------------------
# The formats' names (Q-M1-6, signed 2026-10-15)
# ---------------------------------------------------------------------------

# What each era is called where a person chooses or reads a study's format.
# ``title`` is the full name — the books in brackets are the ones published in
# the format, said so ("the format of …"): read bare, "(NIEHS-12, 13)" beside a
# study looked like the study belonged to both books (the maintainer,
# 2026-11-30).  ``short`` fits a table cell, ``phrase`` is the
# name inside a sentence ("… is written in <phrase>").  Declared here, beside
# DEFAULT_DEFINITION, so no screen or route names a format itself.  An era
# with no entry is named by its file (``era_title``), never guessed.
ERA_TITLES: dict[str, dict[str, str]] = {
    "eras/ntp-rr-2018": {
        "title": "NTP Research Report, as published in December 2018 (the format of RR-8)",
        "short": "NTP Research Report, 2018",
        "phrase": "the NTP Research Report as published in 2018",
    },
    "eras/niehs-2022": {
        "title": "NIEHS Report, as published in October 2022 (the format of NIEHS-02 … 06), one file",
        "short": "NIEHS Report, October 2022",
        "phrase": "the NIEHS Report as published in October 2022",
    },
    "eras/niehs-2023": {
        "title": "NIEHS Report, as published in March 2023 (the format of NIEHS-07 … 10)",
        "short": "NIEHS Report, March 2023",
        "phrase": "the NIEHS Report as published in March 2023",
    },
    "eras/niehs-2026": {
        "title": "NIEHS Report, as published in 2026 (the format of NIEHS-12 and 13)",
        "short": "NIEHS Report, 2026",
        "phrase": "the NIEHS Report as published in 2026",
    },
    # The default since 2026-10-21 (DEFAULT_DEFINITION). Words not yet signed.
    "eras/niehs-proposed": {
        "title": ("Proposed NIEHS Report standard: the 2026 format with the gene set "
                  "semantic map and clusters; the format for new studies"),
        "short": "Proposed NIEHS standard",
        "phrase": "the proposed NIEHS Report standard",
    },
}

# What a definition may alter besides its structure (_DEFINITION_KEYS), in the
# words a person reads ("… with its own series details").
ALTERATION_WORDS: dict[str, str] = {
    "packaging": "packaging",
    "object_position": "placement of tables and figures",
    "book_meta": "series details",
    "phrasing": "wording",
    "tissue_order": "order of tissues",
    "abstract_genes": "naming of genes in the abstract",
}


def era_title(era: str | None) -> dict[str, str]:
    """{title, short, phrase} of an era; an undeclared one is named by its file."""
    if era in ERA_TITLES:
        return dict(ERA_TITLES[era])
    name = era or "an undeclared format"
    return {"title": name, "short": name, "phrase": name}


def definition_outline(name: str) -> dict:
    """Where a definition stands among the declared formats, read from the
    files without composing them: ``{era, changes, alters}``.

    ``era`` is the first ``eras/…`` definition on its ``extends`` chain (the
    name itself when it is one; None when the chain reaches no era).
    ``changes`` counts the structural changes the definitions between it and
    its era state; ``alters`` lists the other keys they set (book_meta, …),
    in ALTERATION_WORDS order.  Cheap: one small YAML read per link."""
    changes, alters = 0, []
    seen: list[str] = []
    current: str | None = name
    while current and not current.startswith("eras/"):
        if current in seen:
            raise ValueError(f"definition {name!r}: extends cycle {' -> '.join((*seen, current))}")
        seen.append(current)
        raw = _read(current)
        if not is_extension(raw):
            return {"era": None, "changes": changes, "alters": alters}
        changes += len(raw.get("changes") or [])
        alters += [k for k in ALTERATION_WORDS if k in raw and k not in alters]
        current = str(raw["extends"])
    return {"era": current, "changes": changes,
            "alters": [k for k in ALTERATION_WORDS if k in alters]}


# The name this had before it was public: callers not moved over yet use it.
_templates_dir = templates_dir
