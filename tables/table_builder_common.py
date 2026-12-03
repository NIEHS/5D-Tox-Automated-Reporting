"""
table_builder_common.py — Shared utilities for NIEHS table builders.

All rule-based table builders (body_weight_table.py, clinical_pathology_table.py,
organ_weight_table.py, tissue_concentration_table.py) use common functions for:
  - Dose key formatting (matching JavaScript's String(number))
  - Mean ± SE computation and display formatting
  - Adaptive decimal place selection by value magnitude
  - Sidecar JSON loading and discovery
  - N-row construction with attrition markers
  - Shared footnote constants (BMD definition, stat method)

These were extracted from body_weight_table.py to avoid duplication across
the per-platform builders.  body_weight_table.py now imports from here too.
"""

from __future__ import annotations

from common.animal_selection import is_biosampling

import json
import math
import os
import re


# ---------------------------------------------------------------------------
# Constants — shared NIEHS table text
# ---------------------------------------------------------------------------

# The BMD/BMDL definition line that appears ABOVE the lettered footnotes is
# built per table from the BMR(s) its BMDs were fit at (bmd_definition_footnote):
# it was a literal "one standard deviation" for every table of every study.

# Significance-marker text.  The `*` / `**` markers themselves are baked
# into the mean ± SE cell strings upstream by bmdx-pipe's build_table_data;
# the legend explaining them, and each table's statistical-method footnote,
# are written from the study's method profile (pipeline.method_profile
# marker_legend / statistics_sentence, ADR-0027) so they name what ran.

# The semantics paragraph: what a marker on a dosed-group cell means
# versus a marker on the vehicle-control cell.  Applies to every apical
# table that carries `*` / `**` markers.
SIGNIFICANCE_EXPLANATION = (
    "Statistical significance for a dosed group indicates a significant "
    "pairwise test compared to the vehicle control group. Statistical "
    "significance for the vehicle control group indicates a significant "
    "trend test."
)


def significance_explanation(dose_unit: str | None = None) -> str:
    """SIGNIFICANCE_EXPLANATION naming the study's control group — the
    chamber control in an inhalation (ppm) study, which has no vehicle."""
    from pipeline.study_design import control_group

    return SIGNIFICANCE_EXPLANATION.replace("vehicle control", control_group(dose_unit))


# ---------------------------------------------------------------------------
# Typed footnote model
# ---------------------------------------------------------------------------
# Apical-table footnotes used to be a bare `list[str]`, lettered a/b/c... by
# position in whichever renderer happened to walk the list — with the cell
# superscript markers lettered by a *separate* counter inside the builder.
# Two independent counters that only lined up by luck, plus a `*`/`**`
# significance legend that was computed and then never rendered at all.
#
# This model replaces that.  A footnote is now a typed record:
#
#   {"kind": "legend",     "text": str}
#       The `*`/`**` significance legend / explanation.  Rendered as an
#       unlettered block above the lettered footnotes.  No letter, no marker.
#
#   {"kind": "definition", "text": str}
#       An abbreviation / BMD definition paragraph.  Unlettered, rendered
#       above the lettered footnotes.
#
#   {"kind": "lettered",   "text": str, "id": str,
#    "marker": {"target": "caption" | "header" | "cells" | "none"},
#    "letter": str}        # <- assigned by finalize_footnotes, not the builder
#       A lettered footnote.  `id` is a stable identity (NOT the letter);
#       `marker.target` declares where the letter also appears:
#         "caption" — superscripted after the table's caption (a table with
#                    no first-column header: NIEHS-07 … 10's plasma table)
#         "header" — superscripted on the table's first-column header
#                    ("Endpoint^a,b": the notes on the whole table)
#         "cells"  — superscripted on specific row cells; the rows name
#                    this footnote by `id` via their `marker_refs` dict
#         "none"   — appears only in the footnote list, no in-table marker
#
# A row that hosts a cell marker carries `marker_refs: {cell: footnote_id}` —
# the stable id (or a list of ids, "6^c,d"), never a letter.  The cell is a
# dose key (js_dose_key), "label" (the row's label: "Relative (mg/g)^e"), or
# "bmd"/"bmdl".  `finalize_footnotes` is the single place that turns ids into
# letters: it assigns the letters and derives each row's
# `markers: {cell: "c" | "c,d"}` from `marker_refs`.  Because it always
# re-derives from `marker_refs`, it is idempotent and safe to run again after
# more footnotes are merged in downstream (see report_data.py).  The emitters
# print the letters (rendering.render_common.apical_table_plan).

# ---------------------------------------------------------------------------
# Report-level organ allowlist (per-area limiting factor)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Report-level data-selection predicates — MOVED to document_model/filters.py.
#
# These decide WHICH data appears in a report (sexes/assays/organs/genes/gene
# sets); they are report-level data selection, not table-cell construction, and
# are used across pipeline/ narrative/ rendering/ as well as here.  They were
# historically extracted into this "table builder utility" module by proximity
# (the organ matcher started inside body_weight_table.py).  They now live in
# document_model/filters.py beside the filter *config* loaders.
#
# Re-exported here so existing `from tables.table_builder_common import
# organ_allowed` (etc.) call sites keep working.  Prefer importing from
# document_model.filters in new code.
# ---------------------------------------------------------------------------
from document_model.filters import (  # noqa: E402,F401
    filter_allows,
    organ_allowed,
    sex_allowed,
    assay_allowed,
    gene_allowed,
    gene_set_allowed,
    filter_genomics_sections,
)


def present_sexes(table_data: dict) -> list[str]:
    """The sexes that actually have rows in a builder's sex-keyed `table_data`,
    in canonical order ("Male", "Female")."""
    keys = {str(k).strip().title(): v for k, v in (table_data or {}).items()}
    return [s for s in ("Male", "Female") if keys.get(s)]


def sex_subject(table_data: dict, design: dict | None = None) -> str:
    """The caption subject for the sexes PRESENT in the table and the study's
    species — "Male and Female Rats", "Female Mice" — or the bare species when
    the table carries no sex dimension.  Captions must state what the data
    shows, never a fixed sex or species.  ``design`` is the study design
    (pipeline.study_design.study_design_facts); None ⇒ the standard design."""
    from pipeline.study_design import require_design, species_plural

    species = species_plural(require_design(design), capitalize=True)
    sexes = present_sexes(table_data)
    return f"{' and '.join(sexes)} {species}" if sexes else species


def apical_caption(template: str, table_data: dict, compound_name: str,
                   design: dict | None = None) -> str:
    """Fill an apical caption template's {subject} ("Male Rats") and
    {treatment} ("Administered Triclosan for Five Days" / "Exposed to … for
    Five Days") from the table's sexes and the study design (None ⇒ the
    standard design)."""
    from pipeline.study_design import require_design, caption_treatment

    facts = require_design(design)
    return (template.replace("{subject}", sex_subject(table_data, design))
            .replace("{treatment}", caption_treatment(facts, compound_name)))


def legend_footnote(text: str) -> dict:
    """Build a `legend` footnote record (unlettered, e.g. the `*`/`**` key)."""
    return {"kind": "legend", "text": text}


def definition_footnote(text: str) -> dict:
    """Build a `definition` footnote record (unlettered abbreviation paragraph)."""
    return {"kind": "definition", "text": text}


def bmd_definition_footnote(bmrs: list[dict] | None) -> dict:
    """The `definition` record of a table's BMD/BMDL columns, for the benchmark
    response(s) its BMDs were fit at (tables.apical_bmds.platform_bmrs of the
    study's record of the apical BMD method).  It is not lettered: a standalone
    paragraph below the table rule, before footnote (a).  The record carries
    the BMRs (``bmrs``): the column headers' subscript is read from it
    (render_common.apical_table_plan), so header and definition cannot
    disagree.  No BMR given: the terms alone, and no subscript."""
    from tables.apical_bmds import bmd_terms

    bmrs = [dict(b) for b in bmrs or [] if isinstance(b, dict) and b.get("factor") is not None]
    return {"kind": "definition", "bmrs": bmrs,
            "text": f"{bmd_terms(bmrs)}; NA = not applicable; ND = not determined."}


MARKER_TARGETS = ("caption", "header", "cells", "none")


def lettered_footnote(text: str, footnote_id: str, target: str = "none") -> dict:
    """
    Build a `lettered` footnote record.

    Args:
        text:        The footnote sentence.
        footnote_id: A stable identity string (e.g. "data_format",
                     "attrition_333_male").  Rows reference this id in their
                     `marker_refs`; it is NOT the displayed letter.
        target:      Where the assigned letter also appears in the table —
                     "caption", "header", "cells", or "none" (default).
    """
    if target not in MARKER_TARGETS:
        raise ValueError(
            f"lettered_footnote target must be one of {MARKER_TARGETS}, got {target!r}"
        )
    return {
        "kind": "lettered",
        "text": text,
        "id": footnote_id,
        "marker": {"target": target},
    }


def finalize_footnotes(
    footnotes: list[dict],
    serialized_rows: dict[str, list[dict]] | None = None,
) -> list[dict]:
    """
    Assign letters to lettered footnotes and derive row cell markers.

    This is the single lettering authority for the typed footnote model.
    It walks `footnotes` in order: every `kind == "lettered"` record gets
    the next sequential letter (a, b, c, ...) written into `fn["letter"]`;
    `legend` and `definition` records are skipped (they carry no letter).

    It then walks `serialized_rows` ({sex: [row, ...]}) and, for every row
    carrying a `marker_refs` dict ({cell: footnote_id or [ids]}), derives a
    fresh `markers` dict ({cell: "c" or "c,d"}) by resolving each id through
    the letter map.  `marker_refs` is the stable, builder-owned source of
    truth; `markers` is always rebuilt from it — so this function is
    idempotent and may be called again after additional footnotes are
    merged into the list (report_data.py does exactly that).

    Args:
        footnotes:       The typed footnote list.  Mutated in place — each
                         lettered record gains a `letter` field.
        serialized_rows: {sex: [row dict, ...]}.  Rows with `marker_refs`
                         gain/refresh a derived `markers` dict.  May be
                         None for footnote lists that have no cell markers.

    Returns:
        The same `footnotes` list (mutated), for call-site convenience.
    """
    # Pass 1: assign letters to lettered footnotes, build id -> letter map.
    letter_ord = ord("a")
    id_to_letter: dict[str, str] = {}
    for fn in footnotes:
        if not isinstance(fn, dict) or fn.get("kind") != "lettered":
            continue
        letter = chr(letter_ord)
        letter_ord += 1
        fn["letter"] = letter
        fid = fn.get("id")
        if fid:
            id_to_letter[fid] = letter

    # Pass 2: re-derive each row's `markers` dict from its stable
    # `marker_refs`.  A ref pointing at an unknown id (e.g. a footnote that
    # was removed) is dropped rather than rendered as a dangling marker.
    for rows in (serialized_rows or {}).values():
        for row in rows:
            refs = row.get("marker_refs")
            if not refs:
                continue
            markers = {}
            for cell, fids in refs.items():
                letters = sorted(id_to_letter[f] for f in _ids(fids) if f in id_to_letter)
                if letters:
                    markers[cell] = ",".join(letters)
            row["markers"] = markers

    return footnotes


def _ids(fids) -> list[str]:
    """A cell's footnote ids: one id or a list of them."""
    return [fids] if isinstance(fids, str) else list(fids or [])


def add_marker_ref(row: dict, cell: str, footnote_id: str) -> None:
    """Point ``row``'s ``cell`` (a dose key, "label", "bmd", "bmdl") at a
    footnote as well as any it already points at ("6^c,d")."""
    refs = row.setdefault("marker_refs", {})
    ids = _ids(refs.get(cell))
    if footnote_id not in ids:
        ids.append(footnote_id)
    refs[cell] = ids[0] if len(ids) == 1 else ids


# ---------------------------------------------------------------------------
# Shared apical missing-animal pipeline
# ---------------------------------------------------------------------------
# Apical tables built from sidecar data (clinical pathology, organ weight)
# share the same missing-animal story, so the detection and footnote-building
# live here rather than being copied per builder:
#
#   detect_core_animal_availability  — scans a sidecar's Core Animals and
#       splits each dose group into "has usable data" vs "all-NA"; also
#       reports the per-dose total.
#   build_sample_availability_footnotes — turns the all-NA animals into
#       deduped-by-count "sample not received" footnotes (one footnote per
#       distinct count, its marker on every affected n-row cell).
#   build_attrition_footnote — turns whole-dose-groups-with-no-data into a
#       single "all rats found dead" footnote.
#
# Body weight does NOT use this pipeline: its missing-animal model is
# death-based (per-animal terminal-day tracking), not all-NA, so it keeps
# its own attrition logic in body_weight_table.py.

def _day(obs: dict) -> int | None:
    m = re.search(r"-?\d+", str(obs.get("day") or ""))
    return int(m.group()) if m else None


def _has_value(obs: dict) -> bool:
    v = obs.get("value")
    return bool(v and str(v).strip() and str(v).strip().upper() != "NA")


def removed_early(sc: dict) -> set[str]:
    """The Core Animals of a sidecar whose last recorded value is before the
    scheduled removal (the latest day any Core Animal has a value on): found
    dead or moribund, weighed at death.  Integration leaves their organ
    weights out (bmdx_pipe.pool_integrator._keep_scheduled_removals)."""
    last: dict[str, int] = {}
    for aid, rec in (sc or {}).get("animals", {}).items():
        if is_biosampling(rec.get("selection")):
            continue
        days = [d for o in rec.get("observations", []) if _has_value(o)
                and (d := _day(o)) is not None]
        if days:
            last[aid] = max(days)
    scheduled = max(last.values(), default=None)
    return {aid for aid, d in last.items() if d < scheduled}


def roster_sidecars(sidecar_paths: dict[str, str]) -> dict[str, dict]:
    """The study roster beside a platform's sidecars: the body weight
    sidecars of the same session (every animal on study), {} when none."""
    any_path = next(iter((sidecar_paths or {}).values()), None)
    if not any_path:
        return {}
    session_dir = os.path.dirname(os.path.dirname(any_path))
    return {sex: load_sidecar(p) for sex, p in
            find_sidecar_paths(session_dir, platform="Body Weight").items()}


def whole_groups_removed_early(roster: dict[str, dict] | None) -> dict[str, dict[float, int]]:
    """``{sex: {dose: n}}``: the dose groups of the study roster (the body
    weight sidecars: every animal on study) none of whose Core Animals reached
    the scheduled removal."""
    out: dict[str, dict[float, int]] = {}
    for sex, sc in (roster or {}).items():
        early = removed_early(sc)
        by_dose: dict[float, list[bool]] = {}
        for aid, rec in (sc or {}).get("animals", {}).items():
            if not is_biosampling(rec.get("selection")):
                by_dose.setdefault(rec["dose"], []).append(aid in early)
        groups = {d: len(f) for d, f in by_dose.items() if f and all(f)}
        if groups:
            out[sex] = groups
    return out


def detect_core_animal_availability(
    sidecar_data: dict[str, dict],
    scheduled_only: bool = False,
) -> tuple[
    dict[str, dict[float, int]],
    dict[str, dict[float, int]],
    dict[str, dict[float, list[str]]],
]:
    """
    Scan sidecar Core Animals for sample availability, per sex and dose.

    Biosampling Animals are excluded — they are a separate cohort and
    never count toward an apical table's N.  A Core Animal is "available"
    if it has at least one non-empty, non-"NA" observation value; one
    whose every observation is empty/NA is a missing-sample animal
    (sample not received, clotted, insufficient volume, etc.).

    Args:
        sidecar_data: {sex: parsed-sidecar-dict}, as returned by
                      load_sidecar() per sex.
        scheduled_only: an animal removed early (removed_early: weighed at
                      death) counts in the group's total but neither as
                      available nor as a missing sample — organ weights,
                      which count the scheduled necropsy only.

    Returns:
        A 3-tuple of per-sex, per-dose dicts:
          - core_n_by_sex_dose:     {sex: {dose: count with usable data}}
          - total_core_by_sex_dose: {sex: {dose: total Core Animals}}
          - missing_sample_animals: {sex: {dose: [animal_id, ...] with no data}}
    """
    core_n_by_sex_dose: dict[str, dict[float, int]] = {}
    total_core_by_sex_dose: dict[str, dict[float, int]] = {}
    missing_sample_animals: dict[str, dict[float, list[str]]] = {}

    for sex, sc in sidecar_data.items():
        dose_with_data: dict[float, set[str]] = {}
        dose_all: dict[float, set[str]] = {}
        dose_missing: dict[float, list[str]] = {}

        early = removed_early(sc) if scheduled_only else set()
        for aid, rec in sc.get("animals", {}).items():
            selection = rec.get("selection", "Unknown")
            # Include Core Animals and animals with unknown selection.
            # "Unknown" means the CSV had no Selection column — those are
            # implicitly Core Animals (e.g. a Hormones CSV with no
            # Biosampling cohort provides no Selection column).
            if is_biosampling(selection):
                continue
            dose = rec["dose"]
            dose_all.setdefault(dose, set()).add(aid)
            if aid in early:
                continue

            # A value the package left out (ADR-0037) was received: the
            # animal is not a missing sample for it.
            has_data = any(
                isinstance(obs.get("excluded"), dict)
                or (obs.get("value") and obs["value"].strip()
                    and obs["value"].strip().upper() != "NA")
                for obs in rec.get("observations", [])
            )
            if has_data:
                dose_with_data.setdefault(dose, set()).add(aid)
            else:
                dose_missing.setdefault(dose, []).append(aid)

        core_n_by_sex_dose[sex] = {
            dose: len(aids) for dose, aids in dose_with_data.items()
        }
        total_core_by_sex_dose[sex] = {
            dose: len(aids) for dose, aids in dose_all.items()
        }
        missing_sample_animals[sex] = dose_missing

    return core_n_by_sex_dose, total_core_by_sex_dose, missing_sample_animals


def build_sample_availability_footnotes(
    missing_sample_animals: dict[str, dict[float, list[str]]],
    total_core_by_sex_dose: dict[str, dict[float, int]],
    sorted_doses: list[float],
) -> tuple[list[dict], dict[str, dict[float, str]]]:
    """
    Build deduped "sample not received" footnotes from all-NA Core Animals.

    One footnote per DISTINCT missing-sample COUNT — NOT per (sex, dose).
    "One sample ... was not received" / "2 samples ... were not received"
    each appear once; the footnote's letter is superscripted on every
    n-row cell that has that count.  (A per-(sex, dose) footnote — the old
    behavior — produced a dozen near-duplicates for a dense table like
    hematology.)  Footnotes are created in first-appearance order — Male
    before Female, lowest dose first — so the first marker the reader
    meets is "c".

    A dose group where EVERY Core Animal is missing data is skipped here:
    that is whole-group attrition, handled by build_attrition_footnote(),
    not a sample-availability note.

    Args:
        missing_sample_animals: {sex: {dose: [animal_id, ...]}} from
                                detect_core_animal_availability().
        total_core_by_sex_dose: {sex: {dose: total Core Animals}} — used
                                to tell partial missing from whole-group
                                attrition.
        sorted_doses:           Ordered dose list (column order).

    Returns:
        (footnote_records, n_row_marker_refs) where footnote_records is a
        list of typed `lettered` footnote dicts (target "cells") and
        n_row_marker_refs is {sex: {dose: footnote_id}} for the caller to
        merge onto its n-rows before finalize_footnotes runs.
    """
    footnotes: list[dict] = []
    n_row_marker_refs: dict[str, dict[float, str]] = {}
    fid_by_count: dict[int, str] = {}

    for sex in ("Male", "Female"):
        missing = missing_sample_animals.get(sex, {})
        totals = total_core_by_sex_dose.get(sex, {})
        n_row_marker_refs.setdefault(sex, {})
        for dose in sorted_doses:
            missing_at_dose = missing.get(dose, [])
            if not missing_at_dose:
                continue
            count = len(missing_at_dose)
            # Whole-group attrition (every Core Animal missing) belongs to
            # build_attrition_footnote, not here — skip it so we don't emit
            # an orphaned "N samples not received" note for a dead group.
            if count >= totals.get(dose, 0) > 0:
                continue
            fid = fid_by_count.get(count)
            if fid is None:
                # First (sex, dose) seen with this count — emit the footnote.
                # "dose group(s)" because one footnote can span several.
                fid = f"sample_avail_count_{count}"
                if count == 1:
                    text = (
                        "One sample in the indicated dose group(s) was "
                        "not received."
                    )
                else:
                    text = (
                        f"{count} samples in the indicated dose group(s) "
                        f"were not received."
                    )
                footnotes.append(lettered_footnote(text, fid, target="cells"))
                fid_by_count[count] = fid
            n_row_marker_refs[sex][dose] = fid

    return footnotes, n_row_marker_refs


def _latest_observation_day(sidecar_data: dict[str, dict] | None,
                            groups: list[tuple[str, float]]) -> int | None:
    """The latest study day ("SD3" -> 3) any Core Animal in the given
    (sex, dose) groups has an observation recorded on — when the last of them
    was removed.  None when the sidecars record no day for them."""
    wanted = set(groups)
    latest: int | None = None
    for sex, sc in (sidecar_data or {}).items():
        for rec in (sc or {}).get("animals", {}).values():
            if is_biosampling(rec.get("selection")) or (sex, rec.get("dose")) not in wanted:
                continue
            for obs in rec.get("observations", []):
                m = re.search(r"-?\d+", str(obs.get("day") or ""))
                if m and (latest is None or int(m.group()) > latest):
                    latest = int(m.group())
    return latest


def build_attrition_footnote(
    total_core_by_sex_dose: dict[str, dict[float, int]],
    core_n_by_sex_dose: dict[str, dict[float, int]],
    sorted_doses: list[float],
    dose_unit: str,
    design: dict | None = None,
    sidecar_data: dict[str, dict] | None = None,
) -> tuple[dict | None, dict[str, dict[float, str]]]:
    """
    Build a single attrition footnote for whole dose groups with no data.

    A (sex, dose) group is "attrited" when it had Core Animals
    (total > 0) but none with usable data (core_n == 0) — every animal
    died or was moribund before the sample could be collected.  One
    footnote covers every such group; the affected dose groups are named
    in the text (derived, not hard-coded), and the footnote's letter is
    superscripted on the first attrited (sex, dose) n-row cell.

    Args:
        total_core_by_sex_dose: {sex: {dose: total Core Animals}}.
        core_n_by_sex_dose:     {sex: {dose: count with usable data}}.
        sorted_doses:           Ordered dose list.
        dose_unit:              Dose unit string for the footnote text.
        design:                 Study design facts (pipeline.study_design) for
                                the species word; None ⇒ the standard design.
        sidecar_data:           {sex: parsed sidecar} the counts came from; the
                                attrited groups' Core Animals' latest recorded
                                observation day is the "by study day N" in the
                                text.  No day recorded (or no sidecars) ⇒ "before
                                study termination" — the day is never assumed.

    Returns:
        (footnote_record_or_None, n_row_marker_refs).  The record is a
        typed `lettered` footnote dict (target "cells"), or None when no
        whole-group attrition was found.  n_row_marker_refs is
        {sex: {dose: "attrition"}} for the caller to merge.
    """
    dead: list[tuple[str, float]] = []
    for sex in ("Male", "Female"):
        total = total_core_by_sex_dose.get(sex, {})
        with_data = core_n_by_sex_dose.get(sex, {})
        for dose in sorted_doses:
            if total.get(dose, 0) > 0 and with_data.get(dose, 0) == 0:
                dead.append((sex, dose))

    if not dead:
        return None, {}

    dead_doses = sorted({d for _, d in dead})
    dead_sexes = sorted({s for s, _ in dead})
    dose_str = " and ".join(
        format_dose_label(d, dose_unit) for d in dead_doses
    )
    sex_str = (
        "male and female" if len(dead_sexes) == 2
        else dead_sexes[0].lower()
    )
    from pipeline.study_design import require_design, species_plural

    animals = species_plural(require_design(design))
    removal_day = _latest_observation_day(sidecar_data, dead)
    when = (f"by study day {removal_day}" if removal_day is not None
            else "before study termination")
    text = (
        f"All {sex_str} {dose_str} {dose_unit} {animals} were found dead "
        f"or moribund and euthanized {when}."
    )
    # Marker on the first attrited (sex, dose) cell — the footnote text
    # names every affected group, so one marker introduces it.
    first_sex, first_dose = dead[0]
    n_row_marker_refs = {first_sex: {first_dose: "attrition"}}
    return (
        lettered_footnote(text, "attrition", target="cells"),
        n_row_marker_refs,
    )


# ---------------------------------------------------------------------------
# Shared skeleton of the sidecar + NTP-stats tables (organ weight, clinical
# pathology).  Body weight computes its own values and footnotes.
# ---------------------------------------------------------------------------

# The lettered data-format footnote of the organ-weight and clinical-pathology
# tables [Canonical, NIEHS Report 10].  Body weight's names grams.
FOOTNOTE_MEAN_SE_FORMAT = "Data are displayed as mean \u00b1 standard error of the mean."


def collect_table_doses(sidecar_data: dict[str, dict], ntp_stats: dict[str, list]) -> list[float]:
    """Every dose of the table's columns, ascending: each sidecar animal's dose
    plus every dose an NTP stats row has a value for (in case a sidecar is
    incomplete), so both sexes share one column set."""
    doses: set[float] = set()
    for sc in sidecar_data.values():
        for rec in sc.get("animals", {}).values():
            doses.add(rec["dose"])
    for sex_rows in ntp_stats.values():
        for row in sex_rows:
            vbd = row.get("values_by_dose", {}) if isinstance(row, dict) else getattr(row, "values_by_dose", {})
            for d_str in vbd.keys():
                try:
                    doses.add(float(d_str))
                except (ValueError, TypeError):
                    pass
    return sorted(doses)


def standard_apical_footnotes(dose_unit: str, method, platform: str,
                              bmrs: list[dict] | None = None) -> list[dict]:
    """The footnotes every organ-weight / clinical-pathology table opens with,
    in render order: the significance explanation and */** marker key
    (legends), the BMD/BMDL definition, (a) the data format and, when the
    study's method profile names tests for ``platform``, (b) the statistical
    method — both marked on the first-column header ("Endpoint^a,b", as
    NIEHS-07 … 13 print them).  ``method`` None ⇒ the session's default method profile.
    ``bmrs``: the benchmark response(s) the table's BMDs were fit at."""
    from pipeline.method_profile import marker_legend, session_method, statistics_sentence

    method = method if method is not None else session_method(None)
    footnotes: list[dict] = [
        legend_footnote(significance_explanation(dose_unit)),
        legend_footnote(marker_legend(method)),
        bmd_definition_footnote(bmrs),
        lettered_footnote(FOOTNOTE_MEAN_SE_FORMAT, "data_format", target="header"),
    ]
    stat_text = statistics_sentence(method, method.pairwise(platform))
    if stat_text:
        footnotes.append(lettered_footnote(stat_text, "stat_method", target="header"))
    return footnotes


def availability_footnotes(
    sidecar_data: dict[str, dict],
    availability: tuple,
    sorted_doses: list[float],
    dose_unit: str,
    design: dict | None,
    roster: dict[str, dict] | None = None,
) -> tuple[list[dict], dict[str, dict[float, str]]]:
    """The sample-availability footnotes plus the attrition footnote, and the
    merged ``{sex: {dose: footnote_id}}`` n-row marker bindings of both.
    ``availability`` is detect_core_animal_availability's result.

    ``roster`` (the study's body weight sidecars) names the dose groups that
    were all removed before the scheduled removal although this platform's
    sidecars hold none of their animals (NIEHS-10's clinical pathology at 333
    and 1,000 mg/kg): the attrition note covers them too, its day from the
    roster."""
    core_n_by_sex_dose, total_core_by_sex_dose, missing_sample_animals = availability
    records, sa_refs = build_sample_availability_footnotes(
        missing_sample_animals, total_core_by_sex_dose, sorted_doses,
    )
    totals = {sex: dict(d) for sex, d in total_core_by_sex_dose.items()}
    day_source = sidecar_data
    absent = {sex: {d: n for d, n in groups.items() if not totals.get(sex, {}).get(d)}
              for sex, groups in whole_groups_removed_early(roster).items()}
    if any(absent.values()):
        for sex, groups in absent.items():
            totals.setdefault(sex, {}).update(groups)
        day_source = _merge_day_sources(sidecar_data, roster or {})
    attr_record, attr_refs = build_attrition_footnote(
        totals, core_n_by_sex_dose, sorted_doses, dose_unit, design, day_source,
    )
    if attr_record is not None:
        records.append(attr_record)
    n_row_marker_refs: dict[str, dict[float, str]] = {}
    for refs in (sa_refs, attr_refs):
        for sex, dose_refs in refs.items():
            n_row_marker_refs.setdefault(sex, {}).update(dose_refs)
    return records, n_row_marker_refs


def _merge_day_sources(sidecar_data: dict[str, dict], roster: dict[str, dict]) -> dict[str, dict]:
    """Per sex, the platform's animals and the roster's (the roster's only for
    the animals the platform lacks), for _latest_observation_day."""
    out: dict[str, dict] = {}
    for sex in dict.fromkeys([*sidecar_data, *roster]):
        animals = dict((roster.get(sex) or {}).get("animals", {}))
        animals.update((sidecar_data.get(sex) or {}).get("animals", {}))
        out[sex] = {"animals": animals}
    return out


def attach_n_row_marker_refs(
    serialized: dict[str, list[dict]], n_row_marker_refs: dict[str, dict[float, str]],
) -> None:
    """Bind each sex's footnote ids to the cells of its n-row (the first row,
    built before the footnotes existed); finalize_footnotes then turns the
    ids into letters."""
    for sex, rows in serialized.items():
        sex_refs = n_row_marker_refs.get(sex, {})
        if sex_refs and rows and rows[0].get("is_n_row"):
            for d, fid in sex_refs.items():
                add_marker_ref(rows[0], js_dose_key(d), fid)


# ---------------------------------------------------------------------------
# Values the package says were left out (ADR-0037)
# ---------------------------------------------------------------------------
# A sidecar observation the conversion left out keeps no value and carries the
# mark ``excluded`` (bmdx_pipe.excluded_values).  The statistics are already
# without it; the table says so on the cell, as NIEHS-12 Table 3 does:
# "n = 9. One value was excluded as an outlier."

_COUNT_WORDS = ("", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten")


def excluded_by_endpoint(sc: dict) -> dict[str, dict[float, list[dict]]]:
    """``{endpoint (lower case): {dose: [{animal_id, day, reason}, ...]}}``:
    the Core Animals' values of a sidecar that were left out."""
    out: dict[str, dict[float, list[dict]]] = {}
    for aid, rec in (sc or {}).get("animals", {}).items():
        if is_biosampling(rec.get("selection")):
            continue
        for obs in rec.get("observations", []):
            ex = obs.get("excluded")
            if isinstance(ex, dict):
                out.setdefault(str(obs.get("endpoint", "")).strip().lower(), {}).setdefault(
                    rec["dose"], []).append(
                        {"animal_id": aid, "day": obs.get("day"), "reason": ex.get("reason")})
    return out


def core_n_with_values(sc: dict, endpoints: list[str], dose: float) -> int:
    """How many Core Animals of a dose group have a number for every one of
    ``endpoints`` (a row's endpoint, or the inputs of a derived one)."""
    wanted = {str(e).strip().lower() for e in endpoints}
    n = 0
    for rec in (sc or {}).get("animals", {}).values():
        if is_biosampling(rec.get("selection")) or rec.get("dose") != dose:
            continue
        have = set()
        for obs in rec.get("observations", []):
            try:
                float(obs.get("value"))
            except (TypeError, ValueError):
                continue
            have.add(str(obs.get("endpoint", "")).strip().lower())
        n += wanted <= have
    return n


def excluded_note_text(n: int, reasons: list[str]) -> str:
    """The note of a cell some of whose values were left out:
    "n = 9. One value was excluded as an outlier."."""
    from bmdx_pipe.excluded_values import NOTE_PHRASES
    sentences = []
    for reason in dict.fromkeys(reasons):
        count = reasons.count(reason)
        subject = (f"{_COUNT_WORDS[count]} value was" if count == 1
                   else f"{_COUNT_WORDS[count] if count < len(_COUNT_WORDS) else count} values were")
        sentences.append(f"{subject} excluded {NOTE_PHRASES[reason]}.")
    return f"n = {n}. " + " ".join(sentences)


def note_excluded_cell(footnotes: list[dict], row: dict, dose: float, n: int,
                       reasons: list[str]) -> None:
    """Mark a row's cell of one dose with the note that values were left out
    of it; the note is added to ``footnotes`` once per distinct wording.

    The note is printed whatever the report's ``table_notes:
    outlier_exclusions`` says: that switch is for the exclusions a rule makes
    (the internal dose outlier test, which NIEHS-12 applies without a note);
    a value the package names is noted (NIEHS-12 Table 3 notes its one)."""
    text = excluded_note_text(n, reasons)
    fid = "excluded_" + re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    if not any(isinstance(f, dict) and f.get("id") == fid for f in footnotes):
        footnotes.append(lettered_footnote(text, fid, target="cells"))
    add_marker_ref(row, js_dose_key(dose), fid)


# ---------------------------------------------------------------------------
# Dose key formatting
# ---------------------------------------------------------------------------

def js_dose_key(dose: float) -> str:
    """
    Format a dose float as a string matching JavaScript's String(number).

    JavaScript's String(0.15) produces "0.15", String(0.0) produces "0",
    String(1000.0) produces "1000".  Python's str(0.0) produces "0.0".
    We need consistent keys between Python serialization and JavaScript
    object property access.

    Args:
        dose: A numeric dose value (e.g., 0.0, 0.3, 1.0, 10.0).

    Returns:
        String representation matching JavaScript's String(number) behavior.
    """
    if dose == int(dose):
        return str(int(dose))
    return str(dose)


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

def mean_se(values: list[float]) -> tuple[float, float]:
    """
    Compute mean and standard error of the mean for a list of values.

    SE = SD / sqrt(N), where SD uses population-corrected (N-1) denominator
    (Bessel's correction), matching the standard biostatistical convention.

    Args:
        values: List of numeric values.  Empty list returns (0.0, 0.0).

    Returns:
        (mean, se) tuple.  If N < 2, SE is 0.0 (no variability estimable
        from a single observation).
    """
    n = len(values)
    if n == 0:
        return (0.0, 0.0)
    mean_val = sum(values) / n
    if n < 2:
        return (mean_val, 0.0)
    variance = sum((v - mean_val) ** 2 for v in values) / (n - 1)
    se_val = math.sqrt(variance) / math.sqrt(n)
    return (mean_val, se_val)


def format_mean_se(mean: float, se: float, decimals: int = 1) -> str:
    """
    Format mean ± SE as a display string matching NIEHS reference style.

    Uses non-breaking spaces (U+00A0) around the ± (U+00B1) so the value
    never wraps across lines in the PDF table — "296.5 ± 4.4" stays on
    one line regardless of column width.

    Args:
        mean:     The arithmetic mean.
        se:       The standard error of the mean.
        decimals: Number of decimal places (default 1).

    Returns:
        Formatted string like "296.5\u00a0±\u00a04.4".
    """
    return f"{_round_half_up(mean, decimals)}\u00a0\u00b1\u00a0{_round_half_up(se, decimals)}"


def format_mean_se_sig(mean: float, se: float, sig_figs: int = 3) -> str:
    """Mean ± SE with each number at `sig_figs` significant figures, rounded
    independently ("33.8 ± 4.43", "137 ± 10.6") — the NIEHS tissue-concentration
    style (the method profile's internal_dose.sig_figs)."""
    return (f"{_round_sig_half_up(mean, sig_figs)}\u00a0\u00b1\u00a0"
            f"{_round_sig_half_up(se, sig_figs)}")


def _round_sig_half_up(value: float, sig_figs: int) -> str:
    """`value` at `sig_figs` significant figures, halves rounded up, written
    positionally: trailing zeros kept ("50.0", "0.630") and no exponent for
    large values ("19500", "700").  Zero prints as "0"."""
    from decimal import ROUND_HALF_UP, Decimal

    d = Decimal(f"{value:.12g}")  # settle binary noise, as _round_half_up does
    if d == 0:
        return "0"
    exp = d.adjusted() - sig_figs + 1
    q = d.quantize(Decimal(1).scaleb(exp), rounding=ROUND_HALF_UP)
    if q.adjusted() > d.adjusted():  # rounded up a decade: 99.96 -> 100, not 100.0
        q = q.quantize(Decimal(1).scaleb(exp + 1), rounding=ROUND_HALF_UP)
    return str(int(q)) if q == q.to_integral_value() and q.as_tuple().exponent >= 0 else f"{q:f}"


def _round_half_up(value: float, decimals: int) -> str:
    """`value` at `decimals` places, halves rounded up as printed tables do.
    Binary floats miss exact decimal halves — the mean of 1.19, 1.16, 1.14
    and 1.21 is 1.175 but computes as 1.17499…, which f"{:.2f}" prints as
    "1.17" — so the value is first settled to 10 significant decimals.  A
    value that rounds to zero prints unsigned: a mean gain of -0.04 g is
    "0.0", as NIEHS-12 prints it, not "-0.0"."""
    from decimal import ROUND_HALF_UP, Decimal

    q = Decimal(repr(round(value, 10))).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    return str(q.copy_abs() if q == 0 else q)


def format_row_cell(shown, decimals: int | None, stats=None, values=None) -> str:
    """One mean ± SE cell at its row's precision (tables.display_precision).

    `stats` is the unrounded [mean, se] the statistics carry
    (TableRow.mean_se_by_dose); `values` the group's individual values when
    only those are at hand.  The significance marker on the already-formatted
    cell (`shown`, e.g. "97.30 ± 11.70*") is kept.  A group without a positive
    SE prints the mean alone, as the statistics step does.  With no precision
    or no numbers, `shown` is returned as it is.
    """
    if decimals is None:
        return shown
    if stats and stats[0] is not None:
        m, s = stats[0], stats[1]
    elif values:
        m, s = mean_se(values)
    else:
        return shown
    marker = re.search(r"\*+$", str(shown or "").strip())
    marker = marker.group() if marker else ""
    if s is not None and s > 0:
        return format_mean_se(m, s, decimals) + marker
    return f"{_round_half_up(m, decimals)}{marker}"


def adaptive_decimals(*values: float) -> int:
    """
    Choose decimal places by value magnitude for NIEHS table display.

    The NIEHS reference uses different decimal precision depending on the
    measurement scale:
      - Large values (≥100): 1 decimal (e.g., body weight "296.5 ± 4.4")
      - Medium values (≥1):  2 decimals (e.g., organ weight "1.06 ± 0.03")
      - Small values (≥0.01): 3 decimals (e.g., hormone "0.123 ± 0.012")
      - Very small (<0.01):  4 decimals

    Args:
        *values: One or more representative values (typically means) to
                 determine the appropriate scale.

    Returns:
        Number of decimal places to use for formatting.
    """
    # Use the maximum absolute value to determine scale
    max_val = max(abs(v) for v in values) if values else 0
    if max_val >= 100:
        return 1
    elif max_val >= 1:
        return 2
    elif max_val >= 0.01:
        return 3
    else:
        return 4


# ---------------------------------------------------------------------------
# Display precision (the configurable rounding "knob")
# ---------------------------------------------------------------------------
# How many digits after the decimal point a raw numeric value is rounded to
# when shown in a report table.  This is the single place the report's
# configurer changes display precision — it is a DISPLAY concern only.  We
# round at render time and never mutate the underlying data, so changing this
# value and re-rendering is enough; no pipeline re-run is needed and the full-
# precision number is always preserved upstream.
#
# Why this exists: some numbers reach the tables as raw modeling-step floats
# carrying ~17 digits of IEEE floating-point noise (e.g. a gene BMD of
# 0.05773500056931743).  Those extra digits are not measured precision — the
# source data has no inherent precision at that scale — so they only make
# columns needlessly wide.  Rounding them for display loses nothing real.
#
# Default is 2; a deployment that wants more or fewer digits overrides it
# (and per-call `decimals=` lets a specific column opt out).
DISPLAY_DECIMALS = 2


def format_display_number(value, decimals: int = DISPLAY_DECIMALS) -> str:
    """
    Round a single numeric value to `decimals` places for table display.

    - None  -> the em-dash placeholder "—" (matches the table convention for
      "no value").
    - Non-numeric input (an already-formatted string, a label, "—") is
      returned unchanged, so this is safe to call on any cell value.
    - A number (int / float / numeric string) is rendered with exactly
      `decimals` digits after the decimal point, e.g. with the default of 2:
      0.05773500056931743 -> "0.06", 1.388534135554733 -> "1.39", 19.85 ->
      "19.85".  Fixed (not stripped) decimals keep a numeric column visually
      aligned.

    `decimals` defaults to the module-level DISPLAY_DECIMALS knob; pass an
    explicit value to override the precision for one call.
    """
    if value is None:
        return "—"
    try:
        num = float(value)
    except (TypeError, ValueError):
        # Already a string label / placeholder / pre-formatted value.
        return str(value)
    return f"{num:.{decimals}f}"


# Pattern that recognises a "mean ± SE" display cell so it can be re-rounded.
#
# It deliberately tolerates everything these strings actually carry by the time
# they reach a renderer:
#   - a leading minus that may be ASCII "-" or the Unicode minus sign "−"
#     (U+2212), since NIEHS-style negative means use the typographic minus;
#   - any spacing around the ± — bmdx-pipe emits plain ASCII spaces (" ± ")
#     while our own format_mean_se emits non-breaking spaces (U+00A0); we
#     normalise U+00A0 to a regular space before matching so one pattern covers
#     both;
#   - an optional trailing significance marker ("*" or "**") that the upstream
#     statistics step bakes onto the SE (e.g. "0.8 ± 0.2*").
# Anything that is NOT a mean ± SE pair (a bare "n" count like "10", an
# incidence cell like "0/10", or a sentinel like "NA"/"ND"/"NVM"/"—") simply
# fails to match and is returned untouched.
_MEAN_SE_RE = re.compile(
    r"^\s*"
    r"(?P<mean>[-−]?\d+(?:\.\d+)?)"   # the mean, optionally negative
    r"\s*±\s*"                         # the ± separator, any surrounding space
    r"(?P<se>\d+(?:\.\d+)?)"               # the standard error
    r"(?P<marker>\*{1,2})?"                # optional significance marker (* or **)
    r"\s*$"
)


def format_mean_se_display(cell, decimals: int | None = None, sig_figs: int | None = None):
    """
    Re-round a pre-formatted "mean ± SE" table cell for display.

    Many apical cells reach the renderer as strings that were already formatted
    upstream (by bmdx-pipe) with inconsistent precision — e.g. one row shows
    "64.8 ± 4.0" while the cell beside it shows "67.00 ± 0.95" and another shows
    "0.0267 ± 0.0033".  That ragged precision widens columns and looks untidy
    next to the NIEHS reference, whose cells are uniform per magnitude
    ("311.0 ± 5.2", "11.48 ± 0.31").  This helper parses such a cell and
    re-emits it at a single, magnitude-appropriate precision.

    Like format_display_number, this is a DISPLAY-time normalisation: it never
    sees or mutates the underlying data, so the configurer can change precision
    and re-render with no pipeline re-run.

    Args:
        cell:     The cell value.  Only strings shaped like "mean ± SE" (with
                  optional sign, spacing, and a trailing * / ** marker) are
                  reformatted; anything else — n counts, "0/10" incidence,
                  "NA"/"ND"/"—", non-strings — is returned unchanged.
        decimals: Number of decimals to use.  When None (the default), the
                  precision is chosen by the mean's magnitude via
                  adaptive_decimals(), reproducing the NIEHS reference rule
                  (≥100 → 1, ≥1 → 2, ≥0.01 → 3, else 4).  Pass an explicit
                  value to force a fixed precision for one call.
        sig_figs: Significant figures for mean and SE each (overrides
                  `decimals`) — the tissue-concentration convention.

    Returns:
        The reformatted "mean ± SE" string (non-breaking spaces around ±, with
        any significance marker re-attached to the SE), or the original value
        unchanged when it is not a mean ± SE cell.
    """
    if not isinstance(cell, str):
        return cell
    # Normalise non-breaking spaces to regular ones so the single pattern
    # matches both our own output and the upstream plain-space output.
    match = _MEAN_SE_RE.match(cell.replace(" ", " "))
    if not match:
        return cell
    # The mean may carry a Unicode minus; convert it so float() accepts it.
    mean = float(match.group("mean").replace("−", "-"))
    se = float(match.group("se"))
    marker = match.group("marker") or ""
    if sig_figs is not None:
        return format_mean_se_sig(mean, se, sig_figs) + marker
    chosen = decimals if decimals is not None else adaptive_decimals(mean)
    # Reuse format_mean_se for the canonical non-breaking-space style, then
    # re-attach the significance marker directly after the SE (no space).
    return format_mean_se(mean, se, decimals=chosen) + marker


# ---------------------------------------------------------------------------
# Sidecar loading and discovery
# ---------------------------------------------------------------------------

def load_sidecar(path: str) -> dict:
    """
    Load a sidecar JSON file written by tox_study_csv_to_pivot_txt().

    The sidecar captures per-animal metadata that the wide-format pivot
    discards: Selection, observation day, terminal flag, and raw values.

    Args:
        path: Absolute path to the .sidecar.json file.

    Returns:
        Parsed dict: {source, platform, sex, animals: {aid: {dose, selection, observations}}}.

    Raises:
        FileNotFoundError: If the sidecar doesn't exist.
        json.JSONDecodeError: If the file isn't valid JSON.
    """
    with open(path, "r") as f:
        return json.load(f)


def find_sidecar_paths(session_dir: str, platform: str) -> dict[str, str]:
    """
    Scan a session's files/ directory for sidecar JSON files matching a platform.

    Sidecar files are named like `body_weight_truth_male.sidecar.json` and
    are written by tox_study_csv_to_pivot_txt() alongside the pivot txt.

    Args:
        session_dir: Absolute path to the session directory (e.g.,
                     sessions/DTXSID50469320/).
        platform:    The platform name to match (e.g., "Body Weight",
                     "Organ Weight", "Clinical Chemistry").

    Returns:
        {"Male": "/path/to/male.sidecar.json", "Female": "/path/to/female.sidecar.json"}
        Only present sexes are included.  Empty dict if no sidecars found.
    """
    files_dir = os.path.join(session_dir, "files")
    if not os.path.isdir(files_dir):
        return {}

    result: dict[str, str] = {}
    for fname in os.listdir(files_dir):
        if not fname.endswith(".sidecar.json"):
            continue
        sc_path = os.path.join(files_dir, fname)
        try:
            with open(sc_path, "r") as f:
                sc = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue

        # Only match sidecars for the requested platform
        if sc.get("platform") != platform:
            continue

        sex = sc.get("sex", "Unknown")
        if sex in ("Male", "Female"):
            result[sex] = sc_path

    return result


# ---------------------------------------------------------------------------
# N-row builder
# ---------------------------------------------------------------------------

def build_n_row(
    animals_by_dose: dict[float, list],
    sorted_doses: list[float],
    marker_refs: dict[float, str] | None = None,
) -> dict:
    """
    Build an n-row dict showing sample sizes per dose group.

    The n-row is the first data row in every NIEHS table, showing how many
    animals contributed to each dose group's statistics.  It has BMD/BMDL
    set to "NA" (not applicable — sample size is not a dose-response endpoint).

    Args:
        animals_by_dose: {dose: [list of animal values/IDs]} — the length
                         of each list is the N for that dose.
        sorted_doses:    Ordered list of dose values for column layout.
        marker_refs:     Optional {dose: footnote_id} mapping — the stable
                         footnote IDs whose letters should be superscripted
                         on this n-row's cells (e.g. an attrition or
                         sample-availability footnote).  finalize_footnotes
                         later resolves these ids into the displayed
                         `markers` dict; see the typed footnote model above.

    Returns:
        Row dict with: label="n", doses, values (N per dose), marker_refs
        (only when given), bmd="NA", bmdl="NA", is_n_row=True.
    """
    n_vals: dict[str, str] = {}
    refs: dict[str, str] = {}

    for dose in sorted_doses:
        dk = js_dose_key(dose)
        n = len(animals_by_dose.get(dose, []))
        n_vals[dk] = str(n) if n > 0 else "\u2013"

        ref = (marker_refs or {}).get(dose)
        if ref:
            refs[dk] = ref

    row = {
        "label": "n",
        "doses": sorted_doses,
        "values": n_vals,
        "bmd": "NA",
        "bmdl": "NA",
        "is_n_row": True,
    }
    if refs:
        row["marker_refs"] = refs

    return row


# ---------------------------------------------------------------------------
# BMD/BMDL display helpers
# ---------------------------------------------------------------------------

# A BMD a reviewer rejected (pipeline.bmd_review: the row is UREP, the reviewed
# values kept on ``row._urep``).  The data tables print the reviewed BMD and
# BMDL with this lettered note on both cells; the BMD summary (Table 8) prints
# UREP.  As NIEHS-07 … 10 print them (e.g. NIEHS-10 Table 5, "0.811^h").
REVIEWED_BMD_ID = "bmd_reviewed_unreliable"
REVIEWED_BMD_NOTE = (
    "BMD values are much lower than would be expected given the "
    "lowest-observed-effect level and no-observed-effect level values, "
    "suggesting that the BMD estimates do not accurately reflect the true "
    "potency of the effect of these endpoints and are likely an anomalous "
    "product of the BMD modeling approach.")


def imputation_footnote(imputed_cells: dict | None, dose_unit: str) -> dict | None:
    """The imputation footnote of an apical table, or None.

    The BMD/BMDL values come from a modeling dataset in which missing
    individual values were replaced with the dose-group mean (the study's
    data leaves them missing; BMDExpress cannot fit a curve with gaps).  Per
    Auerbach (Weekly Meeting 7, ~00:28) the report footnotes which dose groups
    that affected.  The marker target is "none": the affected dose groups are
    named in the text, and the imputation touched the modeling input, not the
    mean +/- SE shown in the table.

    ``imputed_cells``: {sex: {dose_str: count}} for the table's assay
    (``integrated["_meta"]["imputed_cells"][assay]``)."""
    if not imputed_cells:
        return None
    affected_doses: set[float] = set()
    total_imputed = 0
    for sex_doses in imputed_cells.values():
        for dose_str, count in sex_doses.items():
            try:
                affected_doses.add(float(dose_str))
            except (TypeError, ValueError):
                continue
            total_imputed += count
    if not affected_doses:
        return None
    dose_list = ", ".join(format_dose_label(d, dose_unit) for d in sorted(affected_doses))
    value_word = "value" if total_imputed == 1 else "values"
    was_were = "was" if total_imputed == 1 else "were"
    group_word = "group" if len(affected_doses) == 1 else "groups"
    return lettered_footnote(
        f"Benchmark dose modeling used an inferred dataset in which "
        f"{total_imputed} missing individual {value_word} {was_were} "
        f"replaced with the dose-group mean (affected dose "
        f"{group_word}: {dose_list} {dose_unit}).",
        "imputation",
        target="none",
    )


def mark_imputed_bmd(entry: dict, stat_row) -> None:
    """Keep on ``entry`` that its benchmark dose is the study team's and that
    its analysis ran on filled-in values (``row._imputed``,
    pipeline.bmd_imputed): data for the pages that follow a table back.
    Nothing is printed from it; the table's imputation footnote is
    ``imputation_footnote``."""
    imputed = (stat_row.get("_imputed") if isinstance(stat_row, dict)
               else getattr(stat_row, "_imputed", None))
    if not imputed:
        return
    try:
        float(str(entry.get("bmd")).lstrip("<").strip())
    except (TypeError, ValueError):
        return
    entry["imputed"] = {"count": imputed["count"], "doses": list(imputed["doses"])}


def mark_reviewed_bmd(entry: dict, stat_row) -> None:
    """Keeps on ``entry`` that its benchmark dose rests on filled-in values
    (``mark_imputed_bmd``), then:

    When the reviewer rejected ``stat_row``'s BMD, put its reviewed BMD and
    BMDL in ``entry``'s cells and point both at the reviewed-BMD note
    (``reviewed_bmd_footnotes`` adds it).  Only a cell that would print UREP:
    one the builder's own rules leave ND (the statistical gate) stays ND."""
    mark_imputed_bmd(entry, stat_row)
    urep = (stat_row.get("_urep") if isinstance(stat_row, dict)
            else getattr(stat_row, "_urep", None))
    if not urep or entry.get("bmd") != "UREP":
        return
    entry["bmd"], entry["bmdl"] = urep.get("bmd") or "—", urep.get("bmdl") or "—"
    for cell in ("bmd", "bmdl"):
        add_marker_ref(entry, cell, REVIEWED_BMD_ID)


def reviewed_bmd_footnotes(serialized: dict[str, list[dict]]) -> list[dict]:
    """The reviewed-BMD note, when a row of the table points at it."""
    for rows in serialized.values():
        for row in rows:
            if REVIEWED_BMD_ID in _ids((row.get("marker_refs") or {}).get("bmd")):
                return [lettered_footnote(REVIEWED_BMD_NOTE, REVIEWED_BMD_ID, target="cells")]
    return []


def bmd_display_from_stats(
    ntp_stats_row,
    responsive: bool | None = None,
) -> tuple[str, str]:
    """
    Apply NIEHS business rules to determine BMD/BMDL cell text from NTP stats.

    Rules:
        - If the endpoint is NOT responsive (Jonckheere trend AND pairwise
          test not both significant): "ND" (not determined).
        - If responsive AND BMDExpress produced a result: show numeric value.
        - If responsive BUT modeling failed: "ND".

    Args:
        ntp_stats_row:  A TableRow object with bmd_str, bmdl_str, responsive.
        responsive:     Override for responsiveness check (if None, uses
                        ntp_stats_row.responsive).

    Returns:
        (bmd_text, bmdl_text) tuple of display strings.
    """
    is_responsive = responsive if responsive is not None else getattr(ntp_stats_row, "responsive", False)

    if not is_responsive:
        return ("ND", "ND")

    bmd = getattr(ntp_stats_row, "bmd_str", None)
    bmdl = getattr(ntp_stats_row, "bmdl_str", None)
    bmd = bmd if bmd and bmd != "\u2014" else "ND"
    bmdl = bmdl if bmdl and bmdl != "\u2014" else "ND"
    return (bmd, bmdl)


# Sentinels the BMD column uses for "no real modeled value", across the
# apical builders: "\u2014" \u2014 endpoint not modeled by BMDExpress (clinical
# pathology); "ND" \u2014 not determined (gate didn't pass / modeling failed);
# "NA" \u2014 not applicable (the n-row); "" \u2014 empty.
_NON_REPORTABLE_BMD = {"\u2014", "ND", "NA", ""}


def is_reportable_bmd(bmd_text) -> bool:
    """
    True when a BMD cell holds a real modeled value \u2014 a number, or a
    BMDExpress status code (NVM, UREP, <LNZD/3) \u2014 rather than a
    "nothing here" sentinel.

    This is the `reportable` half of the row-emphasis rule the apical
    table builders share: a row is emphasized (bold) when it passed the
    NTP responsive gate OR its BMD column is reportable.  Defined here so
    all three builders test it the same way instead of each re-deriving
    the sentinel set.
    """
    if bmd_text is None:
        return False
    return str(bmd_text).strip() not in _NON_REPORTABLE_BMD


# ---------------------------------------------------------------------------
# Caption compound-name refresh
# ---------------------------------------------------------------------------

# The apical table captions all end in the NIEHS treatment clause "<Species>
# Administered <compound> for Five Days" (apical_caption).  The compound and the
# study design are DATA and the caption is DOCUMENT text — they should be composed
# at render time, but the section cache bakes them in at Process time (so a session
# integrated before its name resolved carries the DTXSID in every caption, and a
# design recorded later would not show).  This recomposes that clause with the
# current name and design so the rendered caption always reflects them, regardless
# of what was cached.
_CAPTION_TREATMENT_RE = re.compile(
    r"(?:(?P<species>\b[A-Z][a-z]+) )?(?P<verb>Administered|Exposed to) "
    r"(?P<compound>.+?)(?: for (?:[A-Z][a-z]+|\d+) (?:Days?|Hours?))?$")


def refresh_caption_compound(caption: str, compound_name: str,
                             design: dict | None = None) -> str:
    """Recompose the trailing "<Species> Administered <compound> for <N> Days"
    clause of an apical caption: the compound from `compound_name` (kept as
    cached when empty) and — when `design` is given — the species, verb and
    duration from the study design.  No-op when the caption lacks the clause
    (a caption of another form), or when there is neither a name nor a design."""
    if not caption or not (compound_name or design is not None):
        return caption
    from pipeline.study_design import _SPECIES_PLURAL, caption_treatment, species_plural

    known_species = {n.title() for n in _SPECIES_PLURAL.values()} | {"Animals"}

    def _recompose(m: re.Match) -> str:
        compound = compound_name or m.group("compound")
        species = m.group("species")
        if design is None:
            verb_clause = m.group(0)[m.start("verb") - m.start():]
            return ((f"{species} " if species else "")
                    + verb_clause.replace(m.group("compound"), compound, 1))
        if species in known_species:
            species = species_plural(design, capitalize=True)
        return (f"{species} " if species else "") + caption_treatment(design, compound)

    return _CAPTION_TREATMENT_RE.sub(_recompose, caption, count=1)


# ---------------------------------------------------------------------------
# Dose label formatting
# ---------------------------------------------------------------------------

def format_dose_label(dose: float, unit: str = "mg/kg") -> str:
    """
    Format a dose value for display in footnotes and captions.

    Drops trailing .0 for whole numbers and adds thousands separators.

    Args:
        dose: Numeric dose value.
        unit: Dose unit string (not appended — caller adds if needed).

    Returns:
        Formatted dose string like "333", "1,000", "0.15".
    """
    if dose == int(dose):
        return f"{int(dose):,}"
    return str(dose)
