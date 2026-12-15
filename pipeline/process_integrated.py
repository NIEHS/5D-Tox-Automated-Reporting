"""
The process-integrated endpoint and the animal-traceability endpoint.

This module owns the two heavy POST handlers that consume the
integrated BMDProject after the pool has been validated and merged:

  POST /api/process-integrated/{dtxsid}    api_process_integrated
  POST /api/generate-animal-report/{dtxsid} api_generate_animal_report

api_process_integrated is the "god function" of the codebase — it
orchestrates NTP statistics (Jonckheere; Williams/Dunnett, Shirley/Dunn), BMDS
modeling (pybmds in a thread pool), section-card assembly per platform,
LLM-driven methods narrative generation, BMD summary tables, genomics
extraction with GO enrichment, and adversity signatures.  Each phase
is delegated to a helper in processing_helpers.py and gated by a
hash-keyed disk cache from cache_plumbing.py, so unchanged inputs hit
the cache instead of re-running the work (BMDS alone can take 8+
minutes uncached).

api_generate_animal_report is much smaller: a thin transport wrapper over
workflow.steps.generate_animal_report_step (ADR-0014 step 2), run in a thread
pool, which builds a per-animal traceability report and persists it as
animal_report.json.

The _BMD_STAT_LABELS dict lives here because it's used only by
api_process_integrated to set human-readable column headers for the
selected BMD statistic.  It was kept in pool_orchestrator.py during the
earlier extractions (processing_helpers / cache_plumbing /
integrated_io) so the god function could reach for it without a
cross-module import; now that the god function moves here, the
constant follows.

Both handlers register on pool_globals.router so the existing
`include_router(pool_orchestrator.router)` mount in background_server.py
continues to expose them with no other change.
"""

# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------

import asyncio
import functools
import hashlib
import json
import logging
import time
from dataclasses import dataclass, field

import orjson

from bmdx_pipe import (
    annotate_missing_animals,
    backfill_missing_doses,
    build_clinical_obs_tables,
    build_table_data,
)
from tables.apical_bmds import run_bmds_for_endpoints
from styling_export.llm_helpers import llm_generate_json_async as _llm_generate_json_async

from common.dispositions import dispositions
from common.session_files import read_session_json
from pipeline.pool_globals import _session_dir
from pipeline.session_store import cached_bm2_jsons, read_narrative_overrides
from pipeline.section_serializers import _build_clinical_obs_section
from pipeline.content_registry import register_content_kind, run_content_plan
from pipeline.cache_plumbing import (
    _load_cache,
    _save_cache,
    _CHARTS_CACHE_SCHEMA_VERSION,
    _hash_ntp,
    _hash_sections,
    _hash_sidecars,
    clinical_obs_paths,
    content_digest,
    _hash_bmds,
    _hash_genomics,
    _hash_bmd_summary,
    _hash_methods,
    _serialize_platform_tables,
    _deserialize_platform_tables,
    _restore_category_lookup,
)
from pipeline.processing_helpers import (
    _drop_internal_dose,
    _filter_gene_expression,
    _partition_by_platform,
    _build_section_cards,
    _extract_genomics,
    _GO_CUTOFFS_OFF,
    apply_genomics_cutoffs,
    _build_apical_bmd_summary,
    _build_bmds_bmd_summary,
    fill_rows_from_toxicr,
    _BMD_DIVERGENCE_TOL,
    apply_apical_filters,
    apply_section_filters,
)
from workflow.errors import StepError


logger = logging.getLogger(__name__)


# Task #34 — the bm2↔ToxicR overlap divergence hard-stop.
#
# Where the .bm2 AND the ToxicR recompute both model an endpoint, they should
# agree (same engine, per-endpoint .bm2 config).  A disagreement beyond tolerance
# means the data or config is wrong, and shipping either number would assert an
# unvalidated BMD — so the design (user decision) is a FULL STOP that halts the
# run and names the endpoint + both values for the data team.
#
# ARMED (2026-09-30): task #48 is resolved — libDRBMD 3.20.158 (byte-identical to
# 3.20.161, the authoritative build) is in place and REPRODUCES the .bm2's
# model-averaged BMDs.  Verified on the real PFHxSAm session: all 11 overlap
# endpoints agree within tolerance (most exact; worst 15%), so the gate no longer
# false-fires.  A genuine overlap divergence beyond tolerance now HALTS the run and
# names the endpoint + both values for the data team.  (History: this was dormant
# while an older libDRBMD build was installed and every overlap spuriously diverged
# — see project_bmd_toxicr_reconcile memory.)
_BMD_HARD_STOP = True


class BmdDivergenceError(StepError):
    """A bm2-modeled apical endpoint and the ToxicR recompute disagree beyond
    tolerance (raised only when _BMD_HARD_STOP is armed).  A correctness gate:
    shipping either number would assert an unvalidated BMD."""


def _report_bmd_divergences(dtxsid: str, divergences: list[dict]) -> None:
    """Handle bm2↔ToxicR overlap divergences (task #34): always log them
    (endpoint + both values) for the data team, and raise BmdDivergenceError to
    halt the run before the payload assembles WHEN the hard-stop is armed.  While
    dormant (_BMD_HARD_STOP is False) divergence is flag-only."""
    lines = [
        f"{d['sex']} {d['endpoint']} ({d['platform']}): "
        f"bm2={d['bm2_bmd']:.4g} vs ToxicR={d['toxicr_bmd']:.4g} "
        f"(Δ{d['rel_delta'] * 100:.0f}%)"
        for d in divergences
    ]
    msg = (
        f"{len(divergences)} apical BMD endpoint(s) diverge between the .bm2 and "
        f"the ToxicR recompute beyond {_BMD_DIVERGENCE_TOL:.0%} — "
        + "; ".join(lines)
    )
    if _BMD_HARD_STOP:
        raise BmdDivergenceError(msg)
    logger.warning("BMD overlap divergence (hard-stop dormant, task #48): %s", msg)


# ---------------------------------------------------------------------------
# UI labels
# ---------------------------------------------------------------------------

# Human-readable labels for BMD statistics, used by the UI to set table
# column headers (e.g. "BMD 5th Pct").
_BMD_STAT_LABELS = {
    "mean": "Mean",
    "median": "Median",
    "minimum": "Minimum",
    "weighted_mean": "Weighted Mean",
    "fifth_pct": "5th %ile",
    "tenth_pct": "10th %ile",
    "lower95": "Lower 95%",
    "upper95": "Upper 95%",
}


# ---------------------------------------------------------------------------
# Pipeline state
# ---------------------------------------------------------------------------


@dataclass
class ProcessContext:
    """
    State threaded through the api_process_integrated pipeline (ADR-0002).

    Two field groups: the immutable request inputs parsed once at the top of
    the orchestrator, and the accumulated state each Layer writes back as it
    runs.  Each Layer takes this object, reads the inputs (plus any upstream
    Layer's output it depends on) and writes its own output onto the matching
    field.  This is an internal implementation detail — NOT the HTTP payload
    and NOT a persisted schema, so it carries no compatibility obligations.

    bmd_stat (scalar, the primary stat) and bmd_stats (the full list) are kept
    as SEPARATE fields because their consumers diverge: NTP / charts / the LLM
    genomics narratives use the scalar, while genomics extraction, the
    genomics cache key, and the bmd_stats payload key use the list.
    """

    # --- immutable request inputs ---
    dtxsid: str
    integrated: dict
    compound_name: str
    dose_unit: str
    bmd_stats: list
    bmd_stat: str
    go_pct: int
    go_min_genes: int
    go_max_genes: int
    go_min_bmd: int

    # Per-area organ allowlist from the template's `organs:` block —
    # {area: [lower-cased tokens]} (areas: "genomics", "organ-weight").  A
    # missing area key ⇒ no filtering for it; None/{} ⇒ no filtering anywhere.
    # Defaulted so test scaffolds that build a context need not pass it.  See
    # document_template.load_report_organs / table_builder_common.organ_allowed.
    organ_filters: dict | None = None

    # The sibling report-level allowlists, same shape conventions:
    #   sex_filters   — {area: [tokens]}, areas "apical"/"genomics"
    #   assay_filters — {area: [tokens]}, areas "clinical-chemistry"/"hematology"
    #   gene_filter / gene_set_filter — flat [tokens], genomics-only
    # All default to None ⇒ no filtering, so existing scaffolds are unaffected.
    # See document_template.load_report_{sex,assays,genes,gene_sets} and the
    # table_builder_common matchers.
    sex_filters: dict | None = None
    assay_filters: dict | None = None
    gene_filter: list | None = None
    gene_set_filter: list | None = None

    # --- accumulated state (None until the producing Layer runs) ---
    platform_tables: dict | None = None
    # The record of how the apical BMDs are computed
    # (tables.apical_bmds.apical_bmd_method): the Methods paragraph, the tables'
    # BMD column definitions and headers and the BMD summary's legend read it.
    apical_bmd_method: dict | None = None
    ntp_hash: str | None = None
    bmds_inputs: list | None = None
    sections_hash: str | None = None
    bmds_hash: str | None = None
    genomics_hash: str | None = None
    methods_hash: str | None = None
    fps_for_methods: dict | None = None
    sections: list | None = None
    unified_narratives: dict | None = None
    bmds_results: dict | None = None
    genomics_sections: dict | None = None
    methods_result: dict | None = None
    apical_bmd_summary: list | None = None
    apical_bmd_summary_bmds: list | None = None
    bmd_divergences: list | None = None
    # Fixed decimals every BMD in the report prints with (report_bmd_decimals).
    bmd_decimals: int | None = None
    # The study's resolved analysis method (pipeline.method_profile, ADR-0027);
    # None only in test scaffolds, which then get the session's (or newest) method.
    method: object | None = None
    # A reviewer's UREP decisions (bmd_reviews.json) and the screen's flags,
    # each with its decision or None: pending (pipeline.bmd_review).
    bmd_reviews: dict | None = None
    bmd_flags: list | None = None
    # The study's parameters, each recorded or stated (pipeline.study_parameters);
    # complete, or Process was refused.  dose_unit is its dose unit.
    study_parameters: "object | None" = None
    chart_images: list | None = None
    llm_gs_by_organ: dict | None = None
    llm_gene_by_organ: dict | None = None
    gene_set_narrative: dict | None = None
    gene_narrative: dict | None = None
    apical_bmd_narrative: dict | None = None
    # Content-prep degradation log. The LLM narrative builders are fail-soft
    # (a failed call yields an empty narrative rather than aborting the whole
    # process), but the content skip-guard (prepare_content_if_changed) must
    # NOT persist such a run: with an unchanged fingerprint the empty
    # narrative would be restored on every later process until the data
    # changed. Builders append a short reason here; a non-empty list means
    # "outputs are usable but incomplete — do not cache".
    content_errors: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# Pipeline layer functions
# ---------------------------------------------------------------------------
# Each function is one "Layer" of api_process_integrated, extracted from the
# old monolithic handler (ADR-0002).  They are module-level so each phase is
# independently testable; the orchestrator below sequences them, preserving
# the dependency ordering and the asyncio.gather parallelism.  Each takes the
# shared ProcessContext, reads its inputs and upstream outputs from it, and
# writes its own output back onto it.


async def _build_apical_bmd_narrative(ctx):
    """
    Layer 3.5c — Apical BMD Summary narratives.

    Two-part narrative for the "Apical Endpoint Benchmark Dose Summary"
    section:
      descriptive — programmatic summary of the BMD findings: most
                    sensitive endpoint, BMD range, per-sex.
      analytical  — LLM paragraph interpreting biological significance,
                    organ-system sensitivity, sex differences, and
                    dose-response coherence.
    Both are combined into apical_bmd_narrative["paragraphs"] which
    report_data.py prepends to the BMD summary table.
    """
    dtxsid = ctx.dtxsid
    apical_bmd_summary = ctx.apical_bmd_summary
    methods_result = ctx.methods_result
    compound_name = ctx.compound_name
    dose_unit = ctx.dose_unit

    apical_bmd_narrative: dict = {}
    if apical_bmd_summary:
        try:
            from narrative.methods_report import build_apical_bmd_summary_narrative
            _methods_ctx = (
                methods_result.get("context") if methods_result else None
            ) or {}
            _chem_name = _methods_ctx.get("chemical_name") or compound_name or "the test article"
            _dose_groups = _methods_ctx.get("dose_groups") or []
            _design = ctx.study_parameters.facts()
            _days = _design["duration_days"]

            # Descriptive paragraphs (deterministic, no LLM).
            desc_paras = build_apical_bmd_summary_narrative(
                apical_bmd_summary,
                compound_name=_chem_name,
                dose_unit=dose_unit,
                design=_design,
            )

            # LLM analytical paragraph (async, cached per summary hash).
            llm_paras: list[str] = []
            try:
                from narrative.apical_bmd_llm import generate_apical_bmd_narrative_async
                from narrative.test_article import abbreviation_of
                llm_result = await generate_apical_bmd_narrative_async(
                    dtxsid=dtxsid,
                    compound_name=_chem_name,
                    dose_unit=dose_unit,
                    apical_bmd_summary=apical_bmd_summary,
                    study_duration=f"{_days}-day" if _days else None,
                    dose_groups=_dose_groups,
                    design=_design,
                    abbreviation=_methods_ctx.get("abbreviation") or abbreviation_of(
                        read_session_json(dtxsid, "identity.json")),
                )
                llm_paras = llm_result.get("paragraphs", [])
                if "error" in llm_result:
                    # The generator is itself fail-soft and returns {"error"}
                    # instead of raising — treat that exactly like an exception.
                    ctx.content_errors.append(
                        f"apical_bmd_narrative: {llm_result['error']}"
                    )
            except Exception as _llm_e:
                logger.warning("Apical BMD LLM narrative failed: %s", _llm_e)
                ctx.content_errors.append(f"apical_bmd_narrative: {_llm_e}")

            apical_bmd_narrative = {
                "descriptive": desc_paras,
                "analytical": llm_paras,
                # Flat paragraphs list for the PDF renderer — descriptive
                # first, then LLM analytical paragraph(s) below.
                "paragraphs": desc_paras + llm_paras,
            }
        except Exception as _apical_narr_e:
            logger.warning("Apical BMD narrative build failed: %s", _apical_narr_e)
            ctx.content_errors.append(f"apical_bmd_narrative: {_apical_narr_e}")
    ctx.apical_bmd_narrative = apical_bmd_narrative


def _build_genomics_body_narratives(ctx):
    """
    Layer 3.5b — Deterministic body narratives.

    Per-organ findings paragraphs (plus the methodology + caveat
    intros).  Built by the shared assembler so the HTML in-app
    view and the PDF render identical prose above each organ's
    genomics table — no divergence between the two renderers.
    The LLM output from Layer 3.5a is merged in as `by_organ_llm`.
    """
    genomics_sections = ctx.genomics_sections
    methods_result = ctx.methods_result
    compound_name = ctx.compound_name
    llm_gs_by_organ = ctx.llm_gs_by_organ
    llm_gene_by_organ = ctx.llm_gene_by_organ

    gene_set_narrative = None
    gene_narrative = None
    if genomics_sections:
        try:
            from genomics.genomics_narratives import build_genomics_body_narratives
            _methods_ctx = (
                methods_result.get("context") if methods_result else None
            )
            _chem_name = (
                (_methods_ctx or {}).get("chemical_name")
                or compound_name
                or "the test article"
            )
            narratives = build_genomics_body_narratives(
                genomics_sections=genomics_sections,
                methods_context=_methods_ctx,
                chemical_name=_chem_name,
            )
            gene_set_narrative = narratives.get("gene_set_narrative")
            gene_narrative = narratives.get("gene_narrative")
            # Attach the LLM tier under each narrative dict so both
            # the HTML (read from by_organ_llm) and the PDF (export
            # payload passes it through to Typst) see the same data.
            if gene_set_narrative is not None:
                gene_set_narrative["by_organ_llm"] = llm_gs_by_organ
            if gene_narrative is not None:
                gene_narrative["by_organ_llm"] = llm_gene_by_organ
        except Exception as e:
            # Non-fatal — the PDF export path still auto-populates
            # on its own if the in-app response is missing this.
            logger.warning(
                "Genomics body narrative assembly failed: %s", e,
            )
    ctx.gene_set_narrative = gene_set_narrative
    ctx.gene_narrative = gene_narrative


async def _build_genomics_llm_narratives(ctx):
    """
    Layer 3.5a — LLM-generated per-{organ,sex} narratives.

    Runs the shared `generate_genomics_narrative_async` once per
    organ × sex, in parallel.  Each call does enrichment against
    the report's knowledge base (cached in `_cache_interpretation_*.json`) and
    then one LLM call for the biology interpretation.  Per-sex
    results are aggregated under each organ into the narrative
    dict's `by_organ_llm` field so both HTML and PDF render
    identical analysis under each organ's table.
    """
    dtxsid = ctx.dtxsid
    genomics_sections = ctx.genomics_sections
    compound_name = ctx.compound_name
    bmd_stat = ctx.bmd_stat
    dose_unit = ctx.dose_unit

    llm_gs_by_organ: dict[str, list[str]] = {}
    llm_gene_by_organ: dict[str, list[str]] = {}
    if genomics_sections:
        try:
            from narrative.genomics_llm import generate_genomics_narrative_async

            # Load identity from session for chemical name — used in
            # the LLM prompt's "{compound} exposure" phrasing.  Falls
            # back to the request's compound_name if identity is missing.
            _identity = read_session_json(dtxsid, "identity.json") or {}
            _llm_compound = _identity.get("name", compound_name)
            from narrative.test_article import abbreviation_of

            # Override file: user's Lock/Unlock edits persist here and
            # WIN over any freshly generated LLM output for the same
            # organ×kind pair.  Load once; pass into the merge below.
            _overrides = read_narrative_overrides(_session_dir(dtxsid))

            from pipeline.study_design import subject_phrase
            _subject = subject_phrase(ctx.study_parameters.facts())

            async def _one(key, gen_data):
                """LLM-generate narrative for a single organ×sex."""
                organ = gen_data.get("organ", "")
                sex = gen_data.get("sex", "")
                gs_by_stat = gen_data.get("gene_sets_by_stat") or {}
                gene_sets_for_llm = gs_by_stat.get(bmd_stat) or []
                try:
                    return key, await generate_genomics_narrative_async(
                        dtxsid=dtxsid,
                        compound=_llm_compound,
                        abbreviation=abbreviation_of(_identity),
                        organ=organ,
                        sex=sex,
                        gene_sets=gene_sets_for_llm,
                        top_genes=gen_data.get("top_genes") or [],
                        all_genes=gen_data.get("all_genes") or [],
                        total_responsive=gen_data.get("total_responsive_genes", 0),
                        dose_unit=dose_unit,
                        subject=_subject,
                        bmd_decimals=gen_data.get("bmd_decimals"),
                    )
                except Exception as e:
                    logger.warning(
                        "LLM narrative failed for %s: %s", key, e,
                    )
                    return key, {"error": str(e)}

            # Parallel fanout — N calls, wall-clock ≈ one LLM call.
            tasks = [_one(k, v) for k, v in genomics_sections.items()]
            llm_results = await asyncio.gather(*tasks)

            # Bundle the per-sex LLM results under each organ, then fold
            # them into per-organ paragraph lists (male-then-female, sex-
            # labelled) with user overrides winning — all in the shared
            # `aggregate_organ_llm_narratives` helper so the session-reload
            # and Regenerate paths stay in lockstep with this one.
            per_organ_bundles: dict[str, dict[str, dict[str, list[str]]]] = {}
            for key, llm_out in llm_results:
                if not llm_out or "error" in llm_out:
                    # Per-organ×sex failure (raised in _one, or returned as
                    # {"error"} by the generator): the organ renders with an
                    # empty narrative this run — flag so it is not cached.
                    ctx.content_errors.append(
                        f"genomics_narrative[{key}]: "
                        f"{(llm_out or {}).get('error', 'no output')}"
                    )
                    continue
                organ = (genomics_sections[key].get("organ") or "").lower()
                sex = (genomics_sections[key].get("sex") or "").lower()
                per_organ_bundles.setdefault(organ, {})[sex] = {
                    "gs": llm_out.get("gene_set_narrative") or [],
                    "gn": llm_out.get("gene_narrative") or [],
                }

            from genomics.genomics_narratives import aggregate_organ_llm_narratives
            llm_gs_by_organ, llm_gene_by_organ = aggregate_organ_llm_narratives(
                per_organ_bundles, overrides=_overrides,
            )
        except Exception as e:
            logger.warning(
                "LLM narrative pipeline failed: %s", e,
            )
            ctx.content_errors.append(f"genomics_narrative: {e}")
    ctx.llm_gs_by_organ = llm_gs_by_organ
    ctx.llm_gene_by_organ = llm_gene_by_organ


def _build_bmd_summary(ctx):
    """
    Layer 3 — BMD summary (depends on NTP + BMDS).

    Two summary tables: one from BMDExpress 3 results (apical) and
    one from pybmds results (BMDS).  Both need platform_tables +
    bmds_results, so they run after Layers 1 and 2 complete.
    """
    dtxsid = ctx.dtxsid
    platform_tables = ctx.platform_tables
    bmds_results = ctx.bmds_results

    from pipeline.bmd_review import with_reviews
    bmd_summary_hash = _hash_bmd_summary(ctx.ntp_hash, with_reviews(ctx.bmds_hash, ctx.bmd_reviews))
    bmd_summary_cached = _load_cache(dtxsid, "bmd_summary", bmd_summary_hash)

    if bmd_summary_cached:
        apical_bmd_summary = bmd_summary_cached["apical"]
        apical_bmd_summary_bmds = bmd_summary_cached["bmds"]
    else:
        # Built from the FULL superset platform_tables and cached filter-agnostic
        # (the bmd_summary hash is ntp+bmds only — no filters), so the cache
        # serves every version.
        apical_bmd_summary = _build_apical_bmd_summary(
            platform_tables, tbw_tested=_tbw_tested(ctx), bmd_method=ctx.apical_bmd_method)
        apical_bmd_summary_bmds = _build_bmds_bmd_summary(
            platform_tables, bmds_results,
        )
        _save_cache(dtxsid, "bmd_summary", bmd_summary_hash, {
            "apical": apical_bmd_summary,
            "bmds": apical_bmd_summary_bmds,
        })
    # Presentation: rebuild THIS version's summary from an apical-filtered copy
    # of the superset platform_tables.  Filtering platform_tables (raw endpoint
    # labels) rather than the flat summary rows (display-relabeled endpoints,
    # e.g. "Neutrophil Count" → "Neutrophils") is what keeps the row set
    # byte-identical to the pre-phase-2 build.  A no-filter version reuses the
    # cached superset directly.
    # Only the apical SEX + ASSAY filters narrow the summaries, matching the
    # pre-phase-2 behavior (the summary was built from the sex/assay-filtered
    # platform_tables).  The organ-weight ORGAN allowlist deliberately does NOT
    # touch the summaries — pre-phase-2 it filtered only the Organ Weight section
    # table + narrative, never the BMD summary rows.
    _sex_allow = (ctx.sex_filters or {}).get("apical")
    _tables_for_summary = platform_tables
    if _sex_allow or ctx.assay_filters:
        _tables_for_summary = apply_apical_filters(
            platform_tables, sex_allow=_sex_allow, assay_filters=ctx.assay_filters,
        )
        apical_bmd_summary_bmds = _build_bmds_bmd_summary(_tables_for_summary, bmds_results)

    # Task #34 — the RENDERED apical summary is the bm2 summary reconciled with the
    # ToxicR recompute: provenance stamped, bm2-blank endpoints filled from viable
    # ToxicR fits, and overlap divergences collected.  Built from the SAME
    # (filter-applied) tables so the row set matches the platform tables.
    divergences: list[dict] = []
    apical_bmd_summary = _build_apical_bmd_summary(
        _tables_for_summary, bmds_results=bmds_results, divergences=divergences,
        bmd_decimals=ctx.bmd_decimals, tbw_tested=_tbw_tested(ctx),
        bmd_method=ctx.apical_bmd_method,
    )
    if divergences:
        _report_bmd_divergences(ctx.dtxsid, divergences)
    ctx.apical_bmd_summary = apical_bmd_summary
    ctx.apical_bmd_summary_bmds = apical_bmd_summary_bmds
    ctx.bmd_divergences = divergences


def _chart_types_fingerprint(registry: dict) -> dict:
    """
    A JSON-stable fingerprint of a chart-type registry for the charts cache key.

    The registry holds ChartType objects (not JSON-serializable); we key on each
    type's NAME + data spec — the only parts that change the rendered output.
    Code types (umap/cluster) contribute just their name; a data-driven type
    contributes its spec, so editing a chart_types declaration re-renders.
    """
    return {name: getattr(ct, "spec", {}) for name, ct in sorted(registry.items())}


async def _build_charts(ctx):
    """
    Layer 2.5 — Charts + Enrichr (depends on genomics output).

    Server-side Plotly rendering of UMAP scatter and cluster scatter
    charts, plus Enrichr enrichment analysis for each gene-overlap
    cluster.  Cached as _cache_charts_{hash}.json so that PDF
    previews and exports never re-render charts or re-call Enrichr.

    The hash is the same as genomics (same inputs determine the
    gene sets that feed the charts).  Chart images are base64 PNGs.
    """
    dtxsid = ctx.dtxsid
    genomics_sections = ctx.genomics_sections
    genomics_hash = ctx.genomics_hash
    bmd_stat = ctx.bmd_stat
    dose_unit = ctx.dose_unit

    chart_images = []
    if genomics_sections:
        # Chart styling + data-driven chart types are authored in the SAME
        # document template that drives structure (chart_style / chart_types
        # blocks).  Load the raw blocks (for the cache key) and the built
        # registry (for rendering).  Absent config ⇒ {} / built-in types ⇒
        # today's render.
        from document_model.document_tree import ACTIVE_TEMPLATE
        from document_model.document_template import load_chart_style, load_chart_types
        chart_style_cfg = load_chart_style(ACTIVE_TEMPLATE)
        chart_types_reg = load_chart_types(ACTIVE_TEMPLATE)

        # Bump _CHARTS_CACHE_SCHEMA_VERSION (defined near the other
        # cache schema constants) when the chart-rendering algorithm
        # itself changes — e.g. when the jitter formula is fixed.
        # The chart cache normally tracks the genomics_hash so that
        # changes to which gene sets exist propagate; mixing in the
        # charts schema version on top of that lets us invalidate
        # *only* the chart SVGs/PNGs without forcing the (expensive)
        # genomics + LLM narrative pipeline to re-run.  The chart
        # style/type config is folded in too, so editing the template's
        # chart blocks re-renders the charts without touching genomics.
        # Phase 4: genomics_hash is now cutoff-AGNOSTIC (the GO cutoffs are
        # applied after the genomics cache read), but the charts render from the
        # cutoff-FILTERED gene sets — so the GO cutoffs must be folded into the
        # chart key directly, else changing a cutoff would serve stale charts.
        from knowledge_base.enrichr_client import enrichr_allowed
        charts_hash = hashlib.sha256(
            json.dumps({
                "genomics_hash": genomics_hash,
                "charts_schema": _CHARTS_CACHE_SCHEMA_VERSION,
                "chart_style": chart_style_cfg,
                "chart_types": _chart_types_fingerprint(chart_types_reg),
                "go_cutoffs": [ctx.go_pct, ctx.go_min_genes,
                               ctx.go_max_genes, ctx.go_min_bmd],
                # Cluster labels come from Enrichr or internal GO terms by the
                # egress gate — a switched gate must not serve the other's charts.
                "enrichr": enrichr_allowed(),
            }, sort_keys=True, default=str).encode()
        ).hexdigest()[:16]
        charts_cached = _load_cache(dtxsid, "charts", charts_hash)

        # Schema migration: caches written before SVGs were added to
        # the chart payload lack `umap_svg`/`cluster_svg`.  Shared
        # `cache_has_svg` probe + `render_chart_images_for_sections`
        # batch render live in genomics_viz so this code path and
        # the session-load migration stay in lockstep.
        from genomics.genomics_viz import (
            cache_has_svg, render_chart_images_for_sections,
        )

        if charts_cached and cache_has_svg(charts_cached):
            chart_images = charts_cached
        else:
            if charts_cached:
                logger.info(
                    "Chart cache for %s lacks SVG — re-rendering",
                    dtxsid,
                )
            # Run in the thread pool so we don't block the event
            # loop while Plotly+kaleido serialises figures.
            loop = asyncio.get_running_loop()
            chart_images = await loop.run_in_executor(
                None,
                lambda: render_chart_images_for_sections(
                    genomics_sections=genomics_sections,
                    bmd_stat=bmd_stat,
                    dose_unit=dose_unit,
                    chart_style_cfg=chart_style_cfg,
                    chart_types=chart_types_reg,
                ),
            )
            if chart_images:
                _save_cache(dtxsid, "charts", charts_hash, chart_images)
    ctx.chart_images = chart_images


async def _build_ntp_stats(ctx):
    """
    Layer 1 — NTP stats (depends only on integrated data + bmd_stat).

    This is the foundation: category lookup → filter GE experiments →
    build_table_data (Jonckheere + Williams/Dunnett/Shirley/Dunn) → partition
    by platform → annotate missing animals.  ~5s on miss.
    """
    dtxsid = ctx.dtxsid
    integrated = ctx.integrated
    bmd_stat = ctx.bmd_stat

    from genomics.bmdexpress_categories import report_bmd_decimals

    ctx.bmd_decimals = report_bmd_decimals(integrated)
    ntp_hash = _hash_ntp(integrated, bmd_stat, _method(ctx).signature())
    ntp_cached = _load_cache(dtxsid, "ntp", ntp_hash)

    if ntp_cached:
        platform_tables = _deserialize_platform_tables(ntp_cached)
    else:
        cat_lookup = _restore_category_lookup(integrated, bmd_stat)
        apical_integrated = _drop_internal_dose(_filter_gene_expression(integrated))
        # NOTE: legacy-vs-truth deduplication used to happen here via
        # _dedup_legacy_apical_experiments().  As of ADR-0001 step 4
        # that responsibility moved into the BMDProject schema —
        # load_integrated() returns already-deduped data and
        # save_integrated() rejects duplicates outright.  No fix-up
        # is needed in the processing path.

        loop = asyncio.get_running_loop()
        table_data = await loop.run_in_executor(
            None, functools.partial(build_table_data, bmd_decimals=ctx.bmd_decimals,
                                    stats_method=_method(ctx).stats_method(),
                                    criteria=_method(ctx).acceptance_criteria(),
                                    derived_endpoints=_method(ctx).get(
                                        "apical.derived_endpoints")),
            apical_integrated, cat_lookup,
        )

        source_files = integrated.get("_meta", {}).get("source_files", {})
        platform_tables = _partition_by_platform(
            apical_integrated, source_files, table_data,
        )

        # Annotate missing animals from xlsx study file rosters —
        # compare bm2 N counts against xlsx Core Animals roster to
        # detect animals that died before terminal sacrifice.
        xlsx_rosters = integrated.get("_meta", {}).get("xlsx_rosters", {})
        if xlsx_rosters:
            annotate_missing_animals(platform_tables, xlsx_rosters)
            # Backfill absent dose columns with "–" so every platform
            # table shows the full study dose design (NIEHS convention).
            backfill_missing_doses(platform_tables, xlsx_rosters)

        _save_cache(
            dtxsid, "ntp", ntp_hash,
            _serialize_platform_tables(platform_tables),
        )
    ctx.platform_tables = platform_tables
    ctx.ntp_hash = ntp_hash


# ---------------------------------------------------------------------------
# Layer 2 units — Sections + BMDS + Genomics + Methods (independent, parallel)
# ---------------------------------------------------------------------------
# These four units depend on Layer 1 output but NOT on each other, so the
# orchestrator launches them concurrently via asyncio.gather.  BMDS (~8min)
# is the bottleneck; sections (<1s), genomics (~10s), and methods (one LLM
# call) finish quickly alongside it.  Each takes its pre-loaded cache + hash
# so the orchestrator owns the cache-key computation.


async def _get_sections(ctx):
    """Build section cards with narratives + unified narratives, or return cached."""
    dtxsid = ctx.dtxsid
    integrated = ctx.integrated
    platform_tables = ctx.platform_tables
    compound_name = ctx.compound_name
    dose_unit = ctx.dose_unit
    sections_hash = ctx.sections_hash
    # Phase 2: the report-level apical + organ-weight filters are applied AFTER
    # the (filter-agnostic) cache read, in the presentation step at the end of
    # this function — NOT during the build.  These are the version's filters.
    ow_allow = (ctx.organ_filters or {}).get("organ-weight")
    ow_sex_allow = (ctx.sex_filters or {}).get("organ-weight")
    apical_sex_allow = (ctx.sex_filters or {}).get("apical")
    # Species, verb and duration for the table captions (the render path
    # recomposes them from the current design, so a cached caption is not stale).
    from pipeline.study_design import internal_assessment
    _design = ctx.study_parameters.facts()

    sections_cached = _load_cache(dtxsid, "sections", sections_hash)
    if sections_cached:
        # The cache holds the FULL superset; filter it for this version below.
        sections = sections_cached["sections"]
    else:
        # _build_section_cards is sync (reads sidecar files, generates
        # narratives from templates) — wrap in executor to avoid
        # blocking the event loop during parallel execution.  Built as the FULL
        # superset (no apical/organ filters) so the cache serves every version.
        loop = asyncio.get_running_loop()
        # imputed_cells is recorded on _meta by the BMDProject schema's
        # legacy/truth dedup — see _dedupe_legacy_apical_pre.
        imputed_cells = integrated.get("_meta", {}).get("imputed_cells")
        sections = await loop.run_in_executor(
            None,
            lambda: _build_section_cards(
                platform_tables, compound_name, dose_unit,
                dtxsid=dtxsid, imputed_cells=imputed_cells, design=_design,
                method=_method(ctx), bmd_method=ctx.apical_bmd_method,
                dispositions=dispositions(integrated.get("_meta", {}).get("study_structure")),
            ),
        )
        # Clinical obs tables bypass Java integration (categorical data).
        # Built separately and appended as an incidence section card (superset).
        clin_obs = _build_clinical_obs_section(integrated, compound_name, dose_unit,
                                               session_dir=_session_dir(dtxsid))
        if clin_obs and clin_obs.get("tables_json"):
            sections.append(clin_obs)

        # ── Tissue Concentration (Table 7): pharmacokinetic table ──────
        # Plasma concentrations of the Biosampling Animals (G2), or blood and
        # tissue concentrations by study day (G3) — NOT modeled by BMDExpress.  It has
        # no entries in platform_tables, so it must be built separately
        # from sidecar data (similar to Clinical Observations).  Built as the
        # full superset (no sex prune); pruned in the presentation step below.
        if dtxsid:
            from tables.table_builder_common import find_sidecar_paths as _find_sidecar
            from tables.tissue_concentration_table import build_tissue_concentration_table_from_sidecar
            from pipeline import pdf_data as _pdf_data

            session_dir = str(_session_dir(dtxsid))
            tc_sidecar_paths = _find_sidecar(session_dir, platform="Tissue Concentration")
            if tc_sidecar_paths:
                tc_result = build_tissue_concentration_table_from_sidecar(
                    sidecar_paths=tc_sidecar_paths,
                    compound_name=compound_name,
                    dose_unit=dose_unit,
                    design=_design,
                    method=_method(ctx),
                    # An inhaled study's theoretical inhaled dose, read from
                    # the table among its files (ADR-0041): the day-layout
                    # table normalizes by it as well as by the exposure.
                    inhaled_dose=_pdf_data.inhaled_dose_for(dtxsid, session_dir),
                )
                # The table held against the laboratory's own summary of the
                # same concentrations, where the study's files have it (the
                # PA48 PDF, ADR-0041): every cell compared, the result kept.
                from pipeline.pdf_compare import record_concentration_comparison
                record_concentration_comparison(session_dir, (tc_result or {}).get("table_data"))
                if tc_result and tc_result.get("table_data"):
                    # A paragraph LIST, matching every other card's narrative shape
                    # (generate_platform_narrative returns list[str]). A bare string
                    # here made downstream paragraph-counting read its characters as
                    # paragraphs — keep it a one-element list like its siblings.
                    # The builder states what the data hold (matrices and study
                    # days) when it can; the G2 plasma table is biosampling-only.
                    narrative = [tc_result.get("summary") or (
                        f"Plasma concentrations of {compound_name} were measured in "
                        f"animals dedicated for {internal_assessment(dose_unit)}.")]
                    sections.append({
                        "platform": "Tissue Concentration",
                        "title": "Tissue Concentration",
                        "tables_json": tc_result["table_data"],
                        "narrative": narrative,
                        "first_col_header": tc_result.get("first_col_header"),
                        "caption": tc_result.get("caption"),
                        "footnotes": tc_result.get("footnotes"),
                        "table_type": tc_result.get("table_type"),
                    })
                    logger.info(
                        "Tissue Concentration section built from sidecar (%d sexes)",
                        len(tc_result["table_data"]),
                    )

        # Persist the FULL superset section cards (filter-agnostic cache).
        _save_cache(dtxsid, "sections", sections_hash, {"sections": sections})

    # ══════════════════════════════════════════════════════════════════════
    # Presentation — apply THIS VERSION's apical + organ-weight filters to the
    # superset cards, and (re)generate the sex-dependent unified narratives.
    # Runs for BOTH a cache hit and a fresh build, so the cache stays a reusable
    # superset while the returned payload is the filtered report.
    # ══════════════════════════════════════════════════════════════════════
    sections = apply_section_filters(
        sections,
        sex_allow=apical_sex_allow,
        assay_filters=ctx.assay_filters,
        organ_allowlist=ow_allow,
        ow_sex_allow=ow_sex_allow,
        compound_name=compound_name,
        design=_design,
    )

    # The per-card `narrative` is generated (generic path) from the responsive
    # rows, so it is sex/assay-sensitive: the superset card carries the full
    # narrative, but this version's card must describe only its filtered
    # endpoints.  Regenerate it from THIS version's apical-filtered TableRows for
    # the generic-path platforms (Clinical Chemistry / Hematology / Hormones);
    # the sidecar builders (Body/Organ Weight) and incidence cards keep theirs.
    if apical_sex_allow or ctx.assay_filters:
        from narrative.unified_narrative import generate_platform_narrative
        _narr_tables = apply_apical_filters(
            platform_tables, sex_allow=apical_sex_allow, assay_filters=ctx.assay_filters,
        )
        _GENERIC_NARR_PLATFORMS = {"Clinical Chemistry", "Hematology", "Hormones"}
        for card in sections:
            plat = card.get("platform")
            if plat not in _GENERIC_NARR_PLATFORMS:
                continue
            sex_rows = _narr_tables.get(plat, {})
            responsive_rows = {
                sex: [r for r in rows if r.responsive]
                for sex, rows in sex_rows.items()
            }
            responsive_rows = {s: rs for s, rs in responsive_rows.items() if rs}
            card["narrative"] = generate_platform_narrative(
                plat, responsive_rows, compound_name, dose_unit, _design)

    # ── Unified cross-platform narratives ─────────────────────────
    # The NIEHS reference report groups narrative prose into two
    # unified sections that span multiple platforms, rather than
    # per-platform isolated narratives.  These are generated here
    # alongside the per-card narratives (which are kept for backward
    # compatibility with old approved sessions).
    from narrative.unified_narrative import (
        extract_mortality,
        generate_apical_narrative,
        generate_clinical_pathology_narrative,
    )
    from tables.body_weight_table import find_sidecar_paths

    # 1. Load mortality data from body weight sidecars
    session_dir = str(_session_dir(dtxsid))
    sidecar_paths = find_sidecar_paths(session_dir, platform="Body Weight")
    # The Removal Reasons workbook's dispositions, when the study has one, say
    # how and when each animal left (common.dispositions).
    sidecar_mortality = (extract_mortality(
        sidecar_paths, integrated.get("_meta", {}).get("study_structure"))
        if sidecar_paths else None)

    # 2. Load clinical obs incidence for the animal condition paragraph
    csv_paths = clinical_obs_paths(integrated, session_dir)
    clin_obs_incidence = None
    if csv_paths:
        clin_obs_incidence = build_clinical_obs_tables(csv_paths)

    # 3. Generate the two unified narratives.  These are sex-dependent
    # (a paragraph per surviving sex) and cheap/deterministic, so they are
    # (re)generated here per version rather than cached — from a platform_tables
    # narrowed by THIS version's apical sex + assay filters, so the prose matches
    # the filtered tables.  (Before phase 2 the pipeline filtered platform_tables
    # in place, so feeding the filtered copy here is byte-identical.)
    narr_tables = apply_apical_filters(
        platform_tables,
        sex_allow=apical_sex_allow,
        assay_filters=ctx.assay_filters,
    )
    apical_narrative = generate_apical_narrative(
        narr_tables, compound_name, dose_unit,
        sidecar_mortality=sidecar_mortality,
        clinical_obs_incidence=clin_obs_incidence,
        organ_allowlist=ow_allow,
        ow_sex_allowlist=ow_sex_allow,
        design=_design,
    )
    clin_path_narrative = generate_clinical_pathology_narrative(
        narr_tables, compound_name, dose_unit, design=_design,
    )

    unified_narratives = {}
    if apical_narrative:
        unified_narratives["apical"] = {
            "title": "Animal Condition, Body Weights, and Organ Weights",
            "paragraphs": apical_narrative,
        }
    if clin_path_narrative:
        unified_narratives["clinical_pathology"] = {
            "title": "Clinical Pathology",
            "paragraphs": clin_path_narrative,
        }

    # Internal Dose Assessment — screening-level plasma toxicokinetics (half-life,
    # dose proportionality) computed deterministically from the plasma-concentration
    # sidecars, with a reference-faithful narrative grounded in those numbers. Feeds
    # the dedicated Internal Dose Assessment Results node (narrative_key
    # internal_dose); the table renders from the tissue-conc apical section.
    if dtxsid:
        try:
            from tables.table_builder_common import find_sidecar_paths as _find_sc
            from tables.toxicokinetics import (
                compute_toxicokinetics,
                build_internal_dose_narrative,
            )
            _id_paths = _find_sc(str(_session_dir(dtxsid)), platform="Tissue Concentration")
            if _id_paths:
                _tk = compute_toxicokinetics(_id_paths, _method(ctx))
                _id_paras = build_internal_dose_narrative(_tk, compound_name, dose_unit, _design)
                if not _id_paras:
                    # No plasma time course to model (the G3 blood/tissue table by
                    # study day): say what was measured, from the table's card.
                    _id_paras = next((list(c.get("narrative") or []) for c in sections
                                      if c.get("platform") == "Tissue Concentration"
                                      and c.get("table_type") == "pharmacokinetic"), [])
                if _id_paras:
                    unified_narratives["internal_dose"] = {
                        "title": "Internal Dose Assessment",
                        "paragraphs": _id_paras,
                    }
        except Exception:
            logger.exception("Internal-dose narrative failed for %s (skipped)", dtxsid)

    # A Results section whose data domains were all absent states so from its
    # document node's gate (requires_platform / not_collected_text, rendered by
    # render_common.narrative_plan) — the wording is the document's, not Process's.

    ctx.sections = sections
    ctx.unified_narratives = unified_narratives

    # Persist the default-filtered unified narratives alongside the superset
    # section cards, so the session-reload export path (latex_export.load_session_data,
    # which has no live payload) can overlay them.  The `sections` list stays the
    # filter-agnostic superset; only the narrative key is (re)written.  Cheap:
    # rewrites one small JSON.  (Per-version narrative regeneration at export is a
    # follow-up; the default version the Overleaf bundle uses is correct.)
    _superset = _load_cache(dtxsid, "sections", sections_hash)
    if isinstance(_superset, dict) and "sections" in _superset:
        _superset["unified_narratives"] = unified_narratives
        _save_cache(dtxsid, "sections", sections_hash, _superset)


def _tbw_tested(ctx) -> bool:
    """Whether the study's method tests terminal body weight (its marks, BMD
    and BMD summary line: apical.terminal_body_weight_tested)."""
    return _method(ctx).get("apical.terminal_body_weight_tested") is not False


async def _get_bmds(ctx):
    """Fit apical BMDs with the study's engine, or return cached: NTP's BMDS 2.7
    package (pipeline.bmds27) for the BMDS-era method, else the ToxicR Java engine.

    Each endpoint is fit with the config its .bm2 was run with (parse_bmd_configs);
    config-less apical platforms are inferred per assay family and flagged. The
    ToxicR fit is BMDExpress-identical, so its overlap values validate against the
    .bm2 (hard-stop) and its fills complete the report.
    """
    from tables.apical_bmds import parse_bmd_configs

    dtxsid = ctx.dtxsid
    bmds_inputs = ctx.bmds_inputs
    bmds_hash = ctx.bmds_hash

    bmds_cached = _load_cache(dtxsid, "bmds", bmds_hash)
    if bmds_cached:
        ctx.bmds_results = bmds_cached
        return
    if not bmds_inputs:
        ctx.bmds_results = {}
        return

    loop = asyncio.get_running_loop()
    if _method(ctx).get("apical.bmd.engine") == "bmds_2_7_high_dose_drop":
        # NTP's BMDS 2.7 package under Wine (pipeline.bmds27): the method of the
        # BMDS-era reports.  Its full record — every model of every high-dose-drop
        # round — is kept beside the results, as NTP deposited theirs.
        from pipeline import bmds27
        from pipeline.bmds27.engine import run_endpoints

        results, record = await loop.run_in_executor(
            None, functools.partial(run_endpoints, executor=bmds27.executor()), bmds_inputs)
        path = _session_dir(dtxsid) / "bmds27_runs.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_bytes(orjson.dumps({"bmds_hash": bmds_hash, "endpoints": record},
                                     option=orjson.OPT_SERIALIZE_NUMPY))
        tmp.replace(path)
        _save_cache(dtxsid, "bmds", bmds_hash, results)
        ctx.bmds_results = results
        return

    # {(sex, platform_token): config} from the .bm2 analysisInfo — matched per endpoint.
    configs = parse_bmd_configs(ctx.integrated)

    results = await loop.run_in_executor(
        None, functools.partial(run_bmds_for_endpoints, method=_method(ctx)),
        bmds_inputs, configs,
    )
    _save_cache(dtxsid, "bmds", bmds_hash, results)
    ctx.bmds_results = results


def _apical_bmd_method(ctx, modeled: dict[str, list[str]]) -> dict:
    """tables.apical_bmds.apical_bmd_method for the platforms and sexes whose
    rows are modeled (``modeled``: {platform: [sexes]})."""
    from tables.apical_bmds import TOXICR_ENGINE, apical_bmd_method

    method = _method(ctx)
    engine_bmr = None
    if method.get("apical.bmd.engine") != TOXICR_ENGINE:
        from pipeline.bmds27.engine import default_bmr
        engine_bmr = default_bmr()
    return apical_bmd_method(ctx.integrated, method,
                             {p: sorted(sexes) for p, sexes in sorted(modeled.items())},
                             engine_bmr)


async def _bmds_then_sections(ctx):
    """BMDS, then the ToxicR fills onto the rows, then the reviewer's UREP
    decisions on them, then the section cards."""
    await _get_bmds(ctx)
    n = fill_rows_from_toxicr(ctx.platform_tables, ctx.bmds_results,
                              bmd_decimals=ctx.bmd_decimals, method=_method(ctx))
    if n:
        logger.info("Filled %d bm2-blank apical BMDs from ToxicR", n)
    _review_bmds(ctx)
    await _get_sections(ctx)


def _imputed_for_key(*, integrated_meta: dict, integrated: dict):
    """What the sections cache key holds of imputation: the per-assay map of
    the one-file-per-assay path, and, when the study team's analyses mark
    endpoints (pipeline.bmd_imputed), those too.  A study with neither keeps
    the key it had."""
    from pipeline.bmd_imputed import imputed_by_endpoint

    cells = integrated_meta.get("imputed_cells")
    marked = imputed_by_endpoint(integrated)
    if not marked:
        return cells
    return {"cells": cells,
            "endpoints": sorted([list(k), v] for k, v in marked.items())}


def _review_bmds(ctx) -> None:
    """Screen every apical BMD and apply the reviewer's decisions to the rows
    (pipeline.bmd_review), so the tables, narratives and BMD summary agree.
    The flags are written to bmd_flags.json: what the reviewer decides on, and
    what the publish gate reads."""
    from pipeline.bmd_imputed import apply as mark_imputed
    from pipeline.bmd_review import FLAGS_FILE, apply_reviews, pending

    # Which benchmark doses are the study team's and rest on filled-in values
    # (the tables mark them; the application's own fits are not among them).
    mark_imputed(ctx.platform_tables, ctx.integrated)
    ctx.bmd_flags = apply_reviews(ctx.platform_tables, ctx.bmd_reviews)
    waiting = {f["key"] for f in pending(ctx.bmd_flags)}
    (_session_dir(ctx.dtxsid) / FLAGS_FILE).write_text(
        json.dumps({"flags": ctx.bmd_flags}, indent=1), encoding="utf-8")
    if waiting:
        logger.warning("%d apical BMD(s) of %s far below the NOEL/LOEL await review: %s",
                       len(waiting), ctx.dtxsid, ", ".join(sorted(waiting)))


async def _get_genomics(ctx):
    """Extract gene expression + GO filtering, or return cached."""
    dtxsid = ctx.dtxsid
    genomics_hash = ctx.genomics_hash

    genomics_cached = _load_cache(dtxsid, "genomics", genomics_hash)
    if genomics_cached:
        ctx.genomics_sections = genomics_cached
    else:
        # Extract the FULL GO superset (cutoffs OFF) so the cache is cutoff-
        # agnostic; the version's GO cutoffs are applied after the read below.
        result = await _extract_genomics(
            dtxsid, ctx.integrated, ctx.bmd_stats,
            **_GO_CUTOFFS_OFF,
            gene_min_fold_change=_method(ctx).get("genomics.gene_min_fold_change"),
        )
        _save_cache(dtxsid, "genomics", genomics_hash, result)
        ctx.genomics_sections = result

    # GO-category cutoffs (phase 4): applied AFTER the cache read so the cached
    # superset serves every version — a cutoff change re-filters instantly with
    # no Java re-extraction.  Runs before the organ/sex/gene post-filter below.
    if ctx.genomics_sections:
        ctx.genomics_sections = apply_genomics_cutoffs(
            ctx.genomics_sections,
            go_pct=ctx.go_pct, go_min_genes=ctx.go_min_genes,
            go_max_genes=ctx.go_max_genes, go_min_bmd=ctx.go_min_bmd,
        )

    # Genomics post-filter — the single genomics choke point shared with the
    # Overleaf export (latex_export.load_session_data calls the SAME
    # filter_genomics_sections so both surfaces agree).  Applied AFTER the cache
    # save so the genomics cache stays filter-agnostic and editing any allowlist
    # re-filters instantly without re-running the costly extraction.  Drops
    # whole organ/sex sections and prunes the per-section gene / gene-set lists;
    # the result cascades to charts, narratives, and the gene tables, which all
    # read this dict.
    if ctx.genomics_sections:
        from document_model.filters import filter_genomics_sections
        ctx.genomics_sections = filter_genomics_sections(
            ctx.genomics_sections,
            organ=(ctx.organ_filters or {}).get("genomics"),
            sex=(ctx.sex_filters or {}).get("genomics"),
            genes=ctx.gene_filter,
            gene_sets=ctx.gene_set_filter,
        )


async def _get_methods(ctx):
    """
    Generate Materials and Methods via LLM, or return cached.

    Extracts study metadata from fingerprints, animal report, and
    .bm2 caches (dose groups, sample sizes, BMDExpress parameters),
    then calls the LLM to produce structured prose for each NIEHS
    M&M subsection.  The result is cached so subsequent calls
    (page reloads, PDF exports) return instantly.
    """
    dtxsid = ctx.dtxsid
    integrated = ctx.integrated
    fps_for_methods = ctx.fps_for_methods
    methods_hash = ctx.methods_hash

    methods_cached = _load_cache(dtxsid, "methods", methods_hash)
    if methods_cached:
        ctx.methods_result = methods_cached
        return

    from narrative.methods_report import (
        MethodsReport,
        build_methods_prompt,
        build_subsection_skeleton,
        build_sample_counts_table,
        extract_methods_context,
    )

    # Identity (chemical name, casrn, dtxsid), the .bm2 caches (BMDExpress
    # metadata) and the animal report. A missing file is "not available"; an
    # unreadable one raises UnreadableSessionFile rather than writing Methods
    # without the chemical or the animal counts.
    identity = read_session_json(dtxsid, "identity.json") or {"dtxsid": dtxsid}
    bm2_jsons = cached_bm2_jsons(_session_dir(dtxsid))
    animal_report_data = read_session_json(dtxsid, "animal_report.json")

    # No protocol defaults: every design fact is the study's parameter, recorded
    # or stated (pipeline.study_parameters; Process refused an incomplete set).

    # Extract structured context from all data sources.
    # Pass session_dir so biosampling dose groups can be scanned
    # from sidecar files, and integrated so the genomics assay
    # (e.g., TempO-Seq) can be identified from chip metadata.
    methods_ctx = extract_methods_context(
        identity=identity,
        fingerprints=fps_for_methods,
        animal_report=animal_report_data,
        parameters=ctx.study_parameters,
        bm2_jsons=bm2_jsons,
        session_dir=str(_session_dir(dtxsid)),
        integrated=integrated,
        method=_method(ctx),
        apical_bmd_method=ctx.apical_bmd_method,
        details=_stated_details(dtxsid),
        stated_fields=_stated_fields(dtxsid),
    )

    # Build and call the LLM
    system, prompt = build_methods_prompt(methods_ctx)
    try:
        subsection_texts = await _llm_generate_json_async(
            "methods-generator", prompt, system,
        )
    except Exception as e:
        logger.warning("Methods LLM generation failed: %s", e)
        ctx.methods_result = None
        return

    # Assemble into structured sections: the data-built subsections (Study
    # Design, Dose Selection, Chemistry) plus the LLM-written rest.
    from narrative.methods_design import assemble_methods_sections
    sections = assemble_methods_sections(
        methods_ctx, build_subsection_skeleton(methods_ctx), subsection_texts,
    )

    table1 = build_sample_counts_table(methods_ctx)
    report = MethodsReport(sections=sections, context=methods_ctx)
    report_dict = report.to_dict()

    if table1:
        report_dict["table1"] = table1

    report_dict["section_key"] = "methods"
    report_dict["model_used"] = "claude-sonnet-4-6"
    # The prompt, as sent, kept with the text it produced.
    report_dict["prompt"] = {"system": system, "user": prompt}

    _save_cache(dtxsid, "methods", methods_hash, report_dict)
    ctx.methods_result = report_dict


async def run_data(ctx) -> None:
    """Concern [1] — processing (ADR-0021), Layers 1 → 3.

    Input → processed data: NTP stats, BMDS modeling, genomics extraction,
    charts, and the BMD summary. A pure function of the imported data (no
    declarations) — reproducible and hash-keyed; the golden-oracle domain.
    Mutates ``ctx`` in place (platform_tables, per-unit hashes, bmds/genomics
    results, charts, apical BMD summaries).

    Behavior- and perf-preserving carve-out of the block that used to run inline
    in ``run_process`` from ``_build_ntp_stats`` through ``_build_bmd_summary``.
    In Layer 2, ``_get_sections`` runs after BMDS (its tables and narratives
    carry the ToxicR-filled BMDs); ``_get_methods`` and genomics stay
    co-scheduled with it. Relocating the content producers into content
    preparation is deferred (Phase D/E). See ADR-0021.
    """
    dtxsid = ctx.dtxsid
    integrated = ctx.integrated
    compound_name = ctx.compound_name
    dose_unit = ctx.dose_unit
    bmd_stats = ctx.bmd_stats

    # ══════════════════════════════════════════════════════════════
    # Layer 1 — NTP stats (depends only on integrated data + bmd_stat)
    # ══════════════════════════════════════════════════════════════
    await _build_ntp_stats(ctx)

    # Phase 2: the apical SEX + ASSAY allowlists are NO LONGER applied here.
    # platform_tables stays the FULL superset so every compute stage
    # (sections, BMDS, summary, narratives) and its cache is filter-agnostic
    # and reusable across report versions.  The report-level apical +
    # organ-weight filters are applied ONCE at the end, in the presentation
    # step, to build the returned (default-filtered) payload — the same
    # "compute full, filter at read" model genomics already uses.

    # ══════════════════════════════════════════════════════════════
    # Layer 2 — Sections + BMDS + Genomics (independent, parallel)
    # ══════════════════════════════════════════════════════════════
    # These three units depend on Layer 1 output but NOT on each other,
    # so they can run concurrently.  BMDS (~8min) is the bottleneck;
    # sections (<1s) and genomics (~10s) finish quickly alongside it.
    # The preamble below computes each unit's cache key onto ctx; each
    # unit loads its own cache from that key.

    # Collect _bmds_input dicts from ALL TableRows — the full superset, so
    # BMDS models every endpoint once and the result cache serves every
    # version regardless of its apical filters (dropped endpoints are pruned
    # from the summary at presentation time, not skipped in modeling).
    # Attach the platform (the platform_tables key) onto each _bmds_input so the
    # ToxicR path can resolve the per-endpoint fit config (recorded vs inferred BMR).
    ctx.bmds_inputs = []
    modeled: dict[str, list[str]] = {}
    for platform, sex_rows in ctx.platform_tables.items():
        for sex, rows in sex_rows.items():
            for row in rows:
                bi = getattr(row, "_bmds_input", None)
                if bi:
                    bi = {**bi, "platform": platform}
                    ctx.bmds_inputs.append(bi)
                    if sex not in modeled.setdefault(platform, []):
                        modeled[platform].append(sex)
    # What is modeled, and with which settings: one record for everything the
    # report says about it.
    ctx.apical_bmd_method = _apical_bmd_method(ctx, modeled)

    # Compute per-unit hashes.  The sections stage reads sidecar JSONs
    # and the clinical-obs CSVs straight off disk and uses
    # _meta.imputed_cells — none of which flow through ntp_hash — so fold
    # a fingerprint of those inputs into the sections key, otherwise
    # editing a sidecar would silently serve a stale report.
    _meta = integrated.get("_meta", {})
    sections_sidecar_hash = _hash_sidecars(
        str(_session_dir(dtxsid)),
        extra_paths=clinical_obs_paths(integrated, _session_dir(dtxsid)),
    )
    # Phase 2: filter-agnostic sections cache — no allowlists in the key.
    ctx.bmds_hash = (_hash_bmds(ctx.bmds_inputs, _method(ctx).signature())
                     if ctx.bmds_inputs else "empty")
    from pipeline.bmd_review import REVIEWS_FILE, with_reviews
    ctx.bmd_reviews = read_session_json(dtxsid, REVIEWS_FILE) or {}
    ctx.sections_hash = _hash_sections(
        ctx.ntp_hash, compound_name, dose_unit,
        sidecar_hash=sections_sidecar_hash,
        imputed_cells=_imputed_for_key(integrated_meta=_meta, integrated=ctx.integrated),
        # The reviewer's UREP decisions change the rows the sections are built
        # from (pipeline.bmd_review), as the ToxicR fills do.
        bmds_hash=with_reviews(ctx.bmds_hash, ctx.bmd_reviews),
        dispositions=dispositions(_meta.get("study_structure")),
    )

    ge_source = _meta.get("source_files", {}).get("gene_expression")
    ge_filename = ge_source.get("filename", "") if ge_source else ""
    # Cutoff-agnostic key (phase 4): the GO cutoffs are applied after the
    # cache read (apply_genomics_cutoffs), so they no longer key the cache.
    # Phase D: fold in the genomics sidecar's content (the actual extraction
    # source now), so a re-extracted sidecar invalidates the cache — the old
    # filename-only key was content-blind.
    from pipeline.processing_helpers import GENOMICS_SIDECAR_NAME
    _sidecar = _session_dir(dtxsid) / GENOMICS_SIDECAR_NAME
    _sidecar_sig = content_digest(_sidecar) if _sidecar.exists() else ""
    # The method's gene fold-change floor shapes the cached top genes.
    ctx.genomics_hash = _hash_genomics(
        bmd_stats, ge_filename,
        f"{_sidecar_sig}|fc={_method(ctx).get('genomics.gene_min_fold_change')}")

    # --- Materials and Methods (LLM-generated, cached) ---
    # Uses fingerprints + .bm2 metadata + animal report to extract
    # study context, then calls the LLM to produce structured prose
    # for each M&M subsection.  Runs in parallel with the other
    # Layer 2 tasks since it has no dependency on NTP stats output.

    # Collect fingerprints as plain dicts for the methods context extractor
    _fps_for_methods = {}
    # ensure_fingerprints, not the raw in-memory dict: after a server restart the
    # in-memory pool is empty until something reloads it, and an empty set here
    # silently yields protocol-default methods (no sexes, no dose groups).
    from pipeline.pool_fingerprints import ensure_fingerprints
    session_fps = ensure_fingerprints(dtxsid)
    for fid, fp in session_fps.items():
        if hasattr(fp, "__dataclass_fields__"):
            _fps_for_methods[fid] = {
                k: getattr(fp, k) for k in fp.__dataclass_fields__
            }
        else:
            _fps_for_methods[fid] = fp
    ctx.fps_for_methods = _fps_for_methods
    ctx.methods_hash = _hash_methods(
        dtxsid, _fps_for_methods,
        {**ctx.study_parameters.to_dict(), "method": _method(ctx).signature()})

    # Launch all four concurrently — cached units return instantly,
    # uncached units run in parallel (BMDS in thread pool, genomics
    # in thread pool via _extract_genomics, sections in thread pool,
    # methods via async LLM call).  Each writes its output onto ctx;
    # they touch disjoint fields so the shared object is safe under
    # asyncio's single-threaded cooperative scheduling.
    #
    # NOTE (ADR-0021): _get_sections and _get_methods are concern-[2] content
    # producers, but they stay in this data-concern gather ON PURPOSE — they
    # overlap the ~8min BMDS bottleneck at zero marginal cost. Splitting them
    # out cleanly is Phase D/E, not this behavior-preserving carve-out.
    #
    # Sections wait for BMDS: the ToxicR fills are written onto the TableRows
    # (fill_rows_from_toxicr) before the section tables and narratives are
    # built, so Tables 2–7, the narratives and the BMD summary agree.  BMDS is
    # the ToxicR Java fit now (seconds, not the former ~8 min pybmds run), and
    # genomics + methods still overlap it.
    await asyncio.gather(
        _bmds_then_sections(ctx),
        _get_genomics(ctx),
        _get_methods(ctx),
    )

    # ══════════════════════════════════════════════════════════════
    # Layer 2.5 — Charts + Enrichr (depends on genomics output)
    # ══════════════════════════════════════════════════════════════
    await _build_charts(ctx)

    # ══════════════════════════════════════════════════════════════
    # Layer 3 — BMD summary (depends on NTP + BMDS)
    # ══════════════════════════════════════════════════════════════
    _build_bmd_summary(ctx)


def _prepare_references(ctx) -> None:
    """Content-kind adapter (ADR-0021 F): drive _persist_references off ctx so the
    references kind has the uniform ``(ctx) -> None`` prep-method signature the
    registry expects. The genomics narrative pass persisted a per-stratum
    reference pool + [Pn]-citing prose into each interpretation cache; this
    assembles the report-wide, globally-numbered references.json. A SIDE EFFECT
    (not in result_payload) — the 12-key contract + golden oracle are unaffected;
    the References section is surfaced from this at render time."""
    _persist_references(ctx.dtxsid, ctx.genomics_sections)


# ── Content-kind registry (ADR-0021 F) ───────────────────────────────────────
# Register the built-in content kinds with their prep methods and dependency
# edges, so prepare_content drives an OPEN registry (content_registry) instead of
# a hardcoded call sequence. Registration ORDER == today's execution order, and
# the `after` edges encode the real data flow, so the stable topological plan
# reproduces the exact 3.5a→3.5b→3.5c→3.5d sequence → byte-identical payload.
# A new content kind (a future figure/chart kind, an extra narrative) registers
# here (or from an extension) without editing prepare_content.
#
#   genomics-llm  →  genomics-body   (body merges the LLM narratives 3.5a wrote)
#                 →  references       (references reads the pool 3.5a persisted)
#   apical-bmd    (independent)
register_content_kind("genomics-llm", _build_genomics_llm_narratives)
register_content_kind(
    "genomics-body", _build_genomics_body_narratives, after=("genomics-llm",)
)
register_content_kind("apical-bmd", _build_apical_bmd_narrative)
register_content_kind(
    "references", _prepare_references, after=("genomics-llm",)
)


async def prepare_content(ctx) -> None:
    """Concern [2] — content preparation (ADR-0021), Layers 3.5a–d.

    Reduces the processed data on ``ctx`` (genomics extraction, BMD summary,
    apical tables) into document CONTENT: the genomics prose narratives, the
    apical BMD narrative, and the report-wide reference list. Runs strictly
    AFTER every data layer ([1]) has populated ``ctx``; mutates ``ctx`` in
    place (``genomics_sections`` narratives, ``gene_set_narrative``,
    ``gene_narrative``, ``apical_bmd_narrative``) and persists ``references.json``
    as a side effect.

    ADR-0021 F: the content kinds are an OPEN registry (content_registry), not a
    hardcoded sequence — this drives the registry's stable dependency-ordered
    plan. The built-ins (registered above) reproduce the exact prior order, so
    the payload stays byte-identical; a new content kind registers without
    editing this function.
    """
    await run_content_plan(ctx)


# ── Content skip-guard (ADR-0021 Phase C) ────────────────────────────────────
# prepare_content is the seam-level twin of build_session_db_if_changed: when the
# concern-[1] outputs AND the content declarations AND the user-authored override
# files are all unchanged, re-running it reproduces byte-identical output, so we
# skip the reassembly and restore the cached payload fields instead. The guard is
# FAIL-SAFE by construction — the fingerprint folds in EVERY input that can change
# a content output, so a stale fingerprint can only ever force a re-run, never
# serve stale prose.
_CONTENT_FP_NAME = ".prepare_content.fingerprint"
_CONTENT_CACHE_NAME = ".prepare_content.outputs.json"

# The ctx fields prepare_content writes — the complete output surface it must
# restore on a skip. Three are payload-bearing (gene_set_narrative,
# gene_narrative, apical_bmd_narrative); the two llm_* fields feed the
# session-reload/regenerate paths. references.json is a prior-run side effect
# already on disk and is left untouched on a skip.
_CONTENT_OUTPUT_FIELDS = (
    "llm_gs_by_organ",
    "llm_gene_by_organ",
    "gene_set_narrative",
    "gene_narrative",
    "apical_bmd_narrative",
)


def _content_fingerprint(ctx) -> str:
    """Content signature: every input that can change a prepare_content output.

    Folds in (a) the concern-[1] output hashes already on ctx — ntp/bmds/genomics/
    methods — which capture the processed data the reductions consume; (b) the
    content DECLARATIONS that transform data into prose (compound_name, dose_unit,
    bmd_stat, and the GO cutoffs — the cutoffs matter because genomics_sections is
    filtered AFTER the genomics cache read, so a cutoff change alters the narrative
    inputs without touching genomics_hash); and (c) the (size, mtime) of the two
    user-authored files that WIN OVER generated prose — identity.json and
    genomics_narrative_overrides.json — so an override edit re-runs content."""
    session = _session_dir(ctx.dtxsid)
    user_files: list[list] = []
    # knowledge_base.json: the knowledge base the genomics prose is grounded in
    # (pipeline.kb_currency rewrites it when that changes).
    for name in ("identity.json", "genomics_narrative_overrides.json", "knowledge_base.json"):
        p = session / name
        try:
            # by content: a record saved again with the same words is the same
            user_files.append([name, p.stat().st_size, content_digest(p)])
        except OSError:
            user_files.append([name, None, None])
    payload = {
        "data_hashes": {
            "ntp": ctx.ntp_hash,
            "bmds": ctx.bmds_hash,
            "genomics": ctx.genomics_hash,
            "methods": ctx.methods_hash,
        },
        "declarations": {
            "compound_name": ctx.compound_name,
            "dose_unit": ctx.dose_unit,
            "bmd_stat": ctx.bmd_stat,
            "go_pct": ctx.go_pct,
            "go_min_genes": ctx.go_min_genes,
            "go_max_genes": ctx.go_max_genes,
            "go_min_bmd": ctx.go_min_bmd,
        },
        "user_files": user_files,
    }
    blob = orjson.dumps(payload, option=orjson.OPT_SORT_KEYS)
    return hashlib.sha256(blob).hexdigest()[:16]


async def prepare_content_if_changed(ctx) -> bool:
    """Run prepare_content, or skip + restore its outputs when nothing changed.

    Returns True if content was (re)prepared, False if the skip-guard restored a
    cached result. Mirrors build_session_db_if_changed: skip only when the
    fingerprint matches AND the cached outputs are present and loadable; any doubt
    re-runs. Fail-safe — the cache is written only after a real run, and a corrupt
    or partial cache falls through to a full re-run.
    """
    session = _session_dir(ctx.dtxsid)
    fp_path = session / _CONTENT_FP_NAME
    cache_path = session / _CONTENT_CACHE_NAME
    fingerprint = _content_fingerprint(ctx)

    if fp_path.exists() and cache_path.exists():
        try:
            if fp_path.read_text().strip() == fingerprint:
                cached = orjson.loads(cache_path.read_bytes())
                # Restore every output field. A missing key ⇒ cache is stale/
                # partial ⇒ fall through to a full re-run rather than restore junk.
                if all(k in cached for k in _CONTENT_OUTPUT_FIELDS):
                    for k in _CONTENT_OUTPUT_FIELDS:
                        setattr(ctx, k, cached[k])
                    logger.info(
                        "Content for %s unchanged — skipped preparation", ctx.dtxsid
                    )
                    from common import provenance
                    provenance.record("content_skipped", dtxsid=ctx.dtxsid)
                    return False
        except Exception:
            logger.warning(
                "Content cache unreadable for %s, re-preparing", ctx.dtxsid
            )

    ctx.content_errors = []
    from common import provenance
    _content_t0 = time.monotonic()
    await prepare_content(ctx)
    provenance.record(
        "content_regenerated", dtxsid=ctx.dtxsid,
        ms=round((time.monotonic() - _content_t0) * 1000, 1),
    )

    # A degraded run (some fail-soft builder dropped its output — see
    # ProcessContext.content_errors) is served to the user this once but NOT
    # cached: caching it would pin the missing narrative to this fingerprint
    # and every later process would "skip" straight back to the hole. Leaving
    # the stale cache/fingerprint in place is fine — its fingerprint no longer
    # matches (or it never existed), so the next run re-prepares.
    if ctx.content_errors:
        logger.warning(
            "Content for %s prepared with %d degraded output(s); not caching: %s",
            ctx.dtxsid, len(ctx.content_errors), "; ".join(ctx.content_errors),
        )
        return True

    # Persist the outputs + fingerprint AFTER a successful run. Fail-soft: a cache
    # write error just means the next run won't skip (never a correctness issue).
    try:
        outputs = {k: getattr(ctx, k) for k in _CONTENT_OUTPUT_FIELDS}
        cache_path.write_bytes(orjson.dumps(outputs, option=orjson.OPT_NON_STR_KEYS))
        fp_path.write_text(fingerprint)
    except Exception:
        logger.warning("Failed to persist content cache for %s", ctx.dtxsid)
    return True


def _resolve_compound_name(dtxsid: str) -> str:
    """The session's chemical name from identity.json, else "Test Compound".

    The single fallback when a caller omits `compound_name`. Mirrors the identity
    read already used for the LLM prompt (and rendering/preview_surface._identity):
    identity.json is authored at integration, so a processable session has it.
    An absent identity (or one without a name) falls back to the scaffold
    default; an unreadable one raises UnreadableSessionFile."""
    name = ((read_session_json(dtxsid, "identity.json") or {}).get("name") or "").strip()
    return name or "Test Compound"


def _stated_fields(dtxsid: str) -> dict:
    """The facts a person stated, as they stand when Process runs."""
    from pipeline.study_parameters import stated_fields
    return stated_fields(dtxsid)


def _stated_details(dtxsid: str) -> dict:
    """What no data file records, stated in the study facts workbook: the
    details the Materials and Methods print as written."""
    from pipeline.study_details import stated
    return stated(dtxsid)


def _method(ctx):
    """The context's resolved method; a scaffold context without one gets the
    session's (its pin, else the newest profile)."""
    if ctx.method is None:
        from pipeline.method_profile import session_method
        ctx.method = session_method(ctx.dtxsid)
    return ctx.method


def _resolve_request_method(dtxsid: str, body: dict):
    """The study's method with what the Process request states explicitly on
    top (source "request"): `bmd_stats` / `bmd_stat` → the GO ranking; any
    `go_*` cutoff → the GO display cutoffs (unnamed ones keep the profile's)."""
    from pipeline.method_profile import ensure_pin, session_method

    ensure_pin(dtxsid)        # a study tracking the newest profile moves to it first
    method = session_method(dtxsid)
    genomics: dict = {}
    stats = body.get("bmd_stats")
    if isinstance(stats, list) and stats:
        genomics["go_ranking"] = list(stats)
    elif body.get("bmd_stat"):
        genomics["go_ranking"] = [body["bmd_stat"]]
    given = {k[3:]: body[k] for k in ("go_pct", "go_min_genes", "go_max_genes", "go_min_bmd")
             if body.get(k) is not None}
    if given:
        genomics["go_display"] = {**method.get("genomics.go_display"), **given}
    return session_method(dtxsid, {"genomics": genomics}) if genomics else method


def _session_view_filters(dtxsid: str):
    """The process-time allowlists from the session's default view or, failing
    that, the study overlay (view_config.effective_view); None when neither
    declares `filters` (⇒ the template's apply).

    Returns (organ_filters, sex_filters, assay_filters, gene_filter,
    gene_set_filter) in the legacy shapes ProcessContext carries."""
    from document_model.view_config import DEFAULT_VIEW, effective_view
    from document_model.document_template import resolve_report_allowlist

    try:
        view = effective_view(dtxsid, DEFAULT_VIEW) or {}
    except Exception:
        return None
    if "filters" not in view:
        return None
    filters = view.get("filters") or {}

    def _by_area(dim: str) -> dict:
        return {
            area: tokens for area in (filters.get(dim) or {})
            if (tokens := resolve_report_allowlist(filters, dim, area))
        }

    assays = {}
    for area, sexmap in (filters.get("assays") or {}).items():
        assays[area] = sexmap["*"] if set(sexmap) == {"*"} else {
            s: t for s, t in sexmap.items() if s != "*"}
    return (
        _by_area("organs"),
        _by_area("sex"),
        assays,
        resolve_report_allowlist(filters, "genes") or [],
        resolve_report_allowlist(filters, "gene_sets") or [],
    )


def _build_process_context(dtxsid: str, params: dict, store) -> "ProcessContext":
    """Parse request params + template filters, load the integrated project, and
    build the ProcessContext threaded through every layer.

    Extracted from run_process (ADR-0021 E) so both the data+content pass
    (run_process) and the standalone document pass (run_document) build the ctx
    identically — a single source of the parse/filters/load preamble. Raises
    StepError(400) when the session is not integrated. Also migrates any leftover
    monolithic _processed_cache_* files (a cheap idempotent cleanup)."""
    body = params or {}
    # Compound name resolution order: caller-supplied → session identity.json →
    # "Test Compound" default. Resolving from identity when the caller omits it is
    # what keeps a bare re-process (e.g. run_process(dtxsid, {})) from baking a wrong
    # name — the dtxsid or "Test Compound" — into the sections cache's captions and
    # narratives. identity.json is authored at integration and always on disk for a
    # processable session, so the default is now only a last resort.
    compound_name = body.get("compound_name") or _resolve_compound_name(dtxsid)

    # The study's analysis method (ADR-0027): its pinned profile, its study
    # overlay, then what THIS request states explicitly.  The GO ranking
    # statistics (each its own GO table, the first the primary) and the GO
    # display cutoffs come from it; a request that names them overrides.
    method = _resolve_request_method(dtxsid, body)
    for deviation in method.deviations:
        logger.warning("Method for %s: %s", dtxsid, deviation)
    # The document definition likewise (ADR-0029 §12): a session tracking the
    # current definition records it (a change, in its history); a fixed one
    # renders from its snapshot and is told when the files moved on.
    from document_model.definition_pin import drift, ensure_pin as ensure_definition_pin
    ensure_definition_pin(dtxsid)
    if (moved := drift(dtxsid)):
        logger.warning("Document definition: %s", moved)
    # The knowledge base the definition (else the default) names: a change
    # discards the genomics interpretation written from the previous one and
    # stales its sections (pipeline.kb_currency).
    from pipeline.kb_currency import reconcile as reconcile_knowledge_base
    reconcile_knowledge_base(dtxsid)
    bmd_stats = list(method.get("genomics.go_ranking"))
    bmd_stat = bmd_stats[0]  # primary stat for category lookup
    _go = method.get("genomics.go_display")
    go_pct, go_min_genes = _go["pct"], _go["min_genes"]
    go_max_genes, go_min_bmd = _go["max_genes"], _go["min_bmd"]

    # Per-area organ allowlist from the active template's `organs:` block
    # ({area: [tokens]}; {} ⇒ no filtering).  Loaded from the template like the
    # chart config.  See document_template.load_report_organs.
    from document_model.document_tree import ACTIVE_TEMPLATE
    from document_model.document_template import (
        load_report_organs,
        load_report_sex,
        load_report_assays,
        load_report_genes,
        load_report_gene_sets,
    )
    organ_filters = load_report_organs(ACTIVE_TEMPLATE)
    sex_filters = load_report_sex(ACTIVE_TEMPLATE)
    assay_filters = load_report_assays(ACTIVE_TEMPLATE)
    gene_filter = load_report_genes(ACTIVE_TEMPLATE)
    gene_set_filter = load_report_gene_sets(ACTIVE_TEMPLATE)
    # A session's default view or its study overlay (templates/studies/<dtxsid>/
    # view.yaml, ADR-0027 §1) that declares `filters` overrides the template's —
    # the same resolution the render path (view_config.resolve_view_filters)
    # applies, so a row the view keeps is never dropped here first.
    _view = _session_view_filters(dtxsid)
    if _view is not None:
        organ_filters, sex_filters, assay_filters, gene_filter, gene_set_filter = _view

    # --- Load integrated data (through the injected store) ---
    integrated = store.get_integrated(dtxsid)
    if not integrated:
        raise StepError(
            "No integrated data found -- run integration first", status_code=400
        )

    # The study's parameters (species … dose unit), each recorded by the data or
    # stated in study_design.json — no fallback: missing or conflicting ones
    # refuse Process, named (pipeline.study_parameters).  A ppm study reads ppm
    # everywhere, including render-only paths that see only caches.
    from pipeline import study_parameters
    params = study_parameters.load(dtxsid, store, integrated)
    if not params.complete:
        raise StepError(str(study_parameters.StudyParametersIncomplete(dtxsid, params)), 422)
    dose_unit = params.values["dose_unit"]
    asked = (body.get("dose_unit") or "").strip()
    if asked and asked.lower() != dose_unit.lower():
        raise StepError(
            f"{dtxsid}: the request names the dose unit {asked!r}, but the study's is "
            f"{dose_unit!r} ({params.sources['dose_unit']}); state the unit in "
            "study_design.json, not in the request", 422)
    logger.info("Study parameters for %s: %s", dtxsid,
                {p: f"{v} ({params.sources.get(p)})" for p, v in params.values.items()
                 if v is not None})

    # Bundle the parsed request inputs into the context object threaded
    # through every Layer.  Accumulated state (platform_tables, hashes,
    # cached blobs, each Layer's output) is filled in as the pipeline runs.
    ctx = ProcessContext(
        dtxsid=dtxsid,
        integrated=integrated,
        compound_name=compound_name,
        dose_unit=dose_unit,
        study_parameters=params,
        bmd_stats=bmd_stats,
        bmd_stat=bmd_stat,
        go_pct=go_pct,
        go_min_genes=go_min_genes,
        go_max_genes=go_max_genes,
        go_min_bmd=go_min_bmd,
        organ_filters=organ_filters,
        sex_filters=sex_filters,
        assay_filters=assay_filters,
        gene_filter=gene_filter,
        gene_set_filter=gene_set_filter,
        method=method,
    )

    # --- Migrate old monolithic cache files ---
    # The old _processed_cache_{hash}.json format is replaced by per-section
    # caches.  Delete any leftover monolithic files so they don't accumulate.
    for old_cache in _session_dir(dtxsid).glob("_processed_cache_*.json"):
        old_cache.unlink(missing_ok=True)
        logger.info("Migrated old monolithic cache: %s", old_cache.name)

    return ctx


def _assemble_payload(ctx) -> dict:
    """Assemble the 12-key result_payload from a fully-populated ctx.

    Extracted from run_process (ADR-0021 E) — the SINGLE definition of the
    payload contract (golden byte-oracle domain). run_process returns this whole
    dict; run_document returns its content subset. Structure is identical to the
    old monolithic response so the frontend needs no change."""
    stat_labels = {
        s: _BMD_STAT_LABELS.get(s, s.replace("_", " ").title())
        for s in ctx.bmd_stats
    }
    return {
        "sections": ctx.sections,
        "unified_narratives": ctx.unified_narratives,
        "genomics_sections": ctx.genomics_sections,
        # Per-organ body narratives for Gene Set / Gene BMD — HTML
        # renders `by_organ[organ]` above each organ's table; PDF
        # export consumes the same dict via marshal_export_data.
        "gene_set_narrative": ctx.gene_set_narrative,
        "gene_narrative": ctx.gene_narrative,
        "chart_images": ctx.chart_images if ctx.chart_images else None,
        "apical_bmd_summary": ctx.apical_bmd_summary,
        "apical_bmd_summary_bmds": ctx.apical_bmd_summary_bmds,
        # Apical BMD Summary section narratives (descriptive +
        # analytical).  The flat "paragraphs" list is consumed by
        # report_data.py and the frontend BMD summary card.
        "apical_bmd_narrative": ctx.apical_bmd_narrative,
        "bmd_stats": list(ctx.bmd_stats),
        "bmd_stat_labels": stat_labels,
        # Materials and Methods — LLM-generated structured sections.
        # Included so the frontend can auto-populate the M&M section
        # without requiring a separate generate button click.
        "methods": ctx.methods_result,
    }


# The payload keys produced by concern [2] (content preparation). run_document
# returns exactly these; run_process returns the full 12-key superset. Kept
# explicit so the data/content payload seam is legible and testable.
_CONTENT_PAYLOAD_KEYS = (
    "unified_narratives",
    "genomics_sections",
    "gene_set_narrative",
    "gene_narrative",
    "apical_bmd_narrative",
    "methods",
    "sections",  # carries per-card `narrative` prose (content) with its table content
)


async def run_process(dtxsid: str, params: dict, store) -> dict:
    """
    HTTP-free core of the processing pipeline (ADR-0014, lifted from the route).

    Turns the integrated BMDProject into section cards with tables and narratives
    for each apical endpoint platform. Callers pass already-parsed `params` (the
    request-body dict) and an injected `PoolStore`; the function returns the plain
    `result_payload` dict and raises `StepError` on failure (the route translates
    it to a status code; a notebook/TUI shows a message). Behavior is preserved
    byte-for-byte against the pre-unwrap route handler.

    ADR-0021: run_process is the EAGER composition of the two concern phases —
    run_data (concern [1]) then prepare_content_if_changed (concern [2]) — plus
    payload assembly and the substrate side effect. The two phases are also
    exposed as separate workflow steps (process_step / document_step) over
    run_data + run_document; this function stays the single eager pass the route
    and the golden oracle drive, so the 12-key payload is unchanged.
    """
    ctx = _build_process_context(dtxsid, params, store)

    try:
        # ══════════════════════════════════════════════════════════════
        # Processing (concern [1], ADR-0021) — Layers 1 → 3
        # ══════════════════════════════════════════════════════════════
        # Input → processed data: NTP stats, BMDS, genomics extraction, charts,
        # BMD summary. Carved into run_data(ctx); raises plainly so the
        # StepError wrapping below stays byte-identical.
        await run_data(ctx)

        # ══════════════════════════════════════════════════════════════
        # Content preparation (concern [2], ADR-0021) — Layers 3.5a–d
        # ══════════════════════════════════════════════════════════════
        # Everything strictly-after-all-data: the prose reductions (genomics
        # narratives, apical BMD narrative) and the references side effect.
        # Skip-guarded (Phase C): when the concern-[1] outputs + content
        # declarations + user override files are all unchanged, the cached
        # outputs are restored and the reassembly is skipped — "regenerate
        # content only when the data or declarations change." Fail-safe: any
        # input change re-runs; the payload is byte-identical either way.
        await prepare_content_if_changed(ctx)

        # ══════════════════════════════════════════════════════════════
        # Assembly — combine all results into response payload
        # ══════════════════════════════════════════════════════════════
        result_payload = _assemble_payload(ctx)

        # ══════════════════════════════════════════════════════════════
        # Query substrate (ADR-0016 Phase A) — materialize the session's
        # relational DB + per-table Parquet from the artifacts now in hand.
        # A SIDE EFFECT, not part of result_payload: the golden byte-identical
        # oracle must be unaffected. FAIL-SOFT: a DB build error (e.g. the
        # sandbox fcntl hang, or a schema drift) must never fail the report —
        # the DB just won't be queryable until the next process.
        # ══════════════════════════════════════════════════════════════
        _build_query_substrate(dtxsid, ctx.integrated)

        return result_payload

    except Exception as e:
        logger.exception("Processing integrated data failed for %s", dtxsid)
        raise StepError(f"Processing failed: {e}", status_code=500)


async def run_document(dtxsid: str, params: dict, store) -> dict:
    """Concern [2] as a standalone, HTTP-free pass (ADR-0021 E).

    The content-preparation phase run on its own: build the ctx, ensure the
    concern-[1] data is in hand (run_data — cache-warm and fast after a prior
    process, since every data layer is cache-keyed), then prepare_content_if_changed
    (which itself skips when nothing changed). Returns ONLY the content subset of
    the payload (`_CONTENT_PAYLOAD_KEYS`).

    This reuses the SAME run_data + prepare_content building blocks as run_process
    — NOT the standalone regenerate endpoints — so its output can never drift from
    the eager pass (the endpoints diverge on model/cache; see ADR-0021 R4). It is
    the seam the eager document_step is built on, and the future home of a lazy /
    on-demand content regeneration path.
    """
    ctx = _build_process_context(dtxsid, params, store)
    try:
        await run_data(ctx)
        await prepare_content_if_changed(ctx)
        full = _assemble_payload(ctx)
        return {k: full[k] for k in _CONTENT_PAYLOAD_KEYS}
    except Exception as e:
        logger.exception("Content preparation failed for %s", dtxsid)
        raise StepError(f"Content preparation failed: {e}", status_code=500)


def _persist_references(dtxsid: str, genomics_sections: dict | None) -> None:
    """Assemble + persist the report-wide reference list as references.json.

    A fail-soft side effect of processing (like _build_query_substrate): reads
    the per-stratum reference pools the genomics narrative pass wrote into the
    interpretation caches and writes the assembled, globally-numbered list. Never
    raises — a failure just means the References section stays empty until the
    next process. No-op when there are no genomics sections (apical-only study)."""
    if not genomics_sections:
        return
    try:
        from narrative.references_builder import (
            background_reference_count, build_session_references,
        )
        # Genomics references are numbered after the Background's own list.
        offset = background_reference_count(_session_dir(dtxsid))
        refs = build_session_references(
            _session_dir(dtxsid), genomics_sections, dtxsid=dtxsid, offset=offset,
        )
        # Write when there is ANYTHING to say: resolved references, or
        # warnings (an all-unresolved run must still surface its warnings).
        if refs["references"] or refs["warnings"]:
            out = _session_dir(dtxsid) / "references.json"
            out.write_text(json.dumps({
                "background_offset": offset,
                "references": refs["references"],
                "paragraphs": refs["paragraphs"],
                # Machine-readable hazard flags for a future UI: human-edited
                # narratives whose citations the pipeline could not reconcile.
                "warnings": refs["warnings"],
            }))
            logger.info(
                "Persisted %d graph-grounded references for %s (%d warnings)",
                len(refs["references"]), dtxsid, len(refs["warnings"]),
            )
    except Exception:
        logger.exception(
            "Reference assembly failed for %s (report unaffected)", dtxsid
        )


def _build_query_substrate(dtxsid: str, integrated: dict) -> None:
    """Build sessions/<dtxsid>/session.duckdb (+ session_parquet) as a fail-soft
    side effect of processing. Deferred import so the pipeline doesn't hard-depend
    on duckdb at module load, and any failure is logged, not raised."""
    try:
        from pipeline.session_db import build_session_db_if_changed
        db = build_session_db_if_changed(dtxsid, _session_dir(dtxsid), integrated)
        if db is None:
            logger.info("Query substrate for %s unchanged — skipped rebuild", dtxsid)
        else:
            logger.info("Built query substrate for %s at %s", dtxsid, db)
    except Exception:
        logger.exception(
            "Query substrate build failed for %s (report unaffected)", dtxsid
        )
