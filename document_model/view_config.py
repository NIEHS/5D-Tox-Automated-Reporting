"""
view_config.py — per-DTXSID report VIEWS (structure + filters).

A single processed dataset can be projected into multiple report views, each with
its own document STRUCTURE and its own data FILTERS (which sexes/assays/organs/genes
appear) — and, later, its own computational METHODS.  Phase 2 made the compute
caches filter-agnostic (the full superset), so a view is purely a render-time
projection: no reprocessing when you switch or add one.

A "view" is a saved LENS over the one evolving report, NOT a coexisting version in
a branch/tag tree (ADR-0020: one report that evolves, with history behind it).
Content history/undo lives elsewhere (session_store save_section version numbers +
the /api/session/.../history routes) — that is the "history behind it" and is
distinct from a view.

Storage: ``sessions/<dtxsid>/views/<name>.yaml``.  Each file is a mapping:

    document:   [ ...node entries... ]     # optional — falls back to the global tree
    filters:                               # optional — canonical filter shape
      organs:   {area: {sex|"*": [tokens]}}
      sex:      {area: {sex|"*": [tokens]}}
      assays:   {area: {sex|"*": [tokens]}}
      genes:    {"*": {"*": [tokens]}}
      gene_sets:{"*": {"*": [tokens]}}
    charts:     [types] | null             # optional — closed-vocab enable list
    methods:    { ... }                    # optional — reserved for phase 4

Filter resolution, most specific first (``resolve_view_filters``):
  1. the session's view file (``sessions/<dtxsid>/views/<name>.yaml``);
  2. the study overlay ``templates/studies/<dtxsid>/view.yaml`` — a study's
     version-controlled selections (ADR-0027 §1), e.g. NIEHS-10's "Select"
     endpoints and its liver-only, male-only Table 3;
  3. the shared template, which selects nothing (every organ, sex and
     endpoint), so a new study is never filtered by another study's choices.
A layer counts when it declares ``filters`` or ``charts``.  Back-compat: a legacy single
``sessions/<dtxsid>/document.yaml`` (document_config) is surfaced as the
``default`` view's structure when no views/ dir exists.

Only structure + filters are handled here; the heavy compute never sees a
view.  History/archive mirrors document_config (each save archives the prior
file under history/_views/<name>/).
"""

from __future__ import annotations

from pathlib import Path

import yaml

from common.paths import SESSIONS_DIR
from common.dtxsid import validate_dtxsid

_VIEWS_DIR = "views"
_VIEWS_HISTORY = "_views"
DEFAULT_VIEW = "default"


def views_dir(dtxsid: str) -> Path:
    """Directory holding a session's view files (may not exist)."""
    return SESSIONS_DIR / validate_dtxsid(dtxsid) / _VIEWS_DIR


def view_path(dtxsid: str, name: str) -> Path:
    """Path to one view file (may not exist).  ``name`` is a bare slug."""
    return views_dir(dtxsid) / f"{_safe_name(name)}.yaml"


def _safe_name(name: str) -> str:
    """A filesystem-safe view slug.  Rejects path separators / traversal so a
    view name can never escape the views/ dir."""
    slug = (name or "").strip()
    if not slug or "/" in slug or "\\" in slug or slug in (".", ".."):
        raise ValueError(f"invalid view name {name!r}")
    return slug


def list_views(dtxsid: str) -> list[str]:
    """Names of a session's saved views, sorted; always includes 'default'.

    'default' is implicit — it exists conceptually even with no file (it means
    "the global template's structure + filters"), so callers can always render
    it.  Any *.yaml under views/ is a named view."""
    names = {DEFAULT_VIEW}
    d = views_dir(dtxsid)
    if d.exists():
        names.update(p.stem for p in d.glob("*.yaml") if p.is_file())
    return sorted(names)


def load_view(dtxsid: str, name: str) -> dict:
    """
    Load a view's raw mapping (``{document?, filters?, charts?, methods?}``).

    Returns ``{}`` for a view with no file — including ``default`` when no
    file exists (the caller then falls back to the global template).  Raises
    ValueError if the stored YAML is not a mapping.
    """
    path = view_path(dtxsid, name)
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(
            f"view {name!r} must be a YAML mapping, got {type(data).__name__}"
        )
    return data


def save_view(dtxsid: str, name: str, data: dict) -> None:
    """
    Validate then persist a view mapping, archiving any prior file.

    Validates the STRUCTURE (if a ``document`` block is present) with the same
    full tree build document_config uses, so an invalid structure never lands.
    The ``filters`` block is normalized to the canonical
    ``{dimension: {area: {sex_key: [tokens]}}}`` shape and validated on the way
    in (document_template.normalize_filters_block) — the render-time consumer
    (resolve_report_allowlist) assumes that shape, so a non-canonical or
    malformed filters block must be caught here, not crash at render.  A bad
    ``charts`` block (must be a list of type strings, or null) is rejected too.
    """
    if not isinstance(data, dict):
        raise ValueError("view data must be a mapping")
    document = data.get("document")
    if document is not None:
        # Reuse document_config's validating tree build (raises on bad structure).
        from document_model.document_config import _tree_from_document_list
        if not isinstance(document, list):
            raise ValueError("view 'document' must be a list of node entries")
        _tree_from_document_list(document)

    # Normalize + validate filters (canonical shape), so render never sees a
    # legacy/malformed shape.  Rewrite the stored value with the canonical form.
    data = dict(data)  # don't mutate the caller's mapping
    if "filters" in data:
        from document_model.document_template import normalize_filters_block
        data["filters"] = normalize_filters_block(data.get("filters"))

    # charts is a closed-vocab enable list: a list of type strings, or null
    # (absent/null ⇒ render all; [] ⇒ render none — presence-sensitive, so we
    # keep [] distinct from absent and never coerce it away).
    if "charts" in data and data["charts"] is not None:
        charts = data["charts"]
        if not isinstance(charts, list) or not all(isinstance(c, str) for c in charts):
            raise ValueError("view 'charts' must be a list of type strings, or null")

    path = view_path(dtxsid, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    _archive_before_overwrite(path, _history_dir(dtxsid, name))
    path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )


def delete_view(dtxsid: str, name: str) -> bool:
    """Delete a named view file (archiving it first).  'default' cannot be
    deleted (it is implicit).  Returns True if a file was removed."""
    if _safe_name(name) == DEFAULT_VIEW:
        raise ValueError("the 'default' view cannot be deleted")
    path = view_path(dtxsid, name)
    if not path.exists():
        return False
    _archive_before_overwrite(path, _history_dir(dtxsid, name))
    path.unlink()
    return True


def study_view_path(dtxsid: str) -> Path:
    """The study overlay: ``templates/studies/<dtxsid>/view.yaml`` (may not exist)."""
    from document_model.document_template import TEMPLATES_DIR
    return TEMPLATES_DIR / "studies" / validate_dtxsid(dtxsid) / "view.yaml"


def load_study_view(dtxsid: str) -> dict:
    """The study overlay's mapping (``{filters?, charts?}``), its filters in the
    canonical shape; ``{}`` when the study has none."""
    path = study_view_path(dtxsid)
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must be a YAML mapping, got {type(data).__name__}")
    if "filters" in data:
        from document_model.document_template import normalize_filters_block
        data = {**data, "filters": normalize_filters_block(data.get("filters"))}
    return data


def effective_view(dtxsid: str, name: str = DEFAULT_VIEW) -> dict | None:
    """The view layer whose ``filters``/``charts`` apply: the session's view
    file, else the study overlay; None when neither declares them (⇒ the
    shared template's)."""
    view = load_view(dtxsid, name) if name else {}
    if "filters" in view or "charts" in view:
        return view
    study = load_study_view(dtxsid)
    if "filters" in study or "charts" in study:
        return study
    return None


def resolve_view_filters(dtxsid: str, name: str) -> dict:
    """
    The canonical ``{dimension: {area: {sex: [tokens]}}}`` filters + ``charts``
    for a view, ready for the render path.

    Resolution (module docstring): the session's view, else the study overlay,
    else the shared template's filters (document_template.load_report_filters).
    Within the chosen layer an absent ``charts`` falls back to the template's.
    """
    from document_model.document_tree import ACTIVE_TEMPLATE
    from document_model.document_template import load_report_filters

    template = load_report_filters(ACTIVE_TEMPLATE)
    view = effective_view(dtxsid, name)
    if view is None:
        return template
    return {
        "filters": view.get("filters") or {},
        "charts": view["charts"] if "charts" in view else template.get("charts"),
    }


def build_view_tree(dtxsid: str, name: str):
    """
    The DocNode tree for a view: its own ``document`` structure if present,
    else the session's legacy document.yaml (document_config), else the study's
    document definition (ADR-0029) — its own, else the definition of a new
    study (document_definition.DEFAULT_DEFINITION).
    """
    view = load_view(dtxsid, name) if name else {}
    document = view.get("document")
    if document is not None:
        from document_model.document_config import _tree_from_document_list
        return _tree_from_document_list(document)
    # Fall back to the legacy per-session single-structure override, then the
    # study's document definition (ADR-0029: its era base plus alterations).
    from document_model.document_config import build_session_tree
    tree = build_session_tree(dtxsid)
    if tree is not None:
        return tree
    from document_model.document_config import _tree_from_document_list
    from document_model.document_definition import definition_name
    from document_model.document_template import load_template
    return _tree_from_document_list(load_template(definition_name(dtxsid)))


def study_definition_name(dtxsid: str) -> str | None:
    """The study's document definition (``templates/studies/<DTXSID>/document``),
    None when it has none."""
    from document_model.document_definition import study_definition_name as name_of
    return name_of(dtxsid)


def study_document_facts(dtxsid: str) -> dict:
    """The study-level facts of the definition a study renders from (ADR-0029):
    ``book_meta`` (the series, publisher, permissions), ``packaging``,
    ``object_position``, ``tissue_order``, ``abstract_genes``, ``phrasing``,
    ``foreword``, ``dose_terms``, ``organ_descriptions`` and
    ``organ_description_order``, ``table_notes`` and ``citation_style``, from the study's definition, else the
    definition of a new study (DEFAULT_DEFINITION)."""
    from document_model.document_definition import definition_name
    from document_model.document_template import (
        load_abstract_genes, load_book_meta, load_citation_style, load_dose_terms, load_foreword,
        load_object_position, load_organ_description_order, load_organ_descriptions,
        load_packaging, load_pca_figure, load_phrasing, load_table_notes, load_tissue_order,
    )
    name = definition_name(dtxsid)
    return {"book_meta": load_book_meta(name), "packaging": load_packaging(name),
            "object_position": load_object_position(name),
            "tissue_order": load_tissue_order(name),
            "abstract_genes": load_abstract_genes(name),
            "phrasing": load_phrasing(name),
            "foreword": load_foreword(name),
            "dose_terms": load_dose_terms(name),
            "organ_descriptions": load_organ_descriptions(name),
            "organ_description_order": load_organ_description_order(name),
            "table_notes": load_table_notes(name),
            "citation_style": load_citation_style(name),
            "pca_figure": load_pca_figure(name)}


# ---------------------------------------------------------------------------
# History / archive — mirrors document_config._archive_before_overwrite.
# ---------------------------------------------------------------------------

def _history_dir(dtxsid: str, name: str) -> Path:
    return SESSIONS_DIR / validate_dtxsid(dtxsid) / "history" / _VIEWS_HISTORY / _safe_name(name)


def _archive_before_overwrite(path: Path, history_dir: Path) -> None:
    if not path.exists():
        return
    from common.clock import now_iso
    safe_ts = now_iso().replace(":", "-")
    history_dir.mkdir(parents=True, exist_ok=True)
    (history_dir / f"{safe_ts}{path.suffix}").write_text(
        path.read_text(encoding="utf-8"), encoding="utf-8",
    )
