"""
Methods context extractor — derive structured study metadata from the file pool.

The methods-narrative pipeline starts here.  Given fingerprints,
identity, study parameters, the integrated BMDProject, and the
session's animal report + sidecar files, this module produces a
fully-populated MethodsContext that downstream steps consume:

  - build_methods_prompt    (LLM prompt assembly — methods_prompt.py)
  - build_subsection_skeleton (which subsections to include — methods_prompt.py)
  - build_sample_counts_table       (sample-count table — sample_counts_table.py)
  - build_abstract_methods  (Abstract paragraph 1 — abstract_methods.py)
  - build_abstract_results_* (apical / pk / genomics narratives)

Public entry point:

  extract_methods_context(fingerprints, identity, parameters,
                          integrated, animal_report, bm2_jsons,
                          session_dir)

Helpers (private):

  - _parse_bm2_analysis_info       parse the analysisInfo.notes list
                                   from a single .bm2 sub-result into
                                   {key: value} pairs
  - _collect_bm2_analysis_metadata aggregate _parse_bm2_analysis_info
                                   across all sub-results of one bm2
                                   into a single typed metadata dict
  - _extract_biosampling_doses     scan tissue_conc / body_weight
                                   sidecars for rows marked
                                   "biosampling" to get the dose groups
                                   that had blood collection
  - _extract_pk_data               aggregate per-animal plasma
                                   concentrations across timepoints +
                                   compute two-point half-lives via
                                   t½ = ln(2) × Δt / ln(C₁/C₂)
  - _extract_genomics_assay        infer assay name + chip from the
                                   integrated BMDProject's gene-expression
                                   experiments (S1500 in chip name implies
                                   TempO-Seq)
  - _build_genomics_sample_counts  per-(organ, sex, dose) sample counts
                                   for Table 1 from animal_report or
                                   gene_expression fingerprints

All extraction state is read-only on inputs; the function builds a
fresh MethodsContext, populates it, and returns it.  No disk writes,
no LLM calls.  methods_report.py re-exports extract_methods_context
so existing call sites (llm_routes, process_integrated) keep working.
"""

# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------

from __future__ import annotations

from common.animal_selection import is_biosampling

import logging
import re

from narrative.methods_models import MethodsContext


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Extraction: parse bm2 analysisInfo.notes into structured metadata
# ---------------------------------------------------------------------------

def _parse_bm2_analysis_info(notes_list: list[str]) -> dict:
    """
    Parse the analysisInfo.notes list from a .bm2 file's bMDResult,
    williamsTrendResults, curveFitPrefilterResults, or categoryAnalysisResults.

    BMDExpress 3 stores analysis parameters as a flat list of "Key: Value"
    strings in each analysis node's analysisInfo.notes.  This function
    extracts the subset we need for the M&M report.

    Args:
        notes_list: List of strings like ["BMDExpress3 Version: BMDExpress 3.20.0156 BETA",
                    "Models fit: hill, power, exponential 3, exponential 5", ...]

    Returns:
        Dict with parsed fields.  Missing fields are absent (not None).
        Possible keys: bmdexpress_version, bmds_version, bmr_type, bmr_factor,
        models_fit, constant_variance, prefilter_method, prefilter_pvalue,
        fold_change_filter, model_averaging, best_model_selection,
        prefilter_fold_change.
    """
    result = {}
    for note in notes_list:
        # Most notes follow "Key: Value" format
        if ": " not in note:
            # Some notes are just labels like "Williams Trend Test" or "Benchmark Dose Analyses"
            # Use these to identify the prefilter method
            lower = note.strip().lower()
            if "williams" in lower:
                result["prefilter_method"] = "Williams Trend Test"
            elif "curve fit" in lower:
                result["prefilter_method"] = "Curve Fit Prefilter"
            continue

        key, _, value = note.partition(": ")
        key = key.strip()
        value = value.strip()

        if re.fullmatch(r"BMDExpress\d* Version", key):
            # "BMDExpress3 Version: BMDExpress 3.20.0119 BETA";
            # BMDExpress 2.x projects write "BMDExpress2 Version".
            result["bmdexpress_version"] = value
        elif key == "Model Averaging Method":
            result["model_averaging"] = value
        elif key == "Best Model Selection":
            result["best_model_selection"] = value
        elif key == "Used Fold Filter with cuttoff":   # sic, BMDExpress 2.x
            try:
                result["prefilter_fold_change"] = float(value)
            except ValueError:
                pass
        elif key == "BMDS Major Version":
            result["bmds_version"] = value
        elif key == "BMR Type":
            result["bmr_type"] = value
        elif key == "BMR Factor":
            try:
                result["bmr_factor"] = float(value)
            except ValueError:
                result["bmr_factor_str"] = value
        elif key == "Models fit" or key == "Models Used":
            # "hill, power, exponential 3, exponential 5"
            # or "hill: Hill EPA BMDS MLE ToxicR,power: Power EPA BMDS MLE ToxicR,..."
            # Normalize to clean model names
            models = []
            for m in value.split(","):
                # Strip the "Hill EPA BMDS MLE ToxicR" suffix if present
                name = m.split(":")[0].strip()
                if name:
                    models.append(name)
            result["models_fit"] = models
        elif key == "Constant Variance":
            result["constant_variance"] = value in ("1", "true", "True")
        elif key == "Unadjusted P-Value Cutoff":
            try:
                result["prefilter_pvalue"] = float(value)
            except ValueError:
                pass
        elif key == "NOTEL/LOTEL Fold Change Threshold":
            try:
                result["fold_change_filter"] = float(value)
            except ValueError:
                pass

    return result


def _collect_bm2_analysis_metadata(bm2_json: dict) -> dict:
    """
    Collect analysis metadata from ALL analysis nodes in a .bm2 file.

    Merges notes from williamsTrendResults (prefilter), curveFitPrefilterResults,
    bMDResult (BMD modeling params), and categoryAnalysisResults.
    Later entries overwrite earlier ones for the same key, so the BMD result
    (most specific) takes priority.

    Args:
        bm2_json: The full deserialized BMDProject dict from Java export / LMDB cache.

    Returns:
        Merged dict of analysis parameters (same keys as _parse_bm2_analysis_info).
    """
    merged = {}

    # Parse in order of specificity: prefilter < BMD < category
    # Each overwrites the previous for shared keys like bmdexpress_version
    for section_key in ("williamsTrendResults", "curveFitPrefilterResults", "bMDResult", "categoryAnalysisResults"):
        items = bm2_json.get(section_key, [])
        if not items:
            continue
        # Only parse the first item — all experiments in a section share params
        first = items[0] if isinstance(items, list) else items
        if not isinstance(first, dict):
            continue
        notes = first.get("analysisInfo", {}).get("notes", [])
        if notes:
            parsed = _parse_bm2_analysis_info(notes)
            merged.update(parsed)

    # Whether the project ran the Curve Fit Prefilter at all (BMDExpress 2.x
    # projects went straight from the Williams test to BMD modeling).
    merged["curve_fit_prefilter"] = bool(bm2_json.get("curveFitPrefilterResults"))

    # Zero-count probes were excluded when no gene-expression probe has a
    # zero in any sample (TempO-Seq counts are log2(count + 1), so a probe
    # with a zero count anywhere carries a 0 response).
    expr = [e for e in bm2_json.get("doseResponseExperiments") or []
            if isinstance(e, dict) and e.get("chip") and e.get("probeResponses")]
    if expr:
        merged["zero_count_excluded"] = not any(
            v == 0 for e in expr for pr in e["probeResponses"] if isinstance(pr, dict)
            for v in pr.get("responses") or [])

    # The GO gene-set filters, from a GO_BP category analysis (the first
    # category analysis may be a GENE one, which has no gene-set size limits).
    for ca in bm2_json.get("categoryAnalysisResults", []) or []:
        if isinstance(ca, dict) and "_GO_BP_" in (ca.get("name") or ""):
            notes = (ca.get("analysisInfo") or {}).get("notes") or []
            settings = [n for n in notes if any(k in n for k in _GO_FILTER_NOTE_KEYS)]
            if settings:
                merged["go_filter_settings"] = settings
            break

    return merged


def _is_transcriptomic(bm2_json: dict) -> bool:
    """Whether a BMDExpress project holds gene expression (probe responses on
    a chip), not apical endpoints."""
    for e in bm2_json.get("doseResponseExperiments") or []:
        chip = e.get("chip") if isinstance(e, dict) else None
        # A chip shared across experiments is written once, then by @ref (an
        # int); an apical project's is BMDExpress' "generic" placeholder.
        if isinstance(chip, dict):
            provider = str(chip.get("provider") or "").strip().lower()
            name = str(chip.get("name") or chip.get("geoName") or "").strip().lower()
            if provider and provider != "generic" and name != "generic":
                return True
    return False


# The category-analysis note lines that state a GO gene-set filter.
_GO_FILTER_NOTE_KEYS = (
    "Remove BMD > Highest Dose", "Remove BMD with R^2", "Remove genes with BMD/BMDL",
    "Remove genes with BMDU/BMDL", "Identify conflicting probe sets",
    "Min # of Genes in Gene Set", "Max # of Genes in Gene Set",
    "Remove Genes With Step Function", "Deduplicate Gene Sets",
)


# ---------------------------------------------------------------------------
# Extraction: build MethodsContext from file pool data
# ---------------------------------------------------------------------------

def extract_methods_context(
    identity: dict,
    fingerprints: dict,
    animal_report: dict | None = None,
    parameters=None,
    group_sizes: dict | None = None,
    bm2_jsons: dict | None = None,
    session_dir: str | None = None,
    integrated: dict | None = None,
    method=None,
    apical_bmd_method: dict | None = None,
    details: dict | None = None,
    stated_fields: dict | None = None,
) -> MethodsContext:
    """
    Build a MethodsContext from all available data sources.

    ``details``: what no data file records, stated in the study facts workbook
    (pipeline.study_details.stated); printed as written.

    This is the main entry point for extracting study metadata that drives
    both the LLM prompt and the conditional subsection logic.

    Args:
        identity:      Chemical identity dict from the frontend (name, casrn, dtxsid, ...).
        fingerprints:  Dict of {file_id: FileFingerprint-as-dict-or-object} from the server's
                       _pool_fingerprints[dtxsid] cache.  Each fingerprint has domain, sexes,
                       dose_groups, endpoint_names, organ, etc.
        animal_report: Optional dict from animal_report.json (dose_design, domain_coverage, etc.).
        parameters:    The study's parameters (pipeline.study_parameters.StudyParameters),
                       complete: species, strain, route, vehicle, duration, dosing
                       days and schedule, dose unit — recorded or stated, never
                       defaulted.  Required.
        group_sizes:   Optional explicit n_per_group / n_control (else derived from
                       the animal data).
        bm2_jsons:     Optional dict of {file_id: bm2_json_dict} for extracting BMDExpress
                       analysis metadata from analysisInfo.notes.
        session_dir:   Optional path to the session directory.  Used to scan sidecar files
                       for biosampling dose groups (biosampling-cohort animals).
        integrated:    Optional integrated BMDProject dict.  Used to extract the genomics
                       assay/chip from doseResponseExperiments[].chip — e.g., chip name
                       containing "S1500" identifies TempO-Seq.
        method:        The study's resolved method (pipeline.method_profile); its
                       settings travel on the context for the methods prose.
        apical_bmd_method: The record of how the apical BMDs are computed
                       (tables.apical_bmds.apical_bmd_method), as Process built it
                       for the rows it models; else built here for the platforms
                       and sexes the pool's files hold.

    Returns:
        Populated MethodsContext with all available study metadata.
    """
    ctx = MethodsContext()
    # What a person stated: the details are printed as written, and both are
    # kept so a later change of the statement is seen (the publish gate).
    ctx.details = dict(details or {})
    ctx.stated_fields = dict(stated_fields or {})
    if method is not None:
        ctx.method_profile = method.profile
        ctx.method_settings = dict(method.values)
    if parameters is None or not parameters.complete:
        raise ValueError("extract_methods_context needs the study's complete parameters "
                         "(pipeline.study_parameters)")
    group_sizes = group_sizes or {}
    bm2_jsons = bm2_jsons or {}

    # --- Chemical identity ---
    ctx.chemical_name = identity.get("name", "the test chemical")
    from narrative.test_article import abbreviation_of
    ctx.abbreviation = abbreviation_of(identity)
    ctx.casrn = identity.get("casrn", "")
    ctx.dtxsid = identity.get("dtxsid", "")

    # Group sizes: an explicit override only; otherwise derived from the animal
    # data below (never a protocol constant — studies differ, e.g. 4 vs 5).
    ctx.n_per_group = group_sizes.get("n_per_group")
    ctx.n_control = group_sizes.get("n_control")

    # --- Scan fingerprints for platform presence and collect metadata ---
    all_doses: set[float] = set()
    all_sexes: set[str] = set()

    for fid, fp in fingerprints.items():
        # Support both dict and object-style access
        _get = fp.get if isinstance(fp, dict) else lambda k, d=None: getattr(fp, k, d)

        # Use platform directly — no suffix stripping needed.
        # data_type "gene_expression" is checked separately since
        # gene expression files have platform=None.
        platform = _get("platform")
        data_type = _get("data_type")

        if not platform and data_type != "gene_expression":
            continue

        # Set platform presence flags using human-readable platform strings.
        if platform == "Body Weight":
            ctx.has_body_weight = True
        elif platform == "Organ Weights":
            ctx.has_organ_weights = True
            eps = _get("endpoint_names", [])
            ctx.organ_weight_endpoints = list(dict.fromkeys(ctx.organ_weight_endpoints + eps))
        elif platform == "Clinical Chemistry":
            ctx.has_clin_chem = True
            eps = _get("endpoint_names", [])
            ctx.clin_chem_endpoints = list(dict.fromkeys(ctx.clin_chem_endpoints + eps))
        elif platform == "Hematology":
            ctx.has_hematology = True
            eps = _get("endpoint_names", [])
            ctx.hematology_endpoints = list(dict.fromkeys(ctx.hematology_endpoints + eps))
        elif platform == "Hormones":
            ctx.has_hormones = True
            eps = _get("endpoint_names", [])
            ctx.hormone_endpoints = list(dict.fromkeys(ctx.hormone_endpoints + eps))
        elif platform == "Tissue Concentration":
            ctx.has_tissue_conc = True
        if data_type == "gene_expression":
            ctx.has_gene_expression = True
            organ = _get("organ")
            if organ and organ not in ctx.ge_organs:
                ctx.ge_organs.append(organ)

        # Collect doses and sexes from all fingerprints
        doses = _get("dose_groups", [])
        if doses:
            all_doses.update(float(d) for d in doses)
        sexes = _get("sexes", [])
        if sexes:
            all_sexes.update(sexes)

    if all_doses:
        ctx.dose_groups = sorted(all_doses)
    if all_sexes:
        ctx.sexes = sorted(all_sexes)
    # --- How the apical BMDs are computed: the one record the BMD paragraph,
    # the legends and the summary state (tables.apical_bmds).
    record = _apical_bmd_record(ctx, fingerprints, integrated, method)
    ctx.apical_bmd_method = apical_bmd_method if apical_bmd_method is not None else record
    # --- Study design: the study's parameters, each recorded or stated
    # (pipeline.study_parameters) — nothing assumed.
    from pipeline.study_design import strain_display
    values = parameters.values
    ctx.dose_unit = values["dose_unit"]
    ctx.dose_unit_source = parameters.sources["dose_unit"]
    ctx.vehicle = values["vehicle"]
    ctx.route = values["route"]
    ctx.species = values["species"]
    ctx.strain = strain_display(parameters.facts()) or None
    ctx.inhalation = parameters.inhalation
    ctx.duration_days = values["duration_days"]
    ctx.dosing_days = values["dosing_days"]
    ctx.dosing_schedule = values["dosing_schedule"]

    # --- Animal report: domain coverage and biosampling count ---
    if animal_report:
        # Biosampling count from animal_report
        ctx.n_biosampling = animal_report.get("biosampling_count", 0)

        # Fill dose_groups from animal_report if fingerprints didn't have them
        if not ctx.dose_groups and animal_report.get("dose_groups"):
            ctx.dose_groups = [float(d) for d in animal_report["dose_groups"]]

        # Domain coverage can confirm platform presence — keys are now
        # platform strings (e.g., "Body Weight", "Hematology").
        dc = animal_report.get("domain_coverage", {})
        for plat in dc:
            if plat == "Body Weight":
                ctx.has_body_weight = True
            elif plat == "Organ Weights":
                ctx.has_organ_weights = True
            elif plat == "Clinical Chemistry":
                ctx.has_clin_chem = True
            elif plat == "Hematology":
                ctx.has_hematology = True
            elif plat == "Hormones":
                ctx.has_hormones = True
            elif plat == "Tissue Concentration":
                ctx.has_tissue_conc = True
            elif plat == "Gene Expression":
                ctx.has_gene_expression = True

    # --- BMDExpress analysis metadata from .bm2 files ---
    # The transcriptomic analysis' settings (its BMR, models, prefilter) are
    # the gene-expression project's: when the pool also holds apical projects
    # (a study's "Body weight.bm2" …, fitted at their own BMR), they are not.
    projects = [j for j in bm2_jsons.values() if isinstance(j, dict)]
    transcriptomic = [j for j in projects if _is_transcriptomic(j)]
    # Each apical project's BMR, by the platform its file was fingerprinted as.
    platform_of = {}
    for fp in (fingerprints or {}).values():
        fpd = fp if isinstance(fp, dict) else getattr(fp, "__dict__", {})
        name = str(fpd.get("filename") or "")
        if name.lower().endswith(".bm2") and fpd.get("platform"):
            platform_of[name[:-4]] = fpd["platform"]
    for stem, bm2_json in bm2_jsons.items():
        if not isinstance(bm2_json, dict) or bm2_json in transcriptomic:
            continue
        meta = _collect_bm2_analysis_metadata(bm2_json)
        if stem in platform_of and meta.get("bmr_type") and meta.get("bmr_factor") is not None:
            ctx.apical_bmrs = {**(ctx.apical_bmrs or {}),
                               platform_of[stem]: [meta["bmr_type"], meta["bmr_factor"]]}
    for bm2_json in transcriptomic or projects:
        meta = _collect_bm2_analysis_metadata(bm2_json)
        if meta:
            # Apply to context (first non-None wins for each field)
            if meta.get("bmdexpress_version") and not ctx.bmdexpress_version:
                ctx.bmdexpress_version = meta["bmdexpress_version"]
            if meta.get("bmds_version") and not ctx.bmds_version:
                ctx.bmds_version = meta["bmds_version"]
            if meta.get("bmr_type") and not ctx.bmr_type:
                ctx.bmr_type = meta["bmr_type"]
            if meta.get("bmr_factor") is not None and ctx.bmr_factor is None:
                ctx.bmr_factor = meta["bmr_factor"]
            if meta.get("models_fit") and not ctx.models_fit:
                ctx.models_fit = meta["models_fit"]
            if meta.get("constant_variance") is not None and ctx.constant_variance is None:
                ctx.constant_variance = meta["constant_variance"]
            if meta.get("prefilter_method") and not ctx.prefilter_method:
                ctx.prefilter_method = meta["prefilter_method"]
            if meta.get("prefilter_pvalue") is not None and ctx.prefilter_pvalue is None:
                ctx.prefilter_pvalue = meta["prefilter_pvalue"]
            if meta.get("fold_change_filter") is not None and ctx.fold_change_filter is None:
                ctx.fold_change_filter = meta["fold_change_filter"]
            for k in ("model_averaging", "best_model_selection", "prefilter_fold_change",
                      "zero_count_excluded"):
                if meta.get(k) is not None and getattr(ctx, k) is None:
                    setattr(ctx, k, meta[k])
            if meta.get("bmdexpress_version"):
                ctx.curve_fit_prefilter = bool(ctx.curve_fit_prefilter) or meta["curve_fit_prefilter"]
            if meta.get("go_filter_settings") and not ctx.go_filter_settings:
                ctx.go_filter_settings = meta["go_filter_settings"]

    # --- Build genomics sample counts for Table 1 ---
    # Structure: {organ: {sex: {dose: count}}}
    # Source: gene_expression fingerprints' n_animals_by_dose, grouped by organ and sex
    if ctx.has_gene_expression:
        # The integrated project is the source of truth (one experiment per
        # organ × sex, its treatments = the samples that entered the BMD
        # analysis).  File fingerprints are a fallback for sessions without it:
        # a multi-experiment .bm2 has ONE fingerprint with no organ/sex.
        ctx.genomics_sample_counts = (
            _genomics_sample_counts_from_integrated(integrated) if integrated else None
        ) or _build_genomics_sample_counts(fingerprints, ctx.dose_groups)

    # --- Biosampling dose groups (for Abstract-Methods) ---
    # Scan sidecar files for biosampling-cohort animals (common.animal_selection).
    # The reference report writes: "Blood was collected from animals
    # dedicated for internal dose assessment in the 4 and 37 mg/kg groups."
    if session_dir:
        ctx.biosampling_doses = _extract_biosampling_doses(session_dir)
        n_group, n_ctrl = _extract_core_group_sizes(session_dir)
        if ctx.n_per_group is None:
            ctx.n_per_group = n_group
        if ctx.n_control is None:
            ctx.n_control = n_ctrl
        ctx.excluded_values = _excluded_value_counts(session_dir)

    # --- Pharmacokinetics (for Abstract-Results) ---
    # Aggregate plasma concentrations + half-lives from tissue conc
    # sidecars.  Used by build_abstract_results_pk() to produce the
    # cross-sex comparison sentence (e.g., "Half-lives ... were 78.2
    # and 25.6 hours for the 4 and 37 mg/kg groups...").
    if session_dir:
        concs, t_half, timepoints = _extract_pk_data(session_dir, method)
        if concs:
            ctx.pk_concentrations = concs
        if t_half:
            ctx.pk_half_lives = t_half
        if timepoints:
            ctx.pk_timepoints = timepoints

    # --- Genomics assay and chip (for Abstract-Methods) ---
    # Extract from integrated.doseResponseExperiments[].chip.  The chip name
    # or ID identifies the assay — "S1500" implies TempO-Seq, "HG_U133" implies
    # Affymetrix, etc.
    if integrated and ctx.has_gene_expression:
        assay, chip = _extract_genomics_assay(integrated)
        ctx.genomics_assay = assay
        ctx.genomics_chip = chip

    return ctx


# The apical platforms a BMD is modelled for, by the name the method profile
# and the tables use, from the name a file is fingerprinted with.
_BMD_PLATFORMS = {"Body Weight": "Body Weight", "Organ Weights": "Organ Weight",
                  "Organ Weight": "Organ Weight", "Clinical Chemistry": "Clinical Chemistry",
                  "Hematology": "Hematology", "Hormones": "Hormones"}


def _apical_bmd_record(ctx: MethodsContext, fingerprints: dict, integrated: dict | None,
                       method=None) -> dict:
    """tables.apical_bmds.apical_bmd_method for the platforms and sexes the
    pool's files hold, under the study's method (the one passed, else the
    session's pinned one)."""
    from tables.apical_bmds import TOXICR_ENGINE, apical_bmd_method

    if method is None:
        from narrative.methods_prompt import _method
        method = _method(ctx)
    ctx.method_substitutions = [dict(x) for x in getattr(method, "substitutions", None) or []]
    platform_sexes: dict[str, list[str]] = {}
    for fp in (fingerprints or {}).values():
        _get = fp.get if isinstance(fp, dict) else lambda k, d=None: getattr(fp, k, d)
        platform = _BMD_PLATFORMS.get(_get("platform") or "")
        if not platform:
            continue
        have = platform_sexes.setdefault(platform, [])
        have.extend(s for s in sorted(str(x).title() for x in _get("sexes", None) or [])
                    if s not in have)
    platform_sexes = {p: sorted(platform_sexes[p]) for p in _BMD_PLATFORMS.values()
                      if p in platform_sexes}
    engine_bmr = None
    if method.get("apical.bmd.engine") != TOXICR_ENGINE:
        from pipeline.bmds27.engine import default_bmr
        engine_bmr = default_bmr()
    return apical_bmd_method(integrated, method, platform_sexes, engine_bmr)


def _excluded_value_counts(session_dir: str) -> dict | None:
    """{reason: count} of the Core Animals' values the study's package says
    were left out of the analysis (ADR-0037; the marks of the session's
    sidecars), or None when none were: the statistics paragraph states them."""
    from collections import Counter
    from pathlib import Path

    from bmdx_pipe import session_excluded_marks
    from common.animal_selection import is_biosampling

    counts = Counter(m["reason"] for m in session_excluded_marks(Path(session_dir) / "files")
                     if not is_biosampling(m.get("selection")))
    return dict(counts) or None


def _extract_core_group_sizes(session_dir: str) -> tuple[int | None, int | None]:
    """Core-study animals per treated dose group and in the vehicle control,
    counted from the session's apical sidecars (per-animal dose + selection).

    Counts DISTINCT core animals per (sex, dose) across all sidecars, then takes
    the most common count over the treated cells and over the control (dose 0)
    cells.  Returns (n_per_group, n_control); either is None when the data has
    no core animals for it.  Biosampling animals are excluded — they are a
    separate cohort, not part of the core group size."""
    import os
    import json
    from collections import Counter, defaultdict

    files_dir = os.path.join(session_dir, "files")
    if not os.path.isdir(files_dir):
        return None, None
    animals: dict[tuple[str, str], float] = {}
    for fname in os.listdir(files_dir):
        if not fname.endswith(".sidecar.json"):
            continue
        try:
            with open(os.path.join(files_dir, fname)) as f:
                sc = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue
        sex = str(sc.get("sex") or "")
        recs = sc.get("animals") or {}
        # Core Animals when the study marks that cohort; otherwise (no
        # Selection: NIEHS-02 … 06, RR-8) every animal is the core group.
        core_marked = any("core" in str(r.get("selection") or "").lower() for r in recs.values())
        for aid, rec in recs.items():
            sel = str(rec.get("selection") or "").lower()
            if core_marked and "core" not in sel:
                continue
            try:
                animals[(sex, str(aid))] = float(rec.get("dose"))
            except (TypeError, ValueError):
                continue
    if not animals:
        return None, None
    cells: dict[tuple[str, float], int] = defaultdict(int)
    for (sex, _aid), dose in animals.items():
        cells[(sex, dose)] += 1
    treated = Counter(n for (_s, d), n in cells.items() if d != 0)
    control = Counter(n for (_s, d), n in cells.items() if d == 0)
    n_group = treated.most_common(1)[0][0] if treated else None
    n_ctrl = control.most_common(1)[0][0] if control else None
    return n_group, n_ctrl


def _extract_biosampling_doses(session_dir: str) -> list[float]:
    """
    Scan session sidecar JSON files for biosampling animals and collect
    the set of dose groups they belong to.

    Biosampling animals are tagged in sidecar data via the per-animal
    `selection` field ("Biosampling Animals" / "Biosample Animals" —
    common.animal_selection.is_biosampling).  Usually only 2 of the
    study's 10 doses have biosampling animals (the two chosen for
    pharmacokinetic/internal dose assessment).

    Returns a sorted list of dose values.  Empty list if no biosampling
    animals are found.
    """
    import os
    import json

    doses: set[float] = set()
    files_dir = os.path.join(session_dir, "files")
    if not os.path.isdir(files_dir):
        return []

    for fname in os.listdir(files_dir):
        if not fname.endswith(".sidecar.json"):
            continue
        try:
            with open(os.path.join(files_dir, fname)) as f:
                sc = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue

        for _aid, rec in sc.get("animals", {}).items():
            selection = str(rec.get("selection", ""))
            if is_biosampling(selection):
                dose = rec.get("dose")
                if dose is not None:
                    try:
                        doses.add(float(dose))
                    except (TypeError, ValueError):
                        pass

    return sorted(doses)


def _extract_pk_data(session_dir: str, method=None) -> tuple[dict, dict, list[int]]:
    """
    Extract pharmacokinetic data from tissue concentration sidecars.

    Reads any tissue_conc_*.sidecar.json files in the session, scans
    biosampling animal records, and aggregates plasma concentrations
    by (sex, dose, timepoint).  Then computes per-(sex, dose) plasma
    half-lives using the standard two-point formula:

        t½ = ln(2) × Δt / ln(C_early / C_late)

    Half-life is only computed when:
      - Exactly two timepoints exist with positive mean concentrations
      - The early concentration is greater than the late concentration
        (monotonic decay — required for the log-linear assumption)

    Returns:
        (concentrations, half_lives, timepoints)
        concentrations: {sex: {dose: {hour_int: mean_value}}}
        half_lives:     {sex: {dose: hours_float}}
        timepoints:     sorted list of unique hour integers seen across
                        all observations (e.g., [2, 24])
    """
    import os
    import json
    import math

    files_dir = os.path.join(session_dir, "files")
    if not os.path.isdir(files_dir):
        return {}, {}, []

    # The plasma groups the table computes from (tissue_concentration_table:
    # half the limit below it, BD groups have no mean, no unreceived sample).
    from tables.tissue_concentration_table import group_values, plasma_groups
    from tables.table_builder_common import mean_se

    concentrations: dict[str, dict[float, dict[int, float]]] = {}
    timepoints_seen: set[int] = set()
    for fname in sorted(os.listdir(files_dir)):
        if not fname.startswith("tissue_conc") or not fname.endswith(".sidecar.json"):
            continue
        try:
            with open(os.path.join(files_dir, fname)) as f:
                sc = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue
        # The sidecar's "sex" field carries the per-file sex (e.g., "Male"),
        # which we trust over per-animal sex (often None in tissue conc).
        sex = sc.get("sex") or ""
        if not sex:
            continue
        for hour, by_dose in plasma_groups(sc).items():
            for dose, group in by_dose.items():
                values, _ = group_values(group, method)
                if not values:
                    continue
                concentrations.setdefault(sex, {}).setdefault(dose, {})[hour] = mean_se(values)[0]
                timepoints_seen.add(hour)

    # Compute half-lives where we have two-timepoint monotonic decay
    half_lives: dict[str, dict[float, float]] = {}
    for sex, by_dose in concentrations.items():
        for dose, by_hour in by_dose.items():
            tps = sorted(by_hour.keys())
            if len(tps) < 2:
                continue
            # Use the first and last available timepoints
            t_early, t_late = tps[0], tps[-1]
            c_early = by_hour[t_early]
            c_late = by_hour[t_late]
            if c_early <= 0 or c_late <= 0 or c_early <= c_late:
                continue  # require monotonic decay for log-linear half-life
            try:
                t_half = math.log(2) * (t_late - t_early) / math.log(c_early / c_late)
            except (ValueError, ZeroDivisionError):
                continue
            half_lives.setdefault(sex, {})[dose] = t_half

    return concentrations, half_lives, sorted(timepoints_seen)


def _extract_genomics_assay(integrated: dict) -> tuple[str | None, str | None]:
    """
    Identify the genomics assay platform from the integrated BMDProject.

    Scans doseResponseExperiments for gene-expression experiments (those with
    a non-generic chip) and reads chip.name / chip.chipId.  Maps known chip
    identifiers to their canonical assay names:

      - "S1500", "S1500+"        → TempO-Seq
      - "BioSpyder"              → TempO-Seq
      - "HG-U133", "HT_MG_..."   → Affymetrix GeneChip
      - "Illumina"               → Illumina BeadChip / RNA-seq

    Returns (assay_name, chip_name) tuple — either may be None if not
    identifiable.  For unknown chips, returns (None, chip.name) so the
    caller can at least report the raw chip identifier.
    """
    experiments = integrated.get("doseResponseExperiments", [])
    for e in experiments:
        chip = e.get("chip")
        # Skip refs (int) and None — we need a full dict with name/chipId
        if not isinstance(chip, dict):
            continue
        chip_id = str(chip.get("chipId", "") or "")
        chip_name = str(chip.get("name", "") or "")
        provider = str(chip.get("provider", "") or "")
        # Skip placeholder "generic" chips attached to apical experiments
        if chip_id.lower() in ("generic", "") and chip_name.lower() in ("generic", ""):
            continue
        # Compare case-insensitively against known signatures
        # The provider names the vendor when the chip name doesn't ("Rat230_2").
        probe = (chip_id + " " + chip_name + " " + provider).lower()
        if "s1500" in probe or "tempo" in probe or "biospyder" in probe:
            return ("TempO-Seq", chip_name or chip_id)
        if "affy" in probe or "hg-u133" in probe or "ht_mg" in probe:
            return ("Affymetrix GeneChip", chip_name or chip_id)
        if "illumina" in probe:
            return ("Illumina", chip_name or chip_id)
        # Unknown real chip — return its name so the caller can still report it
        return (None, chip_name or chip_id)

    return (None, None)


def _genomics_sample_counts_from_integrated(integrated: dict) -> dict | None:
    """{organ: {sex: {dose: n_samples}}} from the integrated project's
    gene-expression experiments, organ/sex taken from experimentDescription.

    Returns None if any gene-expression experiment lacks an organ or sex (the
    caller then falls back to fingerprints rather than printing "Unknown")."""
    counts: dict[str, dict[str, dict[float, int]]] = {}
    for exp in integrated.get("doseResponseExperiments", []) or []:
        desc = exp.get("experimentDescription") or {}
        if desc.get("dataType") != "gene_expression":
            continue
        organ, sex = desc.get("organ"), desc.get("sex")
        if not organ or not sex:
            return None
        by_dose = counts.setdefault(str(organ).capitalize(), {}).setdefault(
            str(sex).capitalize(), {})
        for t in exp.get("treatments") or []:
            if isinstance(t, dict) and t.get("dose") is not None:
                d = float(t["dose"])
                by_dose[d] = by_dose.get(d, 0) + 1
    return counts or None


def _build_genomics_sample_counts(
    fingerprints: dict,
    dose_groups: list[float],
) -> dict | None:
    """
    Build the Table 1 sample-count matrix from gene_expression fingerprints.

    Each gene_expression fingerprint represents one organ × sex combination.
    We extract n_animals_by_dose from each to build:
        {organ: {sex: {dose: count}}}

    Args:
        fingerprints: Dict of {file_id: fingerprint_dict_or_object}.
        dose_groups:  Sorted list of all dose values in the study.

    Returns:
        Nested dict of sample counts, or None if no GE fingerprints found.
    """
    counts: dict[str, dict[str, dict[float, int]]] = {}

    for fid, fp in fingerprints.items():
        _get = fp.get if isinstance(fp, dict) else lambda k, d=None: getattr(fp, k, d)

        if _get("data_type") != "gene_expression":
            continue

        organ = _get("organ", "Unknown")
        sexes = _get("sexes", [])
        n_by_dose = _get("n_animals_by_dose", {})

        if not n_by_dose:
            continue

        # Each GE fingerprint is typically one sex (inferred by LLM),
        # but may have multiple sexes if the experiment combines them
        sex_label = sexes[0] if sexes else "Unknown"

        if organ not in counts:
            counts[organ] = {}
        if sex_label not in counts[organ]:
            counts[organ][sex_label] = {}

        for dose_str, count in n_by_dose.items():
            dose_val = float(dose_str)
            # Take the max if we see the same organ/sex/dose from multiple files
            existing = counts[organ][sex_label].get(dose_val, 0)
            counts[organ][sex_label][dose_val] = max(existing, count)

    return counts if counts else None

