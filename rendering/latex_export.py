r"""
latex_export.py — Overleaf bundle exporter for the LaTeX rendering path.

This module wraps the LaTeX generator with the file-bundle layer: it pairs the
generated main.tex (Overleaf entry: preamble + \input{report}) and report.tex
(the body) with the niehs.cls class file, a figures/ directory for genomics
chart images, and a short README aimed at the human who'll work in Overleaf.

Why a bundle, not just a .tex
-----------------------------
Per the Option B grilling session (2026-05-19, decision #7), the LaTeX
export path produces a zip the author uploads to Overleaf in a single
drag-and-drop.  Overleaf extracts the zip into a new project, sees
main.tex at the root (its default main document), recognizes niehs.cls as a
local class file alongside, and runs pdflatex.  This works without any
Overleaf configuration — no "set main document" step.

The figures/ directory carries the genomics chart images (one PNG per UMAP /
cluster scatter, decoded from the session chart cache) when the session has
them; a scaffold-only export ships an empty figures/ (a .gitkeep) instead.

Demo / customer hand-off
------------------------
The CLI entry point at the bottom of this file generates a bundle from
scaffold data for the requested chemical and writes it to dist/.  That
file is what a customer demo shows: "drop this zip into Overleaf and
press compile, you get a PDF."

Usage
-----
Programmatic:

    from rendering.report_data import scaffold_report_data
    from rendering.latex_export import build_overleaf_bundle
    data = scaffold_report_data(chemical_name="Perfluorohexanesulfonamide", ...)
    build_overleaf_bundle(data, Path("dist/niehs-overleaf-bundle.zip"))

CLI:

    uv run python -m latex_export                          # default scaffold
    uv run python -m latex_export --dtxsid DTXSID50469320  # named chemical
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------
# zipfile is in the stdlib and produces zips Overleaf accepts directly.
# pathlib for the .cls source path (alongside this file).
# argparse for the CLI entry point used in the demo workflow.

import argparse
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path

from pipeline.study_parameters import required_unit

from common.session_files import read_json_file
from pipeline.session_store import latest_session_cache
from rendering.latex_generator import generate_main_tex, generate_report_body


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# The class file ships at <repo>/latex/niehs.cls and travels with the bundle.
# Resolved relative to this module so callers can be in any CWD.
REPO_ROOT = Path(__file__).resolve().parent.parent
CLASS_FILE = REPO_ROOT / "latex" / "niehs.cls"

# Cover assets (background image, NIH badge) are declared per report-cover
# subtype in cover_layouts and live under assets/.  They ship at the bundle root
# alongside main.tex so _render_cover's bare \includegraphics resolves.  Which
# assets ship is driven by the layouts in play (cover_layouts.required_assets),
# not a hardcoded list here — a new report cover ships its own assets with no
# edit to this module.  ALL_COVER_ASSETS is every registered layout's assets
# (used to declare the managed-dir entries, which must be static).
import document_model.cover_layouts as _cover_layouts

ALL_COVER_ASSETS = _cover_layouts.required_assets(_cover_layouts._COVER_LAYOUTS)

# Default destination for the CLI demo bundle.  dist/ is gitignored so the
# generated zip never accidentally gets committed.
DEFAULT_BUNDLE_PATH = REPO_ROOT / "dist" / "niehs-overleaf-bundle.zip"

# Where dev / working report documents live — one TRACKED directory per session,
# the expanded Overleaf bundle materialized as real files.  This is the local
# git working tree that Overleaf's git-bridge will push/pull (ADR-0005), kept in
# sync with the session cache under sessions/<dtxsid>/.  Unlike dist/ (gitignored
# zips), documents/ is committed so the working tree is portable.
DOCUMENTS_DIR = REPO_ROOT / "documents"

# Sync sidecar dropped in each document directory.  Links the document back to
# its source session and records a content fingerprint, so we can tell when a
# re-sync is needed and (later, ADR-0005) which git commit the generated
# baseline corresponds to.  Deterministic — no timestamps — so an unchanged
# re-sync produces no sidecar diff.
_SYNC_SIDECAR = ".rlm-sync.json"

# Files/dirs the directory writer fully OWNS and regenerates on every sync.  A
# re-sync clears these first so a chart that disappeared upstream (or a renamed
# file) doesn't linger.  Everything else in the document directory — notably
# .git and the .rlm-sync.json sidecar — is left untouched.
_MANAGED_DIR_ENTRIES = (
    "main.tex", "report.tex", "niehs.cls", "README.md", "figures",
    *ALL_COVER_ASSETS,
)


# The customer-facing README that ships INSIDE the zip.  Written in plain
# Markdown because Overleaf's file pane previews .md files inline, so the
# customer sees the instructions the moment they open the project.
_README_TEMPLATE = """# NIEHS Biological Potency Report — Overleaf Bundle

This zip contains a LaTeX render of an NIEHS biological potency report
generated from session data.  Drop it into Overleaf to compile.

## How to use this bundle

1. Go to <https://www.overleaf.com> and sign in.
2. Click **New Project → Upload Project** and select this zip file.
3. Overleaf extracts the files and opens the project.
4. Click **Recompile** (top of the editor) — the PDF appears in the right
   pane.

The main file is `main.tex` (Overleaf's default main document) — it holds the
preamble and `\\input`s `report.tex`, which carries the report body.  Edit the
prose in `report.tex`.  The class file `niehs.cls` defines the NIEHS styling
(page geometry, table layout, footnote chrome) and lives alongside; you don't
need to touch it.

## What's in the bundle

| File                | Purpose                                                |
|---------------------|--------------------------------------------------------|
| `main.tex`          | Entry document: preamble + `\\input{report}`.  Compile this. |
| `report.tex`        | The report body.  Edit this in Overleaf to revise prose.|
| `niehs.cls`         | NIEHS document class.  Hand-edit only for style tweaks.|
| `figures/`          | Genomics charts (UMAP, cluster scatter) as PDFs.       |
| `README.md`         | This file.                                             |

## What's complete and what's pending

This is a generated report from an in-progress migration to LaTeX.  Some
sections render their real content, others appear as visible placeholders
flagged with `[Section pending: ...]`.  Search the .tex for that string
to find every gap; each one will be filled in as the migration progresses.

Currently rendered with real content (when session data exists):

  - Foreword, Authors, Contributors, Peer Review, Publication Details,
    Acknowledgments
  - Background
  - Summary, References

Currently rendered as placeholders (next implementation passes):

  - Cover page (deliberately deferred — replaced with `\\maketitle`)
  - Materials and Methods subsections
  - Results tables (apical dose-response, BMD summary, genomics)
  - Tables list
  - Appendices

## Editing the report

Overleaf's editor is the intended authoring surface.  Edit prose directly
in `report.tex`.  Changes to the document structure (adding sections,
reordering) should not be made in the .tex — those are driven by
`document_tree.py` in the source repo and the .tex regenerates from it.

## Regenerating the bundle

When session data updates (new BMD analysis, fresh narrative), re-export
from the source app to get a fresh zip.  This is a one-way hand-off:
edits made in Overleaf do not flow back to the source session.

From a developer terminal in the source repo:

```
# Scaffold-only bundle (structural skeleton, no chemical-specific data)
uv run python -m latex_export

# Real-session bundle — overlays cached state from sessions/<dtxsid>/
uv run python -m latex_export --session --dtxsid DTXSID50469320
```
"""


# ---------------------------------------------------------------------------
# Helper functions (private)
# ---------------------------------------------------------------------------

def _read_class_file() -> str:
    """
    Read niehs.cls from disk.

    Resolved relative to this module's location, so callers can run from
    any working directory (CLI, web endpoint, etc.).  Errors loudly if
    the file is missing — that's a packaging bug, not user error.
    """
    if not CLASS_FILE.exists():
        raise FileNotFoundError(
            f"Expected niehs.cls at {CLASS_FILE} — the bundle exporter "
            f"cannot ship without the class file."
        )
    return CLASS_FILE.read_text()


def _read_cover_asset(name: str) -> bytes:
    """
    Read a cover asset (background image / NIH badge) by basename from the
    cover_layouts assets/ dir.

    Same fail-loud contract as _read_class_file: a missing asset is a packaging
    bug (the cover node's \\includegraphics would fail to compile), not user
    error.
    """
    path = _cover_layouts.asset_path(name)
    if not path.exists():
        raise FileNotFoundError(
            f"Expected cover asset {name!r} at {path} — the bundle exporter "
            f"cannot ship without it (the cover page's \\includegraphics needs it)."
        )
    return path.read_bytes()


def _cover_subtypes_in_tree(tree) -> "list":
    """
    The cover / title-page subtypes present in a document tree (defaulting when a
    node carries none), so the assembler ships exactly the assets those covers
    need.  Falls back to the global DOCUMENT_TREE when tree is None.
    """
    from document_model.document_tree import DOCUMENT_TREE, walk_tree
    subtypes: list = []
    seen = set()

    def visit(node):
        if node.node_type in ("cover", "title-page"):
            key = node.subtype  # None → default, resolved by required_assets
            if key not in seen:
                seen.add(key)
                subtypes.append(key)

    walk_tree(tree if tree is not None else DOCUMENT_TREE, visit)
    return subtypes


# ---------------------------------------------------------------------------
# Session cache loader — turns a session directory into a data dict
# ---------------------------------------------------------------------------

# Where session caches live.  This module assumes the conventional repo
# layout: sessions/<DTXSID>/ holds the per-chemical state.
_SESSIONS_DIR = REPO_ROOT / "sessions"


def _resolve_apical_filters(dtxsid: str, view: str | None) -> dict:
    """
    Resolve the apical + organ-weight allowlists for a view into the flat
    args apply_section_filters / apply_apical_filters take.

    Reads the view's canonical filters (view_config.resolve_view_filters,
    which falls back to the global template for 'default' / no override) and
    projects them to legacy-shaped allowlists via resolve_report_allowlist.
    All-None ⇒ no filtering (the full superset renders).
    """
    from document_model.view_config import resolve_view_filters, DEFAULT_VIEW
    from document_model.document_template import resolve_report_allowlist

    filters = resolve_view_filters(dtxsid, view or DEFAULT_VIEW).get("filters") or {}

    def _area(dim, area):
        return resolve_report_allowlist(filters, dim, area)

    # assays: rebuild the {area: [tokens] | {sex: [tokens]}} shape the apical
    # filter expects, from the canonical {area: {sex: [tokens]}}.
    assays = {}
    for area, sexmap in (filters.get("assays") or {}).items():
        if set(sexmap) == {"*"}:
            assays[area] = sexmap["*"]
        else:
            assays[area] = {s: t for s, t in sexmap.items() if s != "*"}
    return {
        "sex_apical": _area("sex", "apical"),
        "sex_ow": _area("sex", "organ-weight"),
        "organ_ow": _area("organs", "organ-weight"),
        "assays": assays or None,
    }


def _resolve_go_cutoffs(dtxsid: str, view: str | None) -> dict:
    """
    The GO-category cutoffs for a view, as apply_genomics_cutoffs kwargs.

    They are the study's method's (genomics.go_display of its pinned profile,
    as Process applies them and the Methods state them): fixed defaults stood
    here, so a study whose method sets others (ntp-5day-2018: 10 to 250 genes)
    printed gene sets its Methods excluded.  A view may declare a ``methods``
    block overriding any of go_pct / go_min_genes / go_max_genes / go_min_bmd.
    """
    from pipeline.method_profile import session_method

    go = session_method(dtxsid).get("genomics.go_display")
    cut = dict(go_pct=go["pct"], go_min_genes=go["min_genes"],
               go_max_genes=go["max_genes"], go_min_bmd=go["min_bmd"])
    try:
        from document_model.view_config import load_view, DEFAULT_VIEW
        methods = (load_view(dtxsid, view or DEFAULT_VIEW) or {}).get("methods") or {}
        for k in cut:
            if methods.get(k) is not None:
                cut[k] = methods[k]
    except Exception:
        pass
    return cut


def _resolve_genomics_filters(dtxsid: str, view: str | None) -> dict:
    """
    Resolve the genomics-area allowlists for a view into the kwargs
    filter_genomics_sections takes (organ / sex / genes / gene_sets).

    Mirrors _resolve_apical_filters: reads the view's canonical filters
    (falling back to the global template for 'default' / no override) and
    projects them via resolve_report_allowlist.  Previously this surface read
    the GLOBAL template unconditionally, so a view's genomics filters were
    silently dropped at export.  Flat dimensions (genes / gene_sets) resolve via
    the "*" area; organ/sex are read from the "genomics" area.  All-None ⇒ no
    genomics filtering.
    """
    from document_model.view_config import resolve_view_filters, DEFAULT_VIEW
    from document_model.document_template import resolve_report_allowlist

    filters = resolve_view_filters(dtxsid, view or DEFAULT_VIEW).get("filters") or {}
    return {
        "organ": resolve_report_allowlist(filters, "organs", "genomics"),
        "sex": resolve_report_allowlist(filters, "sex", "genomics"),
        "genes": resolve_report_allowlist(filters, "genes"),
        "gene_sets": resolve_report_allowlist(filters, "gene_sets"),
    }


def _resolve_charts(dtxsid: str, view: str | None):
    """
    The enabled chart-type allowlist for a view (closed-vocab, presence-
    sensitive: None ⇒ render all types, [] ⇒ render none).

    A view's own ``charts`` wins; otherwise the global template's.  Reads the
    value resolve_view_filters already resolved rather than re-reading the
    global template, so a view's chart selection is honored at export.
    """
    from document_model.view_config import resolve_view_filters, DEFAULT_VIEW
    return resolve_view_filters(dtxsid, view or DEFAULT_VIEW).get("charts")


def _load_json(path: Path | None) -> dict | list | None:
    """Read a session JSON file, or None if absent. An unreadable one raises
    UnreadableSessionFile: the export must not quietly drop a section whose
    cache is corrupt."""
    return None if path is None else read_json_file(path)


def _normalize_apical_section(sec: dict) -> dict:
    """
    Backwards-compat shim: delegates to the canonical normalizer in
    report_data so the CLI path and the web-export marshaling path share
    one implementation.
    """
    from rendering.report_data import normalize_apical_section_for_render
    return normalize_apical_section_for_render(sec)


def _reslug(narratives: dict, slug_in_report: dict[str, str]) -> dict:
    """Narratives whose citation tokens name the report's slug for each
    source (the same slug, unless the report already had the source under
    another: a paper a person added, a library entry)."""
    changed = {a: b for a, b in slug_in_report.items() if a != b}
    if not changed:
        return narratives
    from narrative.sources import TOKEN_RE, token

    def fix(text):
        return TOKEN_RE.sub(lambda m: token(changed.get(m.group(1), m.group(1))), text)
    return {key: [fix(p) if isinstance(p, str) else p for p in paragraphs]
            for key, paragraphs in narratives.items()}


def _load_genomics_interpretations(
    session_dir: Path,
    genomics_cache: dict,
) -> dict[tuple[str, str], dict]:
    """
    Build a {(organ_lower, sex_lower): {gene_set_narrative, gene_narrative}}
    map from the per-organ×sex `_cache_interpretation_<organ>_<sex>_*.json`
    files, keyed off the (post-filter) genomics_cache keys so filtered-out
    sections contribute no narrative.

    Mirrors the canonical reader at session_routes.py: split each
    "<organ>_<sex>" key, build the prefix via the shared
    interpretation_cache_prefix helper, and pick the latest cache by mtime.
    """
    out: dict[tuple[str, str], dict] = {}
    if not isinstance(genomics_cache, dict):
        return out
    from genomics.genomics_narratives import interpretation_cache_prefix
    for key in genomics_cache.keys():
        if "_" not in key:
            continue
        organ_k, sex_k = key.split("_", 1)
        organ_k = organ_k.lower()
        sex_k = sex_k.lower()
        prefix = interpretation_cache_prefix(organ_k, sex_k)
        latest = latest_session_cache(session_dir, f"{prefix}*.json")
        interp = _load_json(latest)
        if not isinstance(interp, dict):
            continue
        out[(organ_k, sex_k)] = {
            "gene_set_narrative": interp.get("gene_set_narrative") or [],
            "gene_narrative": interp.get("gene_narrative") or [],
        }
    return out


def _convert_genomics_cache(
    genomics_cache: dict,
    interpretations: dict[tuple[str, str], dict] | None = None,
    dose_unit: str | None = None,
) -> list[dict]:
    """
    Convert the `_cache_genomics_*.json` shape into the list-of-sections
    form data["genomics_sections"] expects.

    Input shape:  {"<organ>_<sex>": {organ, sex, gene_sets_by_stat,
                  top_genes, ...}, ...}.
    Output shape: a flat list with two entries per organ_sex pair —
    one type="gene_set" using gene_sets_by_stat["median"], one
    type="gene" using top_genes.

    When `interpretations` is provided — a {(organ_lower, sex_lower): {
    gene_set_narrative: [...], gene_narrative: [...]}} map read from the
    per-organ×sex `_cache_interpretation_*.json` files — each entry's
    `narrative` is set to the matching LLM interpretation paragraphs (the
    gene_set entry gets gene_set_narrative, the gene entry gets gene_narrative).
    genomics_content.genomics_content_plan then emits a narrative content item
    ahead of the table.  Omitting the arg (default None) leaves `narrative`
    unset — the pre-feature behaviour, tables only.
    """
    # Group the per-(organ, sex) cache into PER-ORGAN entries that stack both
    # sexes in one table (matching the reference Tables 9–12, which show a Male
    # sub-header block then a Female block).  Two entries per organ — one
    # gene_set, one gene — each carrying an ordered `sexes` list.  Organ order
    # is Liver then Kidney (the reference order); Male before Female within.
    out: list[dict] = []
    if not isinstance(genomics_cache, dict):
        return out
    interp = interpretations or {}

    # Collect the raw per-(organ, sex) cache entries grouped by organ.
    by_organ: dict[str, dict[str, dict]] = {}
    for key in sorted(genomics_cache.keys()):
        entry = genomics_cache[key]
        if not isinstance(entry, dict):
            continue
        organ = (entry.get("organ") or "").strip()
        sex = (entry.get("sex") or "").strip()
        by_organ.setdefault(organ.lower(), {})[sex.lower()] = entry

    def _sex_rank(sex_lower: str) -> tuple[int, str]:
        order = {"male": 0, "female": 1}
        return (order.get(sex_lower, 99), sex_lower)

    # Alphabetical here; the caller puts them in the report's tissue order
    # (document_tree.order_tissues with the definition's tissue_order).
    for organ_lower in sorted(by_organ):
        sexes = by_organ[organ_lower]
        # Display organ name from the first cache entry (preserves casing).
        any_entry = next(iter(sexes.values()))
        organ_disp = (any_entry.get("organ") or organ_lower).strip()

        gene_set_sexes: list[dict] = []
        gene_sexes: list[dict] = []
        for sex_lower in sorted(sexes, key=_sex_rank):
            entry = sexes[sex_lower]
            sex_disp = (entry.get("sex") or sex_lower).strip()
            interp_entry = interp.get((organ_lower, sex_lower), {})

            # Rank by the FIRST requested statistic (the run's primary stat:
            # 5th percentile for the 2025 method), not a fixed "median".
            gsb = entry.get("gene_sets_by_stat") or {}
            stat = next((st for st in (entry.get("stat_order") or list(gsb)) if st in gsb),
                        "median")
            gene_sets = gsb.get(stat) or []
            gs_block = {"sex": sex_disp, "gene_sets": gene_sets}
            gs_narr = interp_entry.get("gene_set_narrative")
            if gs_narr:
                gs_block["narrative"] = gs_narr
            gene_set_sexes.append(gs_block)

            top_genes = [
                {**g, "gene": g.get("gene_symbol") or g.get("gene", "")}
                for g in (entry.get("top_genes", []) or [])
            ]
            gn_block = {"sex": sex_disp, "top_genes": top_genes}
            gn_narr = interp_entry.get("gene_narrative")
            if gn_narr:
                gn_block["narrative"] = gn_narr
            gene_sexes.append(gn_block)

        # Aggregate the per-sex LLM interpretation paragraphs to the entry so the
        # content plan renders them once per organ, ahead of the stacked table.
        # (The section-level intro narrative is often empty for a session; these
        # per-(organ, sex) interpretations are the substantive prose we have.)
        gs_narr_all = [p for b in gene_set_sexes for p in (b.get("narrative") or [])]
        gn_narr_all = [p for b in gene_sexes for p in (b.get("narrative") or [])]

        # Table labels from the analysis's own records.  Sections extracted
        # before these were recorded (no stat_order) keep the legacy labels.
        display = None
        if any_entry.get("stat_order"):
            gsb = any_entry.get("gene_sets_by_stat") or {}
            display = {
                "stat": next((st for st in any_entry["stat_order"] if st in gsb), "median"),
                "bmr": any_entry.get("genomic_bmr"),
                "unit": required_unit(dose_unit, "the session's Methods context"),
                # The report's one BMD precision (report_bmd_decimals, stamped
                # by the extraction); an older payload: 1 decimal for the
                # gene-level (2025) tables, else 3.  ADR-0027 profiles will
                # own this.
                "decimals": any_entry.get("bmd_decimals") or (
                    1 if any_entry.get("top_genes_level") == "gene" else 3),
                # A BMD below it prints "<limit (NR)" (render_common.below_lle).
                "lle": any_entry.get("lower_limit_of_extrapolation"),
            }

        gene_set_entry = {
            "type": "gene_set",
            "organ": organ_disp,
            "caption": f"Top Gene Sets — {organ_disp.capitalize()}",
            "sexes": gene_set_sexes,
            "go_descriptions": [],
        }
        if display:
            gene_set_entry["display"] = display
        if gs_narr_all:
            gene_set_entry["narrative"] = gs_narr_all
        out.append(gene_set_entry)

        gene_entry = {
            "type": "gene",
            "organ": organ_disp,
            "caption": f"Top Genes — {organ_disp.capitalize()}",
            "sexes": gene_sexes,
            "gene_descriptions": [],
        }
        if display:
            gene_entry["display"] = display
        if gn_narr_all:
            gene_entry["narrative"] = gn_narr_all
        out.append(gene_entry)
    return out


# The PNG decoder and the chart-attach assembler moved to the shared
# genomics_charts module so BOTH this session-export path AND the web/preview
# path (report_data.marshal_export_data) attach charts identically — see that
# module's header for why the logic can't live privately in either path.  We
# re-bind them to the original private names so this module's internal callers
# (and the unit tests that import them from here) keep working unchanged.
from genomics.genomics_charts import decode_png as _decode_png
from genomics.genomics_charts import attach_genomics_charts as _attach_genomics_charts


def _collect_figure_files(data: dict, tree: list | None = None) -> dict:
    """
    Every image the .tex references, as raw bytes keyed by its figures/ filename,
    for build_overleaf_bundle to write into the zip:

      - every attached genomics chart (validated as decodable when attached by
        _attach_genomics_charts; the None-guard remains as defense in depth), and
      - every tree `figure` node with a payload (ADR-0025 phase 3): a data
        figure's chart-shaped payload, or an authored figure's image file read
        through the shared figure_payload extract — so the \\includegraphics the
        LaTeX emitter writes always has a file behind it.
    """
    import base64
    from document_model.document_tree import render_nodes, walk_tree
    from rendering.render_common import figure_payload

    out: dict[str, bytes] = {}
    for entry in data.get("genomics_sections", []) or []:
        for chart in entry.get("charts") or []:
            name = chart.get("filename")
            raw = _decode_png(chart.get("png_b64"))
            if name and raw is not None:
                out[name] = raw

    def _figure_node(node) -> None:
        if node.node_type != "figure":
            return
        payload = figure_payload(node, data) or {}
        name, b64 = payload.get("filename"), payload.get("png_b64") or ""
        if not name or not b64:
            return
        if b64.startswith("data:"):
            b64 = b64.split(",", 1)[1]
        try:
            out[name] = base64.b64decode(b64)
        except (ValueError, TypeError):
            return
    # The nodes the body renders (render_nodes, as generate_report_body walks
    # them): the study's tree, with its repeated copies — a figure repeated per
    # genomic analysis has a file per copy.
    walk_tree(render_nodes(data, tree), _figure_node)
    return out


def _abstract_genes(dtxsid: str) -> bool:
    from document_model.view_config import study_document_facts
    return study_document_facts(dtxsid)["abstract_genes"]


def methods_key_order(dtxsid: str, view: str | None) -> list[str]:
    """The Materials and Methods subsection keys in the order the study's tree
    places them."""
    from document_model.document_tree import DOCUMENT_TREE, walk_tree
    from document_model.view_config import DEFAULT_VIEW, build_view_tree
    keys: list[str] = []
    walk_tree(build_view_tree(dtxsid, view or DEFAULT_VIEW) or DOCUMENT_TREE,
              lambda n: keys.append(n.methods_key) if n.methods_key else None)
    return keys


def load_session_data(
    dtxsid: str,
    chemical_name: str = "Test Article",
    casrn: str = "000-00-0",
    view: str | None = None,
    definition_of: str | None = None,
) -> dict:
    """
    Build a report data dict by overlaying a session's cached state onto
    the canonical scaffold.  ``definition_of``: the session whose document
    definition the data is written for (a member study's data is written for
    its report's); by default this one.

    What gets overlaid (when the corresponding cache file exists):

      - data["background"]["paragraphs"]           ← background.json
      - data["abstract"]["sections"]["Background"] ← background.json:abstract_background
      - data["bmd_summary"]["endpoints"]           ← _cache_bmd_summary_*.json:apical
      - data["summary"]["paragraphs"]              ← summary.json (legacy: _cache_summary_generated.json)
      - data["apical_sections"]                    ← _cache_sections_*.json:sections (normalized)
      - data["unified_narratives"]                 ← _cache_sections_*.json:unified_narratives
      - data["genomics_sections"]                  ← _cache_genomics_*.json (converted)

    Anything not present in the session caches keeps the scaffold's
    placeholder content.  This way the bundle always has the full
    structure; whatever the session has gets surfaced, whatever it
    doesn't shows as a visible "[pending]" line in Overleaf.

    Args:
        dtxsid:        Session identifier (folder under sessions/).
        chemical_name: Display name for titles and captions.  Should
                       match what's in the session's metadata.
        casrn:         CASRN for the title page.

    Returns:
        A data dict the generator can consume.  Falls back to scaffold-
        only when the session folder doesn't exist.
    """
    # Import lazily — scaffold_report_data has heavy transitive deps
    # (methods_report → llm_helpers → anthropic) we don't want pulled
    # in when latex_export is imported as a library by the web app.
    from rendering.report_data import scaffold_report_data

    data = scaffold_report_data(
        chemical_name=chemical_name,
        casrn=casrn,
        dtxsid=dtxsid,
    )

    # Resolve the sessions root at call time from the canonical source
    # (session_store.SESSIONS_DIR) rather than the import-frozen _SESSIONS_DIR,
    # so a SESSIONS_DIR env override or a test's patched dir is honored.
    from pipeline.session_store import SESSIONS_DIR as _sessions_root
    session_dir = _sessions_root / dtxsid
    if not session_dir.exists():
        # No session on disk — return the scaffold unchanged.  This is
        # the same behavior the scaffold-only CLI invocation produces.
        return data

    # The test article's short name in prose ("1,4-DCB"), when one is recorded
    # (identity.json, generate_report --compound-name).
    identity = _load_json(session_dir / "identity.json")
    if isinstance(identity, dict) and str(identity.get("abbreviation") or "").strip():
        data["abbreviation"] = str(identity["abbreviation"]).strip()

    # ── A published report's companion (rendering.published_clone) ────
    # Its content is the book's; nothing of a study's data is overlaid.
    from rendering.published_clone import CLONE_FILE, CONTENT_FILE, apply_clone
    if (session_dir / CLONE_FILE).is_file():
        apply_clone(data, _load_json(session_dir / CONTENT_FILE) or {})
        clone = _load_json(session_dir / CLONE_FILE)
        data["published_from"] = data.get("report_number") or (
            clone.get("report") if isinstance(clone, dict) else None) or "The report"
        _number_and_list(data, dtxsid, view)
        data["layout_style"] = _resolve_export_layout_style(dtxsid)
        return data

    # The study's integrated dataset is read ONCE for this load, at its first
    # use: it is the largest file of a session (over a hundred megabytes for a
    # study with five tissues) and parsing it at each use was a fifth of a
    # render.  Nothing below alters it.
    _integrated_read: list = []

    def _integrated():
        if not _integrated_read:
            _integrated_read.append(_load_json(session_dir / "integrated.json"))
        return _integrated_read[0]

    # ── Background paragraphs + abstract Background sentence ──────────
    bg = _load_json(session_dir / "background.json")
    # The sources the report may cite ({slug: record}, narrative.sources):
    # what people added to the study, then each writer's.  The text cites
    # them by token; the numbers and the References list are derived from
    # what the presented report prints (rendering.citations, ADR-0038).
    from narrative.sources import (
        background_sources, load_session_sources, merge as merge_sources, tokens_for_numbers,
    )
    data["sources"] = {}
    merge_sources(data["sources"], load_session_sources(session_dir))
    # The scaffold's placeholder list goes: a session's list is derived.
    data["references"] = {"paragraphs": []}
    # What the writers cited that named none of the sources offered to them
    # (narrative.citation_check issue dicts); the citation check reports them.
    data["citation_warnings"] = []
    if isinstance(bg, dict):
        data["citation_warnings"].extend(
            {**issue, "where": issue.get("where") or "Background"}
            for issue in (bg.get("citation_report") or {}).get("issues") or []
            if isinstance(issue, dict))
        # The Background cites its own numbered list of public sources.
        bg_sources, bg_slug_by_number = background_sources(bg.get("references") or [],
                                                            bg.get("sources"))
        bg_slug_by_number = {n: merge_sources(data["sources"], {slug: bg_sources[slug]})[slug]
                             for n, slug in bg_slug_by_number.items()}
        if bg.get("paragraphs"):
            data["background"] = {
                "paragraphs": [tokens_for_numbers(p, bg_slug_by_number) for p in bg["paragraphs"]],
            }
        abs_bg = tokens_for_numbers((bg.get("abstract_background") or "").strip(),
                                    bg_slug_by_number)
        if abs_bg and isinstance(data.get("abstract"), dict):
            sections = data["abstract"].setdefault("sections", [])
            # Replace any existing scaffold "Background" entry rather
            # than appending a duplicate.
            replaced = False
            for s in sections:
                if isinstance(s, dict) and s.get("label") == "Background":
                    s["text"] = abs_bg
                    replaced = True
                    break
            if not replaced:
                sections.insert(0, {"label": "Background", "text": abs_bg})

    # ── Front matter: authors / contributors / publication overrides ──
    # Human-set metadata the pipeline can't derive, persisted by the Configure UI.
    # Overlaid identically here and in marshal_export_data (report_data) so preview
    # and export agree.
    front_matter = _load_json(session_dir / "front_matter.json")
    if isinstance(front_matter, dict) and front_matter:
        from rendering.front_matter import overlay_front_matter
        overlay_front_matter(data, front_matter)

    # ── BMD summary endpoints ─────────────────────────────────────────
    bmd_path = latest_session_cache(session_dir, "_cache_bmd_summary_*.json")
    bmd_cache = _load_json(bmd_path)
    # A processed session with NO summary endpoints replaces the scaffold's
    # placeholder row too (the section then shows its prose only).
    if isinstance(bmd_cache, dict) and "apical" in bmd_cache:
        paragraphs = data.get("bmd_summary", {}).get("paragraphs", [])
        if not bmd_cache["apical"] and not paragraphs:
            # Same wording as the abstract's no-endpoint sentence.
            paragraphs = ["There were no apical endpoints for which a BMD value "
                          "could be reliably estimated."]
        data["bmd_summary"] = {
            "paragraphs": paragraphs,
            "endpoints": bmd_cache["apical"] or [],
        }

    # ── Summary paragraphs ────────────────────────────────────────────
    # summary.json is the section file the Summary generate/save/approve path
    # writes; _cache_summary_generated.json is a legacy name nothing writes any
    # more, kept as a fallback so an old session still renders its summary.
    for summary_name in ("summary.json", "_cache_summary_generated.json"):
        summary_cache = _load_json(session_dir / summary_name)
        if isinstance(summary_cache, dict) and summary_cache.get("paragraphs"):
            data["summary"] = {"paragraphs": summary_cache["paragraphs"]}
            break

    # ── Apical sections + unified narratives ──────────────────────────
    # The sections cache is the filter-AGNOSTIC superset (phase 2).  Apply THIS
    # view's apical + organ-weight filters here — the render-time analog of
    # what run_process does at presentation — so the bundle shows the view's
    # selected sexes/assays/organs.  Resolve the view's filters (falling back
    # to the global template for 'default'); {} ⇒ no filtering (full superset).
    _vf = _resolve_apical_filters(dtxsid, view)
    # The session's dose unit as Process resolved it (the study parameters:
    # recorded or stated, never assumed), carried by the Methods context; every
    # table header and caption uses it.
    # A session not yet processed has none: what would state it (a table, a
    # BMD) refuses at its use (pipeline.study_parameters.required_unit).
    _mc = _load_json(latest_session_cache(session_dir, "_cache_methods_*.json"))
    session_dose_unit = (((_mc or {}).get("context") or {}).get("dose_unit")
                         if isinstance(_mc, dict) else None)
    data["dose_unit"] = session_dose_unit
    sections_path = latest_session_cache(session_dir, "_cache_sections_*.json")
    sections_cache = _load_json(sections_path)
    if isinstance(sections_cache, dict):
        raw_sections = sections_cache.get("sections", []) or []
        if raw_sections:
            from pipeline.processing_helpers import apply_section_filters
            from pipeline.study_design import study_design_facts
            raw_sections = apply_section_filters(
                raw_sections,
                sex_allow=_vf["sex_apical"],
                assay_filters=_vf["assays"],
                organ_allowlist=_vf["organ_ow"],
                ow_sex_allow=_vf["sex_ow"],
                compound_name=chemical_name,
                # The study's own design: an organ weight caption rebuilt here
                # names its animals ("Mice"), never an assumed rat study.
                design=study_design_facts(_integrated()),
            )
            # Re-interpolate the compound name into each caption: the cache bakes it
            # at Process time, so a session integrated before its name resolved would
            # otherwise render the DTXSID in every caption. (Organ Weight is already
            # rebuilt from filtered rows inside apply_section_filters.)
            from tables.table_builder_common import refresh_caption_compound
            _apical = []
            for s in raw_sections:
                ns = _normalize_apical_section(s)
                ns.setdefault("dose_unit", session_dose_unit)
                if ns.get("caption"):
                    ns["caption"] = refresh_caption_compound(ns["caption"], chemical_name)
                _apical.append(ns)
            data["apical_sections"] = _apical
        # Unified cross-platform narratives are cached in the sections blob under
        # the `unified_narratives` key (run_process writes the default-filtered
        # set there for the session-reload export path).  Overlay when present;
        # absent ⇒ the scaffold placeholders stand.  (Per-view narrative
        # regeneration is a follow-up — the default view, which the Overleaf
        # export uses today, is correct.)  The cache-reach-in + process→tree key
        # crosswalk is the SHARED accessor (also used by the session-load API), so
        # the two paths cannot drift.  The render IR wants bare paragraph lists.
        from rendering.report_data_overlays import load_group_narratives
        mapped = {
            k: v["paragraphs"] for k, v in load_group_narratives(session_dir).items()
        }
        if mapped:
            data["unified_narratives"] = mapped

    # ── Materials & Methods prose ─────────────────────────────────────
    # The LLM Methods pass writes a bare dict with a `sections` list whose
    # entries are keyed by the SAME `methods_key`s the template uses, so
    # render_common.methods_subsection_content resolves each M&M subsection by
    # key.  scaffold_report_data already seeds the heading-only M&M tree; this
    # replaces the empty `sections` with the cached prose (mirrors the HTML
    # path at report_data.py).  Omitted ⇒ subsections stay "[Section pending]".
    methods_cache = _load_json(latest_session_cache(session_dir, "_cache_methods_*.json"))
    if isinstance(methods_cache, dict) and isinstance(methods_cache.get("context"), dict):
        # The test article's abbreviation is the study's as recorded now
        # (identity.json), not as it was when the cache was written.
        methods_cache["context"]["abbreviation"] = data.get("abbreviation", "")
    if isinstance(methods_cache, dict) and methods_cache.get("sections"):
        from narrative.methods_design import refresh_data_built
        data["methods"] = {"sections": refresh_data_built(
            methods_cache["sections"], methods_cache.get("context"),
            methods_key_order(dtxsid, view))}
        # The values left out of the study's analysis ({reason: count},
        # ADR-0037): a report over several studies states each study's.
        left_out = (methods_cache.get("context") or {}).get("excluded_values")
        if left_out:
            data["methods"]["excluded_values"] = left_out

    # ── Table 1: Final Sample Counts (the sample-counts-table tree node) ──
    # Built from the cached MethodsContext; when that context lacks
    # genomics_sample_counts (a stale cache), build_sample_counts_from_context
    # reconstructs them from this session's _fingerprints.json, so an older
    # session still renders Table 1.  None ⇒ the node shows its pending stub.
    if isinstance(methods_cache, dict) and methods_cache.get("context"):
        from tables.sample_counts_table import build_sample_counts_from_context
        sample_counts = build_sample_counts_from_context(
            methods_cache["context"], session_dir,
        )
        if sample_counts:
            data["sample_counts"] = sample_counts

    # ── Genomics sections ─────────────────────────────────────────────
    # The on-disk genomics cache is the FULL, filter-agnostic extraction (the
    # web pipeline saves it before filtering).  Re-apply the report-level
    # genomics allowlists HERE — the SAME filter_genomics_sections the web path
    # uses — so the Overleaf bundle and the HTML preview render the identical
    # set.  (Loaded from the active template; {} / [] ⇒ no filtering.)
    genomics_path = latest_session_cache(session_dir, "_cache_genomics_*.json")
    genomics_cache = _load_json(genomics_path)
    if isinstance(genomics_cache, dict) and genomics_cache:
        from document_model.filters import filter_genomics_sections
        # Phase 4: the genomics cache is the cutoff-AGNOSTIC superset — apply THIS
        # view's GO cutoffs first (same apply_genomics_cutoffs the pipeline uses
        # at read), then the organ/sex/gene allowlists.  Cutoffs come from the
        # view's `methods` block, else the pipeline defaults; the allowlists
        # from the view's canonical filters (else the global template) — NOT
        # the global template unconditionally, which silently dropped a view's
        # genomics overrides.
        from pipeline.processing_helpers import apply_genomics_cutoffs
        _cut = _resolve_go_cutoffs(dtxsid, view)
        genomics_cache = apply_genomics_cutoffs(genomics_cache, **_cut)
        genomics_cache = filter_genomics_sections(
            genomics_cache,
            **_resolve_genomics_filters(dtxsid, view),
        )
        # Genomics LLM interpretation: the per-organ×sex biology analysis lives
        # in `_cache_interpretation_<organ>_<sex>_*.json` (top-level
        # gene_set_narrative / gene_narrative paragraph lists), generated and
        # shown on the HTML preview but never carried onto the .tex entries.
        # Build a {(organ,sex): {gene_set_narrative, gene_narrative}} map keyed
        # off the SURVIVING (post-filter) genomics keys, picking the latest
        # cache per organ×sex — the same reader session_routes uses.
        interpretations = _load_genomics_interpretations(
            session_dir, genomics_cache,
        )

        # ── The papers the interpretations cite ─────────────────────────
        # Each interpretation cites papers of the study's knowledge base by
        # the tokens of the pool it was offered.  Here they become citations
        # of source records (narrative.sources): deterministic, no model, no
        # network.  Nothing is numbered: the report's numbers and its
        # References list are derived from what it prints.
        from narrative.references_builder import cited_interpretations
        _cited = cited_interpretations(session_dir, genomics_cache, dtxsid=dtxsid)
        _slug_in_report = merge_sources(data["sources"], _cited["sources"])
        data["citation_warnings"].extend(_cited["warnings"])
        for (organ_k, sex_k), narrs in _cited["rewritten"].items():
            if (organ_k, sex_k) in interpretations:
                interpretations[(organ_k, sex_k)] = _reslug(narrs, _slug_in_report)

        _ctx = methods_cache.get("context") if isinstance(methods_cache, dict) else None
        converted = _convert_genomics_cache(
            genomics_cache, interpretations,
            dose_unit=(_ctx or {}).get("dose_unit") if isinstance(_ctx, dict) else None,
        )
        if converted:
            data["genomics_sections"] = converted

    # A study whose integrated project measured no gene expression has no
    # genomics tables: the scaffold's placeholder entries (liver, kidney) go, so
    # the gene_expression gate prunes the genomics nodes.  An unintegrated
    # session keeps the scaffold.
    _ge_project = _integrated()
    if isinstance(_ge_project, dict) and _ge_project.get("doseResponseExperiments") and not any(
            ((e.get("experimentDescription") or {}).get("dataType") or "").lower() == "gene_expression"
            for e in _ge_project["doseResponseExperiments"]):
        data["genomics_sections"] = []

    # This study's own authored content for study-bound freeform nodes.
    from styling_export.freeform_content import load_study_authored
    data["authored"] = load_study_authored(dtxsid)
    from pipeline.deposit import load_deposit
    data["deposit"] = load_deposit(dtxsid)          # the study's supplemental files

    # ── Genomics charts (base64 PNG) attached to the gene_set entries ──
    # The view's `charts:` allowlist decides WHICH chart types render (None ⇒
    # all; [] ⇒ none), falling back to the global template — honored here so the
    # Overleaf bundle and the HTML preview show the identical set of figures.
    charts_path = latest_session_cache(session_dir, "_cache_charts_*.json")
    charts_cache = _load_json(charts_path)
    if isinstance(charts_cache, list) and data.get("genomics_sections"):
        _attach_genomics_charts(
            data["genomics_sections"], charts_cache,
            enabled_types=_resolve_charts(dtxsid, view),
        )

    # ── Appendix C.1: PCA of the modeled expression data ──────────────
    try:
        from document_model.view_config import study_document_facts
        from genomics.pca_figure import build_pca_figure
        if not session_dose_unit:
            raise ValueError("not processed: no dose unit")
        _facts = study_document_facts(definition_of or dtxsid)
        _pca = build_pca_figure(_integrated() or {},
                                dose_unit=session_dose_unit,
                                tissue_order=_facts["tissue_order"], spec=_facts["pca_figure"])
    except Exception:  # noqa: BLE001 — a figure failure leaves the pending note
        _pca = None
    if _pca:
        data["appendix_pca_figure"] = _pca

    # ── Appendix B: animal identifier roster ──────────────────────────
    animals = _load_animal_identifiers(session_dir, _integrated())
    if animals:
        data["appendix_animals"] = animals
        # The roster renders through the `data-table` node under Appendix B
        # (ADR-0025): the generic matrix shape at the node's data_key.
        from rendering.render_common import build_animal_roster_matrix
        data["appendix_animals_matrix"] = build_animal_roster_matrix(
            animals, dose_unit=session_dose_unit)

    # ── Appendix D-2: BMD Analysis Configuration (provenance record) ──
    # The exact BMDExpress/ToxicR settings each analysis ran with, data-derived
    # from integrated.json's bMDResult.analysisInfo. Deterministic, so the version
    # + settings are preserved (not genericized like the Methods prose). Absent key
    # ⇒ the appendix renders its pending note.
    try:
        from rendering.render_common import build_bmd_config_matrix
        _integ = _integrated()
        if _integ is None:              # no integrated dataset yet
            _integ = {}
        _cfg_matrix = build_bmd_config_matrix(_integ)
    except Exception:
        _integ, _cfg_matrix = {}, None
    if _cfg_matrix:
        data["appendix_bmd_config_matrix"] = _cfg_matrix
    # Title, running header and cover: the animals and route the study records.
    if _integ:
        from rendering.report_data import apply_study_design
        apply_study_design(data, _integ)

    # ── Appendix D-1: apical BMD acceptance criteria (the method profile's) ──
    from pipeline.method_profile import session_method
    from rendering.bmd_appendix import build_bmd_acceptance_matrix
    data["appendix_bmd_acceptance_matrix"] = build_bmd_acceptance_matrix(
        session_method(session_dir.name))

    # ── Abstract (Background + Results + Summary) ─────────────────────
    # Use the SHARED assembler (the same one the web path calls) so both
    # surfaces produce the same abstract.  We pass explicit inputs: the apical
    # endpoints come from `data["bmd_summary"]`, the Background sentence from
    # background.json, and the genomics cache we ALREADY loaded above (so it is
    # not re-read from disk, and there is no second session-path assumption).
    # The Methods paragraph is built from the methods cache's context (the
    # study facts it was extracted from), as on the web path; without it the
    # abstract's Methods stayed pending in every session render.
    from rendering.report_data_overlays import overlay_abstract
    from rendering.render_common import derive_study_sexes
    # Dose unit and groups from the study (the Methods context), so the abstract
    # neither assumes mg/kg nor skips the lower limit of extrapolation.
    from document_model.document_tree import order_tissues
    from document_model.view_config import study_document_facts
    _mctx = dict((methods_cache.get("context") if isinstance(methods_cache, dict) else None) or {})
    # The tissues it names ("the liver and kidney were assayed …"): the
    # integrated dataset's gene-expression experiments, in the definition's
    # tissue order (the 2023 books' liver first, the 2026 books alphabetical) —
    # the file fingerprints the context is extracted from record no organ.
    _tissues = [e.get("organ") for e in order_tissues(
        [{"organ": (x.get("experimentDescription") or {}).get("organ")}
         for x in (_integ or {}).get("doseResponseExperiments") or []
         if ((x.get("experimentDescription") or {}).get("dataType") or "").lower()
         == "gene_expression" and (x.get("experimentDescription") or {}).get("organ")],
        study_document_facts(definition_of or dtxsid)["tissue_order"])]
    if _tissues:
        _mctx["ge_organs"] = list(dict.fromkeys(str(t).strip().lower() for t in _tissues))
    # The BMR the apical BMDs were fit at (the BMD summary's rows), which the
    # abstract names beside the transcriptomic analyses' when they differ.
    _apical_bmrs = {(str(b.get("type")), float(b.get("factor")))
                    for e in (data.get("bmd_summary") or {}).get("endpoints") or []
                    for b in [e.get("bmr") if isinstance(e, dict) else None]
                    if isinstance(b, dict) and b.get("type") and b.get("factor") is not None}
    if len(_apical_bmrs) == 1:
        _mctx["apical_bmr"] = next(iter(_apical_bmrs))
    # No Methods context (not processed): no abstract — nothing assumed.
    if _mctx.get("dose_unit"):
        overlay_abstract(
            data,
            abstract_background=(bg.get("abstract_background") if isinstance(bg, dict) else "") or "",
            genomics_cache=genomics_cache if isinstance(genomics_cache, dict) else None,
            dose_unit=_mctx["dose_unit"],
            dose_groups=_mctx.get("dose_groups") or [],
            methods_context=_mctx or None,
            # Sexes come from the .bm2 metadata (single source of truth): a sex-less
            # study yields [] → sex-neutral abstract; both-sexes yields Male/Female.
            sexes=derive_study_sexes(_integ),
            genes=_abstract_genes(definition_of or dtxsid),
        )

    # ── User-owned content overrides (ADR-0005 round-trip) ────────────
    # Edits a human made to report.tex (in Overleaf, the local stand-in, or by
    # hand) are reconciled into a per-anchor override store.  Surface them so
    # the generator emits the user's version instead of regenerating over it.
    # Keyed by the SAME anchor ids the generator emits (node.id /
    # "<node>::<item>").  Empty when the session has no edits → byte-identical
    # default.  The web/marshal path doesn't set data["overrides"], so it is
    # unaffected until that path opts in.
    from roundtrip.overrides import load_overrides
    data["overrides"] = load_overrides(dtxsid)

    # ── The citations a person placed in this session's text ──────────
    # Applied to the text as loaded (narrative.placed_citations): the stored
    # text is not changed.  Before the studies are merged, so each study's
    # placements are applied to its own text.
    from narrative.placed_citations import apply_to_data, load as load_placed
    placed = load_placed(session_dir)
    if placed:
        data["citations_placed"] = sorted(apply_to_data(data, placed))

    # ── A report over several studies (ADR-0029 §9) ───────────────────
    # The studies' data merged into the report's (rendering.report_compose);
    # a no-op for a single-study session.
    from rendering.report_compose import compose_studies
    compose_studies(data, dtxsid, chemical_name, casrn, view)
    # Per-tissue PCA figures (the 2026 form), keyed for the report's
    # per-analysis figure nodes — each study's from that study's data.
    from genomics.pca_figure import scope_by_analysis
    scope_by_analysis(data)

    # ── The study's tree, its numbering and contents lists ────────────
    _number_and_list(data, dtxsid, view)

    # ── Per-node layout styling (page breaks, typography) ─────────────
    # The template's `styles:` block (+ any per-session styles.yaml override) is
    # the canonical, surface-agnostic per-node style config — including page
    # breaks declared as `break_before: page` on a node id.  The WEB path wires
    # this via report_data._resolve_layout_config; the session/export path (this
    # function) did NOT, so template `styles.instances` breaks were silently
    # ignored on the docx/Overleaf output.  Resolve it here the same way (global
    # template ← per-session override), keyed by this session's dtxsid, so all
    # three surfaces see the same break/typography decisions.
    data["layout_style"] = _resolve_export_layout_style(dtxsid)

    return data


def _number_and_list(data: dict, dtxsid: str, view: str | None) -> None:
    """The study's tree over its finished data, and what follows from it: the
    data-driven genomics table and chart numbers, the protection marks and the
    contents lists.  Runs last, once every study's data is in ``data``."""
    from rendering.report_data import name_report_in_peer_review
    name_report_in_peer_review(data)
    from rendering.genomics_summary import DATA_KEY, most_potent_gene_sets
    from document_model.document_tree import (
        DOCUMENT_TREE, assign_genomics_figure_numbers, assign_genomics_table_numbers,
        order_tissues, study_tree,
    )
    from document_model.view_config import study_document_facts
    # The genomic tissues in the report's order (its definition's tissue_order).
    if data.get("genomics_sections"):
        data["genomics_sections"] = order_tissues(
            data["genomics_sections"], study_document_facts(dtxsid)["tissue_order"])
    data[DATA_KEY] = most_potent_gene_sets(data)
    # An inhaled study's inhaled dose section, from the document among its
    # files (or its studies' files): its prose, its table, its two references.
    from rendering.inhaled_dose import attach_inhaled_dose
    attach_inhaled_dose(data, dtxsid)
    # "Not collected" domains (section-level collapse): the render tree drops the
    # apical table nodes whose data domain this study did not collect, so numbering,
    # the List of Tables and the body stay contiguous.  data["apical_sections"]
    # already holds only the collected apical platforms; gene_expression is
    # collected when genomics is present.  The helper returns the SAME global tree
    # when nothing is dropped (all-present / scaffold), so that path is untouched
    # and byte-identical; a pruned copy is numbered here (the shared global is never
    # mutated).
    _collected = {s["platform"] for s in (data.get("apical_sections") or [])
                  if s.get("platform")}
    if data.get("genomics_sections"):
        _collected.add("gene_expression")
    data["collected_platforms"] = sorted(_collected)  # JSON-safe; emitters re-prune
    # The study's tree: its view's or document definition's (ADR-0029), else the
    # shared template's.
    from document_model.view_config import DEFAULT_VIEW, build_view_tree
    _base_tree = build_view_tree(dtxsid, view or DEFAULT_VIEW) or DOCUMENT_TREE
    render_tree = study_tree(_base_tree, _collected, data.get("authored"), data)
    # The organ weight table's note on its appendix, by the appendix's letter.
    from document_model.document_tree import compute_appendix_letters
    from rendering.report_data_overlays import attach_organ_descriptions_note
    compute_appendix_letters(render_tree)
    attach_organ_descriptions_note(data, render_tree)
    # The notes the report's book does not print (its definition's table_notes).
    from document_model.view_config import study_document_facts
    from rendering.report_data_overlays import apply_table_notes
    apply_table_notes(data, study_document_facts(dtxsid)["table_notes"])
    # Positional table numbers for the data-driven genomics tables — continues
    # the tree sequence (Table 8 → 9, 10, ...); then the attached charts'
    # figure numbers, continuing the tree's figures (ADR-0021 D1).  Same
    # helpers the web/marshal path calls, so both surfaces number identically.
    assign_genomics_table_numbers(render_tree, data.get("genomics_sections"), data)
    assign_genomics_figure_numbers(render_tree, data.get("genomics_sections"))
    # The gene set and gene results as the books write them, over the numbered
    # tables (a definition binds them, rendering.genomics_results).
    # Worded by the definition's phrasing (document_model.phrasing).
    from document_model.phrasing import phrasing_for
    from rendering.genomics_results import attach_genomics_results
    phrasing = phrasing_for(dtxsid)
    attach_genomics_results(data, render_tree, phrasing)
    # The genomic appendices: eFDR (the study's synthetic-null analysis) and the
    # gene set and gene definitions (rendering.genomics_appendix).
    from genomics.efdr import load_efdr
    from pipeline.method_profile import session_method
    from rendering.genomics_appendix import attach_genomics_appendix
    efdr = load_efdr(dtxsid)
    attach_genomics_appendix(data, render_tree, efdr, phrasing,
                             session_method(dtxsid).efdr_generation() if efdr else None)
    # The organ-weight appendix: the organs the study weighed, described in the
    # definition's words (rendering.organ_descriptions).
    from document_model.view_config import study_document_facts
    from rendering.organ_descriptions import attach_organ_descriptions, study_weighed_organs
    _facts = study_document_facts(dtxsid)
    attach_organ_descriptions(data, study_weighed_organs(dtxsid), _facts["organ_descriptions"],
                              _facts["organ_description_order"])
    # The gene set figures' sections (a definition places them): each genomic
    # analysis' semantic map and gene-overlap clusters, from the Process
    # step's charts (rendering.genomic_figures).
    from pipeline.session_store import SESSIONS_DIR as _sessions_root
    from rendering.genomic_figures import attach_genomic_figures
    attach_genomic_figures(data, render_tree, phrasing, _load_json(latest_session_cache(
        _sessions_root / dtxsid, "_cache_charts_*.json")))

    # ── Per-node protection marks (ADR-0014 step 5 render channel, 4b) ─
    # Derive {node.id -> GuardLevel} from the ownership state overlaid onto
    # `data` (approved / user-edited sections), keyed by the SAME node ids the
    # generator emits. render_common.resolve_protection reads it under
    # data["protection"]; an all-OPEN result is omitted → {} → byte-identical.
    from workflow.ownership import protection_map
    _protection = protection_map(_base_tree, data)
    if _protection:
        data["protection"] = _protection

    # ── Manual Table of Contents / Tables list ────────────────────────
    # The docx and HTML surfaces render a STATIC contents list from
    # data["toc_entries"] / data["table_entries"] (LaTeX uses native
    # \tableofcontents, so it doesn't need this).  The web/marshal path
    # builds these via _build_toc_entries after overlay; the session-cache
    # path must too, or the docx/HTML Contents page comes up empty.  Runs
    # after genomics table numbers are assigned so the Tables list is
    # complete.  Also serialize the tree the same way marshal does.
    from document_model.document_tree import serialize_tree
    from rendering.report_data_toc import _build_toc_entries
    data["document_tree"] = serialize_tree(render_tree)
    toc_entries, table_entries, figure_entries = _build_toc_entries(data, tree=render_tree)
    data["toc_entries"] = toc_entries
    data["table_entries"] = table_entries
    data["figure_entries"] = figure_entries


def _resolve_export_layout_style(dtxsid: str) -> dict:
    """The resolved {defaults, types, instances} layout-style config for the
    export path: the global template `styles:` block merged with an optional
    per-session `styles.yaml` override (session wins).  Mirrors
    report_data._resolve_layout_config minus the request-body layer (there is no
    live request on the export path).  Empty ⇒ {} ⇒ no per-node styling."""
    from genomics.chart_style import deep_merge
    from document_model.document_template import load_layout_style
    from document_model.document_tree import ACTIVE_TEMPLATE

    template_cfg = load_layout_style(ACTIVE_TEMPLATE)
    session_cfg = None
    if dtxsid:
        from document_model.document_config import load_session_layout_style
        session_cfg = load_session_layout_style(dtxsid)
    return deep_merge(template_cfg, session_cfg)


# Appendix B / Table B-1 reconstructs the reference's "Animal Numbers and FASTQ
# Data File Names": one row per (animal x sequenced tissue).  animal_report.json
# stores that same fact spread across THREE id-forms per physical animal — a bare
# numeric ANIMAL NUMBER ("111"), a "Plate1-111" LIVER FASTQ file id, and a
# "Plate5-111" KIDNEY FASTQ file id.  The tissue is encoded ONLY in the plate
# prefix (the reference's own Table B-1 pairs Plate1->Liver, Plate5->Kidney);
# domain_presence just says "Gene Expression".  Centralized so the mapping has
# one home if it ever grows.
_PLATE_TISSUE = {"plate1": "Liver", "plate5": "Kidney"}


def _animal_core(animal_id: str) -> str:
    """The trailing numeric run of an id — the physical ANIMAL NUMBER that joins
    the bare / Plate1- / Plate5- forms.  '' when the id has no numeric tail."""
    m = re.search(r"(\d+)$", str(animal_id or ""))
    return m.group(1) if m else ""


def _load_animal_identifiers(session_dir: Path, integrated: dict | None = None) -> list[dict]:
    """The Appendix B roster: one row per sequenced sample, from the study's
    gene-expression experiments when integrated.json has them, else the legacy
    animal_report join (_load_animal_identifiers_from_report).  ``integrated``:
    the session's integrated dataset when the caller has already read it."""
    rows = _sequenced_samples_from_integrated(session_dir, integrated)
    return rows if rows else _load_animal_identifiers_from_report(session_dir)


def _sequenced_samples_from_integrated(session_dir: Path,
                                       integrated: dict | None = None) -> list[dict]:
    """One roster row per sample of every gene-expression experiment.

    The experiment supplies the tissue (experimentDescription.organ), sex and
    each sample's dose; the sample name is the expression data's sample id
    (the FASTQ / library name).  The ANIMAL NUMBER is the animal the animal
    report traced the sample to (the study's sample sheet: its ``samples``);
    else it is filled only when the sample name ends in the number of an
    animal the report knows at the same dose (PFHxSAm's "Plate1-111" → animal
    111); sample ids such as "S1P3_G06" (plate/well) with no sheet carry no
    animal number, and none is invented.
    """
    integ = integrated if integrated is not None else _load_json(session_dir / "integrated.json")
    if not isinstance(integ, dict):
        return []
    report = _load_json(session_dir / "animal_report.json")
    animals = report.get("animals") if isinstance(report, dict) else None
    known: dict[str, dict] = {}
    for rec in (animals or {}).values() if isinstance(animals, dict) else []:
        if isinstance(rec, dict) and str(rec.get("animal_id", "")).isdigit():
            known[str(rec["animal_id"])] = rec
    traced = report.get("samples") if isinstance(report, dict) else None
    traced = traced if isinstance(traced, dict) else {}

    rows: list[dict] = []
    for exp in integ.get("doseResponseExperiments") or []:
        desc = exp.get("experimentDescription") or {}
        if (desc.get("dataType") or "").lower() != "gene_expression":
            continue
        organ = str(desc.get("organ") or "").strip()
        sex = str(desc.get("sex") or "").strip().title()
        for t in exp.get("treatments") or []:
            name = str(t.get("name") or "")
            if not name:
                continue
            sheet_animal = str((traced.get(name) or {}).get("animal_id") or "")
            if sheet_animal and isinstance((animals or {}).get(sheet_animal), dict):
                animal, number = animals[sheet_animal], sheet_animal
            else:
                core = _animal_core(name)
                animal = known.get(core) if core else None
                number = core if animal is not None and animal.get("dose") == t.get("dose") else ""
            rows.append({
                "animal_number": number,
                "sex": (animal or {}).get("sex") or sex,
                "dose": t.get("dose"),
                "tissue": organ.title(),
                "fastq_file_id": name,
            })
    rows.sort(key=lambda r: (
        int(r["animal_number"]) if str(r["animal_number"]).isdigit() else 1 << 30,
        r["tissue"],
        float(r["dose"]) if isinstance(r["dose"], (int, float)) else 0.0,
        r["fastq_file_id"],
    ))
    return rows


def _load_animal_identifiers_from_report(session_dir: Path) -> list[dict]:
    """
    Build the Appendix B FASTQ-mapping roster (reference Table B-1) from
    animal_report.json: one row per (animal x tissue), joining the three id-forms
    by their shared numeric ANIMAL NUMBER.

    Row schema: {animal_number, sex, dose, tissue, fastq_file_id}.  The bare
    numeric record supplies animal_number/sex/dose; each Plate<N>-<num> record
    supplies one tissue row (tissue from the plate prefix, fastq_file_id = the
    plate id itself).  Rows are sorted by numeric animal number, then tissue with
    Kidney before Liver (matching the reference).  Returns [] when the file is
    absent — the appendix then keeps its pending placeholder.

    Columns "Group" (Vehicle control / dose label) and "Survived to Study
    Termination" from the reference are intentionally OMITTED — neither is in our
    per-animal data ({animal_id, sex, dose, selection, domain_presence}); we do
    not fabricate them.

    NOTE: the join lives here because the roster is LaTeX-only today (the
    web/marshal path does not build appendix_animals).  Move it to a shared
    module if the HTML preview grows an Appendix B.
    """
    report = _load_json(session_dir / "animal_report.json")
    animals = report.get("animals") if isinstance(report, dict) else None
    if not isinstance(animals, dict):
        return []

    # Index the bare-numeric records by animal number to supply sex/dose to each
    # tissue row (all id-forms of one animal agree on sex/dose — verified).
    identity: dict[str, dict] = {}
    for rec in animals.values():
        if not isinstance(rec, dict):
            continue
        aid = str(rec.get("animal_id", ""))
        if aid.isdigit():
            identity[aid] = rec

    # The samples: the record's own list (sample → the animal it was traced
    # to, its tissue); a record written before samples were kept apart from
    # the animals has them among the animals, under their plate ids.
    samples = report.get("samples") if isinstance(report.get("samples"), dict) else {}
    entries = [(str(name), s) for name, s in samples.items() if isinstance(s, dict)]
    entries += [(str(rec.get("animal_id", "")), rec) for rec in animals.values()
                if isinstance(rec, dict) and str(rec.get("animal_id", "")) not in samples]

    rows: list[dict] = []
    for aid, rec in entries:
        prefix = aid.split("-", 1)[0].lower() if "-" in aid else ""
        tissue = rec.get("tissue") or _PLATE_TISSUE.get(prefix)
        if tissue is None:
            continue  # bare-numeric and any unknown-prefix ids carry no tissue row
        core = str(rec.get("animal_id") or "") if aid in samples else _animal_core(aid)
        core = core or _animal_core(aid)
        ident = animals.get(core) if isinstance(animals.get(core), dict) else identity.get(core, rec)
        rows.append({
            "animal_number": core or aid,
            "sex": ident.get("sex") or rec.get("sex") or "",
            "dose": ident.get("dose", rec.get("dose")),
            "tissue": tissue,
            "fastq_file_id": aid,
        })

    # Sort by numeric animal number, then Kidney before Liver within an animal.
    _tissue_rank = {"Kidney": 0, "Liver": 1}
    rows.sort(
        key=lambda r: (
            int(r["animal_number"]) if str(r["animal_number"]).isdigit() else 1 << 30,
            _tissue_rank.get(r["tissue"], 9),
        )
    )
    return rows


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_overleaf_bundle(
    data: dict,
    out_path: Path,
    *,
    include_readme: bool = True,
    strict: bool = False,
    tree: "list | None" = None,
) -> Path:
    """
    Build an Overleaf-ready zip from the given report data.

    The zip lays out files at its root (no top-level directory), which is
    the layout Overleaf's "Upload Project" import expects.  Layout:

        report.tex          ← generated from DOCUMENT_TREE + data
        niehs.cls           ← copied from <repo>/latex/niehs.cls
        figures/.gitkeep    ← empty placeholder so the dir exists
        README.md           ← customer-facing instructions

    Args:
        data:           The report data dict — same shape used by
                        latex_generator.generate_latex (and by Typst's
                        marshal_export_data).
        out_path:       Filesystem path the zip will be written to.  The
                        parent directory is created if missing.
        include_readme: Pass False to skip the README (e.g., for tests
                        that only care about the .tex / .cls payload).
        strict:         DELIVERABLE gate (issue #3).  When True, refuse to
                        write the zip if the report still contains any
                        "[... pending]" / "[Placeholder: ...]" marker
                        (raises render_common.PendingContentError).  The
                        customer-facing export route passes strict=True;
                        draft/scaffold callers leave it False.

    Returns:
        out_path, for chaining or convenience in the CLI.
    """
    # Ensure the destination directory exists.  dist/ is the canonical
    # location and is gitignored, but callers can write anywhere.
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Assemble the payload once (shared with the directory writer) then stream
    # it into the zip.  ZIP_DEFLATED is standard PKZIP — Overleaf handles it
    # without special flags; ZIP_LZMA is smaller but some importers reject it.
    # strict runs BEFORE the zip is opened, so a gated build writes nothing.
    files = assemble_bundle_files(data, include_readme=include_readme, strict=strict, tree=tree)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for relpath, raw in files.items():
            zf.writestr(relpath, raw)

    return out_path


# ---------------------------------------------------------------------------
# Shared payload assembly + the expanded-directory writer (ADR-0005)
# ---------------------------------------------------------------------------

def assemble_bundle_files(
    data: dict, *, include_readme: bool = True, strict: bool = False,
    tree: "list | None" = None,
) -> "dict[str, bytes]":
    r"""
    Build the in-memory file payload shared by every bundle writer.

    Returns a mapping of POSIX-style relative path -> raw bytes, so a writer
    can either stream it into a zip (build_overleaf_bundle) or materialize it
    as real files in a directory (write_overleaf_dir) without duplicating the
    assembly.  Layout (Option B split — see generate_main_tex/generate_report_body):

        main.tex            the Overleaf ENTRY: preamble + \input{report}.
                            Matches Overleaf's default main document; app-owned.
        report.tex          the report BODY only — sections + round-trip
                            anchors.  This is the editable / reconciled file.
        niehs.cls           copied from <repo>/latex/niehs.cls
        <cover assets>      the cover subtype's images (e.g. cover-bg.jpg +
                            nih-logo.png), from cover_layouts.required_assets —
                            shipped at the root so the cover's \includegraphics
                            resolves
        figures/<name>      one PNG per attached genomics chart (each carries
                            its own filename so the \includegraphics path
                            always matches the written file) …
        figures/.gitkeep    … or an empty placeholder when there are no charts
        README.md           customer-facing instructions (when include_readme)

    strict (issue #3): when True, this is a DELIVERABLE build — scan the
    assembled report body for surviving "[... pending]" / "[Placeholder: ...]"
    markers and raise PendingContentError if any remain, rather than shipping a
    report with visible gaps.  Default False keeps the draft/preview and
    scaffold-test paths unchanged (they legitimately render stubs).  The scan
    runs on report.tex, which is where every node body lands; main.tex is just
    the preamble + \input, so it carries no node content.
    """
    files: "dict[str, bytes]" = {}
    report_body = generate_report_body(data, tree=tree)
    if strict:
        from rendering.render_common import scan_pending_markers, PendingContentError
        markers = scan_pending_markers(report_body)
        if markers:
            raise PendingContentError(markers)
    files["main.tex"] = generate_main_tex(data).encode("utf-8")
    files["report.tex"] = report_body.encode("utf-8")
    files["niehs.cls"] = _read_class_file().encode("utf-8")
    # Cover assets for whatever cover subtypes the tree uses (background, badge),
    # shipped at the bundle root so the cover's bare \includegraphics resolves.
    for asset in _cover_layouts.required_assets(_cover_subtypes_in_tree(tree)):
        files[asset] = _read_cover_asset(asset)
    figures = _collect_figure_files(data, tree)
    if figures:
        for fig_name, raw in figures.items():
            files[f"figures/{fig_name}"] = raw
    else:
        files["figures/.gitkeep"] = b""
    if include_readme:
        files["README.md"] = _README_TEMPLATE.encode("utf-8")
    return files


def write_files_to_dir(files: "dict[str, bytes]", out_dir: Path) -> Path:
    """
    Materialize an assembled payload as real files under out_dir.

    Clears the managed entries (_MANAGED_DIR_ENTRIES) first so stale figures or
    a renamed file don't linger across syncs, then writes each payload file
    (creating figures/ as needed).  Anything outside the managed set — .git,
    the .rlm-sync.json sidecar — is left untouched.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in _MANAGED_DIR_ENTRIES:
        target = out_dir / name
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
    for relpath, raw in files.items():
        dest = out_dir / relpath
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
    return out_dir


def write_overleaf_dir(
    data: dict, out_dir: Path, *, include_readme: bool = True, strict: bool = False,
) -> Path:
    """
    Write the Overleaf bundle as an EXPANDED DIRECTORY (not a zip).

    Same payload as build_overleaf_bundle, materialized as real files so the
    directory can be a tracked git working tree — the local copy Overleaf's
    git-bridge pushes/pulls (ADR-0005).

    v1 is OUTBOUND ONLY: every call overwrites the managed files
    (report.tex, niehs.cls, figures/, README.md) from the session cache.  It
    does NOT preserve in-place edits yet — protecting human edits is the
    ADR-0005 reconciliation step (override store + diff attribution).

    strict (issue #3): when True, the assembly raises PendingContentError
    before any file is written if the report still contains pending markers —
    so a gated sync leaves the existing directory untouched.

    Returns out_dir.
    """
    return write_files_to_dir(
        assemble_bundle_files(data, include_readme=include_readme, strict=strict),
        out_dir,
    )


def _content_hash(files: "dict[str, bytes]") -> str:
    """
    Deterministic fingerprint of a bundle payload.

    Hashes each file's path + bytes in sorted order — no timestamps — so the
    same cached data always yields the same hash.  The sync sidecar therefore
    only changes when the actual content changes, keeping git diffs meaningful.
    """
    digest = hashlib.sha256()
    for relpath in sorted(files):
        digest.update(relpath.encode("utf-8"))
        digest.update(b"\0")
        digest.update(files[relpath])
        digest.update(b"\0")
    return digest.hexdigest()


def sync_document(
    dtxsid: str,
    chemical_name: str = "Test Article",
    casrn: str = "000-00-0",
    *,
    docs_root: Path = DOCUMENTS_DIR,
    strict: bool = False,
) -> Path:
    """
    Materialize / refresh a session's dev document directory from its cache.

    Loads the session's cached state (load_session_data), writes the expanded
    Overleaf bundle into docs_root/<dtxsid>/, and drops a .rlm-sync.json sidecar
    recording the source session + a content fingerprint.

    On-demand (v1): call whenever you want the document brought current with the
    cache.  Outbound only — see write_overleaf_dir for the edit-preservation
    caveat.

    strict (issue #3): when True, refuse to sync if the report still contains
    "[... pending]" / "[Placeholder: ...]" markers (raises
    PendingContentError) — the existing directory + sidecar are left as they
    were.  Left False for the dev-directory refresh, which is a working draft
    that legitimately shows the gaps still to fill.

    Returns the document directory.
    """
    data = load_session_data(dtxsid, chemical_name=chemical_name, casrn=casrn)
    out_dir = docs_root / dtxsid

    # Assemble once; reuse the same payload for both the files we write and the
    # fingerprint we record, so generate_latex runs exactly once.  strict runs
    # inside the assembly (before any write), so a gated sync is a no-op on disk.
    files = assemble_bundle_files(data, strict=strict)
    write_files_to_dir(files, out_dir)

    sidecar = {
        "source_session": f"sessions/{dtxsid}",
        "dtxsid": dtxsid,
        "content_hash": _content_hash(files),
        # Filled in by the ADR-0005 round-trip layer once this directory is a
        # git remote: the commit representing this generated baseline, against
        # which pulled-back Overleaf edits are diffed.
        "baseline_commit": None,
    }
    (out_dir / _SYNC_SIDECAR).write_text(json.dumps(sidecar, indent=2) + "\n")
    return out_dir


# ---------------------------------------------------------------------------
# CLI entry point — the demo workflow
# ---------------------------------------------------------------------------

def _main() -> None:
    """
    Build a demo bundle from scaffold data and print where it landed.

    Used in two contexts:
      - Customer demos: produces the zip the prospect drags into Overleaf.
      - Local sanity checks: confirms the generator+class+bundle pipeline
        all hang together without spinning up the web app.
    """
    # Import here to keep module import cheap when latex_export is used
    # purely as a library (the web export endpoint, for instance).
    from rendering.report_data import scaffold_report_data

    parser = argparse.ArgumentParser(
        description="Build an Overleaf-ready zip from session or scaffold data.",
    )
    parser.add_argument(
        "--chemical-name",
        default="Perfluorohexanesulfonamide",
        help="Test article name (default: Perfluorohexanesulfonamide)",
    )
    parser.add_argument(
        "--casrn",
        default="41997-13-1",
        help="CASRN for the test article",
    )
    parser.add_argument(
        "--dtxsid",
        default="DTXSID50469320",
        help="DSSTox ID — used as a session identifier when --session is also "
             "passed; otherwise just metadata for the scaffold path.",
    )
    parser.add_argument(
        "--session",
        action="store_true",
        help="Overlay real session content from sessions/<dtxsid>/ on top of "
             "the scaffold.  Sections without cached data still render as "
             "visible [pending] placeholders.  Without this flag the bundle "
             "renders pure scaffold (no session-specific content).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_BUNDLE_PATH,
        help=f"Zip output path (default: {DEFAULT_BUNDLE_PATH})",
    )
    parser.add_argument(
        "--sync-document",
        action="store_true",
        help="Instead of writing a zip, materialize/refresh the dev document "
             "directory documents/<dtxsid>/ from the session cache (the "
             "ADR-0005 git-bridge working tree).  Implies session data.",
    )
    args = parser.parse_args()

    # Dev-document sync path: write the expanded, tracked bundle directory
    # (documents/<dtxsid>/) from session cache, instead of a zip.  Always uses
    # session data — a scaffold-only dev document would defeat the purpose.
    if args.sync_document:
        out_dir = sync_document(
            dtxsid=args.dtxsid,
            chemical_name=args.chemical_name,
            casrn=args.casrn,
        )
        written = sorted(p.relative_to(out_dir).as_posix()
                         for p in out_dir.rglob("*") if p.is_file())
        print(f"Synced dev document → {out_dir}")
        for rel in written:
            print(f"  {rel}")
        return

    # Two build paths:
    #
    #   --session   →  load_session_data overlays cached state on the
    #                  scaffold; the resulting .tex carries real prose,
    #                  real BMD summary rows, real gene-set rankings,
    #                  etc.  Used for the customer demo.
    #
    #   scaffold-only (no --session)  →  pure boilerplate front matter
    #                  + empty body stubs.  Used to demonstrate the
    #                  document structure without coupling to any
    #                  particular session.
    if args.session:
        data = load_session_data(
            dtxsid=args.dtxsid,
            chemical_name=args.chemical_name,
            casrn=args.casrn,
        )
    else:
        data = scaffold_report_data(
            chemical_name=args.chemical_name,
            casrn=args.casrn,
            dtxsid=args.dtxsid,
        )

    bundle = build_overleaf_bundle(data, args.out)
    size_kb = bundle.stat().st_size / 1024
    print(f"Wrote {bundle} ({size_kb:.1f} KB)")
    print()
    print("To demo:")
    print("  1. Open https://www.overleaf.com")
    print("  2. New Project → Upload Project → select this zip")
    print("  3. Hit Recompile")


if __name__ == "__main__":
    _main()


# The name this had before it was public: callers not moved over yet use it.
_methods_key_order = methods_key_order


# The name this had before it was public: callers not moved over yet use it.
_assemble_bundle_files = assemble_bundle_files


# The name this had before it was public: callers not moved over yet use it.
_write_files_to_dir = write_files_to_dir
