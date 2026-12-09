"""
file_integrator — File fingerprinting and cross-validation for pool files.

Every file uploaded to a DTXSID session's pool represents experimental data
at one of three processing tiers:

    xlsx (NTP study team raw)  →  txt/csv (BMDExpress-importable pivot)  →  .bm2 (BMDExpress output)

These tiers describe the *same underlying experimental data* at different
processing stages.  This module fingerprints each file on addition and
cross-validates the pool to detect:

  - Coverage gaps (xlsx exists for Tissue Concentration, but no .bm2 analysis)
  - Structural contradictions (different dose groups or animal counts between tiers)
  - Redundant files (male_body_weight.csv and male_body_weight.txt identical)

Data precedence (default, user-overridable):
    xlsx files from the study team are authoritative.  The chain is:
      1. xlsx  — ground truth (direct from study team)
      2. txt/csv — derived from xlsx (reformatted for BMDExpress import)
      3. bm2   — derived from txt/csv (BMDExpress analysis output)

Primary identifiers:
  - DTXSID is the primary test article identifier
  - IUPAC name is the source of truth for chemical structure

Usage:
    from file_integrator import fingerprint_file, validate_pool, lightweight_validate

    # Fingerprint a single file
    fp = fingerprint_file(file_id, filename, path, "xlsx", ts_added)

    # Full pool validation
    report = validate_pool(dtxsid, fingerprints)

    # Lightweight check on file addition
    issues = lightweight_validate(new_fingerprint, existing_fingerprints)
"""

# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------

import hashlib
import json
import logging
import os
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

logger = logging.getLogger(__name__)

# Tier numbers encode data precedence: lower = more authoritative.
# xlsx is direct from study teams, txt/csv are reformatted for BMDExpress,
# bm2 is BMDExpress output (most derived, least authoritative by default).
TIER_XLSX = 1
TIER_TXT_CSV = 2
TIER_BM2 = 3
# A PDF is read for what it states; it is never one of a platform's tiers.
TIER_PDF = 4

# Platform detection patterns — maps filename substrings (case-insensitive)
# to (platform, data_type) tuples.  The order matters: more specific patterns
# are checked first so "tissue_conc" doesn't accidentally match "clinical".
#
# platform uses the Apical platform vocabulary (e.g., "Body Weight",
# "Clinical Chemistry").  data_type is one of:
#   "tox_study"       — source-of-truth data with potential gaps
#   "inferred"        — gap-filled data for BMDExpress modeling
#   "gene_expression" — transcriptomic microarray/TempO-Seq data
#
# NTP naming conventions use both snake_case (in txt/csv filenames) and
# Title_Case (in xlsx filenames).  Each pattern is a tuple of
# (compiled_regex, platform, data_type) checked against the filename.
_PLATFORM_PATTERNS: list[tuple[re.Pattern, str | None, str]] = [
    # Gene expression — matches both "Gene_Expression" (bm2) and
    # organ-prefixed transcriptomics data like "Liver_PFHxSAm_Male_No0.txt".
    # The organ-prefixed pattern must be VERY large (>100KB) to avoid
    # false positives from small organ weight files.
    # platform is None because gene expression platform comes from chip info.
    (re.compile(r"gene.?expression", re.IGNORECASE), None, "gene_expression"),

    # --- Tox study files (data_type="tox_study") ---
    # Files with "_tox_study" (or legacy "_truth") in the name are source-of-
    # truth data: actual experimental values with potential gaps (missing
    # animals, lost samples).  Used for NTP traditional statistics (Williams,
    # Dunnett, Jonckheere) and for computing N, mean, SD per dose group.
    # These must come BEFORE the generic patterns so that
    # "body_weight_tox_study" matches here, not as "body_weight" below.
    # The _truth alias handles existing files that predate the rename.
    (re.compile(r"tissue.?conc.*_(?:tox_study|truth)", re.IGNORECASE), "Tissue Concentration", "tox_study"),
    (re.compile(r"clinical.?obs.*_(?:tox_study|truth)", re.IGNORECASE), "Clinical", "tox_study"),
    (re.compile(r"clin.*chem.*_(?:tox_study|truth)", re.IGNORECASE), "Clinical Chemistry", "tox_study"),
    (re.compile(r"hematol.*_(?:tox_study|truth)", re.IGNORECASE), "Hematology", "tox_study"),
    (re.compile(r"hormone.*_(?:tox_study|truth)", re.IGNORECASE), "Hormones", "tox_study"),
    (re.compile(r"organ.?weight.*_(?:tox_study|truth)", re.IGNORECASE), "Organ Weight", "tox_study"),
    (re.compile(r"body.?weight.*_(?:tox_study|truth)", re.IGNORECASE), "Body Weight", "tox_study"),

    # --- Inferred files (data_type="inferred") ---
    # Files WITHOUT "_tox_study" in the name are inferred data: gaps filled
    # with dose-group averages so BMDExpress can model them.  The .bm2
    # output from these becomes the source of BMD/BMDL values.
    # Tissue concentration — check before generic "clinical" to avoid
    # "tissue_conc" matching a broader "clin" pattern.
    (re.compile(r"tissue.?conc", re.IGNORECASE), "Tissue Concentration", "inferred"),

    # Clinical observations — "clinical_obs" or "Clinical_Observations"
    (re.compile(r"clinical.?obs", re.IGNORECASE), "Clinical", "inferred"),

    # Clinical chemistry — "clin_chem" or "Clinical_Chemistry" or "Clinical Chemistry"
    # The .* bridge handles both short forms ("clin_chem") and full words
    # ("Clinical_Chemistry") where "ical_" separates "Clin" and "Chem".
    (re.compile(r"clin.*chem", re.IGNORECASE), "Clinical Chemistry", "inferred"),

    # Hematology — "hematol" or "Hematology"
    (re.compile(r"hematol", re.IGNORECASE), "Hematology", "inferred"),

    # Hormones — "hormone" or "Hormone"
    (re.compile(r"hormone", re.IGNORECASE), "Hormones", "inferred"),

    # Organ weights — "organ_weight" or "Organ_Weight"
    (re.compile(r"organ.?weight", re.IGNORECASE), "Organ Weight", "inferred"),

    # Body weight — "body_weight" or "Body_Weight" or "Body weight"
    (re.compile(r"body.?weight", re.IGNORECASE), "Body Weight", "inferred"),
]

# ---------------------------------------------------------------------------
# Backward-compatibility helpers
# ---------------------------------------------------------------------------
# The old 14-domain model used suffixed names like "body_weight_tox_study"
# and "body_weight_inferred".  base_domain() stripped the suffix.
# Now that platform + data_type are separate fields, base_domain() is a
# no-op identity function kept only because it's imported by:
#   methods_report.py, animal_report.py, pool_integrator.py, pool_orchestrator.py
# Those callers will be updated separately.

_DOMAIN_SUFFIX_RE = re.compile(r"(_tox_study|_inferred)$")


def base_domain(domain: str) -> str:
    """
    DEPRECATED — returns its input unchanged.

    Previously stripped _tox_study / _inferred suffixes from the monolithic
    domain string.  Now that platform and data_type are separate fields on
    FileFingerprint, this function is a no-op.  Kept for backward
    compatibility with callers in other modules.

    Args:
        domain: Any domain/platform string.

    Returns:
        The same string, unchanged.
    """
    if not domain:
        return domain
    # Still strip for backward compat — callers pass old-style domain strings
    # until they're migrated to use platform directly.
    return _DOMAIN_SUFFIX_RE.sub("", domain)


# Gene expression txt files are organ-prefixed (e.g., "Liver_PFHxSAm_Male_No0.txt").
# They're distinguished from other small txt files by having >500 data rows
# (probes/genes) and organ-prefixed filenames.
_GENE_EXPR_ORGAN_PATTERN = re.compile(
    r"^(Liver|Kidney|Lung|Heart|Brain|Thymus|Spleen|Adrenal|Testis|Ovary|Thyroid)",
    re.IGNORECASE,
)

# Sex detection patterns for txt/csv filenames (e.g., "male_body_weight.txt").
# Uses word boundary (\b) but also matches at start-of-string — filenames
# like "male_body_weight.txt" start with "male" directly, and \b treats
# the underscore as a word character.  So we also match at string boundaries.
_SEX_PATTERN = re.compile(r"(?:^|[\b_\-\s])(male|female)(?:[\b_\-\s\.]|$)", re.IGNORECASE)

# BM2 experiment name patterns for sex detection (e.g., "BodyWeightMale")
_BM2_SEX_PATTERN = re.compile(r"(Male|Female)", re.IGNORECASE)

# BM2 experiment name → platform mapping.  These are the experiment name
# prefixes used by BMDExpress 3 when exporting apical endpoint data.
# Includes both full BMDExpress names (e.g., "ClinicalChemistry") and
# abbreviated forms from the derived pivots' names (e.g., "clin_chem" →
# stripped to "clinchem").  Both forms are needed because _partition_by_domain
# and _filter_gene_expression strip underscores before matching.
#
# Values are Apical platform vocabulary strings (e.g., "Body Weight").
# The data_type for all bm2 apical data is "inferred" (bm2 = BMDExpress
# output from gap-filled data).
_BM2_PLATFORM_MAP: dict[str, str] = {
    "bodyweight": "Body Weight",
    "organweight": "Organ Weight",
    "clinicalchemistry": "Clinical Chemistry",
    "clinchem": "Clinical Chemistry",
    "hematology": "Hematology",
    "hormone": "Hormones",
    "tissueconcentration": "Tissue Concentration",
    "tissueconc": "Tissue Concentration",
    "clinicalobservation": "Clinical",
    "clinicalobs": "Clinical",
    "clinobs": "Clinical",
}

# Backward-compatibility alias — imported by pool_orchestrator.py and
# pool_integrator.py.  Maps to the old-style domain strings so those
# modules keep working until they're migrated.
_BM2_DOMAIN_MAP: dict[str, str] = {
    # .bm2 files are always produced from inferred (gap-filled) data,
    # so they map to _inferred domains.  The source-of-truth data
    # (with gaps) arrives as separate txt/csv files.
    "bodyweight": "body_weight_inferred",
    "organweight": "organ_weights_inferred",
    "clinicalchemistry": "clin_chem_inferred",
    "clinchem": "clin_chem_inferred",
    "hematology": "hematology_inferred",
    "hormone": "hormones_inferred",
    "tissueconcentration": "tissue_conc_inferred",
    "tissueconc": "tissue_conc_inferred",
    # Clinical observations are categorical, not BMD-modeled — no _inferred variant
    "clinicalobservation": "clinical_obs",
    "clinicalobs": "clinical_obs",
    "clinobs": "clinical_obs",
}


# ---------------------------------------------------------------------------
# LLM-based metadata deduction for .bm2 experiment names
# ---------------------------------------------------------------------------
# The BMDExpress data model stores clinical endpoints identically to gene
# expression probes — "Alanine aminotransferase" is a "probe", "SD0" (study
# day 0) is a "probe".  Experiment names like "female_clin_chem" or
# "Kidney_PFHxSAm_Male_No0" encode metadata that regex alone can't reliably
# extract (especially test article names and strain information).
#
# We use a cheap, fast LLM call (Haiku) to parse experiment names into
# structured metadata: sex, organ, species, strain, domain, and test article.
# This mirrors BMDExpress-3's own LlmMetadataService (Java-side) and uses
# the same controlled vocabulary from vocabulary.yml.

# Controlled vocabulary — mirrors BMDExpress-3's vocabulary.yml so the LLM
# targets canonical values that match the augmented ExperimentDescription schema.
_VOCAB = {
    "species": [
        "rat", "mouse", "human", "rabbit", "dog",
        "monkey", "zebrafish", "guinea pig", "hamster", "pig",
    ],
    "strains": {
        "rat": ["Sprague-Dawley", "Wistar", "Long-Evans", "Fischer 344", "Brown Norway"],
        "mouse": ["C57BL/6", "BALB/c", "CD-1", "FVB/N", "129", "DBA/2", "NOD", "SCID",
                  "B6C3F1", "B6D2F1"],
    },
    "sexes": ["male", "female", "both", "mixed", "NA"],
    "organs": [
        "adrenal", "blood", "bone", "brain", "colon", "heart", "intestine",
        "kidney", "liver", "lung", "muscle", "ovary", "pancreas", "prostate",
        "skin", "spleen", "stomach", "testes", "thymus", "thyroid", "uterus",
    ],
    # Platforms use the Apical platform vocabulary — these are the canonical
    # display names for experimental data categories.  data_type (tox_study,
    # inferred, gene_expression) is a separate concept not in this vocab.
    "platforms": [
        "Body Weight", "Organ Weight", "Clinical Chemistry",
        "Hematology", "Hormones", "Tissue Concentration",
        "Clinical", "gene_expression",
    ],
}

# Cache for LLM deduction results — keyed by experiment name string.
# Avoids redundant API calls when the same experiment names appear in
# multiple validation runs.  Persists for the process lifetime only.
_llm_cache: dict[str, dict] = {}


# Egress guard: prompts may only go to the walled NIEHS toxpipe gateway, never a
# publicly hosted model.  Mirrors APPROVED_LLM_HOSTS in rlm-bmdx's
# styling_export/llm_endpoints.py (bmdx-pipe does not import the app); the
# tests in tests/unit/test_llm_egress_guard.py keep the two in step.  Unset ANTHROPIC_BASE_URL is the dangerous case: the Anthropic SDK
# then silently falls back to the public api.anthropic.com.
_APPROVED_LLM_HOSTS = frozenset({"litellm.toxpipe.niehs.nih.gov"})


def _approved_llm_base_url() -> "str | None":
    """ANTHROPIC_BASE_URL if it names an approved https host, else None."""
    from urllib.parse import urlparse
    base = (os.environ.get("ANTHROPIC_BASE_URL") or "").strip()
    parsed = urlparse(base) if base else None
    if parsed and parsed.scheme == "https" and parsed.hostname in _APPROVED_LLM_HOSTS:
        return base
    return None


def _deduce_metadata_from_experiments(
    experiment_names: list[str],
    probe_ids_sample: list[str] | None = None,
    chip_info: dict | None = None,
) -> dict:
    """
    Use a fast LLM (Haiku) to extract structured metadata from experiment names.

    Given experiment names like ["female_clin_chem", "male_clin_chem"] or
    ["Kidney_PFHxSAm_Female_No0", "Liver_PFHxSAm_Male_No0"], the LLM
    returns structured JSON with:
      - sexes: list of sexes found across all experiments
      - organs: list of organs (for gene expression)
      - species: inferred species (from strain, chip, or naming conventions)
      - strain: inferred strain
      - platform: the Apical platform name or "gene_expression"
      - test_article: the chemical compound name if embedded in experiment names

    Falls back to regex-based detection if the LLM is unavailable or fails.

    Args:
        experiment_names:  List of experiment.name values from BMDProject JSON.
        probe_ids_sample:  Optional sample of probe/endpoint IDs (first 10) to
                           help the LLM distinguish clinical endpoints from genes.
        chip_info:         Optional chip metadata dict with provider, species, name.

    Returns:
        Dict with keys: sexes, organs, species, strain, platform, test_article.
        All values are strings or lists of strings; None if not detected.
    """
    if not experiment_names:
        return {}

    # Build a cache key from the experiment names
    cache_key = "|".join(sorted(experiment_names))
    if cache_key in _llm_cache:
        return _llm_cache[cache_key]

    # Build the prompt — modeled after BMDExpress-3's LlmMetadataService
    prompt = (
        "You extract experimental metadata from BMDExpress experiment names.\n"
        "Given the experiment names and optional context below, return ONLY a "
        "JSON object with these fields (use null if not determinable):\n\n"
        "  sexes       — list of sexes found (from vocabulary)\n"
        "  organs      — list of organs found (from vocabulary), or null\n"
        "  species     — single species string, or null\n"
        "  strain      — single strain string, or null\n"
        "  platform    — one of the platform values, or null\n"
        "  test_article — chemical/compound name if present, or null\n\n"
        "Valid values:\n"
        f"  species: {_VOCAB['species']}\n"
        f"  sexes: {_VOCAB['sexes']}\n"
        f"  organs: {_VOCAB['organs']}\n"
        f"  platforms: {_VOCAB['platforms']}\n"
        f"  strains by species: {_VOCAB['strains']}\n\n"
        "Rules:\n"
        "- Use vocabulary values above when there is a close match.\n"
        "- For test_article, extract the chemical/compound name; replace "
        "underscores with spaces.\n"
        "- If probe IDs are human-readable endpoint names (like 'Albumin', "
        "'Hematocrit', 'Heart'), this is a clinical/apical endpoint file, "
        "NOT gene expression.\n"
        "- If probe IDs look like gene symbols with numeric suffixes "
        "(like 'AADAC_7934', 'CYP1A1_12345'), this is gene expression.\n"
        "- 'SD0', 'SD5' are Study Day body weight measurements → platform = Body Weight.\n"
        "- Return ONLY valid JSON. No markdown, no explanation.\n\n"
        f"Experiment names: {experiment_names}\n"
    )

    if probe_ids_sample:
        prompt += f"Sample probe/endpoint IDs: {probe_ids_sample}\n"
    if chip_info and isinstance(chip_info, dict):
        # Include chip provider and species if available — helps distinguish
        # gene expression (BioSpyder, Affymetrix) from clinical endpoints.
        chip_summary = {
            k: v for k, v in chip_info.items()
            if k in ("provider", "species", "name") and v
        }
        if chip_summary:
            prompt += f"Chip/platform info: {chip_summary}\n"

    # Call Haiku via the Anthropic API — fast (~200ms) and cheap (~$0.0003)
    base_url = _approved_llm_base_url()
    if base_url is None:
        logger.warning(
            "LLM metadata deduction skipped: ANTHROPIC_BASE_URL is not the walled "
            "NIEHS gateway; using regex-based detection instead."
        )
        return {}

    try:
        import anthropic
        client = anthropic.Anthropic(base_url=base_url)
        response = client.messages.create(
            model=_gateway_model_name(_METADATA_MODEL),
            max_tokens=512,
            temperature=0.0,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = response.content[0].text.strip() if response.content else ""

        # Strip markdown code fences if present
        if raw.startswith("```"):
            first_nl = raw.index("\n") if "\n" in raw else 3
            raw = raw[first_nl + 1:]
            if raw.endswith("```"):
                raw = raw[:-3].strip()

        result = json.loads(raw)
        # Haiku sometimes returns a list of objects when there are multiple
        # experiments (e.g., gene expression with 4 organ×sex combos).
        # We expect a single dict — if we get a list, merge them.
        if isinstance(result, list):
            merged: dict = {}
            for item in result:
                if isinstance(item, dict):
                    for k, v in item.items():
                        if k not in merged or merged[k] is None:
                            merged[k] = v
                        elif isinstance(merged[k], list) and isinstance(v, list):
                            # Merge list values (e.g., sexes, organs)
                            merged[k] = sorted(set(merged[k] + v))
            result = merged
        if not isinstance(result, dict):
            logger.warning("LLM returned non-dict: %s", type(result))
            return {}
        _llm_cache[cache_key] = result
        logger.debug("LLM metadata for %s: %s", experiment_names[0], result)
        return result

    except Exception as e:
        logger.warning(
            "LLM metadata deduction failed for experiments %s: %s",
            experiment_names[:2], e,
        )
        # Fall back to empty dict — caller uses regex-based detection
        return {}


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


#: The model that reads a project's experiment names.  Canonical (hyphenated)
#: id; `_gateway_model_name` puts it in the convention the endpoint expects.
_METADATA_MODEL = "claude-haiku-4-5"


def _gateway_model_name(model: str) -> str:
    """The model id in the convention the configured endpoint expects.

    The walled gateway names versions with a dot (`claude-haiku-4.5`) while
    the canonical id is hyphenated (`claude-haiku-4-5`), and sending the wrong
    one is a 400 "Invalid model name".  Until now this module sent a dated id
    (`claude-haiku-4-5-20251001`) that the gateway does not serve at all, so
    every metadata reading here silently failed and fell back to the name
    patterns — which is why real BMDExpress projects carry so little.

    `ANTHROPIC_MODEL_MAP` ("src=dst,…") overrides, as elsewhere.  This mirrors
    `styling_export.llm_endpoints.resolve_model_name`, which this package
    cannot import: bmdx-pipe is the dependency, not the dependent.
    """
    for entry in (os.environ.get("ANTHROPIC_MODEL_MAP") or "").split(","):
        if "=" in entry:
            src, dst = entry.split("=", 1)
            if model == src.strip():
                return dst.strip()
    if not (os.environ.get("ANTHROPIC_BASE_URL") or "").strip():
        return model
    m = re.match(r"^(claude-\w+)-(\d+)-(\d+)$", model)
    return f"{m.group(1)}-{m.group(2)}.{m.group(3)}" if m else model


#: How many of a project's experiment names are read for their test article.
#: Real projects have a handful (one per organ × sex); a project with more is
#: read this far and no further, and says so.
_MAX_EXPERIMENTS_READ = 24


def _same_article(a: str, b: str) -> bool:
    """Whether two readings name the same test article.

    A chemical goes by more than one name — "PFHxSAm" is "Perfluorohexane
    sulfonamide" — and two spellings must never be read as two compounds,
    because that reading BLOCKS a study.  So the test leans toward "the same":
    equal ignoring case and punctuation, one contained in the other, or the
    shorter running through the longer in order (which is what an abbreviation
    does: p-f-h-x-s-a-m through perfluorohexanesulfonamide).

    Leaning this way can only hide a project that genuinely holds two
    chemicals whose names run through each other — which no pair of real
    chemical names does.  Leaning the other way would stop real work on a
    study that is perfectly sound, which is the worse mistake.
    """
    x = re.sub(r"[^a-z0-9]", "", a.lower())
    y = re.sub(r"[^a-z0-9]", "", b.lower())
    if not x or not y:
        return True
    if x == y or x in y or y in x:
        return True
    short, long = (x, y) if len(x) <= len(y) else (y, x)
    letters = iter(long)
    return all(c in letters for c in short)


def read_test_articles(
    experiment_names: list[str],
    probe_sample: list[str] | None = None,
    chip_info: dict | None = None,
) -> tuple[list[str], str]:
    """The test article(s) a project's experiment names speak of, and where
    that reading came from.

    Returns `(articles, basis)`.  `basis` is one of:
      "experiment_names_llm" — a language model read the names and found one
                               or more test articles;
      "none"                 — the names were read and carry no test article
                               (NIEHS-13's are `rat_4D_HE_No0`), so nothing
                               can be said from them;
      "unavailable"          — the names could not be read at all (the model
                               was unreachable), so nothing WAS said.

    The distinction between the last two matters: one is a finding, the other
    is a check that did not happen, and a page must not show them alike.

    Each distinct name is read on its own, so a project whose experiments name
    two chemicals yields two.  Two spellings of one chemical yield one
    (`_same_article`).
    """
    names = [n for n in dict.fromkeys(experiment_names) if n]
    if not names:
        return [], "unavailable"

    found: list[str] = []
    answered = 0
    for name in names[:_MAX_EXPERIMENTS_READ]:
        meta = _deduce_metadata_from_experiments([name], probe_sample, chip_info)
        if not meta:
            continue
        answered += 1
        article = meta.get("test_article")
        if not isinstance(article, str) or not article.strip():
            continue
        article = article.strip()
        if not any(_same_article(article, seen) for seen in found):
            found.append(article)

    if not answered:
        return [], "unavailable"
    return sorted(found), ("experiment_names_llm" if found else "none")


@dataclass
class FileFingerprint:
    """
    Extracted metadata from a single pool file, used for cross-validation.

    Every file in the pool — regardless of type (xlsx, txt, csv, bm2) —
    gets fingerprinted on addition.  The fingerprint captures enough
    structural information to detect overlaps and conflicts between files
    without re-reading the file contents.

    Fields:
      file_id       — UUID from upload (links back to _bm2_uploads/_data_uploads)
      filename      — original filename as uploaded
      file_type     — "xlsx", "txt", "csv", "bm2", or "pdf"
      tier          — precedence rank: 1=xlsx, 2=txt/csv, 3=bm2 (4: a PDF,
                      which is no tier of a platform)

      ts_added      — ISO 8601 timestamp when file entered the pool
      ts_filesystem — ISO 8601 file mtime from the OS (None if unavailable)
      ts_internal   — ISO 8601 date found inside file content:
                        xlsx: from "Key to Column Labels" metadata (column D)
                        bm2:  from BMDProject creation date field (if present)
                        txt/csv: None (no internal dates)

      study_number  — e.g., "C20022-01" (from xlsx data or bm2 metadata)
      species       — e.g., "Sprague Dawley" (from bm2 experiment names)
      sexes         — ["Male", "Female"] or ["Male"] etc.
      dose_groups   — sorted unique doses, e.g., [0, 0.15, 0.5, 1.4, 4, 12, 37, 111]
      dose_unit     — "mg/kg" if detectable

      platform      — Apical platform name ("Body Weight", "Clinical Chemistry",
                        etc.) or None for gene expression / unrecognized files
      data_type     — "tox_study", "inferred", "gene_expression", or
                      "sample_sheet" (sample_sheet: genomic sample → animal), or
                      "removal_reasons" (each animal's disposition; no platform), or
                      "study_facts" (study_facts: what no data file records,
                      stated in a workbook; no platform), or
                      "excluded_values" (excluded_values: the values the package
                      says were left out of the analysis; no platform), or,
                      of a PDF (pdf_data): "sample_sheet", "inhaled_dose",
                      "tissue_concentration", or "document" (not read)
      endpoint_names — e.g., ["SD0", "SD5"] or ["Liver Weight Absolute", ...]
      animal_ids    — e.g., ["101", "102", ...] — for cross-tier count comparison
      n_animals_by_dose — {0.0: 10, 4.0: 8, ...} — animals per dose group

      organ         — e.g., "Liver", "Kidney" (for gene expression files)
      gene_count    — number of probes/genes (for gene expression .txt and .bm2)
    """

    file_id: str
    filename: str
    file_type: str
    tier: int

    # Timestamps — for evaluating data truth precedence
    ts_added: str
    ts_filesystem: str | None = None
    ts_internal: str | None = None

    # Study structural fingerprint
    study_number: str | None = None
    species: str | None = None
    sexes: list[str] = field(default_factory=list)
    dose_groups: list[float] = field(default_factory=list)
    dose_unit: str | None = None

    # Endpoint coverage — platform is the Apical vocabulary name (e.g.,
    # "Body Weight"), data_type distinguishes tox_study vs inferred vs
    # gene_expression.  Together they replace the old monolithic domain string.
    platform: str | None = None
    data_type: str | None = None
    endpoint_names: list[str] = field(default_factory=list)
    animal_ids: list[str] = field(default_factory=list)
    n_animals_by_dose: dict[float, int] = field(default_factory=dict)

    # Study-file detection — True when the xlsx has the two-tab NTP structure:
    # "Key to Column Labels" + "Data" sheets.  Study files are authoritative
    # for doses and animal roster; bm2 files are authoritative for BMD results.
    is_study_file: bool = False

    # Selection groups found in the xlsx "Selection" column (e.g., "Core Animals",
    # "Biosampling Animals").  Used to filter to core animals for the report.
    selection_groups: list[str] = field(default_factory=list)

    # Animals per dose group per selection group.  Outer key is dose, inner
    # maps selection label → set of animal IDs.  Enables detecting which
    # dose groups lost animals (dead before terminal sacrifice).
    animals_by_dose_selection: dict[float, dict[str, list[str]]] = field(default_factory=dict)

    # Core animals per dose × sex — the reference roster for dead-animal
    # detection.  Only populated for study xlsx files with a "Selection"
    # column.  Structure: {dose → {"Male": [aids], "Female": [aids]}}.
    core_animals_by_dose_sex: dict[float, dict[str, list[str]]] = field(default_factory=dict)

    # Each animal's dose, and its sex where the file says (a long-format
    # file's Sex column, a .bm2 experiment named for one sex): what the study
    # structure checks the file against (study_structure).
    animal_doses: dict[str, float] = field(default_factory=dict)
    animal_sexes: dict[str, str] = field(default_factory=dict)

    # The study workbook a txt/csv was written from (a pivot's sidecar
    # "source", a CSV's "# Source:" line); None for an original file.
    derived_from: str | None = None

    # The file's contents as one short value (sha256, first 16 hex), or None
    # when it could not be read.  Two files of one content_hash are the same
    # data under two names — the one duplication a structural comparison
    # cannot prove and the one that would be combined twice.
    content_hash: str | None = None

    # What the CHECK read this file as, before anyone said otherwise.  Kept
    # apart from `platform`/`data_type`, which a person's statement overwrites
    # (pipeline.classifications): without it a correction erases the thing it
    # is a correction OF, and nothing can say whose word a classification is.
    detected_platform: str | None = None
    detected_data_type: str | None = None

    # What a BMDExpress project calls its experiments, kept whatever the
    # project holds.  Apical projects used to lose these (endpoint_names keeps
    # the probe names instead), so nothing could be said about what a project
    # was of.
    experiment_names: list[str] = field(default_factory=list)

    # The test article(s) the experiment names speak of, and where that
    # reading came from: "experiment_names_llm" (a language model read the
    # names), "experiment_names_regex" (a name pattern), or "none" (the names
    # carry no test article, so the application cannot tell).  More than one
    # means the project holds another study's data.
    test_articles: list[str] = field(default_factory=list)
    test_article_basis: str | None = None

    # What a non-genomic BMDExpress project holds, analysis by analysis
    # (bm2_contents.analyses): each benchmark dose analysis with the study
    # number its experiment's name begins with, its endpoints, and the kind
    # of each as the project's own category analysis names it.  [] for any
    # other file and for a genomic project.
    bm2_analyses: list[dict] = field(default_factory=list)

    # Long-format flag — True when a txt/csv file has NTP long format
    # (one row per animal × observation, with Concentration/Animal ID/Sex
    # columns).  These need conversion to wide format before integration.
    is_long_format: bool = False

    # Transcriptomics-specific
    organ: str | None = None
    gene_count: int | None = None


@dataclass
class ValidationIssue:
    """
    A single discrepancy or coverage gap found during cross-validation.

    severity levels:
      "error"   — structural conflict requiring user resolution
                  (e.g., dose groups differ between xlsx and txt)
      "warning" — coverage gap or potential issue
                  (e.g., no bm2 analysis for a domain that has txt data)
      "info"    — informational note, no action needed
                  (e.g., xlsx exists but not all domains have txt/csv)

    issue_type values:
      "dose_mismatch"         — dose_groups differ across tiers in the same domain
      "animal_count_mismatch" — n_animals_by_dose differ (animals added or removed)
      "missing_tier"          — a domain is missing one or more expected tiers
      "redundant_files"       — two files have identical structural fingerprints
      "endpoint_mismatch"     — endpoint names don't match across tiers
      "sex_mismatch"          — sex coverage differs between tiers
    """

    severity: str
    platform: str
    issue_type: str
    message: str
    files_involved: list[str]
    suggested_precedence: str | None = None
    details: dict = field(default_factory=dict)


@dataclass
class ValidationReport:
    """
    Full cross-validation report for a session's file pool.

    coverage_matrix maps domain → { "xlsx": file_id|None, "txt_csv": [file_ids], "bm2": file_id|None }.
    The txt_csv tier can have multiple files because apical data is split by sex
    (e.g., male_body_weight.txt + female_body_weight.txt).

    is_complete is True only if every domain that has any tier also has all
    applicable tiers.  Gene expression typically has no xlsx.
    """

    dtxsid: str
    run_at: str
    file_count: int
    fingerprints: dict[str, dict]         # file_id → fingerprint as dict
    issues: list[dict]                     # list of ValidationIssue as dicts
    coverage_matrix: dict[str, dict]       # domain → tier → file_id(s)
    is_complete: bool


# ---------------------------------------------------------------------------
# Domain detection
# ---------------------------------------------------------------------------


def detect_platform_and_type(
    filename: str,
    file_type: str,
    file_size: int = 0,
    endpoint_names: list[str] | None = None,
) -> tuple[str | None, str | None]:
    """
    Infer the platform and data_type from a filename using NTP naming conventions.

    Checks filename against a prioritized list of regex patterns.  More
    specific patterns (Tissue Concentration, Clinical Observations) are
    checked before generic ones (Body Weight) to avoid false matches.

    For large txt files (>100KB) with organ-prefixed names (e.g.,
    "Liver_PFHxSAm_Male_No0.txt"), returns (None, "gene_expression") —
    these are transcriptomic microarray data, not apical endpoint tables.

    Args:
        filename:       Original filename as uploaded.
        file_type:      "xlsx", "txt", "csv", or "bm2".
        file_size:      File size in bytes (used for gene expression heuristic).
        endpoint_names: Parsed endpoint/row labels (not used currently, reserved
                        for future content-based detection).

    Returns:
        Tuple of (platform, data_type).  platform is an Apical vocabulary
        string like "Body Weight" or None for gene expression / unrecognized.
        data_type is "tox_study", "inferred", or "gene_expression", or None
        if unrecognized.
    """
    # Check named patterns first — covers most NTP file naming conventions
    for pattern, platform, data_type in _PLATFORM_PATTERNS:
        if pattern.search(filename):
            return (platform, data_type)

    # Gene expression heuristic for organ-prefixed txt files.
    # NTP transcriptomics data is named like "Liver_PFHxSAm_Male_No0.txt"
    # and is typically 500KB-1MB (thousands of probes × dozens of animals).
    # We require >100KB to avoid matching small organ weight txt files.
    if file_type in ("txt", "csv") and file_size > 100_000:
        if _GENE_EXPR_ORGAN_PATTERN.match(filename):
            return (None, "gene_expression")

    return (None, None)


def detect_domain(filename: str, file_type: str, file_size: int = 0,
                  endpoint_names: list[str] | None = None) -> str | None:
    """
    DEPRECATED backward-compatibility wrapper around detect_platform_and_type().

    Returns a combined domain string in the old format (e.g.,
    "body_weight_inferred", "gene_expression") for callers that haven't
    been migrated yet.  Imported by: animal_report.py, pool_orchestrator.py.

    Args:
        filename:       Original filename as uploaded.
        file_type:      "xlsx", "txt", "csv", or "bm2".
        file_size:      File size in bytes (used for gene expression heuristic).
        endpoint_names: Parsed endpoint/row labels (reserved for future use).

    Returns:
        Old-style domain string or None if unrecognized.
    """
    platform, data_type = detect_platform_and_type(
        filename, file_type, file_size, endpoint_names,
    )
    return _platform_type_to_domain(platform, data_type)


def _platform_type_to_domain(
    platform: str | None,
    data_type: str | None,
) -> str | None:
    """
    Convert a (platform, data_type) pair back to the old monolithic domain string.

    This is a backward-compatibility helper used by detect_domain() and
    detect_domain_from_bm2() to produce old-style strings for callers that
    haven't been migrated.  Will be removed once all callers use platform
    + data_type directly.

    The mapping reverses _PLATFORM_PATTERNS:
        ("Body Weight", "tox_study")   → "body_weight_tox_study"
        ("Body Weight", "inferred")    → "body_weight_inferred"
        (None, "gene_expression")      → "gene_expression"
        ("Clinical", *)   → "clinical_obs"

    Args:
        platform:  Apical platform name or None.
        data_type: "tox_study", "inferred", or "gene_expression", or None.

    Returns:
        Old-style domain string, or None if both inputs are None.
    """
    if platform is None and data_type is None:
        return None
    if data_type == "gene_expression":
        return "gene_expression"

    # Map platform display names to old-style base domain slugs
    _PLATFORM_TO_SLUG: dict[str, str] = {
        "Body Weight": "body_weight",
        "Organ Weight": "organ_weights",
        "Clinical Chemistry": "clin_chem",
        "Hematology": "hematology",
        "Hormones": "hormones",
        "Tissue Concentration": "tissue_conc",
        "Clinical": "clinical_obs",
    }

    slug = _PLATFORM_TO_SLUG.get(platform or "", platform or "unknown")

    # Clinical observations has no _inferred/_tox_study variant in old model
    if slug == "clinical_obs":
        return "clinical_obs"
    if data_type:
        return f"{slug}_{data_type}"
    return slug


def detect_platform_and_type_from_bm2(
    experiment_names: list[str],
) -> tuple[str | None, str | None]:
    """
    Infer (platform, data_type) from BMDExpress experiment names.

    BMDExpress 3 names experiments like "BodyWeightMale", "OrganWeightFemale",
    "HematologyMale", etc.  We normalize to lowercase and strip sex suffixes
    to match against _BM2_PLATFORM_MAP.

    For gene expression .bm2 files, the experiment names reference individual
    probes/genes rather than named endpoints — these have thousands of
    experiments, which is the distinguishing heuristic.

    All bm2 apical data has data_type="inferred" because bm2 files are
    always produced from gap-filled data.

    Args:
        experiment_names: List of experiment.name values from the BMDProject JSON.

    Returns:
        Tuple of (platform, data_type).  Gene expression → (None, "gene_expression").
        Apical → (platform_name, "inferred").  Unrecognized → (None, None).
    """
    if not experiment_names:
        return (None, None)

    # Gene expression bm2 files have thousands of "experiments" (one per probe).
    # Apical bm2 files have at most ~50 (endpoints × sexes).
    if len(experiment_names) > 200:
        return (None, "gene_expression")

    # Normalize the first experiment name: lowercase, strip sex suffix
    name = experiment_names[0].lower()
    # Remove trailing "male" or "female"
    name = re.sub(r"(male|female)$", "", name).strip()
    # Remove underscores, spaces, hyphens for fuzzy matching
    name_normalized = re.sub(r"[_\s\-]", "", name)

    for prefix, platform in _BM2_PLATFORM_MAP.items():
        if name_normalized.startswith(prefix):
            return (platform, "inferred")

    return (None, None)


def detect_domain_from_bm2(experiment_names: list[str]) -> str | None:
    """
    DEPRECATED backward-compatibility wrapper around detect_platform_and_type_from_bm2().

    Returns an old-style domain string for callers that haven't been
    migrated.  Imported by pool_orchestrator.py (indirectly via detect_domain).

    Args:
        experiment_names: List of experiment.name values from the BMDProject JSON.

    Returns:
        Old-style domain string or None if unrecognized.
    """
    platform, data_type = detect_platform_and_type_from_bm2(experiment_names)
    return _platform_type_to_domain(platform, data_type)


# ---------------------------------------------------------------------------
# Sex detection helpers
# ---------------------------------------------------------------------------


def _detect_sex_from_filename(filename: str) -> list[str]:
    """
    Extract sex indicators from a filename.

    NTP txt/csv files encode sex in the filename: "male_body_weight.txt",
    "female_clin_chem.txt".  Returns the list of sexes found (["Male"],
    ["Female"], or [] if neither is detected).

    Args:
        filename: The original filename.

    Returns:
        List of sex strings with title case (e.g., ["Male"]).
    """
    matches = _SEX_PATTERN.findall(filename)
    return sorted(set(m.title() for m in matches))


def _detect_sexes_from_bm2_experiments(experiment_names: list[str]) -> list[str]:
    """
    Extract sex indicators from BMDExpress experiment names.

    Experiment names encode sex as a suffix: "BodyWeightMale",
    "HematologyFemale".  Returns the unique sexes found.

    Args:
        experiment_names: List of experiment.name values from BMDProject JSON.

    Returns:
        Sorted list of sex strings (e.g., ["Female", "Male"]).
    """
    sexes = set()
    for name in experiment_names:
        matches = _BM2_SEX_PATTERN.findall(name)
        for m in matches:
            sexes.add(m.title())
    return sorted(sexes)


# ---------------------------------------------------------------------------
# Timestamp helpers
# ---------------------------------------------------------------------------


def _get_filesystem_timestamp(path: str) -> str | None:
    """
    Get the file's modification time as an ISO 8601 string.

    Returns None if the file doesn't exist or stat fails.

    Args:
        path: Absolute path to the file on disk.

    Returns:
        ISO 8601 timestamp string or None.
    """
    try:
        mtime = os.path.getmtime(path)
        return datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()
    except OSError:
        return None


# ---------------------------------------------------------------------------
# Fingerprint extractors — one per file type
# ---------------------------------------------------------------------------


def fingerprint_xlsx(
    file_id: str,
    filename: str,
    path: str,
    ts_added: str,
) -> FileFingerprint:
    """
    Extract study metadata + animal/dose structure from an NTP study workbook.

    The workbook is read by study_workbook.read_study_workbook, which finds
    every column by name and smooths over the published layouts (a missing Sex
    column filled from the title, "Study Number" for "NTP Study Number").  From
    the Key sheet: study number, date, dose unit.  From the Data sheet: doses,
    sexes, animals per dose, selection groups (core / biosampling), the core
    animals per dose and sex, and the endpoint columns.

    Args:
        file_id:   UUID from upload.
        filename:  Original filename as uploaded.
        path:      Absolute path to the xlsx file on disk.
        ts_added:  ISO 8601 timestamp when the file entered the pool.

    Returns:
        FileFingerprint with extracted study metadata, doses, animals, endpoints.
    """
    from .study_workbook import read_study_workbook

    fp = FileFingerprint(
        file_id=file_id,
        filename=filename,
        file_type="xlsx",
        tier=TIER_XLSX,
        ts_added=ts_added,
        ts_filesystem=_get_filesystem_timestamp(path),
    )

    # --- The study facts workbook (study_facts) ---
    # Not data of a platform and not a study workbook: what no data file
    # records, stated in a file.  Recognized by its sheet, never by its name.
    # Each stated fact is one of its "endpoint_names", so what it says is part
    # of what a dataset is built from (workflow.integration_basis).
    from .study_facts import DATA_TYPE as _FACTS, is_study_facts_file, read_study_facts
    if is_study_facts_file(path):
        facts, _problems = read_study_facts(path)
        fp.platform, fp.data_type = None, _FACTS
        fp.endpoint_names = [f"{k}={v}" for k, v in sorted(facts.items())]
        return fp

    # --- The report definition workbook (report_definition) ---
    # Which sections the report has, stated in a file.  Recognized by its
    # sheet, never by its name.  It is no data: nothing is combined from it,
    # so it has no "endpoint_names" (a dataset is not built from it).
    from .report_definition import DATA_TYPE as _DEFINITION, is_report_definition_file
    if is_report_definition_file(path):
        fp.platform, fp.data_type = None, _DEFINITION
        return fp

    file_size = os.path.getsize(path) if os.path.exists(path) else 0
    fp.platform, fp.data_type = detect_platform_and_type(filename, "xlsx", file_size)

    wb = read_study_workbook(path)

    # --- Detect study file by sheet structure ---
    # NTP study xlsx files always have exactly two tabs: "Key to Column Labels"
    # and "Data".  This is more reliable than filename patterns for identifying
    # the authoritative study data source.
    fp.is_study_file = wb.is_study_file

    # --- CONTENT/PROVENANCE classification (ADR-0017), increment 1 ---
    # A study-file xlsx IS the raw study-team source of truth — `tox_study` — by
    # its OWN content (the Key+Data sheet structure above), not its filename. The
    # filename detection above mislabels NIEHS-native names like
    # "..._Organ_Weight_Data.xlsx" as `inferred` for lack of a `_truth` token.
    # Platform (from filename) is left as detected; only the data_type
    # provenance is corrected. Non-study xlsx keep the filename-derived data_type.
    if fp.is_study_file and wb.is_removal_reasons:
        # Each animal's disposition and removal day (the study structure's):
        # the animals are fingerprinted for the roster checks, no platform.
        fp.platform, fp.data_type = None, "removal_reasons"
    elif fp.is_study_file:
        fp.data_type = "tox_study"
    else:
        # The study's sample sheet (sample_sheet): which animal each genomic
        # sample came from.  Not data of any platform.
        from .sample_sheet import is_sample_sheet
        if is_sample_sheet(path):
            fp.platform, fp.data_type = None, "sample_sheet"
            return fp

    fp.study_number = wb.study_number
    fp.ts_internal = wb.date
    fp.dose_unit = wb.dose_unit

    doses_set: set[float] = set()
    sexes_set: set[str] = set()
    animal_ids_set: set[str] = set()
    animals_per_dose: dict[float, set[str]] = {}
    # Animals per dose × selection group ("Core Animals" vs "Biosampling
    # Animals"): enables filtering to core animals and detecting which dose
    # groups lost animals.
    animals_by_dose_sel: dict[float, dict[str, set[str]]] = {}
    selections_set: set[str] = set()
    # Core animals by dose × sex for dead-animal detection.  "Core Animals" is
    # the NTP designation for animals intended for terminal sacrifice (vs
    # "Biosampling Animals").  Without a Selection column, every animal is core.
    core_by_dose_sex: dict[float, dict[str, set[str]]] = {}
    has_selection = wb.col("Selection") is not None

    for ob in wb.observations():
        animal_ids_set.add(ob.animal_id)
        if ob.sex:
            sexes_set.add(ob.sex)
            fp.animal_sexes.setdefault(ob.animal_id, ob.sex)
        if ob.dose is None:
            continue
        fp.animal_doses.setdefault(ob.animal_id, ob.dose)
        doses_set.add(ob.dose)
        animals_per_dose.setdefault(ob.dose, set()).add(ob.animal_id)
        if ob.selection:
            selections_set.add(ob.selection)
            animals_by_dose_sel.setdefault(ob.dose, {}).setdefault(ob.selection, set()).add(ob.animal_id)
        is_core = ob.selection == "Core Animals" or not has_selection
        if is_core and ob.sex:
            core_by_dose_sex.setdefault(ob.dose, {}).setdefault(ob.sex, set()).add(ob.animal_id)

    fp.dose_groups = sorted(doses_set)
    fp.sexes = sorted(sexes_set)
    fp.animal_ids = sorted(animal_ids_set)
    # Unique animals per dose (a workbook has a row per animal per observation).
    fp.n_animals_by_dose = {
        dose: len(aids) for dose, aids in sorted(animals_per_dose.items())
    }
    fp.selection_groups = sorted(selections_set)
    fp.animals_by_dose_selection = {
        dose: {sel: sorted(aids) for sel, aids in sel_map.items()}
        for dose, sel_map in sorted(animals_by_dose_sel.items())
    }
    # Core animals by dose × sex — the authoritative roster for dead-animal
    # footnotes.
    fp.core_animals_by_dose_sex = {
        dose: {sex: sorted(aids) for sex, aids in sex_map.items()}
        for dose, sex_map in sorted(core_by_dose_sex.items())
    }
    fp.endpoint_names = [] if fp.data_type == "removal_reasons" else sorted(wb.endpoints)
    return fp


def fingerprint_txt_csv(
    file_id: str,
    filename: str,
    path: str,
    file_type: str,
    ts_added: str,
) -> FileFingerprint:
    """
    Parse the BMDExpress-importable pivot-table format.

    NTP txt/csv files are transposed tables where:
      Row 1: Animal IDs (tab- or comma-separated), first cell blank or label
      Row 2: Dose concentrations per animal (same column order as row 1)
      Row 3+: Endpoint measurements — first cell is the endpoint name,
              remaining cells are values per animal

    For gene expression files (Liver_PFHxSAm_Male_No0.txt), row 1 has
    "Something" then plate-prefixed sample IDs, row 2 has "Doses" then
    concentrations, and rows 3+ are probe/gene expression values.

    Args:
        file_id:    UUID from upload.
        filename:   Original filename as uploaded.
        path:       Absolute path to the txt/csv file on disk.
        file_type:  "txt" or "csv" (determines separator character).
        ts_added:   ISO 8601 timestamp when the file entered the pool.

    Returns:
        FileFingerprint with doses, animal IDs, endpoints, sex, and domain.
    """
    fp = FileFingerprint(
        file_id=file_id,
        filename=filename,
        file_type=file_type,
        tier=TIER_TXT_CSV,
        ts_added=ts_added,
        ts_filesystem=_get_filesystem_timestamp(path),
    )

    # Detect sex from filename — NTP convention: "male_body_weight.txt"
    fp.sexes = _detect_sex_from_filename(filename)

    file_size = os.path.getsize(path) if os.path.exists(path) else 0
    fp.platform, fp.data_type = detect_platform_and_type(filename, file_type, file_size)

    separator = "," if file_type == "csv" else "\t"

    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except Exception as e:
        logger.warning("Could not read %s: %s", filename, e)
        return fp

    # --- The package's excluded values (excluded_values, ADR-0037) ---
    # Not data of a platform: the values the package says were left out of the
    # analysis.  The animals it names are fingerprinted (the file check
    # compares them with the study), and each row is one of its
    # "endpoint_names", so what the file says is part of what a dataset is
    # built from (workflow.integration_basis).
    from .excluded_values import DATA_TYPE as _EXCLUDED, is_excluded_values_file, read_excluded_values
    if is_excluded_values_file(path):
        values, _problems = read_excluded_values(path)
        fp.platform, fp.data_type, fp.sexes = None, _EXCLUDED, []
        fp.animal_ids = sorted({v.animal_id for v in values})
        fp.endpoint_names = [v.key() for v in values]
        return fp

    # Strip trailing whitespace, skip empty lines, and skip metadata comment
    # lines (# Provider:, # Platform:, # Data Type:) prepended by the pivot
    # conversion step.  These headers are for Java's ExperimentDescriptionParser
    # — they must not be treated as data rows during fingerprinting.
    lines = [ln.rstrip("\n\r") for ln in lines
             if ln.strip() and not ln.startswith("#")]
    if len(lines) < 2:
        return fp

    # ----- Detect long format (NTP study data) vs wide format (BMDExpress) -----
    # Long format: header row has named columns like "NTP Study Number",
    # "Concentration", "Animal ID", "Sex".  Each data row is one observation.
    # Wide format: row 1 = animal IDs, row 2 = doses, rows 3+ = endpoints.
    row1_cells = lines[0].split(separator)
    row1_lower = {c.strip().lower() for c in row1_cells}

    # Detect long format by checking for characteristic column names
    _LONG_FORMAT_MARKERS = {"concentration", "animal id", "sex"}
    is_long_format = _LONG_FORMAT_MARKERS.issubset(row1_lower)

    if is_long_format:
        fp.is_long_format = True
        # --- Long-format parsing (source-of-truth _tox_study.csv files) ---
        # Parse header → column indices, then extract doses, animal IDs,
        # sexes, and endpoint names from the data rows.
        header = [c.strip() for c in row1_cells]
        header_lower = [h.lower() for h in header]

        # Find key column indices
        dose_col = header_lower.index("concentration")
        animal_col = header_lower.index("animal id")
        sex_col = header_lower.index("sex") if "sex" in header_lower else None

        # Endpoint columns: everything after the metadata columns.
        # Known metadata columns that are NOT endpoints.
        _META_COLS = {
            "ntp study number", "concentration", "animal id", "sex",
            "selection", "observation day", "terminal flag",
            # Clinical observations metadata
            "observation", "site", "modifier", "severity",
        }
        endpoint_cols = [
            i for i, h in enumerate(header_lower)
            if h not in _META_COLS and h
        ]

        doses_set: set[float] = set()
        animal_ids_set: set[str] = set()
        sexes_set: set[str] = set()
        dose_animal_map: dict[float, set[str]] = {}
        endpoint_names_set: set[str] = set()

        for line in lines[1:]:
            cells = line.split(separator)
            if len(cells) <= max(dose_col, animal_col):
                continue

            # Dose
            try:
                dose_val = float(cells[dose_col].strip())
                doses_set.add(dose_val)
                aid = cells[animal_col].strip()
                if aid:
                    animal_ids_set.add(aid)
                    dose_animal_map.setdefault(dose_val, set()).add(aid)
                    fp.animal_doses.setdefault(aid, dose_val)
            except (ValueError, TypeError, IndexError):
                continue

            # Sex
            if sex_col is not None and sex_col < len(cells):
                s = cells[sex_col].strip()
                if s:
                    sexes_set.add(s.title())
                    fp.animal_sexes.setdefault(aid, s.title())

        fp.dose_groups = sorted(doses_set)
        fp.animal_ids = sorted(animal_ids_set)
        fp.n_animals_by_dose = {
            dose: len(aids) for dose, aids in sorted(dose_animal_map.items())
        }

        # Override sex detection with actual data (more reliable than filename)
        if sexes_set:
            fp.sexes = sorted(sexes_set)

        # Endpoint names from the non-metadata columns
        fp.endpoint_names = [header[i] for i in endpoint_cols]

        return fp

    # ----- Wide-format parsing (BMDExpress input files) -----
    # Row 1: animal IDs (first cell is blank or a label like "Something")
    # Skip the first cell (it's a label column), rest are animal IDs
    animal_ids = [c.strip() for c in row1_cells[1:] if c.strip()]
    fp.animal_ids = sorted(set(animal_ids))

    # Row 2: dose concentrations per animal
    row2_cells = lines[1].split(separator)
    doses_raw = row2_cells[1:]  # skip label cell
    doses_set: set[float] = set()
    # Map dose → set of animal IDs for n_animals_by_dose
    dose_animal_map: dict[float, set[str]] = {}
    for i, d in enumerate(doses_raw):
        try:
            dose_val = float(d.strip())
            doses_set.add(dose_val)
            if i < len(animal_ids):
                if dose_val not in dose_animal_map:
                    dose_animal_map[dose_val] = set()
                dose_animal_map[dose_val].add(animal_ids[i])
                fp.animal_doses.setdefault(animal_ids[i], dose_val)
        except (ValueError, TypeError):
            pass

    fp.dose_groups = sorted(doses_set)
    fp.n_animals_by_dose = {
        dose: len(aids) for dose, aids in sorted(dose_animal_map.items())
    }

    # Row 3+: endpoint names (first cell of each row)
    endpoint_names = []
    for line in lines[2:]:
        cells = line.split(separator)
        if cells and cells[0].strip():
            endpoint_names.append(cells[0].strip())
    fp.endpoint_names = endpoint_names

    # Gene expression detection — large files with many rows are probes/genes.
    # Only apply if filename-based detection didn't already assign a platform
    # (e.g., clinical_obs files can have 300+ observation types but aren't GE).
    if len(endpoint_names) > 200 and fp.platform is None:
        fp.data_type = "gene_expression"
        fp.gene_count = len(endpoint_names)
        # Extract organ from filename for gene expression files
        organ_match = _GENE_EXPR_ORGAN_PATTERN.match(filename)
        if organ_match:
            fp.organ = organ_match.group(1).title()

    return fp


def _extract_probe_ids(experiment: dict) -> list[str]:
    """
    Extract probe/endpoint IDs from a BMDExpress experiment.

    In the BMDProject JSON, probeResponses live on the experiment (not on
    each treatment).  Each probeResponse has a 'probe' field that is either:
      - A dict with an 'id' key (e.g., {"@type": "Probe", "id": "SD0"})
      - A stringified dict (Jackson serialization artifact)
      - An integer @ref (forward reference to another object)

    For apical endpoints, probe IDs are human-readable names like
    "Alanine aminotransferase", "SD0", "Heart", "Hematocrit".
    For gene expression, they're gene symbols like "AADAC_7934".

    Args:
        experiment: A doseResponseExperiment dict from the BMDProject JSON.

    Returns:
        List of probe ID strings.
    """
    probe_ids = []
    for pr in experiment.get("probeResponses", []):
        probe = pr.get("probe")
        if isinstance(probe, dict):
            probe_ids.append(str(probe.get("id", "")))
        elif isinstance(probe, str):
            # Jackson sometimes serializes nested objects as strings
            try:
                import ast
                probe_dict = ast.literal_eval(probe)
                if isinstance(probe_dict, dict):
                    probe_ids.append(str(probe_dict.get("id", "")))
                else:
                    probe_ids.append(probe)
            except (ValueError, SyntaxError):
                probe_ids.append(probe)
        elif isinstance(probe, int):
            # @ref — can't resolve without the full object graph
            probe_ids.append(f"@ref:{probe}")
    return probe_ids


def _extract_chip_info(experiment: dict) -> dict | None:
    """
    Extract chip/platform metadata from a BMDExpress experiment.

    The 'chip' field on doseResponseExperiment is either:
      - A dict with provider, species, name, geoName fields
        (e.g., {"provider": "BioSpyder", "species": "Rattus norvegicus",
                "name": "S1500_Plus_Rat"})
      - An integer @ref (when the same chip is shared across experiments)
      - None / null (for shoehorned clinical endpoint data)

    Returns None if chip info is unavailable or is just an @ref.

    Args:
        experiment: A doseResponseExperiment dict from the BMDProject JSON.

    Returns:
        Dict with provider, species, name keys, or None.
    """
    chip = experiment.get("chip")
    if isinstance(chip, dict):
        return {
            "provider": chip.get("provider"),
            "species": chip.get("species"),
            "name": chip.get("name") or chip.get("geoName"),
        }
    return None


def _is_transcriptomic_chip(chip_info: dict | None) -> bool:
    """True for a real expression platform (BioSpyder, Affymetrix, …).

    BMDExpress gives apical/"non-genomic" projects a placeholder chip whose
    provider and name are "generic"; those (and a missing chip) are False."""
    if not chip_info:
        return False
    provider = str(chip_info.get("provider") or "").strip().lower()
    name = str(chip_info.get("name") or "").strip().lower()
    return bool(provider) and provider != "generic" and name != "generic"


def _export_and_cache_bm2_json(path: str) -> dict | None:
    """Deserialize a .bm2 via the Java ExportBm2 helper and store it in the LMDB
    cache.  Returns None (and logs) if Java is unavailable or the export fails —
    the caller then falls back to a partial fingerprint."""
    import tempfile

    import orjson

    from . import bm2_cache
    from .apical_report import export_bm2

    tmp_json = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
            tmp_json = tmp.name
        export_bm2(path, tmp_json, "NONE")
        with open(tmp_json, "rb") as f:
            bm2_json = orjson.loads(f.read())
        bm2_cache.put_json(path, bm2_json)
        return bm2_json
    except Exception as e:
        logger.warning("Could not export %s for content classification: %s", path, e)
        return None
    finally:
        if tmp_json and os.path.exists(tmp_json):
            os.unlink(tmp_json)


#: The kind of a synthetic-null BMDExpress analysis: the null data generated
#: from a tissue's control animals and analyzed with the study's parameters,
#: from which the empirical false discovery rate is counted (NIEHS-12, 13
#: Appendix D.2).  Not data of the study's animals.
EFDR_NULL = "efdr_null"
_NULL_EXPERIMENT = re.compile(r"^Imputed-Data_\d+$")


def is_synthetic_null(experiment_names: list[str]) -> bool:
    """Whether a project's experiments are synthetic null data: every one is
    named as the null-data generator names them (``Imputed-Data_<n>``), and
    there are several.  One experiment so named decides nothing."""
    names = [n for n in experiment_names if n]
    return len(names) >= 2 and all(_NULL_EXPERIMENT.match(n) for n in names)


def fingerprint_bm2(
    file_id: str,
    filename: str,
    path: str,
    ts_added: str,
    bm2_json: dict | None = None,
) -> FileFingerprint:
    """
    Extract metadata from a BMDExpress 3 .bm2 file's JSON representation.

    The BMDProject JSON (from Java export or LMDB cache) stores all data in
    a uniform schema regardless of data type.  The structure is:

      BMDProject
        doseResponseExperiments[]       — one per sex×domain (apical) or
                                          one per organ×sex (gene expression)
          name: str                     — e.g., "female_clin_chem", "Kidney_PFHxSAm_Male_No0"
          chip: dict|int|null           — platform info (BioSpyder, Affymetrix, or null)
          experimentDescription: dict|null — augmented metadata (null in current files)
          treatments[]                  — ONE PER ANIMAL (not per dose group)
            name: str                   — animal ID ("101", "Plate5-116")
            dose: float                 — dose assigned to this animal
          probeResponses[]              — the endpoints or genes
            probe: {id: str}            — endpoint name or gene probe ID
            responses: [float]          — one value per animal (same order as treatments)

    Clinical endpoints are "shoehorned" into this gene-expression schema:
      - "Alanine aminotransferase" is a "probe"
      - "SD0" (study day 0 body weight) is a "probe"
      - The category analysis uses "DEFINED-Category File-Non-genomic 5 day end points"
        where GO terms would normally go

    This function extracts the actual structural data (doses, animal IDs,
    endpoint names from probe.id) and uses an LLM call (Haiku) to infer
    semantic metadata (sex, organ, species, strain, domain) from the
    experiment names — the same approach BMDExpress-3's own
    LlmMetadataService uses on the Java side.

    If bm2_json is not provided, attempts to load from LMDB cache.
    Does NOT trigger Java export (expensive) — returns a partial
    fingerprint if the JSON is unavailable.

    Args:
        file_id:    UUID from upload.
        filename:   Original filename as uploaded.
        path:       Absolute path to the .bm2 file on disk.
        ts_added:   ISO 8601 timestamp when the file entered the pool.
        bm2_json:   Pre-loaded BMDProject dict (optional — avoids cache lookup).

    Returns:
        FileFingerprint with domain, sexes, doses, endpoints, animal IDs, and
        species/strain metadata inferred by LLM.
    """
    fp = FileFingerprint(
        file_id=file_id,
        filename=filename,
        file_type="bm2",
        tier=TIER_BM2,
        ts_added=ts_added,
        ts_filesystem=_get_filesystem_timestamp(path),
    )

    # Filename-based platform/type detection as a fallback
    fp.platform, fp.data_type = detect_platform_and_type(filename, "bm2")

    # Try loading from LMDB cache if not provided — this is fast (~10ms)
    # and avoids the expensive Java export on fingerprinting.
    if bm2_json is None:
        try:
            from . import bm2_cache  # package-relative; a bare import always failed
            bm2_json = bm2_cache.get_json(path)
        except Exception:
            pass

    if bm2_json is None:
        # Only the content says what the file holds (ADR-0017), and the study
        # structure checks its animals, doses and endpoints (ADR-0032): a file
        # fingerprinted from its name alone would pass unchecked.  Pay for the
        # one Java export; the result is cached, so later reads are free.
        bm2_json = _export_and_cache_bm2_json(path)

    if bm2_json is None:
        # No JSON available — return partial fingerprint.  The domain was
        # already detected from filename; we just can't extract dose groups
        # or experiment names without the JSON.
        logger.debug("No cached JSON for %s — partial fingerprint only", filename)
        # The project was never opened, so nothing was read from it and
        # nothing may be concluded: a page must not show this as "no test
        # article found".
        fp.test_article_basis = "project_not_read"
        return fp

    # --- Extract structural data from doseResponseExperiments ---
    experiments = bm2_json.get("doseResponseExperiments", [])
    if not experiments:
        fp.test_article_basis = "project_not_read"
        return fp

    experiment_names = [exp.get("name", "") for exp in experiments]
    # Kept whatever the project holds.  An apical project's experiment names
    # used to be lost here (endpoint_names keeps the probe names instead), so
    # nothing could be said about what the project was OF.
    fp.experiment_names = [name for name in experiment_names if name]

    # --- A synthetic-null analysis (the eFDR's), not the study's data ---
    # Its experiments are generated null data, not animals: it is read for
    # the empirical false discovery rate and never combined with the study's
    # data.  Recognized by what it holds, never by its name — read as gene
    # expression (which it looks like) it would displace the study's own
    # genomic project in the combined dataset.
    if is_synthetic_null(fp.experiment_names):
        fp.platform, fp.data_type = None, EFDR_NULL
        fp.test_articles, fp.test_article_basis = [], "none"
        return fp

    # --- The study team's analyses of several kinds of data, or studies ---
    # A non-genomic project holds the benchmark dose analyses of every
    # endpoint the team modeled, often for several studies at once.  It is no
    # one platform's file, and its own category analysis says which endpoint
    # is which kind (bm2_contents).  Such a project is read for itself: its
    # analyses of this study are combined with the study's data when it is
    # brought in (ADR-0042, team_analyses), so nothing has to be said about
    # it and no model is asked what it is.
    from . import bm2_contents
    fp.bm2_analyses = bm2_contents.analyses(bm2_json)
    if bm2_contents.is_several(fp.bm2_analyses):
        fp.platform, fp.data_type = None, bm2_contents.DATA_TYPE
        fp.endpoint_names = list(dict.fromkeys(
            e["name"] for a in fp.bm2_analyses for e in a["endpoints"]))
        fp.test_articles, fp.test_article_basis = [], "none"
        return fp

    # --- Extract probe/endpoint IDs from all experiments ---
    # For apical files, these are the actual clinical endpoint names
    # (e.g., "Alanine aminotransferase", "SD0", "Heart").
    # For gene expression, these are gene probe IDs (e.g., "AADAC_7934").
    all_probe_ids: list[str] = []
    for exp in experiments:
        all_probe_ids.extend(_extract_probe_ids(exp))
    # Deduplicate while preserving order (probes are shared across experiments)
    seen_probes: set[str] = set()
    unique_probes: list[str] = []
    for pid in all_probe_ids:
        if pid not in seen_probes:
            seen_probes.add(pid)
            unique_probes.append(pid)

    # --- Extract treatments (animal IDs and doses) from first experiment ---
    # Treatments are per-animal, not per-dose-group.  Each treatment has a
    # 'name' (animal ID like "101") and a 'dose' (concentration assigned).
    first_exp = experiments[0]
    treatments = first_exp.get("treatments", [])

    doses_set: set[float] = set()
    animal_ids: list[str] = []
    animals_per_dose: dict[float, set[str]] = {}

    for treatment in treatments:
        dose = treatment.get("dose")
        animal_name = treatment.get("name", "")
        if dose is not None:
            try:
                dose_val = float(dose)
                doses_set.add(dose_val)
                if animal_name:
                    if dose_val not in animals_per_dose:
                        animals_per_dose[dose_val] = set()
                    animals_per_dose[dose_val].add(animal_name)
            except (ValueError, TypeError):
                pass
        if animal_name:
            animal_ids.append(animal_name)

    fp.dose_groups = sorted(doses_set)
    fp.animal_ids = sorted(set(animal_ids))
    fp.n_animals_by_dose = {
        dose: len(aids) for dose, aids in sorted(animals_per_dose.items())
    }

    # Every experiment's animals (the counts above are the first
    # experiment's), with the sex the experiment's name gives.
    for exp in experiments:
        m = _BM2_SEX_PATTERN.search(exp.get("name", ""))
        exp_sex = m.group(1).title() if m else None
        for t in exp.get("treatments", []):
            name = t.get("name") or ""
            try:
                dose_val = float(t.get("dose"))
            except (TypeError, ValueError):
                continue
            if name:
                fp.animal_doses.setdefault(name, dose_val)
                if exp_sex:
                    fp.animal_sexes.setdefault(name, exp_sex)

    # --- Extract chip/platform info ---
    chip_info = _extract_chip_info(first_exp)
    if chip_info and chip_info.get("species"):
        fp.species = chip_info["species"]

    # --- Check for augmented ExperimentDescription (future bm2 files) ---
    # When present, this provides authoritative metadata that supersedes
    # LLM deduction.  Current files have experimentDescription: null.
    exp_desc = first_exp.get("experimentDescription")
    if isinstance(exp_desc, dict) and exp_desc:
        # Future augmented schema — extract directly
        if exp_desc.get("sex"):
            fp.sexes = [exp_desc["sex"].title()]
        if exp_desc.get("organ"):
            fp.organ = exp_desc["organ"].title()
        if exp_desc.get("species"):
            fp.species = exp_desc["species"]
        # Set platform directly from augmented ExperimentDescription.
        # .bm2 files are always produced from gap-filled (inferred) data,
        # so data_type is always "inferred" for apical bm2.
        desc_platform = exp_desc.get("platform", "")
        if desc_platform:
            fp.platform = desc_platform
            fp.data_type = "inferred"
        provider = exp_desc.get("provider", "")
        if provider == "Clinical Endpoint" and not fp.platform:
            fp.platform = "Clinical"
            fp.data_type = "inferred"
        logger.debug("Using augmented ExperimentDescription for %s", filename)
    else:
        # --- LLM-based metadata deduction ---
        # Current .bm2 files lack ExperimentDescription, so we ask an LLM
        # to infer sex, organ, species, strain, and platform from the
        # experiment names and probe ID samples.  This mirrors the approach
        # in BMDExpress-3's LlmMetadataService.
        probe_sample = unique_probes[:15]
        llm_meta = _deduce_metadata_from_experiments(
            experiment_names, probe_sample, chip_info,
        )

        if llm_meta:
            # Apply LLM-inferred metadata, falling back to regex on miss
            if llm_meta.get("sexes"):
                fp.sexes = sorted(
                    s.title() for s in llm_meta["sexes"]
                    if isinstance(s, str)
                )
            # LLM returns "platform" (new) or "domain" (old prompt format).
            # Handle both for transition period.
            llm_platform = llm_meta.get("platform") or llm_meta.get("domain")
            if llm_platform:
                # LLM may return a list — take the first string
                if isinstance(llm_platform, list):
                    llm_platform = llm_platform[0] if llm_platform else None
                if isinstance(llm_platform, str):
                    # LLM might return old-style domain or new platform name.
                    # Check if it's a known platform value first.
                    _KNOWN_PLATFORMS = {
                        "Body Weight", "Organ Weight", "Clinical Chemistry",
                        "Hematology", "Hormones", "Tissue Concentration",
                        "Clinical",
                    }
                    if llm_platform in _KNOWN_PLATFORMS:
                        fp.platform = llm_platform
                        fp.data_type = "inferred"
                    elif llm_platform == "gene_expression":
                        fp.platform = None
                        fp.data_type = "gene_expression"
                    else:
                        # Old-style domain string from LLM — try to parse it
                        # by running it through the old detect_domain path
                        # and extracting the platform from that.
                        old_platform, old_dtype = detect_platform_and_type(
                            llm_platform, "bm2",
                        )
                        if old_platform:
                            fp.platform = old_platform
                            fp.data_type = old_dtype or "inferred"
            if llm_meta.get("species") and not fp.species:
                # Ignore placeholder values like "generic" that Haiku returns
                # when species can't be determined from experiment names alone
                if llm_meta["species"].lower() not in ("generic", "unknown", "na", "null"):
                    fp.species = llm_meta["species"]
            if llm_meta.get("strain"):
                fp.species = (
                    f"{llm_meta['strain']} "
                    f"({llm_meta.get('species', '')})"
                ).strip(" ()")
                # Store strain info in species field since we don't have
                # a separate strain field on FileFingerprint
                if llm_meta.get("species"):
                    fp.species = f"{llm_meta['strain']} {llm_meta['species']}"
            if llm_meta.get("organs"):
                organs = [o.title() for o in llm_meta["organs"] if isinstance(o, str)]
                # Only set organ for gene expression — apical platforms like
                # Organ Weight and Hematology measure *across* organs, so
                # organ is semantically wrong there.
                if organs and fp.data_type == "gene_expression":
                    fp.organ = organs[0]  # primary organ for transcriptomics

        # Regex fallback if LLM didn't return a platform
        if not fp.platform and fp.data_type != "gene_expression":
            fp.platform, fp.data_type = detect_platform_and_type_from_bm2(
                experiment_names,
            )
        # Regex fallback for sex detection
        if not fp.sexes:
            fp.sexes = _detect_sexes_from_bm2_experiments(experiment_names)

    # Content fallback (ADR-0017): a transcriptomics chip identifies a gene-
    # expression project whatever its file or experiment names say — e.g. the
    # 2025 DTT projects "108020004_4D_Genomic_Rats.bm2" with experiments
    # "rat_4D_HE_No0", which no name pattern recognises.  Apical projects carry
    # BMDExpress's "generic" chip (or none), so they never match.
    if not fp.platform and not fp.data_type and any(
        _is_transcriptomic_chip(_extract_chip_info(exp)) for exp in experiments
    ):
        fp.data_type = "gene_expression"

    # --- Set endpoint names and gene count ---
    if fp.data_type == "gene_expression":
        # For gene expression, probeResponses are genes — count them per
        # experiment (each experiment = one organ×sex combination).
        # The total gene count is from the first experiment.
        fp.gene_count = len(first_exp.get("probeResponses", []))
        fp.endpoint_names = experiment_names  # organ×sex experiments
    else:
        # For apical endpoints, the probe IDs are the actual endpoint names
        # (e.g., "Albumin", "SD0", "Heart").  These are what appear as
        # row labels in the NTP tables.
        fp.endpoint_names = unique_probes

    # --- What the project is OF: the test article(s) its experiments name ---
    # A project holding two chemicals carries another study's data, and
    # nothing downstream separates them.  The reading is kept with where it
    # came from, so a page never shows "none found" and "could not look" alike.
    fp.test_articles, fp.test_article_basis = read_test_articles(
        fp.experiment_names, unique_probes[:15], chip_info,
    )

    # --- Study metadata from project-level fields ---
    for key in ("name", "projectName", "studyName"):
        val = bm2_json.get(key, "")
        if val and re.match(r"^[A-Z]\d+-\d+$", str(val)):
            fp.study_number = str(val)
            break

    return fp


def sidecar_dose_unit(path: str) -> str | None:
    """The dose unit a pivot's sidecar records ("dose_unit": the unit its
    source stated — a workbook's Key sheet, a CSV's units companion).  None
    when the file has no sidecar or the sidecar records none; never assumed."""
    sidecar = Path(path).with_suffix(".sidecar.json")
    if Path(path).suffix != ".txt" or not sidecar.exists():
        return None
    try:
        unit = json.loads(sidecar.read_text()).get("dose_unit")
    except (OSError, ValueError):
        return None
    return unit.strip() if isinstance(unit, str) and unit.strip() else None


def derived_source(path: str) -> str | None:
    """The file a derived txt/csv was written from: a CSV's first line
    "# Source: <file>", or a pivot's sidecar "source".  None for an original."""
    p = Path(path)
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            first = f.readline()
    except OSError:
        return None
    if first.startswith("# Source:"):
        return first.split(":", 1)[1].strip()
    sidecar = p.with_suffix(".sidecar.json")
    if p.suffix == ".txt" and sidecar.exists():
        try:
            return json.loads(sidecar.read_text()).get("source")
        except (OSError, ValueError):
            return None
    return None


def fingerprint_pdf(file_id: str, filename: str, path: str, ts_added: str) -> FileFingerprint:
    """A PDF: what it is (pdf_data) and, for the three kinds read as data,
    what it says of the study — its number, species, sexes and groups.

    ``data_type`` is the kind: "sample_sheet", "inhaled_dose",
    "tissue_concentration", or "document" (a report component made from the
    data, of which nothing is read).  No platform: a PDF is never combined
    with the study's tables.
    """
    from .pdf_data import read

    fp = FileFingerprint(
        file_id=file_id, filename=filename, file_type="pdf", tier=TIER_PDF,
        ts_added=ts_added, ts_filesystem=_get_filesystem_timestamp(path),
    )
    got = read(path)
    fp.platform, fp.data_type = None, got.kind
    fp.study_number = got.header.get("study_number")
    fp.species = got.header.get("species")
    if got.ok:
        fp.sexes = list(got.data.get("sexes") or [])
        fp.dose_groups = list(got.data.get("dose_groups") or [])
        fp.dose_unit = got.data.get("dose_unit") or got.data.get("group_unit")
    return fp


def fingerprint_file(
    file_id: str,
    filename: str,
    path: str,
    file_type: str,
    ts_added: str,
    bm2_json: dict | None = None,
) -> FileFingerprint:
    """
    Router — dispatches to the appropriate fingerprint extractor by file_type.

    This is the main entry point for fingerprinting.  Call this instead of
    the type-specific functions to ensure consistent handling.

    Args:
        file_id:    UUID from upload.
        filename:   Original filename as uploaded.
        path:       Absolute path to the file on disk.
        file_type:  "xlsx", "txt", "csv", or "bm2".
        ts_added:   ISO 8601 timestamp when the file entered the pool.
        bm2_json:   Pre-loaded BMDProject dict (only used for bm2 files).

    Returns:
        FileFingerprint with as much metadata as could be extracted.
    """
    if file_type == "xlsx":
        fp = fingerprint_xlsx(file_id, filename, path, ts_added)
    elif file_type in ("txt", "csv"):
        fp = fingerprint_txt_csv(file_id, filename, path, file_type, ts_added)
        fp.derived_from = derived_source(path)
        fp.dose_unit = fp.dose_unit or sidecar_dose_unit(path)
    elif file_type == "bm2":
        fp = fingerprint_bm2(file_id, filename, path, ts_added, bm2_json)
    elif file_type == "pdf":
        fp = fingerprint_pdf(file_id, filename, path, ts_added)
    else:
        # Unknown file type — return a minimal fingerprint
        logger.warning("Unknown file type '%s' for %s", file_type, filename)
        fp = FileFingerprint(
            file_id=file_id,
            filename=filename,
            file_type=file_type,
            tier=99,
            ts_added=ts_added,
            ts_filesystem=_get_filesystem_timestamp(path),
        )
    # What the file IS, as against what it holds: two names over one content
    # are the same data twice, which no structural comparison can prove.
    fp.content_hash = content_hash_of(path)
    # What the check read, kept before a person's statement can overwrite
    # `platform`/`data_type`.  A correction must not erase what it corrects.
    fp.detected_platform, fp.detected_data_type = fp.platform, fp.data_type
    return fp


def content_hash_of(path: str) -> str | None:
    """A file's content as one short value, or None when it cannot be read.

    Cheap enough to take for every file on every check: a whole real study
    (17 MB, the largest .bm2 on file being 16.8 MB) hashes in 0.04 s.
    """
    try:
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(block)
    except OSError:
        logger.warning("Could not read %s to hash it", path)
        return None
    return "sha256:" + digest.hexdigest()[:16]


# ---------------------------------------------------------------------------
# Cross-validation engine
# ---------------------------------------------------------------------------


def _build_coverage_matrix(
    fingerprints: dict[str, FileFingerprint],
) -> dict[str, dict[str, list[str] | str | None]]:
    """
    Build a coverage matrix mapping (platform, data_type) → tier → file_id(s).

    Groups fingerprints by platform AND data_type so that tox_study and
    inferred files for the same platform get separate coverage entries.
    This ensures both are included in integration — tox_study data provides
    raw values for NTP stats, inferred .bm2 data provides BMD results.

    The compound key format is "Platform|data_type" (e.g., "Body Weight|tox_study",
    "Body Weight|inferred").  Gene expression uses "gene_expression".

    Args:
        fingerprints: All fingerprints in the pool (file_id → FileFingerprint).

    Returns:
        Dict of compound_key → { "xlsx": file_id|None, "txt_csv": [file_ids], "bm2": file_id|None }
    """
    matrix: dict[str, dict] = {}

    for fid, fp in fingerprints.items():
        # Determine the grouping key — compound of platform + data_type.
        # Gene expression (platform=None) uses just "gene_expression".
        if fp.data_type == "gene_expression":
            group_key = "gene_expression"
        elif fp.platform is not None and fp.data_type:
            group_key = f"{fp.platform}|{fp.data_type}"
        elif fp.platform is not None:
            group_key = fp.platform
        else:
            continue  # unrecognized file — skip

        if group_key not in matrix:
            matrix[group_key] = {"xlsx": None, "txt_csv": [], "bm2": None}

        entry = matrix[group_key]
        if fp.tier == TIER_XLSX:
            entry["xlsx"] = fid
        elif fp.tier == TIER_TXT_CSV:
            entry["txt_csv"].append(fid)
        elif fp.tier == TIER_BM2:
            entry["bm2"] = fid

    return matrix


def _check_coverage(
    domain: str,
    tiers: dict,
    fingerprints: dict[str, FileFingerprint],
) -> list[ValidationIssue]:
    """
    Check tier coverage for a single domain.

    Reports missing tiers as warnings or info depending on the domain.
    Gene expression typically has no xlsx (transcriptomics data comes as
    txt from the microarray platform, not from NTP study team xlsx).

    Args:
        domain:       The endpoint domain (e.g., "body_weight").
        tiers:        The coverage entry { "xlsx": ..., "txt_csv": [...], "bm2": ... }
        fingerprints: All fingerprints in the pool.

    Returns:
        List of ValidationIssue objects for missing tiers.
    """
    issues = []

    has_xlsx = tiers["xlsx"] is not None
    has_txt_csv = len(tiers["txt_csv"]) > 0
    has_bm2 = tiers["bm2"] is not None

    # Gene expression: xlsx is not expected (data comes as txt from microarray)
    if domain == "gene_expression":
        if not has_txt_csv:
            issues.append(ValidationIssue(
                severity="warning",
                platform=domain,
                issue_type="missing_tier",
                message=f"{domain}: no txt/csv gene expression input data found",
                files_involved=[tiers["bm2"]] if has_bm2 else [],
            ))
        if not has_bm2 and has_txt_csv:
            issues.append(ValidationIssue(
                severity="warning",
                platform=domain,
                issue_type="missing_tier",
                message=f"{domain}: txt/csv exists but no .bm2 analysis found",
                files_involved=tiers["txt_csv"],
            ))
        return issues

    # Apical platforms: all three tiers are expected (xlsx → txt/csv → bm2)
    if not has_xlsx:
        issues.append(ValidationIssue(
            severity="info",
            platform=domain,
            issue_type="missing_tier",
            message=f"{domain}: no xlsx (study team raw data) found",
            files_involved=tiers["txt_csv"] + ([tiers["bm2"]] if has_bm2 else []),
        ))

    if not has_txt_csv:
        # Missing txt/csv means can't re-run BMDExpress — significant gap
        issues.append(ValidationIssue(
            severity="warning",
            platform=domain,
            issue_type="missing_tier",
            message=f"{domain}: no txt/csv (BMDExpress input) found",
            files_involved=([tiers["xlsx"]] if has_xlsx else [])
                         + ([tiers["bm2"]] if has_bm2 else []),
        ))

    if not has_bm2:
        # Missing bm2 means analysis not yet done for this platform
        sev = "warning" if (has_xlsx or has_txt_csv) else "info"
        issues.append(ValidationIssue(
            severity=sev,
            platform=domain,
            issue_type="missing_tier",
            message=f"{domain}: no .bm2 (BMDExpress analysis) found",
            files_involved=([tiers["xlsx"]] if has_xlsx else [])
                         + tiers["txt_csv"],
        ))

    return issues


def _check_dose_consistency(
    domain: str,
    tiers: dict,
    fingerprints: dict[str, FileFingerprint],
) -> list[ValidationIssue]:
    """
    Compare dose_groups across all files in the same domain.

    Dose groups must match exactly between xlsx and txt/csv (txt/csv is
    derived from xlsx), and between txt/csv and bm2 (bm2 is derived from
    txt/csv).  Any mismatch is an error requiring user resolution.

    Args:
        domain:       The endpoint domain.
        tiers:        The coverage entry from the coverage matrix.
        fingerprints: All fingerprints in the pool.

    Returns:
        List of ValidationIssue objects for dose group mismatches.
    """
    issues = []

    # Collect all dose group sets in this domain, tagged by file
    dose_sets: list[tuple[str, list[float]]] = []

    if tiers["xlsx"]:
        fp = fingerprints[tiers["xlsx"]]
        if fp.dose_groups:
            dose_sets.append((fp.file_id, fp.dose_groups))

    for txt_id in tiers["txt_csv"]:
        fp = fingerprints[txt_id]
        if fp.dose_groups:
            dose_sets.append((fp.file_id, fp.dose_groups))

    if tiers["bm2"]:
        fp = fingerprints[tiers["bm2"]]
        if fp.dose_groups:
            dose_sets.append((fp.file_id, fp.dose_groups))

    if len(dose_sets) < 2:
        return issues  # Can't compare with fewer than 2

    # Compare all pairs — O(n²) but n is tiny (at most ~4 files per domain).
    # Only compare files that share the same sex.  Male and female files
    # within the same domain are independent — different animals, possibly
    # different dose groups (high-dose deaths may differ by sex).
    # Files with no detected sex are compared against everything (conservative).
    def _sexes_overlap(fp_a: FileFingerprint, fp_b: FileFingerprint) -> bool:
        """True if two files should be compared (same sex or sex unknown)."""
        if not fp_a.sexes or not fp_b.sexes:
            return True  # unknown sex → compare conservatively
        return bool(set(fp_a.sexes) & set(fp_b.sexes))

    for i, (ref_id, ref_doses) in enumerate(dose_sets):
        for other_id, other_doses in dose_sets[i + 1:]:
            ref_fp = fingerprints[ref_id]
            other_fp = fingerprints[other_id]

            # Skip comparison if files have different data types —
            # tox_study files (raw, with gaps) are expected to have more
            # dose groups than inferred files (high-dose groups excluded
            # when all animals died).
            if ref_fp.data_type and other_fp.data_type and ref_fp.data_type != other_fp.data_type:
                continue

            # Skip comparison if files are for different sexes
            if not _sexes_overlap(ref_fp, other_fp):
                continue

            # A workbook and the pivot written from it: the pivot holds one
            # study day per endpoint, so it can lack a group measured on
            # another day.  The study structure checks it instead.
            if other_fp.derived_from == ref_fp.filename or ref_fp.derived_from == other_fp.filename:
                continue

            if ref_doses != other_doses:
                suggested = ref_id if ref_fp.tier <= other_fp.tier else other_id
                issues.append(ValidationIssue(
                    severity="error",
                    platform=domain,
                    issue_type="dose_mismatch",
                    message=(
                        f"{domain}: dose groups differ between "
                        f"{ref_fp.filename} ({ref_fp.file_type}) and "
                        f"{other_fp.filename} ({other_fp.file_type})"
                    ),
                    files_involved=[ref_id, other_id],
                    suggested_precedence=suggested,
                    details={
                        "expected": ref_doses,
                        "actual": other_doses,
                        "expected_file": ref_fp.filename,
                        "actual_file": other_fp.filename,
                    },
                ))

    return issues


def _check_animal_counts(
    domain: str,
    tiers: dict,
    fingerprints: dict[str, FileFingerprint],
) -> list[ValidationIssue]:
    """
    Compare animal counts per dose group across tiers.

    txt/csv files are split by sex (e.g., male_body_weight.txt has only male
    animals), while xlsx has both sexes.  So we compare the *sum* of txt/csv
    animal counts against the xlsx per-sex counts.

    For now, we just compare total unique animal counts between xlsx and
    the union of all txt/csv files in the same domain.

    Args:
        domain:       The endpoint domain.
        tiers:        The coverage entry from the coverage matrix.
        fingerprints: All fingerprints in the pool.

    Returns:
        List of ValidationIssue objects for animal count mismatches.
    """
    issues = []

    xlsx_id = tiers["xlsx"]
    txt_csv_ids = tiers["txt_csv"]

    if not xlsx_id or not txt_csv_ids:
        return issues  # Need both tiers to compare

    xlsx_fp = fingerprints[xlsx_id]
    xlsx_animal_count = len(xlsx_fp.animal_ids)

    # Union of all txt/csv animal IDs in this domain
    txt_csv_animals: set[str] = set()
    for tid in txt_csv_ids:
        tfp = fingerprints[tid]
        txt_csv_animals.update(tfp.animal_ids)
    txt_csv_count = len(txt_csv_animals)

    if xlsx_animal_count > 0 and txt_csv_count > 0:
        if txt_csv_count > xlsx_animal_count:
            # Extra animals in txt/csv — something is wrong
            issues.append(ValidationIssue(
                severity="error",
                platform=domain,
                issue_type="animal_count_mismatch",
                message=(
                    f"{domain}: txt/csv files have {txt_csv_count} unique animals "
                    f"but xlsx has only {xlsx_animal_count} "
                    f"({txt_csv_count - xlsx_animal_count} extra)"
                ),
                files_involved=[xlsx_id] + txt_csv_ids,
                suggested_precedence=xlsx_id,
                details={
                    "xlsx_count": xlsx_animal_count,
                    "txt_csv_count": txt_csv_count,
                },
            ))
        elif txt_csv_count < xlsx_animal_count:
            # Fewer animals in txt/csv — some may have been excluded (common)
            issues.append(ValidationIssue(
                severity="warning",
                platform=domain,
                issue_type="animal_count_mismatch",
                message=(
                    f"{domain}: txt/csv files have {txt_csv_count} unique animals "
                    f"vs {xlsx_animal_count} in xlsx "
                    f"({xlsx_animal_count - txt_csv_count} excluded)"
                ),
                files_involved=[xlsx_id] + txt_csv_ids,
                suggested_precedence=xlsx_id,
                details={
                    "xlsx_count": xlsx_animal_count,
                    "txt_csv_count": txt_csv_count,
                },
            ))

    return issues


def _check_sex_coverage(
    domain: str,
    tiers: dict,
    fingerprints: dict[str, FileFingerprint],
) -> list[ValidationIssue]:
    """
    Ensure male/female split is consistent across tiers.

    xlsx files have both sexes in one file; txt/csv files are split by sex
    (one file per sex per domain).  bm2 experiments encode sex in the name.

    Checks that the set of sexes in txt/csv matches the xlsx and bm2.

    Args:
        domain:       The endpoint domain.
        tiers:        The coverage entry from the coverage matrix.
        fingerprints: All fingerprints in the pool.

    Returns:
        List of ValidationIssue objects for sex coverage mismatches.
    """
    issues = []

    # Collect sexes from each tier
    xlsx_sexes: set[str] = set()
    txt_csv_sexes: set[str] = set()
    bm2_sexes: set[str] = set()

    if tiers["xlsx"]:
        xlsx_sexes = set(fingerprints[tiers["xlsx"]].sexes)
    for tid in tiers["txt_csv"]:
        txt_csv_sexes.update(fingerprints[tid].sexes)
    if tiers["bm2"]:
        bm2_sexes = set(fingerprints[tiers["bm2"]].sexes)

    # Compare xlsx vs txt_csv
    if xlsx_sexes and txt_csv_sexes and xlsx_sexes != txt_csv_sexes:
        missing_in_txt = xlsx_sexes - txt_csv_sexes
        if missing_in_txt:
            issues.append(ValidationIssue(
                severity="warning",
                platform=domain,
                issue_type="sex_mismatch",
                message=(
                    f"{domain}: xlsx has {sorted(xlsx_sexes)} but txt/csv "
                    f"only covers {sorted(txt_csv_sexes)} "
                    f"(missing: {sorted(missing_in_txt)})"
                ),
                files_involved=[tiers["xlsx"]] + tiers["txt_csv"],
            ))

    # Compare txt_csv vs bm2
    if txt_csv_sexes and bm2_sexes and txt_csv_sexes != bm2_sexes:
        missing_in_bm2 = txt_csv_sexes - bm2_sexes
        if missing_in_bm2:
            issues.append(ValidationIssue(
                severity="warning",
                platform=domain,
                issue_type="sex_mismatch",
                message=(
                    f"{domain}: txt/csv covers {sorted(txt_csv_sexes)} but "
                    f".bm2 only has {sorted(bm2_sexes)} "
                    f"(missing: {sorted(missing_in_bm2)})"
                ),
                files_involved=tiers["txt_csv"] + ([tiers["bm2"]] if tiers["bm2"] else []),
            ))

    return issues


def _check_duplicate_contents(
    fingerprints: dict[str, FileFingerprint],
) -> list[ValidationIssue]:
    """
    Detect the same file under two names: identical contents, byte for byte.

    This is the one duplication that admits no doubt, and the one a structural
    comparison (`_check_redundancy`) cannot prove: two names over one content
    are the same data, and integration would combine it twice — every animal
    counted twice, every mean drawn from a doubled sample.

    An error, therefore, not a note: the study cannot be combined until one of
    the two goes.  Either one; they are the same file.  Measured against the
    twelve published studies and the eight others on file (453 files), no real
    package contains such a pair.

    Files whose contents could not be read carry no hash and are skipped.
    """
    issues = []
    by_content: dict[str, list[str]] = {}
    for fid, fp in fingerprints.items():
        if fp.content_hash:
            by_content.setdefault(fp.content_hash, []).append(fid)

    for fids in by_content.values():
        if len(fids) < 2:
            continue
        names = sorted(fingerprints[fid].filename for fid in fids)
        issues.append(ValidationIssue(
            severity="error",
            platform=fingerprints[fids[0]].platform or "unknown",
            issue_type="duplicate_files",
            message=(
                f"{' and '.join(names)} are the same file under different "
                f"names (identical contents). Combining both would count the "
                f"same data twice."
            ),
            files_involved=sorted(fids),
            details={"filenames": names},
        ))
    return issues


def _check_test_articles(
    fingerprints: dict[str, FileFingerprint],
) -> list[ValidationIssue]:
    """
    Detect a BMDExpress project that holds more than one test article.

    A project whose experiments name two chemicals carries another study's
    data, and nothing downstream separates them: its benchmark doses would be
    read as this study's.  An error, so the study cannot be combined until a
    person settles it (narrowing a project to one study's experiments is not
    done inside the application).

    Silence is not agreement.  Where the experiment names carry no test
    article at all — NIEHS-13's are `rat_4D_HE_No0` — nothing is raised and
    the fingerprint's `test_article_basis` says "none", so the page can say
    the application cannot tell rather than implying it checked.
    """
    issues = []
    for fid, fp in fingerprints.items():
        if fp.file_type != "bm2" or len(fp.test_articles) < 2:
            continue
        named = sorted(fp.test_articles)
        issues.append(ValidationIssue(
            severity="error",
            platform=fp.platform or "unknown",
            issue_type="several_test_articles",
            message=(
                f"{fp.filename} holds experiments of more than one test "
                f"article ({', '.join(named)}). Only one of them is this "
                f"study's."
            ),
            files_involved=[fid],
            details={"test_articles": named,
                     "basis": fp.test_article_basis,
                     "experiment_names": list(fp.experiment_names)},
        ))
    return issues


def _check_name_against_contents(
    fingerprints: dict[str, FileFingerprint],
) -> list[ValidationIssue]:
    """
    Detect a file whose contents belong to an assay other than its name's.

    A file is recognized from its name (`detect_platform_and_type`), so a
    correctly named file holding something else is taken at its word.  This
    reads the other way: a table's endpoints are compared with the endpoints
    of the study's OWN authoritative workbooks, and a file is flagged only
    when another assay's workbook matches STRICTLY BETTER than the assay its
    name claims.

    Comparative, never absolute.  Requiring a file to overlap its own assay
    would misfire on 24 real files — a body-weight workbook's endpoints are
    study-day columns while its table's are not — so the absence of overlap
    says nothing and only a better match elsewhere is evidence.

    The authority is the study's own workbooks, so no list of which endpoints
    belong to which assay is written down anywhere (CONTEXT.md: no hard-coded
    report facts).  Nothing is reclassified here: the finding is reported and
    a person's statement remains the only thing that changes what a file is.
    """
    authority: dict[str, set[str]] = {}
    for fp in fingerprints.values():
        if fp.file_type == "xlsx" and fp.platform and fp.endpoint_names:
            authority.setdefault(fp.platform, set()).update(fp.endpoint_names)
    if len(authority) < 2:
        return []   # nothing to be mistaken for

    issues = []
    for fid, fp in fingerprints.items():
        if fp.file_type not in ("txt", "csv") or not fp.platform or not fp.endpoint_names:
            continue
        if fp.platform not in authority:
            continue
        mine = set(fp.endpoint_names)
        share = len(mine & authority[fp.platform]) / len(mine)
        better = [(len(mine & eps) / len(mine), other)
                  for other, eps in authority.items()
                  if other != fp.platform and len(mine & eps) / len(mine) > share]
        if not better:
            continue
        best_share, best = max(better)
        issues.append(ValidationIssue(
            severity="error",
            platform=fp.platform,
            issue_type="name_disagrees_with_contents",
            message=(
                f"{fp.filename} is named for {fp.platform}, but what it "
                f"measures matches {best} better "
                f"({best_share:.0%} of its measurements against "
                f"{share:.0%} for {fp.platform})."
            ),
            files_involved=[fid],
            details={"named": fp.platform, "contents_match": best,
                     "share_named": round(share, 3),
                     "share_contents": round(best_share, 3)},
        ))
    return issues


def _check_redundancy(
    fingerprints: dict[str, FileFingerprint],
) -> list[ValidationIssue]:
    """
    Detect files with identical structural fingerprints (same data, different formats).

    Two files are considered redundant if they share the same domain, sexes,
    dose_groups, and endpoint_names — meaning they contain the same data in
    different file formats (e.g., male_body_weight.csv and male_body_weight.txt).

    Args:
        fingerprints: All fingerprints in the pool.

    Returns:
        List of ValidationIssue objects for redundant file pairs.
    """
    issues = []
    seen: dict[tuple, str] = {}  # signature → first file_id

    for fid, fp in fingerprints.items():
        if fp.file_type == "pdf":
            # No measurements are fingerprinted of a PDF, so every two "look
            # alike"; two of one kind are the PDF check's finding.
            continue
        if fp.data_type == EFDR_NULL:
            # Generated null data: every such project has no animals, sexes or
            # measurements read, so all of them "look alike" and none is a copy.
            continue
        # Build a structural signature: (platform, data_type, sorted_sexes,
        # sorted_doses, sorted_endpoints, animal_id_sample).  Including
        # animal_ids prevents false positives for sex-split files (male and
        # female txt files share the same platform/endpoints but have
        # different animal cohorts).
        sig = (
            fp.platform,
            fp.data_type,
            tuple(fp.sexes),
            tuple(fp.dose_groups),
            tuple(fp.endpoint_names[:20]),  # truncate for efficiency
            tuple(sorted(fp.animal_ids)[:10]),  # sample of animal IDs
        )
        if sig in seen:
            other_fid = seen[sig]
            other_fp = fingerprints[other_fid]
            # Only flag as redundant if they're the same tier (different tiers
            # are expected to have the same data at different processing stages)
            if fp.tier == other_fp.tier:
                issues.append(ValidationIssue(
                    severity="info",
                    platform=fp.platform or "unknown",
                    issue_type="redundant_files",
                    message=(
                        f"{fp.filename} and {other_fp.filename} appear to "
                        f"contain the same data (same platform, sexes, doses, endpoints)"
                    ),
                    files_involved=[fid, other_fid],
                ))
        else:
            seen[sig] = fid

    return issues


def _check_roster_consistency(
    fingerprints: dict[str, FileFingerprint],
    structure=None,
) -> list[ValidationIssue]:
    """
    Top-level roster validation — runs before all other checks.

    The study roster per sex is the UNION of animal IDs from ALL files
    (all domains, all tiers).  No domain has special roster authority —
    every file that reports animal IDs contributes to the universal roster.

    Once the universal roster is built, each individual file's animal set
    must be a subset.  An animal ID appearing in only one file is fine
    (that file simply has the most complete roster).  An animal ID NOT
    in the universal set is impossible by construction (union includes
    everything), so the only check is whether files are internally
    consistent (no IDs that appear in one file but are clearly erroneous).

    Currently this is a no-op warning generator: it reports which files
    have fewer animals than the largest file for each sex, as an FYI.
    This helps users spot files that are missing animals (dead animals,
    excluded dose groups) without blocking processing.

    Args:
        fingerprints: Dict of file_id → FileFingerprint for all pool files.

    Returns:
        List of ValidationIssue objects (informational, not blocking).
    """
    issues: list[ValidationIssue] = []

    # --- Build universal roster per sex from ALL files ---
    # files_by_sex: {"Male": {file_id: set(animal_ids), ...}, ...}
    files_by_sex: dict[str, dict[str, set[str]]] = {}

    for fid, fp in fingerprints.items():
        if not fp.animal_ids:
            continue
        # Gene expression files use plate/sample IDs (e.g., "Plate5-116"),
        # not study animal IDs (e.g., "101").  Exclude from roster.
        if fp.data_type == "gene_expression":
            continue
        # The excluded-values file names single values, not a roster.
        if fp.data_type == "excluded_values":
            continue

        sexes = fp.sexes if fp.sexes else ["Unknown"]
        for sex in sexes:
            files_by_sex.setdefault(sex, {})[fid] = set(fp.animal_ids)

    # For each sex, compute the universal roster (union) and report
    # files that have fewer animals as informational warnings.  With a study
    # structure, the roster is the study's own (the workbooks'), and a file's
    # animals are compared with the study's animals of the file's sex.
    for sex, files in files_by_sex.items():
        if not files:
            continue

        roster: set[str] = set()
        if structure is not None:
            roster = structure.roster(sex if sex in structure.sexes else None)
        if not roster:
            for aids in files.values():
                roster |= aids

        # Find the file with the most animals (typically body weight)
        largest_fid = max(files, key=lambda f: len(files[f]))
        largest_fp = fingerprints[largest_fid]

        for fid, file_animals in files.items():
            missing = roster - file_animals
            if missing and len(missing) <= len(roster) * 0.5:
                # File has fewer animals than the universal roster —
                # expected for domains where high-dose animals died.
                fp = fingerprints[fid]
                issues.append(ValidationIssue(
                    severity="info",
                    platform=fp.platform or "unknown",
                    issue_type="roster_subset",
                    message=(
                        f"{fp.filename} ({sex}): {len(file_animals)}/{len(roster)} "
                        f"animals — missing {len(missing)} "
                        f"({', '.join(sorted(list(missing)[:5]))})"
                    ),
                    files_involved=[fid],
                    details={
                        "sex": sex,
                        "file_count": len(file_animals),
                        "roster_count": len(roster),
                        "missing_count": len(missing),
                    },
                ))

    return issues


# ---------------------------------------------------------------------------
# Content-anchored dataType classification (ADR-0017, Increment D)
# ---------------------------------------------------------------------------


def _anchor_dose_set_for_sex(
    anchor: "FileFingerprint",
    sex: str | None,
) -> set[float] | None:
    """The set of dose GROUPS the study-xlsx anchor covers for ONE sex.

    Prefers the per-sex `core_animals_by_dose_sex` (a dose is present for the sex
    when it has at least one core animal of that sex). Falls back to the anchor's
    whole-study `dose_groups` when the per-sex structure is absent (e.g. an xlsx
    with no Selection column) or the sex is unknown. Returns None only when the
    anchor carries no dose information at all.
    """
    cds = anchor.core_animals_by_dose_sex or {}
    if cds and sex:
        doses = {float(d) for d, by_sex in cds.items() if by_sex.get(sex)}
        if doses:
            return doses
    if anchor.dose_groups:
        return {float(d) for d in anchor.dose_groups}
    return None


def classify_derived_by_anchor(
    fingerprints: dict[str, FileFingerprint],
) -> dict[str, tuple[str | None, str]]:
    """Derive each derived txt/csv file's dataType from its DOSE-GROUP
    relationship to the study-xlsx ANCHOR — ADR-0017 Increment D.

    The study xlsx self-identifies as the source-of-truth anchor (Increment 1:
    is_study_file → tox_study). Here every txt/csv in the same platform is
    compared to that anchor's dose-group set — fingerprint-only, no file
    re-reads. The comparison is at the DOSE-GROUP level, deliberately NOT the
    per-dose animal count:

      * a dose group the anchor HAS is ENTIRELY ABSENT from the derived file →
        PROVABLE LOSS → data_type = "inferred". This is the dead-out-dose drop
        (all animals at that dose died, so the inferred/modeling file omits the
        group so BMDExpress can curve-fit). A tox_study file preserves the
        anchor's dose groups; only a modeling projection drops one.
      * the derived file has the SAME dose-group set as the anchor → AMBIGUOUS.
        Content cannot separate a faithful tox_study reshape from a no-gap
        inferred pivot (e.g. Hormones / Clinical Chemistry, where nothing died).
        Per the maintainer's decision we DO NOT override — the prior label
        (filename / Confirm) stands.
      * the derived file carries a dose the anchor LACKS → UNEXPECTED. Not a
        provable projection; leave the label and let the structural checks
        (_check_dose_consistency) surface any real conflict.

    Why dose-GROUP not animal-count: a tox_study measurement file legitimately
    contains FEWER animals than the anchor's assigned core roster — only animals
    actually measured for that platform appear (biosampling / unmeasured animals
    are absent). So "fewer animals than the anchor" does NOT prove inferred and
    would wrongly relabel truth files. A whole DROPPED dose group is the clean,
    provable signal.

    Only CHANGES a label when content PROVES loss (a dropped dose group). Never
    contradicts a human Confirm on ambiguous data. When the pool has no
    study-xlsx anchor for a platform, that platform is skipped (filename stays
    the fallback).

    Mutates `fp.data_type` in place for the reclassified files and RETURNS a
    decision log {file_id: (resulting_data_type, reason)} for every txt/csv
    considered, so callers can report what happened.
    """
    # Index study-xlsx anchors by platform (only files that self-identify).
    anchors: dict[str, FileFingerprint] = {}
    for fp in fingerprints.values():
        if fp.tier == TIER_XLSX and fp.is_study_file and fp.platform:
            anchors[fp.platform] = fp

    decisions: dict[str, tuple[str | None, str]] = {}
    if not anchors:
        return decisions

    for fid, fp in fingerprints.items():
        if fp.tier != TIER_TXT_CSV:
            continue
        # gene_expression txt is not an apical roster projection — never touch it.
        if fp.data_type == "gene_expression":
            continue
        anchor = anchors.get(fp.platform)
        if anchor is None:
            continue  # no anchor for this platform → filename fallback stands
        if fp.derived_from == anchor.filename:
            # The workbook's own pivot: tox_study by construction.  It holds one
            # study day per endpoint, so a group measured on another day (an
            # early sacrifice) is absent without any loss of data.
            decisions[fid] = (fp.data_type, "derived_from_anchor")
            continue

        derived_doses = {float(d) for d in (fp.dose_groups or [])}
        if not derived_doses:
            decisions[fid] = (fp.data_type, "no_dose_groups")
            continue

        sex = (fp.sexes or [None])[0]
        anchor_doses = _anchor_dose_set_for_sex(anchor, sex)
        if not anchor_doses:
            decisions[fid] = (fp.data_type, "anchor_no_dose_groups")
            continue

        # A dose in the derived file the anchor never had → unexpected conflict.
        if derived_doses - anchor_doses:
            decisions[fid] = (fp.data_type, "unexpected_dose_not_in_anchor")
            continue

        dropped_doses = anchor_doses - derived_doses
        if dropped_doses:
            # Provable loss vs the source of truth → inferred, from content.
            if fp.data_type != "inferred":
                fp.data_type = "inferred"
            decisions[fid] = ("inferred", "provable_loss")
            continue

        # Same dose-group set as the anchor → ambiguous; keep the prior label.
        decisions[fid] = (fp.data_type, "ambiguous_keep_prior")

    return decisions


def validate_pool(
    dtxsid: str,
    fingerprints: dict[str, FileFingerprint],
    structure=None,
) -> ValidationReport:
    """
    Run full cross-validation on a session's file pool.

    Validation hierarchy (each level blocks the next):
      0. Roster consistency — _tox_study files define the authoritative animal
         roster per sex.  All _tox_study files for the same sex must agree.
         Every other file must be a subset.  Errors here block everything.
      1. Domain assignment — every file must have a recognized domain.
         Unassigned files block all processing.
      2. Intra-domain dose consistency — files within the same domain + sex
         must agree on dose groups.
      3. Animal count consistency — do animal counts match across tiers?
      4. Sex coverage — is the male/female split consistent?
      5. Redundancy detection — are there duplicate files?

    Builds a coverage matrix showing the tier completeness per domain.

    With a study structure (study_structure, from the pool's study
    workbooks), the roster is the study's, and every file is checked against
    it (check_against_structure): an animal, dose, or sex the study doesn't
    have, or an animal under another dose or sex, is an error.

    Args:
        dtxsid:       The DTXSID identifier for this session.
        fingerprints: Dict of file_id → FileFingerprint for all pool files.
        structure:    The StudyStructure the workbooks describe, or None.

    Returns:
        ValidationReport with issues, coverage matrix, and completeness flag.
    """
    now = datetime.now(tz=timezone.utc).isoformat()

    # --- Content-anchored dataType classification (ADR-0017, Increment D) ---
    # Runs BEFORE the coverage matrix and dose checks so those see the
    # content-derived label, not the filename guess: a derived txt whose roster
    # provably lost data vs the study xlsx is relabeled "inferred" here, which is
    # exactly what lets _check_dose_consistency's cross-datatype exemption fire.
    # Only provable loss changes a label; ambiguous/anchorless files keep theirs.
    classify_derived_by_anchor(fingerprints)

    matrix = _build_coverage_matrix(fingerprints)
    all_issues: list[ValidationIssue] = []

    # --- Level 0: Roster consistency (top-level, blocks everything) ---
    roster_issues = _check_roster_consistency(fingerprints, structure)
    all_issues.extend(roster_issues)
    if structure is not None:
        from .study_structure import check_against_structure
        all_issues.extend(check_against_structure(fingerprints, structure))

    # --- Level 1: Unassigned files block all processing ---
    # A file is unassigned if it has no platform AND no data_type — meaning
    # neither filename patterns nor content-based detection could identify it.
    for fid, fp in fingerprints.items():
        if fp.platform is None and fp.data_type is None:
            all_issues.append(ValidationIssue(
                severity="error",
                platform="unassigned",
                issue_type="unassigned_file",
                message=(
                    f"{fp.filename} could not be assigned to a recognized platform. "
                    f"Remove it or rename it so the system can identify its purpose."
                ),
                files_involved=[fid],
            ))

    # --- Level 2+: Per-domain checks ---
    for domain, tiers in matrix.items():
        all_issues.extend(_check_coverage(domain, tiers, fingerprints))
        all_issues.extend(_check_dose_consistency(domain, tiers, fingerprints))
        all_issues.extend(_check_animal_counts(domain, tiers, fingerprints))
        all_issues.extend(_check_sex_coverage(domain, tiers, fingerprints))

    # Cross-domain checks
    all_issues.extend(_check_redundancy(fingerprints))
    # What the step promises: nothing twice, nothing from another study,
    # nothing that is not what its name says.  Each of these blocks.
    all_issues.extend(_check_duplicate_contents(fingerprints))
    all_issues.extend(_check_test_articles(fingerprints))
    all_issues.extend(_check_name_against_contents(fingerprints))

    # Compute completeness — every domain with any file should have all
    # applicable tiers.  Gene expression doesn't need xlsx.
    is_complete = True
    for domain, tiers in matrix.items():
        if domain == "gene_expression":
            if not tiers["txt_csv"] or tiers["bm2"] is None:
                is_complete = False
        else:
            if tiers["xlsx"] is None or not tiers["txt_csv"] or tiers["bm2"] is None:
                is_complete = False

    # Serialize coverage matrix for JSON output — convert lists to
    # JSON-friendly format
    coverage_json = {}
    for domain, tiers in matrix.items():
        coverage_json[domain] = {
            "xlsx": tiers["xlsx"],
            "txt_csv": tiers["txt_csv"],
            "bm2": tiers["bm2"],
        }

    # Serialize fingerprints with JSON-safe keys — several dict fields use
    # float dose keys which orjson rejects (dict keys must be str).  Convert
    # them to strings here for safe serialization.
    fp_dicts = {}
    for fid, fp in fingerprints.items():
        d = asdict(fp)
        for float_key_field in (
            "n_animals_by_dose",
            "animals_by_dose_selection",
            "core_animals_by_dose_sex",
        ):
            if d.get(float_key_field):
                d[float_key_field] = {
                    str(k): v for k, v in d[float_key_field].items()
                }
        fp_dicts[fid] = d

    return ValidationReport(
        dtxsid=dtxsid,
        run_at=now,
        file_count=len(fingerprints),
        fingerprints=fp_dicts,
        issues=[asdict(issue) for issue in all_issues],
        coverage_matrix=coverage_json,
        is_complete=is_complete,
    )


def lightweight_validate(
    new_fp: FileFingerprint,
    existing_fps: dict[str, FileFingerprint],
) -> list[ValidationIssue]:
    """
    Quick validation of a single new file against the existing pool.

    Called on file addition (upload or zip extraction) to provide immediate
    feedback without running full pool validation.  Checks:
      1. Dose group match against existing files in the same domain
      2. Obvious redundancy (same domain + tier + endpoints)

    Much faster than full validation (~10ms) because it only examines
    files in the same domain as the new file.

    Args:
        new_fp:       Fingerprint of the newly added file.
        existing_fps: Existing fingerprints in the pool (file_id → fingerprint).

    Returns:
        List of ValidationIssue objects (may be empty if no issues).
    """
    issues: list[ValidationIssue] = []

    # A file needs either a platform or a data_type to be matchable
    if new_fp.platform is None and new_fp.data_type is None:
        return issues

    # Determine the grouping key for matching — same logic as _build_coverage_matrix
    if new_fp.data_type == "gene_expression":
        new_group_key = "gene_expression"
    else:
        new_group_key = new_fp.platform

    if new_group_key is None:
        return issues

    # Find existing files in the same platform group
    def _group_key(fp: FileFingerprint) -> str | None:
        if fp.data_type == "gene_expression":
            return "gene_expression"
        return fp.platform

    same_platform = {
        fid: fp for fid, fp in existing_fps.items()
        if _group_key(fp) == new_group_key
    }

    if not same_platform:
        return issues

    # Check dose group consistency
    if new_fp.dose_groups:
        for fid, fp in same_platform.items():
            if fp.dose_groups and fp.dose_groups != new_fp.dose_groups:
                suggested = fid if fp.tier < new_fp.tier else new_fp.file_id
                issues.append(ValidationIssue(
                    severity="error",
                    platform=new_group_key,
                    issue_type="dose_mismatch",
                    message=(
                        f"Dose groups in {new_fp.filename} differ from "
                        f"{fp.filename} ({fp.file_type})"
                    ),
                    files_involved=[new_fp.file_id, fid],
                    suggested_precedence=suggested,
                    details={
                        "new_doses": new_fp.dose_groups,
                        "existing_doses": fp.dose_groups,
                    },
                ))

    # Check for redundancy (same tier + similar structure)
    new_sig = (new_fp.platform, new_fp.data_type, tuple(new_fp.sexes), tuple(new_fp.dose_groups))
    for fid, fp in same_platform.items():
        if fp.tier == new_fp.tier:
            existing_sig = (fp.platform, fp.data_type, tuple(fp.sexes), tuple(fp.dose_groups))
            if new_sig == existing_sig and new_fp.endpoint_names[:10] == fp.endpoint_names[:10]:
                issues.append(ValidationIssue(
                    severity="info",
                    platform=new_group_key,
                    issue_type="redundant_files",
                    message=(
                        f"{new_fp.filename} appears redundant with "
                        f"{fp.filename} (same platform, sexes, doses)"
                    ),
                    files_involved=[new_fp.file_id, fid],
                ))

    return issues
