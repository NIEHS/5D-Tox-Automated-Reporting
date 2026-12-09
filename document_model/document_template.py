"""
document_template.py — load a data-driven document template and instantiate it
into the canonical DocNode tree (ADR-0003, Phase 2).

A *template* is data (a YAML file under templates/): an ordered, nested
selection of component types from the catalog (render_capabilities).  This
module turns that data into the runtime DocNode tree the renderers and the
navigation panel consume.  So the document structure is now AUTHORED as data
and the in-memory tree is the OUTPUT of instantiating it — invariant #2 (the
tree drives all structure) is preserved; only the tree's *source* moved from a
hand-written Python literal to a template the instantiator reproduces.

Three things the template does NOT carry, because they are computed:

  - level — derived as `0 if the type is headingless else nesting depth`,
    using the catalog's `headingless` flag.
  - table_number — positional, assigned later by the numbering pre-pass
    (compute_table_numbers).
  - figure_number — reserved positional field; there is no DocNode-level
    figure-numbering pass yet (genomics chart figure numbers are assigned on
    the chart payloads by genomics_charts.attach_genomics_charts), so it stays
    None on the tree today.

Single source of truth for the node shape
------------------------------------------
The set of fields a template node may bind is DERIVED from the DocNode
dataclass (document_node.DocNode) — see `_BINDING_FIELDS` — rather than
re-listed here.  Adding a field to DocNode therefore cannot silently diverge
from what the instantiator forwards or what the validator accepts.

Import graph (no cycle): document_node (a leaf module) ← document_template ←
document_tree; document_template also reads the catalog (render_capabilities).
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------

import re
from dataclasses import fields
from pathlib import Path


from document_model.document_node import DocNode
from document_model.content_item import ContentItem
from styling_export.freeform_content import VALID_REPRESENTATIONS, resolve_freeform
from document_model.render_capabilities import (
    AUTHORED_FIGURE_SUBTYPES,
    BINDINGS,
    COMPONENT_CATALOG,
    CONTENT_KINDS,
    FIGURE_SUBTYPES,
    BITS_PART_ELEMENTS,
    PACKAGING_PART_ELEMENTS,
    ROLE_PROFILE,
    bindings_for,
    capabilities_for,
    default_binding_for,
    default_book_part_type,
    default_element,
    is_allowed_child,
    is_captionable,
    is_headingless,
    preset_for,
    required_bindings_for,
    role_for,
)


# ---------------------------------------------------------------------------
# Constants — derived from the DocNode shape so they cannot drift
# ---------------------------------------------------------------------------

# Where authored templates live.  One file per template; YAML is the authoring
# format (comments, readability), JSON is the canonical comparison form used by
# the golden-tree test.
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"

# DocNode fields the instantiator computes or handles specially, so a template
# must NOT bind them by name:
#   level, table_number, figure_number — computed
#   node_type — bound via the template's `type` key (the one renamed field)
#   children  — recursion, not a scalar binding
#   region    — set by the top-level region container (ADR-0004 amendment d),
#               inherited by descendants — never authored on a node entry.
#   resolved_content — computed by _instantiate_node from the authored
#               content/content_file/representation (freeform nodes); never
#               authored.
# `role` and `binding` (ADR-0025) are NOT listed: they are DocNode fields a
# template entry MAY carry — `role` only to assert the preset's role, `binding`
# to pick one of the preset's listed bindings — and the instantiator fills in
# the computed/default value when an entry omits them.
_COMPUTED_OR_SPECIAL = frozenset(
    {"level", "node_type", "children", "content_items", "table_number",
     "figure_number", "region", "resolved_content",
     # ADR-0025 §5 / ADR-0028 §3: numbering products, never authored.
     "appendix_letter", "appendix_scope", "table_label", "figure_label",
     "sec_label",
     # ADR-0029: set when a `repeat` section is expanded per study.
     "scope_species", "scope_organ", "scope_analysis"}
)

# ADR-0029: what a section may repeat over (document_tree.study_tree).
_REPEATS = ("deposit_species", "study_species", "genomic_organs", "genomic_analyses",
            "study_analyses")
# What generated prose may cite a node as (DocNode.cited_as).
CITED_AS = ("supplemental-data", "gene-set-summary-table", "efdr-table",
            "genomic-figures-appendix", "organ-weight-descriptions")

# How a citation is written where it is printed (ADR-0038): a superscript
# number after the punctuation, as every published book prints them
# ("…Dunnett.²⁰", "…samples.³⁻⁶"), or a bracketed number ("[3, 7]").  Declared
# for the document (``citation_style:``) and, where a section differs, on its
# node (DocNode.citation_style).
CITATION_STYLES = ("superscript", "bracket")
DEFAULT_CITATION_STYLE = "superscript"

# The component types whose content is AUTHORED (in the template or an external
# file) rather than read from the pipeline data dict, as content / content_file
# / representation.  Their content bindings get a dedicated validation branch +
# a resolve step at instantiation.  `authored-table` (ADR-0025) joins the two
# freeform types: its caption is a table caption, its body is supplied markup.
_FREEFORM_TYPES = frozenset({"freeform-page", "freeform-block", "authored-table"})

# Types that name a SUPPLIED FILE in `content_file` WITHOUT a representation
# (the file is not markup to splice): a supplementary-material entry names its
# data file; an authored figure (subtype diagram / photograph) names its image.
_FILE_ONLY_TYPES = frozenset({"supplementary-material"})

# Node types that may carry a `subtype`.  For cover/title-page it selects the
# branded cover layout (see cover_layouts); for `figure` it is the pictorial KIND
# (render_capabilities.FIGURE_SUBTYPES: chart | logo — ADR-0012).  A subtype on
# any other type is a template authoring error.
_SUBTYPABLE_TYPES = frozenset({"cover", "title-page", "figure"})

# Valid region names — project directly to BITS <front-matter> / <book-body> /
# <book-back> on a future BITS export (ADR-0004 amendment d).
_VALID_REGIONS: tuple[str, ...] = ("front", "body", "back")
_REGION_CONTAINER_KEYS = frozenset({"region", "children"})

# The scalar binding fields a template node supplies BY THE SAME NAME as the
# DocNode field (id, title, data_key, platform, narrative_key, ready_key,
# methods_key).  DERIVED from DocNode so there is ONE source of truth: add a
# (non-computed) field to DocNode and it becomes forwardable automatically,
# with no risk of the validator and the constructor disagreeing.
_BINDING_FIELDS = tuple(
    f.name for f in fields(DocNode) if f.name not in _COMPUTED_OR_SPECIAL
)

# Every key a template node entry may carry: the binding fields plus `type`
# (→ node_type), `children` (recursion), and `content_items` (ADR-0003 Part B
# ordered sub-addressable items).  Anything else is an authoring mistake (a typo,
# a stale field) and is rejected loudly.
_KNOWN_KEYS = frozenset(_BINDING_FIELDS) | {"type", "children", "content_items"}

# Keys every node entry must supply regardless of type.  `type` is required
# too, UNLESS the entry states an explicit `role` + `binding` pair that resolves
# to a preset (see _resolve_type) — ADR-0025 §4: presets are sugar.
_REQUIRED_KEYS = ("id", "title")


# ---------------------------------------------------------------------------
# Helper / validation functions (private)
# ---------------------------------------------------------------------------

def _resolve_type(entry: dict) -> str:
    """
    The catalog type (preset) a validated-shape entry denotes.

    Either the entry names a `type`, or it states a `role` + `binding` pair
    (ADR-0025 §4) that resolves to the canonical preset for that pair.  A pair
    with no preset is a loud error naming the pair, so an author learns that the
    combination needs an emitter before it can be used — never a silent
    fallback to some other type.
    """
    node_id = entry.get("id", "<no-id>")
    if "type" in entry:
        return entry["type"]
    role, binding = entry.get("role"), entry.get("binding")
    if not role or not binding:
        raise ValueError(
            f"template node {node_id!r} is missing required key 'type' "
            f"(or an explicit 'role' + 'binding' pair)"
        )
    if role not in ROLE_PROFILE:
        raise ValueError(
            f"template node {node_id!r}: role {role!r} is not in the profile "
            f"(known: {sorted(ROLE_PROFILE)})"
        )
    if binding not in BINDINGS:
        raise ValueError(
            f"template node {node_id!r}: binding {binding!r} is not a binding "
            f"(known: {sorted(BINDINGS)})"
        )
    preset = preset_for(role, binding)
    if preset is None:
        raise ValueError(
            f"template node {node_id!r}: no canonical preset for role {role!r} "
            f"with binding {binding!r} — name an explicit `type:` instead"
        )
    return preset


def _validate_entry(entry: dict, parent_type: str | None) -> None:
    """
    Reject a malformed template entry before it becomes a broken tree node.

    Checks, in order: it's a mapping; it has the required keys; it has no
    unknown keys; its type exists in the catalog (or its role + binding pair
    resolves to one); an explicit `role` matches the preset and an explicit
    `binding` is one the preset lists; the role profile permits this type under
    its parent; and every field the type REQUIRES (e.g. a `table` needs a
    `platform`) is present and non-empty.
    """
    if not isinstance(entry, dict):
        raise ValueError(
            f"template node must be a mapping, got {type(entry).__name__}: {entry!r}"
        )

    node_id = entry.get("id", "<no-id>")

    missing = [k for k in _REQUIRED_KEYS if k not in entry]
    if missing:
        raise ValueError(f"template node {node_id!r} is missing required key(s): {missing}")

    unknown = set(entry) - _KNOWN_KEYS
    if unknown:
        raise ValueError(f"template node {node_id!r} has unknown key(s): {sorted(unknown)}")

    node_type = _resolve_type(entry)
    if node_type not in COMPONENT_CATALOG:
        raise ValueError(
            f"template node {node_id!r} uses type {node_type!r}, which is not in the catalog"
        )

    # ADR-0025: an explicit `role` may only ASSERT the preset's role (the tree
    # carries the computed role either way); an explicit `binding` must be one
    # the preset admits — `binding: llm` on a data table is a lie the workflow
    # would act on, so it is refused here.
    role = entry.get("role")
    if role is not None and role != role_for(node_type):
        raise ValueError(
            f"template node {node_id!r}: role {role!r} does not match type "
            f"{node_type!r} (role {role_for(node_type)!r})"
        )
    binding = entry.get("binding")
    if binding is not None and binding not in bindings_for(node_type):
        raise ValueError(
            f"template node {node_id!r}: binding {binding!r} is not one type "
            f"{node_type!r} admits ({list(bindings_for(node_type))})"
        )

    # Containment grammar: a child's type must be an allowed child of its
    # parent's type.  Top-level nodes have no parent and are not checked here.
    if parent_type is not None and not is_allowed_child(parent_type, node_type):
        raise ValueError(
            f"template node {node_id!r}: type {node_type!r} is not an allowed child "
            f"of parent type {parent_type!r}"
        )

    # Required bindings: a type may declare wiring it cannot render without
    # (e.g. a `table` must name a `platform`).  Catch the omission HERE, at
    # load time, instead of as a silently-empty section at render time.
    for binding in required_bindings_for(node_type):
        value = entry.get(binding)
        if value is None or value == "":
            raise ValueError(
                f"template node {node_id!r} of type {node_type!r} is missing "
                f"required binding {binding!r}"
            )

    # Layout settings are gated on the type's capability (ADR-0003 Amendment 1):
    # orientation may only be authored on an orientable type, and only as
    # portrait/landscape.  A bad hand-edit fails loudly at load time.
    orientation = entry.get("orientation")
    if orientation is not None:
        if orientation not in ("portrait", "landscape"):
            raise ValueError(
                f"template node {node_id!r}: orientation must be 'portrait' or "
                f"'landscape', got {orientation!r}"
            )
        if not capabilities_for(node_type).orientable:
            raise ValueError(
                f"template node {node_id!r}: orientation set but type "
                f"{node_type!r} is not orientable"
            )

    # Captions are gated on the type's captionable flag (ADR-0004 amendment a):
    # caption only on table-like types (BITS <table-wrap>/<fig>); a section
    # carries only <title>.  Empty/None captions are simply absent.
    if entry.get("caption") and not is_captionable(node_type):
        raise ValueError(
            f"template node {node_id!r}: caption set but type "
            f"{node_type!r} is not captionable"
        )

    _validate_deposit_fields(entry, node_id, node_type)

    # Authored-content bindings (freeform-page / freeform-block / authored-table).
    if node_type in _FREEFORM_TYPES:
        _validate_freeform_entry(entry, node_id)
    elif node_type in _FILE_ONLY_TYPES and entry.get("binding") == "derived":
        _validate_derived_file_list(entry, node_id)
    elif node_type in _FILE_ONLY_TYPES or (
        node_type == "figure" and entry.get("subtype") in AUTHORED_FIGURE_SUBTYPES
    ):
        # A supplied FILE (a data file, an image): `content_file` names it and
        # nothing else applies — no inline content, no representation.
        _validate_file_only_entry(entry, node_id, node_type)
    elif any(entry.get(k) for k in ("content", "content_file", "representation")):
        # content/content_file/representation only mean something on the
        # authored types; flag a stray binding on any other type rather than
        # silently ignoring it.
        raise ValueError(
            f"template node {node_id!r} of type {node_type!r}: "
            f"content/content_file/representation are only valid on "
            f"{sorted(_FREEFORM_TYPES | _FILE_ONLY_TYPES)} (or an authored figure)"
        )

    # `subtype` (which branded cover layout) is only meaningful on cover /
    # title-page; flag a stray subtype on any other type (same discipline as the
    # freeform bindings above) rather than silently ignoring it.
    if entry.get("subtype") and node_type not in _SUBTYPABLE_TYPES:
        raise ValueError(
            f"template node {node_id!r} of type {node_type!r}: "
            f"subtype is only valid on {sorted(_SUBTYPABLE_TYPES)}"
        )
    # A figure's subtype is its provenance declaration (ADR-0023) and must be a
    # known kind — an unknown one would render as a chart-shaped pending note.
    if node_type == "figure" and entry.get("subtype") and entry["subtype"] not in FIGURE_SUBTYPES:
        raise ValueError(
            f"template node {node_id!r}: figure subtype {entry['subtype']!r} is not "
            f"one of {sorted(FIGURE_SUBTYPES)}"
        )

    # ADR-0003 Part B: validate an authored content_items list (if any).
    if entry.get("content_items"):
        _validate_content_items(entry["content_items"], node_id)

    _validate_bits_part_fields(entry, node_id, parent_type)
    _validate_flow_before_sections(entry, node_id)


# Roles that are FLOW content (BITS blocks) and so must precede any titled
# sub-section among their siblings — the (blocks)*, sec* content model.
_FLOW_ROLES = frozenset({"table-wrap", "fig", "supplementary-material"})


def _validate_bits_part_fields(entry: dict, node_id: str, parent_type: str | None) -> None:
    """ADR-0028 §1/§6: `element` / `book_part_type` name a top-level PART, so they
    are refused on nested nodes; `element` must be a part-level BITS element;
    `parts` is a list of part labels."""
    for key in ("element", "book_part_type"):
        if entry.get(key) is not None and parent_type is not None:
            raise ValueError(
                f"template node {node_id!r}: {key!r} names a top-level part "
                f"and is not valid on a nested node"
            )
    element = entry.get("element")
    if element is not None and element not in BITS_PART_ELEMENTS:
        raise ValueError(
            f"template node {node_id!r}: element {element!r} is not a part-level "
            f"BITS element (known: {sorted(BITS_PART_ELEMENTS)})"
        )
    parts = entry.get("parts")
    if parts is not None and (
        not isinstance(parts, list) or not all(isinstance(p, str) and p.strip() for p in parts)
    ):
        raise ValueError(
            f"template node {node_id!r}: parts must be a list of non-empty labels"
        )


def _validate_flow_before_sections(entry: dict, node_id: str) -> None:
    """ADR-0028 §4 (the ADR-0025 §6 rule, now enforced): among a node's
    children, flow content — a table, a figure, a supplied file — may not follow
    a TITLED sub-section, because BITS containers are (blocks)*, sec* and the
    projection keeps document order.  An untitled authored block (a
    freeform-block with no title) is flow, not a sub-section."""
    seen_section: str | None = None
    for child in entry.get("children", []) or []:
        if not isinstance(child, dict):
            continue  # reported by the child's own validation
        child_role = role_for(_resolve_type(child))
        if child_role in _FLOW_ROLES and seen_section is not None:
            raise ValueError(
                f"template node {node_id!r}: {child.get('id')!r} ({child_role}) follows "
                f"the sub-section {seen_section!r}; tables, figures and supplied files "
                f"must come before a section's sub-sections — nest it in the section "
                f"it belongs to"
            )
        if child_role == "sec" and (child.get("title") or "").strip():
            seen_section = child.get("id")


def _validate_content_items(items, node_id: str) -> None:
    """Validate a node's authored content_items list (ADR-0003 Part B).

    Loud, load-time checks mirroring _validate_entry's discipline: the list is a
    list of mappings; each item has `id` + `kind`; no unknown keys; `kind` is in
    CONTENT_KINDS; content source is exactly one of `text` xor `data_key`;
    `orientation` (if set) is portrait/landscape; and item ids are UNIQUE WITHIN
    the component (not global — the composite "<node>::<item>" key is what is
    addressed, so cross-component reuse is legitimate and must NOT be indexed
    globally)."""
    if not isinstance(items, list):
        raise ValueError(
            f"template node {node_id!r}: content_items must be a list, "
            f"got {type(items).__name__}"
        )
    seen: set[str] = set()
    for i, item in enumerate(items):
        where = f"template node {node_id!r} content_items[{i}]"
        if not isinstance(item, dict):
            raise ValueError(f"{where}: each item must be a mapping, got {type(item).__name__}")
        unknown = set(item) - _CONTENT_ITEM_KEYS
        if unknown:
            raise ValueError(f"{where}: unknown key(s) {sorted(unknown)}")
        item_id = item.get("id")
        if not item_id:
            raise ValueError(f"{where}: missing required 'id'")
        kind = item.get("kind")
        if kind not in CONTENT_KINDS:
            raise ValueError(
                f"{where} (id={item_id!r}): kind {kind!r} is not a content kind "
                f"(known: {sorted(CONTENT_KINDS)})"
            )
        # Content source: exactly one of inline `text` or a `data_key` pointer.
        has_text = item.get("text") is not None
        has_data_key = bool(item.get("data_key"))
        if has_text and has_data_key:
            raise ValueError(f"{where} (id={item_id!r}): set only one of 'text' or 'data_key'")
        orientation = item.get("orientation")
        if orientation is not None and orientation not in ("portrait", "landscape"):
            raise ValueError(
                f"{where} (id={item_id!r}): orientation must be 'portrait' or "
                f"'landscape', got {orientation!r}"
            )
        if item_id in seen:
            raise ValueError(
                f"{where}: duplicate content-item id {item_id!r} within node "
                f"{node_id!r} (item ids must be unique within a component)"
            )
        seen.add(item_id)


def _validate_derived_file_list(entry: dict, node_id: str) -> None:
    """A DERIVED supplementary-material node lists the study's deposited files of
    one kind (`deposit_group`, pipeline.deposit.KINDS); it names no file itself."""
    from pipeline.deposit import KINDS
    if entry.get("deposit_group") not in KINDS:
        raise ValueError(
            f"template node {node_id!r}: a derived supplementary-material lists one "
            f"deposit_group of {list(KINDS)}, got {entry.get('deposit_group')!r}"
        )
    if entry.get("content_file") or entry.get("content") is not None:
        raise ValueError(
            f"template node {node_id!r}: a derived supplementary-material lists the "
            f"deposit; it names no content_file / content of its own"
        )


def _validate_deposit_fields(entry: dict, node_id: str, node_type: str) -> None:
    """`deposit_group` belongs to a derived supplementary-material; `repeat`
    names one of _REPEATS on a section or a table."""
    if entry.get("deposit_group") is not None and not (
            node_type in _FILE_ONLY_TYPES and entry.get("binding") == "derived"):
        raise ValueError(f"template node {node_id!r}: deposit_group is only valid on a "
                         f"derived supplementary-material")
    repeat = entry.get("repeat")
    if repeat is not None:
        if repeat not in _REPEATS:
            raise ValueError(f"template node {node_id!r}: repeat must be one of "
                             f"{list(_REPEATS)}, got {repeat!r}")
        if role_for(node_type) not in ("sec", "table-wrap", "fig"):
            raise ValueError(f"template node {node_id!r}: only a section, a table or a "
                             f"figure may repeat")
    if entry.get("first_copy") not in (None, True, False):
        raise ValueError(f"template node {node_id!r}: first_copy is true or false")
    if entry.get("drop_when_uncollected") not in (None, True, False):
        raise ValueError(f"template node {node_id!r}: drop_when_uncollected is true or false")
    if entry.get("drop_when_uncollected") and not entry.get("requires_platform"):
        raise ValueError(f"template node {node_id!r}: drop_when_uncollected needs "
                         f"requires_platform (the data the section is about)")
    if entry.get("caption_suffix") is not None and node_type != "genomics-section":
        raise ValueError(f"template node {node_id!r}: caption_suffix is only valid on a "
                         f"genomics-section")
    if entry.get("entry_narrative") is not None and (
            node_type != "genomics-section" or entry["entry_narrative"] not in (True, False)):
        raise ValueError(f"template node {node_id!r}: entry_narrative is true or false, "
                         f"on a genomics-section")
    if entry.get("intro_key") is not None and node_type != "genomics-section":
        raise ValueError(f"template node {node_id!r}: intro_key is only valid on a "
                         f"genomics-section")
    if entry.get("study_title") is not None and repeat != "study_species":
        raise ValueError(f"template node {node_id!r}: study_title is only valid on a "
                         f"`repeat: study_species` node")
    if entry.get("citation_style") is not None and entry["citation_style"] not in CITATION_STYLES:
        raise ValueError(f"template node {node_id!r}: citation_style must be one of "
                         f"{list(CITATION_STYLES)}, got {entry['citation_style']!r}")
    if entry.get("cited_as") is not None and entry["cited_as"] not in CITED_AS:
        raise ValueError(f"template node {node_id!r}: cited_as must be one of "
                         f"{list(CITED_AS)}, got {entry['cited_as']!r}")
    route = entry.get("requires_route")
    if route is not None:
        from pipeline.study_design import ROUTES
        if route not in ROUTES:
            raise ValueError(f"template node {node_id!r}: requires_route must be one of "
                             f"{list(ROUTES)}, got {route!r}")


def _validate_file_only_entry(entry: dict, node_id: str, node_type: str) -> None:
    """
    Validate a node that names a SUPPLIED FILE (ADR-0025): a supplementary-
    material entry (its data file) or an authored figure (its image).  Rules:
    `content_file` is a required, single, non-empty path; inline `content` and
    `representation` are meaningless here and rejected.  Existence of the file
    is NOT checked at load — the fixture that documents the reference report
    names files the app does not ship; the emitter reports a missing file.
    """
    content_file = entry.get("content_file")
    if not isinstance(content_file, str) or not content_file.strip():
        raise ValueError(
            f"template node {node_id!r} of type {node_type!r}: requires "
            f"`content_file` (the supplied file's path)"
        )
    if entry.get("content") is not None or entry.get("representation"):
        raise ValueError(
            f"template node {node_id!r} of type {node_type!r}: only "
            f"`content_file` applies (no inline content / representation)"
        )


def _validate_freeform_entry(entry: dict, node_id: str) -> None:
    """
    Validate the authored-content bindings of a freeform node.

    Rules:
      - `content` may be an inline string OR a dual-source mapping
        ({latex, html}); `content_file` is an external path OR a dual-source
        mapping of paths ({latex, html}).
      - exactly ONE source: `content` xor `content_file`.
      - a dual-source mapping (inline OR file) needs no `representation`;
        otherwise `representation` ∈ {latex, html, docx} is REQUIRED.
      - `representation: docx` MUST use a single-path `content_file`.
    """
    content = entry.get("content")
    content_file = entry.get("content_file")
    representation = entry.get("representation")

    is_dual_content = isinstance(content, dict)
    is_dual_file = isinstance(content_file, dict)
    has_inline = content is not None
    has_file = content_file is not None and content_file != ""

    if has_inline and has_file:
        raise ValueError(
            f"freeform node {node_id!r}: set exactly one of `content` / "
            f"`content_file`, not both"
        )
    has_session = bool(entry.get("session_content"))
    if entry.get("deposit_text") is not None and not (
            has_session and "{doi}" in str(entry["deposit_text"])):
        raise ValueError(f"freeform node {node_id!r}: `deposit_text` needs `session_content` "
                         "and a {doi} placeholder")
    if not has_inline and not has_file:
        if has_session:
            return  # content is per-study, resolved per request (render_nodes)
        raise ValueError(
            f"freeform node {node_id!r}: requires `content`, `content_file`, "
            f"or `session_content`"
        )

    if is_dual_content or is_dual_file:
        # A dual-source mapping (inline strings OR file paths) carries its own
        # per-surface source; a representation is meaningless (and a
        # `latex`/`html` key must exist).
        mapping = content if is_dual_content else content_file
        which = "content" if is_dual_content else "content_file"
        if not ({"latex", "html"} & set(mapping)):
            raise ValueError(
                f"freeform node {node_id!r}: dual-source `{which}` mapping must "
                f"have a `latex` and/or `html` key"
            )
        if representation is not None:
            raise ValueError(
                f"freeform node {node_id!r}: `representation` is not allowed with "
                f"a dual-source `{which}` mapping"
            )
        return

    # Single-source: representation is required and must be valid.
    if not representation:
        raise ValueError(
            f"freeform node {node_id!r}: `representation` is required "
            f"(one of {sorted(VALID_REPRESENTATIONS)})"
        )
    if representation not in VALID_REPRESENTATIONS:
        raise ValueError(
            f"freeform node {node_id!r}: `representation` must be one of "
            f"{sorted(VALID_REPRESENTATIONS)}, got {representation!r}"
        )
    if representation == "docx" and not has_file:
        raise ValueError(
            f"freeform node {node_id!r}: representation 'docx' requires "
            f"`content_file` (a .docx path)"
        )


def _validate_region_container(entry: dict) -> None:
    """
    Validate a top-level region container ({region: ..., children: [...]}) —
    ADR-0004 amendment d.  Caller has already confirmed `region` is a key.
    """
    extra = set(entry) - _REGION_CONTAINER_KEYS
    if extra:
        raise ValueError(f"region container has unknown key(s): {sorted(extra)}")
    region = entry["region"]
    if region not in _VALID_REGIONS:
        raise ValueError(
            f"region must be one of {list(_VALID_REGIONS)}, got {region!r}"
        )
    children = entry.get("children", [])
    if not isinstance(children, list):
        raise ValueError("region container 'children' must be a list")


# The keys a content_item entry may carry (ADR-0003 Part B).  Mirrors the
# ContentItem dataclass fields; an unknown key is a loud authoring error, same
# discipline as _KNOWN_KEYS for nodes.
_CONTENT_ITEM_KEYS = frozenset({
    "id", "kind", "part", "orientable", "breakable", "orientation",
    "break_before", "break_after", "text", "data_key", "caption",
})


def _instantiate_content_item(item: dict) -> ContentItem:
    """Build one ContentItem from a validated template entry (ADR-0003 Part B).

    Validation (kind membership, text-xor-data_key, id-uniqueness) has already
    run in _validate_content_items; this only constructs.  Absent optional keys
    take the ContentItem dataclass defaults.
    """
    return ContentItem(
        id=item["id"],
        kind=item["kind"],
        part=item.get("part"),
        orientable=bool(item.get("orientable", False)),
        breakable=bool(item.get("breakable", False)),
        orientation=item.get("orientation"),
        break_before=bool(item.get("break_before", False)),
        break_after=bool(item.get("break_after", False)),
        text=item.get("text"),
        data_key=item.get("data_key"),
        caption=item.get("caption"),
    )


def _instantiate_node(
    entry: dict,
    depth: int,
    parent_type: str | None,
    region: str | None,
) -> DocNode:
    """
    Instantiate a single node entry, recursing into its children.  `region`
    is the book region inherited from the top-level region container (ADR-0004
    amendment d); descendants share it.  `depth` (1 at the top) drives level
    derivation; `parent_type` drives containment validation.
    """
    _validate_entry(entry, parent_type)
    node_type = _resolve_type(entry)
    # level is derived, never authored: headingless types (cover, title page,
    # bare data tables) are level 0; everything else takes its nesting depth.
    level = 0 if is_headingless(node_type) else depth
    children = [
        _instantiate_node(c, depth + 1, node_type, region)
        for c in entry.get("children", [])
    ]
    # ADR-0003 Part B: an ordered list of sub-addressable content items the
    # component owns.  Built like `children` (a special, non-scalar-binding key);
    # empty for every current node (none author content_items yet).
    content_items = [_instantiate_content_item(ci) for ci in entry.get("content_items", [])]
    # Forward every binding field by name; an absent optional field becomes
    # None (DocNode's default), exactly matching the old hand-written literal.
    bindings = {name: entry.get(name) for name in _BINDING_FIELDS}
    # ADR-0025: the tree carries both axes explicitly.  `role` is always the
    # preset's (an authored value was already checked to match); `binding` is
    # the authored choice or the preset's default.
    bindings["role"] = role_for(node_type)
    bindings["binding"] = entry.get("binding") or default_binding_for(node_type)
    # ADR-0028 §1: a top-level node carries the BITS part it projects to — the
    # authored `element` / `book_part_type`, else the defaults for its type and
    # region.  Nested nodes project by role and carry neither.
    if parent_type is None:
        element = entry.get("element") or default_element(node_type, region)
        bindings["element"] = element
        # An explicit empty book_part_type means the part has none (the 2022
        # books' Publication Details); absent means the element's default.
        bindings["book_part_type"] = (
            (entry["book_part_type"] or None) if "book_part_type" in entry
            else default_book_part_type(element)
        )
    node = DocNode(
        node_type=node_type, level=level, children=children,
        content_items=content_items, region=region, **bindings
    )
    # Freeform nodes carry AUTHORED content; resolve it to per-surface markup
    # ONCE here (a docx file is parsed a single time) and store it on the node so
    # both renderers just read node.resolved_content.  Validation has already
    # confirmed the source fields are well-formed.
    if node_type in _FREEFORM_TYPES and (node.content is not None or node.content_file):
        node.resolved_content = resolve_freeform(
            node.content, node.content_file, node.representation,
            base_dir=TEMPLATES_DIR,
        )
    return node


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def load_raw(name: str):
    """Parse a template YAML file by name; return the raw deserialized value
    (a list for legacy scaffolds, or a mapping with a ``document:`` key for the
    full config).  Raises FileNotFoundError if absent.  ``@pinned/<id>`` is a
    session's pinned definition (document_model.definition_pin)."""
    from document_model.definition_pin import PINNED, load_snapshot
    if name.startswith(PINNED):
        return load_snapshot(name[len(PINNED):])
    # ``sessions/<id>`` is the definition a person created for a study, kept
    # with the study (document_model.session_definition), not under templates/.
    from document_model.session_definition import PREFIX as _STATED
    path = TEMPLATES_DIR / f"{name}.yaml"
    if not name.startswith(_STATED) and not path.exists():
        raise FileNotFoundError(f"no template named {name!r} at {path}")
    # A definition that `extends` another (ADR-0029) is composed here, so every
    # loader below reads the composed mapping; a full template comes back as
    # read.  Parsed once while its files are unchanged (load_definition): a
    # render asks hundreds of times.
    from document_model.document_definition import load_definition
    return load_definition(name)


def load_template(name: str) -> list[dict]:
    """
    Load a template by name (without extension) from TEMPLATES_DIR.

    Returns the raw list of node-entry dicts (the *document* structure).  The
    file may be EITHER:

      - a bare YAML list of node entries (legacy scaffolds, unit-test fixtures), or
      - a mapping with a ``document:`` key holding that list, alongside optional
        sibling blocks (``chart_style``, ``chart_types``) read by
        :func:`load_chart_style` / :func:`load_chart_types`.

    Either way this returns the document LIST, so ``instantiate``, ``build_tree``,
    and the golden-tree test are unaffected by the sibling blocks.  Raises
    ValueError if the shape is neither.
    """
    data = load_raw(name)
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and "document" in data:
        doc = data["document"]
        if not isinstance(doc, list):
            raise ValueError(
                f"template {name!r}: 'document' must be a list of node entries, "
                f"got {type(doc).__name__}"
            )
        _check_packaging(name, doc, data.get("packaging") or "chunked")
        return doc
    raise ValueError(
        f"template {name!r} must be a YAML list of node entries, or a mapping "
        f"with a 'document' key, got {type(data).__name__}"
    )


def _check_packaging(name: str, document: list, packaging: str) -> None:
    """ADR-0029: every top-level part — its BITS element (declared, else its
    type's default) and book-part-type — is one the NTP report grammar produces
    for the definition's packaging (vocab/ntp-bits-grammar.yaml): a chunked book
    has no top-level <sec>, a single-file one no <book-part> chapters, and no
    book has a part type its template has no heading style for."""
    from document_model.ntp_grammar import part_constructs
    allowed = PACKAGING_PART_ELEMENTS.get(packaging)
    if allowed is None:
        raise ValueError(f"template {name!r}: packaging must be one of "
                         f"{sorted(PACKAGING_PART_ELEMENTS)}, got {packaging!r}")
    constructs = part_constructs(packaging)
    for container in document:
        if not isinstance(container, dict):
            continue
        if "id" in container:                      # a region-less top-level node
            region, entries = None, [container]
        else:                                      # a region container
            region, entries = container.get("region"), container.get("children") or []
        for entry in entries:
            if not isinstance(entry, dict) or "id" not in entry:
                continue
            element = entry.get("element") or default_element(_resolve_type(entry), region)
            if element is None:
                continue                            # print-only (toc, tables-list)
            if element not in allowed:
                raise ValueError(
                    f"template {name!r}: node {entry['id']!r} is a <{element}>, which a "
                    f"{packaging} book does not hold (it holds {sorted(allowed)})"
                )
            bpt = ((entry["book_part_type"] or None) if "book_part_type" in entry
                   else default_book_part_type(element))
            if (element, bpt) not in constructs:
                known = sorted(t or "(none)" for e, t in constructs if e == element)
                raise ValueError(
                    f"template {name!r}: node {entry['id']!r} is a <{element}> of type "
                    f"{bpt or '(none)'}, which no NTP template heading makes in a "
                    f"{packaging} book (types: {known})"
                )


def load_chart_style(name: str) -> dict:
    """
    Load the ``chart_style`` block from a template (the three-layer style config
    consumed by chart_style.resolve_chart_style).  Returns ``{}`` when the file
    is a bare list or has no ``chart_style`` key — so the no-config render path
    (built-in defaults only) is unchanged.

    Validates SHAPE only (loudly): ``chart_style`` must be a mapping whose
    ``defaults``/``types``/``instances`` sub-blocks, when present, are mappings.
    Unknown *style keys* are not fatal here — they are reported per-instance at
    render time (genomics_viz logs chart_style.unknown_style_keys).
    """
    data = load_raw(name)
    if not isinstance(data, dict):
        return {}
    cfg = data.get("chart_style")
    if cfg is None:
        return {}
    if not isinstance(cfg, dict):
        raise ValueError(
            f"template {name!r}: 'chart_style' must be a mapping, "
            f"got {type(cfg).__name__}"
        )
    for sub in ("defaults", "types", "instances"):
        if sub in cfg and not isinstance(cfg[sub], dict):
            raise ValueError(
                f"template {name!r}: chart_style.{sub} must be a mapping, "
                f"got {type(cfg[sub]).__name__}"
            )
    return cfg


_BOOK_META_KEYS = frozenset({"collection", "series", "publisher", "permissions"})


def load_book_meta(name: str) -> dict:
    """
    Load the ``book_meta`` block (ADR-0028 §6): the facts that belong to the
    report SERIES rather than the study — the Bookshelf collection, the series
    title + ISSN, the publisher, the permissions statement — which the BITS
    projection writes into <collection-meta> / <book-meta>.  Returns ``{}`` for a
    bare-list template or one without the block.  Shape-checked loudly: a mapping
    whose known sub-blocks are mappings; an unknown key is an authoring error.
    """
    data = load_raw(name)
    raw = data.get("book_meta") if isinstance(data, dict) else None
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(
            f"template {name!r}: 'book_meta' must be a mapping, got {type(raw).__name__}"
        )
    unknown = set(raw) - _BOOK_META_KEYS
    if unknown:
        raise ValueError(f"template {name!r}: book_meta has unknown key(s): {sorted(unknown)}")
    for key, value in raw.items():
        if not isinstance(value, dict):
            raise ValueError(
                f"template {name!r}: book_meta.{key} must be a mapping, "
                f"got {type(value).__name__}"
            )
    return raw


_POSITIONS = ("float", "anchor")


def load_object_position(name: str) -> dict:
    """The BITS @position of tables and figures per region (ADR-0029):
    ``{body: float, back: anchor}`` style; a region left out gets no
    @position.  Shape-checked loudly."""
    raw = load_raw(name)
    block = raw.get("object_position") if isinstance(raw, dict) else None
    if block is None:
        return {}
    if not isinstance(block, dict) or not all(
            k in ("front", "body", "back") and v in _POSITIONS for k, v in block.items()):
        raise ValueError(f"template {name!r}: object_position maps front/body/back "
                         f"to one of {_POSITIONS}, got {block!r}")
    return block


def load_tissue_order(name: str) -> list[str]:
    """The order the report takes the tissues of its genomic analyses in
    (ADR-0029): the tissues named first, in that order, then the rest
    alphabetically.  [] (all alphabetically) when the template names none."""
    raw = load_raw(name)
    order = raw.get("tissue_order") if isinstance(raw, dict) else None
    if order is None:
        return []
    if not isinstance(order, list) or not all(isinstance(t, str) for t in order):
        raise ValueError(f"template {name!r}: tissue_order is a list of tissues, got {order!r}")
    return [t.strip().lower() for t in order]


# Which of the notes a table may carry the report prints (``table_notes:``):
# a book that makes an exclusion without noting it says so here.
TABLE_NOTES = {"outlier_exclusions": True}


def load_table_notes(name: str) -> dict:
    """The table notes the report prints: TABLE_NOTES, with the definition's
    ``table_notes:`` over it.  ``outlier_exclusions: false`` — the tables do
    not note the values the outlier test excluded (NIEHS-12 excludes them
    silently; NIEHS-13 notes them)."""
    raw = load_raw(name)
    block = raw.get("table_notes") if isinstance(raw, dict) else None
    if block is None:
        return dict(TABLE_NOTES)
    if not isinstance(block, dict) or set(block) - set(TABLE_NOTES) or not all(
            isinstance(v, bool) for v in block.values()):
        raise ValueError(f"template {name!r}: table_notes takes {sorted(TABLE_NOTES)} "
                         f"as true/false, got {block!r}")
    return {**TABLE_NOTES, **block}


def load_phrasing(name: str) -> dict:
    """The wording of the prose the report writes from its data (ADR-0029 §11,
    document_model.phrasing): the definition's ``phrasing:`` block, checked
    against its schema.  {} when the definition states none."""
    from document_model.phrasing import PhrasingError, validate
    raw = load_raw(name)
    block = raw.get("phrasing") if isinstance(raw, dict) else None
    if block is None:
        return {}
    try:
        validate(block)
    except PhrasingError as e:
        raise ValueError(f"template {name!r}: {e}") from None
    return block


_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def load_foreword(name: str) -> list:
    """The Foreword the definition states (``foreword:``, ADR-0029): a list of
    paragraphs, each a string whose ``[text](url)`` links become inline
    ext-link units (render_common's inline model).  [] when the definition
    states none, except a session's snapshot pinned before the block existed,
    which takes the shared template's."""
    from rendering.render_common import make_ext_link
    from document_model.definition_pin import PINNED
    raw = load_raw(name)
    paras = raw.get("foreword") if isinstance(raw, dict) else None
    if paras is None:
        if name.startswith(PINNED):
            # A snapshot pinned before definitions stated the Foreword rendered
            # the shared template's.
            from document_model.document_tree import ACTIVE_TEMPLATE
            if (TEMPLATES_DIR / f"{ACTIVE_TEMPLATE}.yaml").exists():
                return load_foreword(ACTIVE_TEMPLATE)
        return []
    if not isinstance(paras, list) or not all(isinstance(p, str) and p.strip() for p in paras):
        raise ValueError(f"template {name!r}: foreword is a list of paragraphs, got {paras!r}")
    out = []
    for text in paras:
        runs, pos = [], 0
        for m in _LINK.finditer(text):
            if m.start() > pos:
                runs.append(text[pos:m.start()])
            runs.append(make_ext_link(m.group(1), m.group(2)))
            pos = m.end()
        if pos < len(text):
            runs.append(text[pos:])
        out.append(runs)
    return out


def load_organ_descriptions(name: str) -> dict:
    """The definition's ``organ_descriptions`` ({organ: its description, the
    books' text}) for the appendix "Organ Weight Descriptions"
    (rendering.organ_descriptions); {} when it states none."""
    raw = load_raw(name)
    texts = raw.get("organ_descriptions") if isinstance(raw, dict) else None
    if texts is None:
        return {}
    if not isinstance(texts, dict) or not all(
            isinstance(k, str) and isinstance(v, str) and v.strip() for k, v in texts.items()):
        raise ValueError(f"template {name!r}: organ_descriptions is {{organ: description}}, "
                         f"got {texts!r}")
    return texts


def load_organ_description_order(name: str) -> list[str]:
    """The order the appendix describes organs in (``organ_description_order``);
    the organs it does not name follow alphabetically.  [] = alphabetical."""
    raw = load_raw(name)
    order = raw.get("organ_description_order") if isinstance(raw, dict) else None
    if order is None:
        return []
    if not isinstance(order, list) or not all(isinstance(o, str) for o in order):
        raise ValueError(f"template {name!r}: organ_description_order is a list of organs, "
                         f"got {order!r}")
    return order


_DOSE_TERM_KEYS = frozenset({"dose", "internal_dose"})


def load_dose_terms(name: str) -> dict:
    """The words the definition's headings name the dose by, per route
    (``dose_terms:``, ADR-0029): ``{route: {dose, internal_dose}}`` — "Dose" /
    "Internal Dose" for gavage, "Exposure Concentration" / "Internal
    Concentration" for inhalation.  {} when the definition states none."""
    from pipeline.study_design import ROUTES
    raw = load_raw(name)
    terms = raw.get("dose_terms") if isinstance(raw, dict) else None
    if terms is None:
        return {}
    if not isinstance(terms, dict):
        raise ValueError(f"template {name!r}: dose_terms is a mapping of routes, got {terms!r}")
    for route, words in terms.items():
        if route not in ROUTES:
            raise ValueError(f"template {name!r}: dose_terms route {route!r} is not one of "
                             f"{list(ROUTES)}")
        if (not isinstance(words, dict) or set(words) != _DOSE_TERM_KEYS
                or not all(isinstance(w, str) and w for w in words.values())):
            raise ValueError(f"template {name!r}: dose_terms.{route} states "
                             f"{sorted(_DOSE_TERM_KEYS)}, got {words!r}")
    return terms


def load_knowledge_base(name: str) -> str | None:
    """The literature knowledge base the definition names (knowledge_base.registry);
    None when it names none (the report reads the default)."""
    raw = load_raw(name)
    kb = raw.get("knowledge_base") if isinstance(raw, dict) else None
    if kb is None:
        return None
    if not isinstance(kb, str) or not kb.strip():
        raise ValueError(f"template {name!r}: knowledge_base is a knowledge base's name, got {kb!r}")
    return kb.strip()


def load_citation_style(name: str) -> str:
    """How the report writes its citations where no section says otherwise
    (ADR-0038): the definition's ``citation_style:``, one of CITATION_STYLES.
    The published books' superscript when the template says nothing."""
    raw = load_raw(name)
    style = raw.get("citation_style") if isinstance(raw, dict) else None
    if style is None:
        return DEFAULT_CITATION_STYLE
    if style not in CITATION_STYLES:
        raise ValueError(f"template {name!r}: citation_style must be one of "
                         f"{list(CITATION_STYLES)}, got {style!r}")
    return style


# The form of the principal component analysis figures (``pca_figure:``).  The
# books show the same analysis in two forms, each from its own plotting tool:
#   rows    one figure for the study, a row of three panels per tissue and sex,
#           each component oriented so its largest score is positive
#           (NIEHS-07 … 10, Appendix C);
#   corner  one figure per tissue and sex, three panels in a corner with the
#           title and the legend in the fourth, a marker per dose group, the
#           components oriented as the decomposition returns them, percentages
#           to one decimal (NIEHS-12, 13, Figures D-1 …).
PCA_FIGURE_STYLES = ("rows", "corner")
DEFAULT_PCA_FIGURE = {"style": "rows", "legend_title": "Dose (${unit})", "notes": []}


def load_pca_figure(name: str) -> dict:
    """How the report draws its principal component analysis figures
    (``pca_figure:`` — ``style``, ``legend_title`` with ``${unit}``, and the
    ``notes`` printed under each figure).  The 2023 books' form when the
    template says nothing."""
    raw = load_raw(name)
    block = raw.get("pca_figure") if isinstance(raw, dict) else None
    if block is None:
        return dict(DEFAULT_PCA_FIGURE)
    if not isinstance(block, dict) or set(block) - set(DEFAULT_PCA_FIGURE):
        raise ValueError(f"template {name!r}: pca_figure states only "
                         f"{sorted(DEFAULT_PCA_FIGURE)}, got {block!r}")
    out = {**DEFAULT_PCA_FIGURE, **block}
    if out["style"] not in PCA_FIGURE_STYLES:
        raise ValueError(f"template {name!r}: pca_figure.style must be one of "
                         f"{list(PCA_FIGURE_STYLES)}, got {out['style']!r}")
    if not isinstance(out["legend_title"], str) or not (
            isinstance(out["notes"], list) and all(isinstance(n, str) for n in out["notes"])):
        raise ValueError(f"template {name!r}: pca_figure.legend_title is text and "
                         f"notes a list of paragraphs")
    return out


def load_abstract_genes(name: str) -> bool:
    """Whether the abstract names individual genes (ADR-0029): the 2023 books
    do, the 2026 books name gene sets only.  True when the template says
    nothing."""
    raw = load_raw(name)
    genes = raw.get("abstract_genes", True) if isinstance(raw, dict) else True
    if not isinstance(genes, bool):
        raise ValueError(f"template {name!r}: abstract_genes is true or false, got {genes!r}")
    return genes


def load_packaging(name: str) -> str:
    """How the report's BITS is packaged (ADR-0029): ``chunked`` (a TOC.nxml and
    one file per part, NIEHS-07 on) unless the definition says ``single-file``
    (the whole book in one book-part, RR-8 and NIEHS-02 … 06)."""
    from document_model.document_definition import packaging_of
    return packaging_of(load_raw(name))


def load_chart_types(name: str):
    """
    Load the ``chart_types`` block and build the effective chart-type registry.

    Returns ``chart_registry.build_registry(raw)`` — the built-in code types
    (umap, cluster) merged with the data-driven types declared in the template.
    Each declared spec is validated LOUDLY by build_registry (a name colliding
    with a code type, a non-mapping spec, or a missing trace/x/y raises).  A bare
    list or a missing ``chart_types`` key yields just the built-ins (today's
    behaviour).
    """
    import genomics.chart_registry as chart_registry

    data = load_raw(name)
    raw = data.get("chart_types") if isinstance(data, dict) else None
    if raw is not None and not isinstance(raw, dict):
        raise ValueError(
            f"template {name!r}: 'chart_types' must be a mapping of "
            f"name → spec, got {type(raw).__name__}"
        )
    return chart_registry.build_registry(raw)


def load_layout_style(name: str) -> dict:
    """
    Load the ``styles`` block from a template (the per-content-type font & flow
    config consumed by layout_style.resolve_layout_style).  Returns ``{}`` when
    the file is a bare list or has no ``styles`` key — so the no-config render
    path (each renderer's built-in look) is unchanged.

    Validates loudly at load time — this is stricter than load_chart_style
    because a bad style would corrupt the .tex compile / the CSS, not just log a
    warning:
      - ``styles`` is a mapping whose ``defaults``/``types``/``instances`` sub-
        blocks, when present, are mappings;
      - every ``styles.types`` key names a real catalog content type (a typo like
        ``narrtive`` would silently never match, so reject it);
      - every style leaf VALUE on a KNOWN key is acceptable
        (layout_style.validate_style: enum / length / color / number / bool).
    Unknown style KEYS stay non-fatal (reported at render time via
    layout_style.unknown_layout_keys), mirroring chart_style's discipline.
    """
    import document_model.layout_style as layout_style

    data = load_raw(name)
    if not isinstance(data, dict):
        return {}
    cfg = data.get("styles")
    if cfg is None:
        return {}
    if not isinstance(cfg, dict):
        raise ValueError(
            f"template {name!r}: 'styles' must be a mapping, "
            f"got {type(cfg).__name__}"
        )
    for sub in ("defaults", "types", "instances", "title_page"):
        if sub in cfg and not isinstance(cfg[sub], dict):
            raise ValueError(
                f"template {name!r}: styles.{sub} must be a mapping, "
                f"got {type(cfg[sub]).__name__}"
            )
    # types keys must be real content types (a typo would silently never match).
    for node_type in (cfg.get("types") or {}):
        if node_type not in COMPONENT_CATALOG:
            raise ValueError(
                f"template {name!r}: styles.types.{node_type!r} is not a catalog "
                f"content type"
            )
    # title_page keys are ROLES from a closed set (a typo would silently never match).
    for role in (cfg.get("title_page") or {}):
        if role not in layout_style.TITLE_PAGE_ROLES:
            raise ValueError(
                f"template {name!r}: styles.title_page.{role!r} is not a "
                f"title-page role (known: {sorted(layout_style.TITLE_PAGE_ROLES)})"
            )
    # Value-check every style dict across all layers.
    layers: list[tuple[str, dict]] = []
    if isinstance(cfg.get("defaults"), dict):
        layers.append(("defaults", cfg["defaults"]))
    for k, v in (cfg.get("types") or {}).items():
        if isinstance(v, dict):
            layers.append((f"types.{k}", v))
    for k, v in (cfg.get("instances") or {}).items():
        if isinstance(v, dict):
            layers.append((f"instances.{k}", v))
    for k, v in (cfg.get("title_page") or {}).items():
        if isinstance(v, dict):
            layers.append((f"title_page.{k}", v))
    for where, style in layers:
        errors = layout_style.validate_style(style)
        if errors:
            raise ValueError(
                f"template {name!r}: styles.{where} has invalid value(s): "
                f"{'; '.join(errors)}"
            )
    return cfg


# The content AREAS an organ allowlist may scope — the only two places organ is
# a row/section axis (genomics sections; the organ-weight apical table).  A
# closed vocabulary so a typo'd area key (e.g. `genomic:`) fails loudly at load
# rather than silently filtering nothing.
REPORT_ORGAN_AREAS: frozenset[str] = frozenset({"genomics", "organ-weight"})

# Sex is a row/column axis in several places: the apical tables (a "Male"/
# "Female" key in every table_data), the genomics sections (one entry per
# organ×sex), and the Organ Weight table specifically (the reference's Table 3
# shows only the sex that had a responsive organ — e.g. "Liver Weights of Male
# Rats").  `apical` narrows EVERY apical table's sexes uniformly; `organ-weight`
# narrows ONLY the organ-weight table, so the reference can drop female from
# Table 3 while keeping both sexes in Tables 2/4/5/6.
REPORT_SEX_AREAS: frozenset[str] = frozenset({"apical", "genomics", "organ-weight"})

# Assays (individual clinical-pathology endpoints) are filterable for the
# multi-endpoint apical platforms.  The reference's "Select" tables (4/5/6) show
# a hand-curated per-sex subset that responsiveness alone does not reproduce, so
# each is driven by an explicit per-sex allowlist.
REPORT_ASSAY_AREAS: frozenset[str] = frozenset(
    {"clinical-chemistry", "hematology", "hormones"}
)


def _load_per_area_block(
    name: str, key: str, valid_areas: frozenset[str], area_noun: str | None = None
) -> dict[str, list[str]]:
    """
    Load a per-area ALLOWLIST block (a sibling of ``document``) — the shared
    loader behind ``organs:``, ``sex:`` and ``assays:``.

    The block is a MAPPING keyed by content area; each value a list of tokens:

        <key>:
          <area>: [token, ...]

    Returns ``{area: [tokens]}`` with each token lower-cased and stripped (the
    canonical match form, since the underlying strings are inconsistently cased
    across the pipeline).  An OMITTED area key (or an empty list) means NO
    filtering for that area; a missing block, or a file that is a bare list,
    means no filtering anywhere — ``{}`` (backward compatible).

    Validates SHAPE loudly:
      - the block must be a MAPPING (a bare list is the rejected flat shape);
      - each key must be one of ``valid_areas``;
      - each value must be a list of strings.

    ``area_noun`` is the word used in the "unknown ... area" error (defaults to
    the block ``key``); the organ loader passes "organ" to keep its historical
    wording stable.
    """
    noun = area_noun or key
    data = load_raw(name)
    if not isinstance(data, dict):
        return {}
    raw = data.get(key)
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(
            f"template {name!r}: {key!r} must be a mapping of area → "
            f"[token, ...], got {type(raw).__name__}"
        )

    filters: dict[str, list[str]] = {}
    for area, tokens in raw.items():
        if area not in valid_areas:
            raise ValueError(
                f"template {name!r}: unknown {noun} area {area!r}; "
                f"must be one of {sorted(valid_areas)}"
            )
        if not isinstance(tokens, list):
            raise ValueError(
                f"template {name!r}: {key}.{area} must be a list of names, "
                f"got {type(tokens).__name__}"
            )
        cleaned: list[str] = []
        for item in tokens:
            if not isinstance(item, str):
                raise ValueError(
                    f"template {name!r}: every entry in {key}.{area} must be a "
                    f"string, got {type(item).__name__}: {item!r}"
                )
            token = item.strip().lower()
            if token:
                cleaned.append(token)
        filters[area] = cleaned
    return filters


def _load_flat_block(name: str, key: str) -> list[str]:
    """
    Load a flat-list ALLOWLIST block (a sibling of ``document``) — the loader
    behind the single-axis genomics blocks ``genes:`` and ``gene_sets:``.

    The block is a LIST of tokens:

        <key>: [token, ...]

    Returns ``[tokens]`` lower-cased and stripped.  A missing block, or a file
    that is a bare list, returns ``[]`` (no filtering).  Validates that the
    block is a list of strings; a mapping is the rejected per-area shape.
    """
    data = load_raw(name)
    if not isinstance(data, dict):
        return []
    raw = data.get(key)
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError(
            f"template {name!r}: {key!r} must be a list of names, "
            f"got {type(raw).__name__}"
        )
    cleaned: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            raise ValueError(
                f"template {name!r}: every entry in {key} must be a string, "
                f"got {type(item).__name__}: {item!r}"
            )
        token = item.strip().lower()
        if token:
            cleaned.append(token)
    return cleaned


def load_report_organs(name: str) -> dict[str, list[str]]:
    """
    Load the ``organs`` block — the per-area organ ALLOWLIST.

        organs:
          genomics: [kidney]            # limit the genomics sections to kidney
          organ-weight: [liver, kidney] # limit the organ-weight table/narrative

    Returns ``{area: [tokens]}`` (lower-cased); filtering compares via
    table_builder_common.organ_allowed (component-aware).  See
    _load_per_area_block for the shape rules.
    """
    return _load_per_area_block(name, "organs", REPORT_ORGAN_AREAS,
                                area_noun="organ")


def load_report_sex(name: str) -> dict[str, list[str]]:
    """
    Load the ``sex`` block — the per-area sex ALLOWLIST.

        sex:
          apical: [male]      # show only male columns in the apical tables
          genomics: [male]    # show only male organ×sex genomics sections

    Returns ``{area: [tokens]}`` (lower-cased).  Filtering compares via
    table_builder_common.sex_allowed (exact match).
    """
    return _load_per_area_block(name, "sex", REPORT_SEX_AREAS)


# Sexes a per-sex assay mapping may key on (lower-cased match form).  A closed
# vocabulary so a typo'd sex key fails loudly at load, matching REPORT_*_AREAS.
_VALID_ASSAY_SEXES: frozenset[str] = frozenset({"male", "female"})


def _clean_token_list(tokens, where: str) -> list[str]:
    """Lower-case + strip a list of string tokens, dropping empties.  Raises if
    ``tokens`` is not a list of strings.  ``where`` names the location for the
    error message."""
    if not isinstance(tokens, list):
        raise ValueError(
            f"{where} must be a list of names, got {type(tokens).__name__}"
        )
    cleaned: list[str] = []
    for item in tokens:
        if not isinstance(item, str):
            raise ValueError(
                f"every entry in {where} must be a string, "
                f"got {type(item).__name__}: {item!r}"
            )
        token = item.strip().lower()
        if token:
            cleaned.append(token)
    return cleaned


def load_report_assays(name: str) -> dict[str, list[str] | dict[str, list[str]]]:
    """
    Load the ``assays`` block — the per-area clinical-pathology endpoint
    ALLOWLIST.  Each area's value is EITHER a flat token list (applies to BOTH
    sexes — the original form) OR a per-sex mapping (different endpoints per
    sex, matching the reference's "Select" tables):

        assays:
          clinical-chemistry:            # flat — same endpoints for both sexes
            [albumin, "alanine aminotransferase"]
          hematology:                    # per-sex — the reference selection
            male: ["neutrophil count"]
            female: ["manual hematocrit"]

    Returns ``{area: [tokens]}`` for a flat area, or ``{area: {sex: [tokens]}}``
    for a per-sex area (all tokens lower-cased/stripped).  Filtering compares via
    table_builder_common.assay_allowed (component-aware); apply_apical_filters
    resolves the per-sex shape inside its sex loop.  Areas are the two
    multi-endpoint platforms only (REPORT_ASSAY_AREAS); Hormones is never
    assay-filtered.  A missing block, or a bare-list file, returns ``{}``.

    Validates SHAPE loudly: the block is a mapping; every area is one of
    REPORT_ASSAY_AREAS; each area value is a token list OR a mapping whose keys
    are in {male, female} and whose values are token lists.
    """
    data = load_raw(name)
    if not isinstance(data, dict):
        return {}
    raw = data.get("assays")
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(
            f"template {name!r}: 'assays' must be a mapping of area → "
            f"[token, ...] or area → {{sex: [token, ...]}}, "
            f"got {type(raw).__name__}"
        )

    filters: dict[str, list[str] | dict[str, list[str]]] = {}
    for area, value in raw.items():
        if area not in REPORT_ASSAY_AREAS:
            raise ValueError(
                f"template {name!r}: unknown assays area {area!r}; "
                f"must be one of {sorted(REPORT_ASSAY_AREAS)}"
            )
        if isinstance(value, dict):
            per_sex: dict[str, list[str]] = {}
            for sex, tokens in value.items():
                sex_key = str(sex).strip().lower()
                if sex_key not in _VALID_ASSAY_SEXES:
                    raise ValueError(
                        f"template {name!r}: unknown sex {sex!r} in "
                        f"assays.{area}; must be one of "
                        f"{sorted(_VALID_ASSAY_SEXES)}"
                    )
                per_sex[sex_key] = _clean_token_list(
                    tokens, f"template {name!r}: assays.{area}.{sex_key}"
                )
            filters[area] = per_sex
        else:
            filters[area] = _clean_token_list(
                value, f"template {name!r}: assays.{area}"
            )
    return filters


def load_report_genes(name: str) -> list[str]:
    """
    Load the ``genes`` block — a flat gene-symbol ALLOWLIST (genomics-only).

        genes: [egr1, ddit4]

    Returns ``[tokens]`` (lower-cased).  Filtering compares via
    table_builder_common.gene_allowed.
    """
    return _load_flat_block(name, "genes")


def load_report_gene_sets(name: str) -> list[str]:
    """
    Load the ``gene_sets`` block — a flat gene-set / GO-term ALLOWLIST
    (genomics-only).

        gene_sets: ["GO:1902893", "cell division"]

    Returns ``[tokens]`` (lower-cased — GO accessions are matched
    case-insensitively against the lower-cased go_id).  Filtering compares via
    table_builder_common.gene_set_allowed (go_id OR go_term-component).
    """
    return _load_flat_block(name, "gene_sets")


def load_report_charts(name: str) -> list[str] | None:
    """
    Load the ``charts`` block — an ALLOWLIST of genomics chart TYPE KEYS to
    render (``umap``, ``cluster``, or any data-driven type in ``chart_types``).

        charts: [umap, cluster]   # render only these types
        charts: []                # render NO genomics charts

    Unlike the token allowlists (``genes``/``gene_sets``/``organs``) whose empty
    form means "no filtering", this block ranges over a CLOSED set of chart
    types, so an explicit empty list genuinely means "render none".  The
    distinction is presence:

      - key ABSENT      → ``None`` → no filtering (every chart type renders —
                          the backward-compatible default);
      - key PRESENT     → the (possibly empty) lower-cased list → only those
                          types render.

    Honored identically by both render paths where charts attach
    (genomics_charts.attach_genomics_charts's ``enabled_types``), so the HTML
    preview and the Overleaf export agree on which figures appear.
    """
    data = load_raw(name)
    if not isinstance(data, dict) or "charts" not in data:
        return None
    raw = data.get("charts")
    if not isinstance(raw, list):
        raise ValueError(
            f"template {name!r}: 'charts' must be a list of chart-type keys, "
            f"got {type(raw).__name__}"
        )
    cleaned: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            raise ValueError(
                f"template {name!r}: every entry in 'charts' must be a string, "
                f"got {type(item).__name__}: {item!r}"
            )
        token = item.strip().lower()
        if token:
            cleaned.append(token)
    return cleaned


# ---------------------------------------------------------------------------
# Canonical filter representation (unification, Phase 1).
#
# The six load_report_* loaders above return THREE incompatible shapes: flat
# `list` (genes/gene_sets), `{area: list}` (organs/sex), and
# `{area: list | {sex: list}}` (assays).  For per-version report configs and a
# single render-time filter application, callers want ONE shape.
#
# The canonical form is a uniform 3-level nesting:
#     {dimension: {area: {sex_key: [tokens]}}}
# where `sex_key` is "*" (both sexes / not sex-scoped) or "male"/"female".
# Flat dimensions collapse to area "*"; non-per-sex areas collapse to sex "*".
# `charts` is deliberately kept OUT of this structure and carried alongside as
# its own field: it is a CLOSED-vocabulary enable-list (absent=all, []=none),
# semantically unlike the open-token allowlists, and forcing it in would break
# that empty-semantics distinction (see load_report_charts).
# ---------------------------------------------------------------------------

# Dimensions carried in the canonical structure (charts handled separately).
REPORT_FILTER_DIMENSIONS: tuple[str, ...] = (
    "organs", "sex", "assays", "genes", "gene_sets",
)


def _normalize_dimension(raw) -> dict[str, dict[str, list[str]]]:
    """
    Map one loaded dimension's raw result to the canonical
    ``{area: {sex_key: [tokens]}}`` form.  Accepts all three input shapes:

      - flat ``[tokens]``                    → ``{"*": {"*": [tokens]}}``
      - ``{area: [tokens]}``                 → ``{area: {"*": [tokens]}}``
      - ``{area: {sex: [tokens]}}`` (assays) → ``{area: {sex: [tokens]}}``

    Tokens are passed through as-is (the loaders already lower-cased/stripped).
    """
    if raw is None:
        return {}
    if isinstance(raw, list):
        return {"*": {"*": list(raw)}} if raw else {}
    if isinstance(raw, dict):
        out: dict[str, dict[str, list[str]]] = {}
        for area, value in raw.items():
            if isinstance(value, dict):
                out[area] = {str(s).strip().lower(): list(t) for s, t in value.items()}
            else:
                out[area] = {"*": list(value or [])}
        return out
    return {}


def normalize_filters(
    *,
    organs=None,
    sex=None,
    assays=None,
    genes=None,
    gene_sets=None,
) -> dict[str, dict[str, dict[str, list[str]]]]:
    """
    Compose the already-loaded per-dimension results into the canonical
    ``{dimension: {area: {sex_key: [tokens]}}}`` structure.  Pure — takes the
    loader outputs, so it is trivially unit-testable against the three shapes.
    Empty dimensions are omitted.
    """
    raw = {
        "organs": organs, "sex": sex, "assays": assays,
        "genes": genes, "gene_sets": gene_sets,
    }
    out: dict[str, dict[str, dict[str, list[str]]]] = {}
    for dim, value in raw.items():
        norm = _normalize_dimension(value)
        if norm:
            out[dim] = norm
    return out


def normalize_filters_block(filters) -> dict:
    """
    Coerce a raw ``filters`` mapping — as a version file / UI may author it, in
    any of the three legacy per-dimension shapes — into the canonical
    ``{dimension: {area: {sex_key: [tokens]}}}`` structure, validating as it goes.

    This is the save-time guard for per-version filters.  ``resolve_report_allowlist``
    (the render-time consumer) assumes the canonical nesting, so a version stored
    with a non-canonical shape (e.g. ``sex: {apical: [male]}`` instead of
    ``{apical: {"*": [male]}}``) would crash at render (``.get`` on a list).
    Normalizing on save both accepts the friendlier per-area shape and guarantees
    what lands on disk is canonical.

    Raises ValueError on structural errors (unknown dimension, non-list leaf
    tokens, wrong nesting) so a bad version fails loudly at save, not silently at
    render.  Empty/None ⇒ ``{}`` (no filtering).
    """
    if not filters:
        return {}
    if not isinstance(filters, dict):
        raise ValueError(f"'filters' must be a mapping, got {type(filters).__name__}")

    def _tokens(val, where: str) -> list[str]:
        # Tokens must be lower-cased + stripped to match the predicate contract
        # (filter_allows expects a pre-lowered allowlist; only the candidate is
        # folded at match time — see document_model/filters.py).  The load_report_*
        # loaders do this; a version file authors raw tokens, so we do it here too
        # or a mixed-case token (e.g. "GO:0051301") would silently never match.
        if not isinstance(val, list):
            raise ValueError(f"{where}: token allowlist must be a list, got {type(val).__name__}")
        cleaned: list[str] = []
        for t in val:
            if not isinstance(t, str):
                raise ValueError(f"{where}: tokens must be strings, got {type(t).__name__}")
            tok = t.strip().lower()
            if tok:
                cleaned.append(tok)
        return cleaned

    out: dict[str, dict[str, dict[str, list[str]]]] = {}
    for dim, raw in filters.items():
        if dim not in REPORT_FILTER_DIMENSIONS:
            raise ValueError(
                f"unknown filter dimension {dim!r}; must be one of "
                f"{list(REPORT_FILTER_DIMENSIONS)}"
            )
        if raw is None:
            continue
        if isinstance(raw, list):  # flat dimension (genes / gene_sets)
            toks = _tokens(raw, dim)
            if toks:
                out[dim] = {"*": {"*": toks}}
            continue
        if not isinstance(raw, dict):
            raise ValueError(
                f"filter dimension {dim!r} must be a list or an {{area: ...}} "
                f"mapping, got {type(raw).__name__}"
            )
        areas: dict[str, dict[str, list[str]]] = {}
        for area, val in raw.items():
            if isinstance(val, dict):  # per-area-per-sex (assays and canonical)
                areas[area] = {
                    str(s).strip().lower(): _tokens(t, f"{dim}.{area}.{s}")
                    for s, t in val.items()
                }
            else:  # per-area flat → sex "*"
                areas[area] = {"*": _tokens(val, f"{dim}.{area}")}
        if areas:
            out[dim] = areas
    return out


def load_report_filters(name: str) -> dict:
    """
    Load ALL report-level data filters for a template as one canonical object:

        {
          "filters": {dimension: {area: {sex_key: [tokens]}}},  # canonical
          "charts":  [types] | None,                            # closed-vocab
        }

    Composes the existing load_report_* loaders through normalize_filters so a
    single caller (the render/marshal path, per-version config) consumes one
    shape instead of three.  The individual loaders remain for the current
    compute-time call sites; this is the seam the render path will read.
    """
    return {
        "filters": normalize_filters(
            organs=load_report_organs(name),
            sex=load_report_sex(name),
            assays=load_report_assays(name),
            genes=load_report_genes(name),
            gene_sets=load_report_gene_sets(name),
        ),
        "charts": load_report_charts(name),
    }


def resolve_report_allowlist(
    filters: dict, dimension: str, area: str | None = None, sex: str | None = None
) -> list[str] | None:
    """
    Extract the token allowlist for one (dimension, area, sex) from a canonical
    ``filters`` structure (the ``"filters"`` value of load_report_filters).

    Resolution falls back through the "*" wildcards: an exact ``area``/``sex``
    key wins; otherwise "*" is used.  Returns None when the dimension/area is
    absent (⇒ no filtering, the loaders' empty convention).
    """
    dim = filters.get(dimension)
    if not dim:
        return None
    area_map = dim.get(area) if area is not None else None
    if area_map is None:
        area_map = dim.get("*")
    if not area_map:
        return None
    sex_key = str(sex).strip().lower() if sex else "*"
    tokens = area_map.get(sex_key)
    if tokens is None:
        tokens = area_map.get("*")
    return tokens


def instantiate(template: list[dict]) -> list[DocNode]:
    """
    Instantiate a template into a flat list of DocNode top-level entries.

    Top-level template entries are EITHER region containers
    ({region: "front"|"body"|"back", children: [...]}) — ADR-0004 amendment d
    — OR bare node entries (back-compat for unit-test scaffolding).  Region
    containers set the `region` for their children and descendants; bare
    entries get region=None.  The returned list is flat (regions are unrolled
    so DOCUMENT_TREE shape is unchanged); each node carries `region`.

    Validates each entry against the catalog (type, containment, required
    bindings, capability-gated orientation/caption), derives heading level
    from the catalog's headingless flag + nesting depth, and recurses into
    children.  Positional table/figure numbers are NOT assigned here — the
    caller runs compute_table_numbers() afterward, exactly as before.
    """
    nodes: list[DocNode] = []
    for entry in template:
        if isinstance(entry, dict) and "region" in entry:
            _validate_region_container(entry)
            region = entry["region"]
            for child in entry.get("children", []):
                nodes.append(_instantiate_node(child, depth=1, parent_type=None, region=region))
        else:
            nodes.append(_instantiate_node(entry, depth=1, parent_type=None, region=None))
    return nodes


def build_tree(name: str) -> list[DocNode]:
    """Convenience: load a named template and instantiate it in one call."""
    return instantiate(load_template(name))


# The name this had before it was public: callers not moved over yet use it.
_load_raw = load_raw
