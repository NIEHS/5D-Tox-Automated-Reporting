"""
body_weight_table.py — Build NIEHS Table 2 (Body Weights) from pipeline data.

Produces the exact structure of NIEHS Report 10 Table 2:

    Table 2. Summary of Body Weights of Male and Female Rats Administered
    {compound} for Five Days

Structure:
    Columns: Study Day^(a,b) | dose₀ | dose₁ | ... | doseₙ | BMD₁Std (unit) | BMDL₁Std (unit)
    Row groups per sex:
        n       — sample sizes per dose group (superscript markers for attrition)
        0       — baseline body weights (study day 0)
        5       — terminal body weights (study day 5)
        Body Weight Gain — per animal, terminal minus baseline weight, with the
                  NTP markers and BMD of the derived endpoint (the 2025 reports'
                  "Summary of Body Weights and Body Weight Gain"; NIEHS-13)
    Footnotes:
        BMD/BMDL definition line (always present, above the lettered footnotes)
        (a) Data format: "Data are displayed as mean ± standard error of the mean;
            body weight data are presented in grams."
        (b) Statistical method: "Statistical analysis performed by the Jonckheere
            (trend) and Williams or Dunnett (pairwise) tests."
        (c,d,...) Animal attrition notes, dynamically generated from missing-animal
            data per dose group.

Business rules:
    - An endpoint row appears in the table ONLY if it passes the gatekeeper:
      significant Jonckheere trend (p ≤ 0.05) AND at least one significant
      Williams/Dunnett pairwise (p ≤ 0.05).  For body weight, BOTH study days appear
      regardless — the gate controls only whether BMD is computed, not row
      inclusion.
    - BMD/BMDL column values:
        "NA"  — not applicable (n row, baseline day 0)
        "ND"  — not determined (endpoint did not pass the gatekeeper, so BMD
                was not computed / is meaningless)
        value — numeric BMD from BMDExpress (endpoint passed gate AND modeling
                succeeded)
    - The n row shows sample sizes from the source-of-truth data (base domain,
      not inferred).  Dose groups where all animals died show "–" with a
      superscript footnote marker.
    - Values are mean ± SE in grams (from source-of-truth data).

Input:
    TableRow objects from build_table_data() / build_table_data_from_bm2(),
    keyed by sex ("Male", "Female").  Each TableRow has:
        label:              "SD0" or "SD5" (BMDExpress probe ID)
        values_by_dose:     {dose: "mean ± SE"} with significance markers
        n_by_dose:          {dose: int}
        bmd_str/bmdl_str:   BMD result string from BMDExpress
        bmd_status:         "viable", "NVM", "NR", "UREP", "failure", or None
        responsive:         True if Jonckheere + pairwise both significant
        missing_animals_by_dose: {dose: count} from xlsx comparison

Output:
    A dict matching the Typst template's apical_sections entry schema,
    ready to be inserted into the report data dict.
"""

from __future__ import annotations
import json
import re
import math
import os
from collections import defaultdict
from dataclasses import dataclass, field

from common.dispositions import removal_phrase
from tables.display_precision import row_decimals
from tables.table_builder_common import (
    apical_caption,
    legend_footnote,
    significance_explanation,
    js_dose_key as _js_dose_key,
    mean_se as _mean_se,
    format_mean_se as _format_mean_se,
    load_sidecar as _load_sidecar,
    find_sidecar_paths,
    bmd_definition_footnote,
    definition_footnote,
    lettered_footnote,
    finalize_footnotes,
    is_reportable_bmd,
    add_marker_ref,
    imputation_footnote,
    mark_reviewed_bmd,
    reviewed_bmd_footnotes,
    excluded_by_endpoint,
    note_excluded_cell,
)


# ---------------------------------------------------------------------------
# Constants — NIEHS Table 2 fixed text
# ---------------------------------------------------------------------------

# Body weights print at one decimal in every NTP summary
# (tables.display_precision.PUBLISHED_DECIMALS["body weight"]).
_BW_DECIMALS = row_decimals("Body Weight")
_GAIN_DECIMALS = row_decimals("Body Weight Gain")

# The table caption template.  {compound} is replaced with the full
# chemical name (table_caption name form, never abbreviated).
CAPTION_TEMPLATE = (
    "Summary of Body Weights of {subject} {treatment}"
)
# With the gain row (NIEHS-13 Table 2).
CAPTION_TEMPLATE_WITH_GAIN = (
    "Summary of Body Weights and Body Weight Gain of {subject} {treatment}"
)

# The derived endpoint's label — the pivot row bmdx-pipe writes
# (pool_integrator._body_weight_gain) and the row this table prints.
BODY_WEIGHT_GAIN = "Body Weight Gain"

# Fixed footnotes that always appear on body weight tables.
# These correspond to the superscript a,b markers on the "Study Day"
# column header.  Their text is verbatim from NIEHS Report 10 Table 2.
FOOTNOTE_DATA_FORMAT = (
    "Data are displayed as mean \u00b1 standard error of the mean; "
    "body weight data are presented in {unit}."
)


def data_format_footnote(sidecars) -> str:
    """FOOTNOTE_DATA_FORMAT in the unit the sidecars record for body weight
    (the Key sheet's "grams"); a Placeholder when none is recorded."""
    from tables.units import UNIT_NOT_RECORDED, mass_name, mass_unit
    unit = mass_name(mass_unit(sidecars, lambda ep: "body weight" in ep.lower()))
    return FOOTNOTE_DATA_FORMAT.format(
        unit=unit or UNIT_NOT_RECORDED.format(what="body weight"))


# The BMD definition is built per table (table_builder_common.bmd_definition_footnote).


# ---------------------------------------------------------------------------
# Study day label mapping
# ---------------------------------------------------------------------------

def _study_day_label(probe_label: str) -> str:
    """
    Convert a BMDExpress probe ID to a study day number for display.

    BMDExpress body weight probes are named "SD0", "SD5", etc.
    The NIEHS table shows just the number: "0", "5".

    If the label doesn't match the SD pattern, return it unchanged
    (defensive — shouldn't happen for body weight data).
    """
    if probe_label.upper().startswith("SD"):
        return probe_label[2:]
    return probe_label


# _js_dose_key, _mean_se, _format_mean_se, _load_sidecar, find_sidecar_paths,
# are imported from table_builder_common.py.


# ---------------------------------------------------------------------------
# Sidecar-based builder — computes stats from raw animal values
# ---------------------------------------------------------------------------
#
# The pipeline's generic path (build_table_data → serialize_table_rows)
# computes stats from BMDExpress-integrated data, which has two problems
# for body weight:
#   1. BMDExpress drops dose groups where ALL animals died (333/1000 mg/kg)
#   2. BMDExpress includes Biosampling Animals, inflating N counts
#
# This alternative builder reads the sidecar JSON written by
# tox_study_csv_to_pivot_txt(), which preserves per-animal metadata
# (Selection, Observation Day, Terminal Flag) that the pivot discards.
# It computes mean±SE directly from the raw Core Animals values.


# _load_sidecar, _mean_se, _format_mean_se are imported from table_builder_common.py.


def _detect_terminal_day(observations: list[dict]) -> str | None:
    """
    Determine which observation day is the terminal measurement for an animal.

    Scans the observations list for the entry with terminal=True.
    Returns the day string (e.g., "SD5", "SD1", "SD0") or None if no
    terminal flag is set.
    """
    for obs in observations:
        if obs.get("terminal"):
            return obs.get("day", "")
    return None



def _resolved(method):
    """The study's method, or the newest profile's for a caller with none
    (pipeline.method_profile; reported as a deviation there)."""
    if method is not None:
        return method
    from pipeline.method_profile import session_method
    return session_method(None)


def build_body_weight_table_from_sidecar(
    sidecar_paths: dict[str, str],
    stats_rows: dict[str, dict] | None = None,
    compound_name: str = "Chemical",
    dose_unit: str | None = None,
    design: dict | None = None,
    method=None,
    dispositions: dict[str, dict] | None = None,
    bmrs: list[dict] | None = None,
    imputed_cells: dict | None = None,
) -> dict:
    """
    Build NIEHS Table 2 (Body Weights) directly from sidecar JSON files.
    ``bmrs``: the benchmark response(s) the table's BMDs were fit at (the
    column definition and header name them; none given, none is named).

    This is the preferred builder for body weight tables when sidecar data
    is available.  It replaces the generic build_table_data → serialize path
    with a direct computation from raw animal-level data, fixing three
    mismatches vs the NIEHS reference:

        1. All 10 dose groups present (including 333/1000 where animals died)
        2. N = Core Animals only (excludes Biosampling Animals)
        3. Correct mean ± SE from Core Animals values

    Args:
        sidecar_paths: {"Male": "/path/to/male.sidecar.json",
                        "Female": "/path/to/female.sidecar.json"}
                       One or both sexes may be present.
        stats_rows:    {sex: {label: TableRow}} — the NTP statistics
                       (bmdx_pipe.build_table_data) of each body weight pivot
                       row: the study days ("SD0" … "SD5") and the derived
                       "Body Weight Gain".  A row's * / ** markers come from it;
                       so does its BMD/BMDL when the statistical gate passed
                       (else ND); and an intermediate study day is shown only
                       when its row is responsive (see _display_days).  The
                       VALUES are computed here from the Core Animals.  None ⇒
                       first and last day, unmarked, BMD ND, no gain row.
        compound_name: Full chemical name for the table caption.
        dose_unit:     Dose unit string (default "mg/kg").
        design:        Study design facts (pipeline.study_design) for the caption's
                       species, verb and duration; None ⇒ the standard design.
        dispositions:  {animal id: {"disposition", "day"}} from the study's
                       Removal Reasons workbook (common.dispositions); an early
                       removal's footnote then says how the animal left
                       ("was euthanized moribund").  None or an animal without
                       one ⇒ "was found dead", as before.

    Returns:
        Dict with keys matching the Typst apical_sections schema,
        identical to build_body_weight_table() output.
    """
    from pipeline.study_parameters import required_unit
    dose_unit = required_unit(dose_unit, "build_body_weight_table_from_sidecar")
    from pipeline.study_design import require_design, species_plural, species_singular

    _facts = require_design(design)
    animals, animal = species_plural(_facts), species_singular(_facts)
    stats_rows = stats_rows or {}

    # ── Load sidecars and extract per-dose-group stats ───────────────────
    # For each sex, group Core Animals by dose and study day, then compute
    # mean ± SE.  Also track attrition (animals whose terminal day isn't
    # the expected terminal — e.g., SD1 instead of SD5 = died/moribund).

    # Collect ALL doses across all sexes to ensure consistent column set.
    # This is critical: 333/1000 mg/kg must appear even if BMDExpress
    # would normally drop them (no surviving animals at SD5).
    all_doses: set[float] = set()

    # {sex: {day: {dose: [value, ...]}}} — raw values for stats computation
    raw_values: dict[str, dict[str, dict[float, list[float]]]] = {}
    # {sex: {animal: (dose, {day: weight})}} — pairs a Core animal's own
    # baseline and terminal weights for the gain row
    per_animal: dict[str, dict[str, tuple[float, dict[str, float]]]] = {}

    # {sex: {dose: {count_died: int, terminal_day: str}}} — attrition data
    # for footnote generation.  We track how many animals at each dose had
    # their terminal measurement on a day earlier than the study endpoint
    # (SD5 for a 5-day study).
    attrition_by_sex_dose: dict[str, dict[float, list[dict]]] = {}

    # Determine the "expected terminal day" — the latest terminal day
    # across all animals in the study.  This is the day when surviving
    # animals are sacrificed (SD5 for a 5-day study, SD28 for 28-day,
    # etc.).  Animals whose terminal day is earlier than this died before
    # study completion — they're attrition cases.
    #
    # Derived from the data by finding the most common terminal day
    # (the mode), since the majority of animals survive to the planned
    # endpoint.  Falls back to the latest day if no terminal flags exist.
    _all_terminal_days: list[str] = []
    _all_obs_days: set[str] = set()
    loaded_sidecars = [_load_sidecar(p) for p in sidecar_paths.values()]
    for sc in loaded_sidecars:
        for rec in sc.get("animals", {}).values():
            for obs in rec.get("observations", []):
                day = obs.get("day", "")
                if day:
                    _all_obs_days.add(day)
                if obs.get("terminal") and day:
                    _all_terminal_days.append(day)

    if _all_terminal_days:
        # Mode of terminal days = the planned sacrifice day
        from collections import Counter
        expected_terminal_day = Counter(_all_terminal_days).most_common(1)[0][0]
    elif _all_obs_days:
        # Fallback: latest observation day by numeric suffix
        expected_terminal_day = max(
            _all_obs_days,
            key=lambda d: int(d[2:]) if d.upper().startswith("SD") and d[2:].isdigit() else 999,
        )
    else:
        expected_terminal_day = ""  # no observations: no study day to name

    left_out: dict[str, dict[int | None, dict[float, list[str]]]] = {}
    # (row, dose, n, reasons) of every cell some of whose values were left out.
    excluded_cells: list[tuple[dict, float, int, list[str]]] = []
    for sex, sc_path in sidecar_paths.items():
        sc = _load_sidecar(sc_path)
        sex_vals: dict[str, dict[float, list[float]]] = {}
        attrition: dict[float, list[dict]] = {}
        # Core Animals only when the study marks that cohort; a study whose
        # files carry no Selection (NIEHS-02 … 06, RR-8: every animal
        # "Unknown") is one cohort — the same rule as bmdx-pipe's pivot.
        core_marked = any("core" in str(r.get("selection", "")).lower()
                          for r in sc.get("animals", {}).values())

        for aid, rec in sc.get("animals", {}).items():
            dose = rec["dose"]
            selection = rec.get("selection", "Unknown")
            all_doses.add(dose)

            # ── Core Animals filter ──────────────────────────────────────
            # Only Core Animals contribute to Table 2 statistics.
            # Biosampling Animals are sampled mid-study for tissue collection
            # and are NOT included in the endpoint body weight stats (their
            # inclusion would inflate N from 5 to 8 at 4/37 mg/kg).
            if core_marked and "core" not in selection.lower():
                continue

            terminal_day = _detect_terminal_day(rec.get("observations", []))

            # Track attrition: animals whose terminal day is before the
            # expected study endpoint (SD5).  These are dead/moribund animals.
            if terminal_day and terminal_day != expected_terminal_day:
                attrition.setdefault(dose, []).append({
                    "animal_id": aid,
                    "terminal_day": terminal_day,
                    "disposition": (dispositions or {}).get(str(aid), {}).get("disposition"),
                })

            # Collect observation values by study day.
            # Exclude post-mortem/carcass weights: when terminal=True on a
            # day EARLIER than the expected terminal day (SD5), the value is
            # not a live body weight measurement.  Example: animal 203 at
            # 1000 mg/kg has terminal=True on SD0 with value 290.7 — that's
            # a carcass weight recorded when found dead.  The NIEHS reference
            # excludes this animal from SD0 stats (N=4, not 5).
            #
            # Non-terminal observations on earlier days still count —
            # animal 201 at 1000 mg/kg has terminal=False on SD0 (281.6)
            # which is a valid live baseline weight.
            for obs in rec.get("observations", []):
                day = obs.get("day", "")
                val_str = obs.get("value")
                is_terminal_obs = obs.get("terminal", False)
                if not day or not val_str:
                    continue

                # Post-mortem filter: if this observation is marked terminal
                # AND the day is NOT the expected study endpoint, it's a
                # carcass weight from a dead/moribund animal — exclude it
                # from body weight statistics.
                if is_terminal_obs and day != expected_terminal_day:
                    continue

                try:
                    fval = float(val_str)
                except (ValueError, TypeError):
                    # Non-numeric ("NA") — don't include in stats but the
                    # animal still counts for attrition tracking above.
                    continue
                sex_vals.setdefault(day, {}).setdefault(dose, []).append(fval)
                per_animal.setdefault(sex, {}).setdefault(aid, (dose, {}))[1][day] = fval

        raw_values[sex] = sex_vals
        attrition_by_sex_dose[sex] = attrition
        # The weights the package says were left out (ADR-0037):
        # {study day: {dose: [reason, ...]}} of the sex's cohort.
        for by_dose in excluded_by_endpoint(sc).values():
            for dose, items in by_dose.items():
                for item in items:
                    left_out.setdefault(sex, {}).setdefault(_day_number(item["day"]), {}) \
                        .setdefault(dose, []).append(item["reason"])

    sorted_doses = sorted(all_doses)

    # ── Build attrition footnotes and marker placement ───────────────────
    # The NIEHS reference uses two distinct marker placement strategies:
    #
    #   1. **N-row markers** — when an individual animal died before baseline
    #      measurements could be taken, reducing N below the expected count.
    #      Example: animal 203 at 1000 mg/kg found dead SD0 → N=4^c instead
    #      of 5.  The marker goes on the n-row cell for that dose.  An animal
    #      removed after the baseline is marked on its group's later cells
    #      instead (Pass 2).
    #
    #   2. **Dash markers** — when all animals at a dose group died before
    #      the terminal study day, so no data exists for that row.  The
    #      marker goes on the "–" dash in the data row, not the n-row.
    #      Example: 333 mg/kg at SD5 → "–^d" because all animals died by
    #      SD1.  The n-row at 333 stays plain "5" (all 5 were alive at
    #      baseline).
    #
    # Footnotes are merged across sexes and doses when the same event
    # applies broadly.  The reference uses:
    #   c = "One male rat was found dead on study day 0."
    #   d = "All male and female 333 and 1,000 mg/kg rats were found dead
    #        or moribund and euthanized by study day 1."
    #
    # We classify attrition events into two categories:
    #   - "individual": ≤1 animal at a dose, died on a non-terminal day
    #     earlier than mass attrition (e.g., SD0 death when others die SD1)
    #   - "mass": all animals at a dose died, typically by the same day
    #
    # Individual events get per-dose footnotes with n-row markers.
    # Mass events are merged into one combined footnote with dash markers.

    # ── Footnotes (typed model — see table_builder_common) ────────────────
    # Body weight's footnote set, in render order.  finalize_footnotes —
    # called at the end, once the rows exist — assigns the a/b/c... letters
    # to the `lettered` records and derives each row's `markers` dict from
    # its `marker_refs`.
    #
    #   definition  — BMD/BMDL abbreviation paragraph         [Canonical]
    #   (a)         — data format (header marker a)           [Canonical]
    #   (b)         — statistical method (header marker b)    [Canonical]
    #   (c,d,...)   — attrition, one per individual-death event [Canonical]
    #   (next)      — mass attrition (one combined footnote)  [Canonical]
    #
    # There is no `*`/`**` significance legend: the sidecar builder computes
    # plain mean +/- SE from Core Animals and runs no pairwise test, so
    # body-weight cells carry no significance markers.  Provenance: every
    # body-weight footnote is Canonical — anchored in NIEHS Report 10 Table 2.
    footnotes: list[dict] = [
        bmd_definition_footnote(bmrs),
        lettered_footnote(data_format_footnote(loaded_sidecars), "data_format", target="header"),
    ]
    # The statistical-method footnote names the tests the study's method
    # profile ran for body weights (ADR-0027).
    from pipeline.method_profile import statistics_sentence
    _method = _resolved(method)
    _stat_text = statistics_sentence(_method, _method.pairwise("Body Weight"))
    if _stat_text:
        footnotes.append(lettered_footnote(_stat_text, "stat_method", target="header"))

    # Footnote IDs to superscript on cells, keyed by location.  Two marker
    # placements (per the NIEHS reference):
    #   n_row_marker_refs  {sex: {dose: id}}        — N reduced by an
    #       individual early death; marker on the n-row cell.
    #   dash_marker_refs   {sex: {(dose, day): id}} — all animals at a dose
    #       died before a study day; marker on that data row's "-" dash.
    # finalize_footnotes turns these stable ids into the displayed letters.
    n_row_marker_refs: dict[str, dict[float, str]] = {}
    dash_marker_refs: dict[str, dict[tuple[float, str], str]] = {}
    #   later_marker_refs  {sex: {dose: [(study day, id)]}} — animals removed
    #       after the first weighing; marker on the cells of the later days.
    later_marker_refs: dict[str, dict[float, list[tuple[int, str]]]] = {}

    # ── Pass 1: Classify individual vs mass attrition ────────────────
    # Individual deaths: animal died on a day EARLIER than the rest of
    # its dose group (e.g., animal 203 died SD0, others died SD1).
    # These reduce the N count and get their own footnote.
    #
    # Mass attrition: ALL animals at a dose died by the same day.
    # These get merged into one combined footnote.
    individual_events: list[dict] = []  # [{sex, dose, count, day}, ...]
    mass_doses: dict[str, set] = {}     # {terminal_day: {dose, ...}}
    mass_sexes: set[str] = set()

    for sex in ("Male", "Female"):
        attrition = attrition_by_sex_dose.get(sex, {})
        n_row_marker_refs.setdefault(sex, {})
        dash_marker_refs.setdefault(sex, {})

        for dose in sorted_doses:
            events = attrition.get(dose, [])
            if not events:
                continue

            # Check if ALL core animals at this dose died (no SD5 data)
            sex_sd5 = raw_values.get(sex, {}).get(expected_terminal_day, {})
            surviving = len(sex_sd5.get(dose, []))
            all_died = (surviving == 0)

            # Group events by terminal day
            by_day: dict[str, list] = defaultdict(list)
            for ev in events:
                by_day[ev["terminal_day"]].append(ev)

            if all_died:
                # Find the latest terminal day for this dose group
                # (the day by which all were dead/moribund)
                latest_day = max(by_day.keys(),
                                 key=lambda d: int(d[2:]) if d.upper().startswith("SD") and d[2:].isdigit() else 999)

                # Check for individual early deaths (died before the
                # group's main terminal day).  E.g., animal 203 died SD0
                # while the rest of 1000 mg/kg died SD1.
                for day, day_events in sorted(by_day.items()):
                    if day != latest_day:
                        # Individual early death(s) — separate footnote
                        individual_events.extend(
                            _by_disposition(sex, dose, day, day_events))

                # Record the mass attrition (by the latest day)
                mass_doses.setdefault(latest_day, set()).add(dose)
                mass_sexes.add(sex)
            else:
                # Partial attrition — some animals died but not all.
                # Each gets its own individual footnote.
                for day, day_events in sorted(by_day.items()):
                    individual_events.extend(
                        _by_disposition(sex, dose, day, day_events))

    # ── Pass 2: individual-removal footnotes ─────────────────────────
    # Where the mark goes is where the removal shows (the books): an animal
    # removed by the first weighing is not in the table, so its group's n-row
    # cell carries it ("4^c", NIEHS-10); one removed later is in the n but
    # missing from every later row, so the later study days' cells and the
    # gain cell carry it ("295.8^c", NIEHS-07; "18.5 ± 0.4*^c", NIEHS-12).
    # One note per group and placement, its removals joined as the books
    # join them ("One male rat was moribund and euthanized on study day 1
    # and three male rats were found dead on study day 4."); groups whose
    # notes read the same share one.
    first_day = min(_all_obs_days, key=lambda d: (_day_number(d) is None, _day_number(d) or 0),
                    default="")
    first_number = _day_number(first_day)
    clauses: dict[tuple, list[str]] = defaultdict(list)
    removed_from: dict[tuple, int] = {}     # a group's earliest later removal
    for ev in individual_events:
        number = _day_number(ev["day"])
        later = number is not None and first_number is not None and number > first_number
        if later:
            key = (ev["sex"], ev["dose"])
            removed_from[key] = min(removed_from.get(key, number), number)
        day_num = ev["day"][2:] if ev["day"].upper().startswith("SD") else ev["day"]
        disposition = ev["disposition"]
        count = ev["count"]
        verb = (removal_phrase(disposition, count) if disposition else
                "was found dead" if count == 1 else "were found dead")
        noun = animal if count == 1 else animals
        clauses[(ev["sex"], ev["dose"], later)].append(
            f"{_count_word(count)} {ev['sex'].lower()} {noun} {verb} on study day {day_num}")
    indiv_fid_by_text: dict[str, str] = {}
    for (sex, dose, later), parts in clauses.items():
        text = " and ".join(parts)
        text = f"{text[0].upper()}{text[1:]}."
        fid = indiv_fid_by_text.get(text)
        if fid is None:
            fid = f"indiv_removal_{len(indiv_fid_by_text)}"
            footnotes.append(lettered_footnote(text, fid, target="cells"))
            indiv_fid_by_text[text] = fid
        if not later:
            n_row_marker_refs[sex][dose] = fid
        else:
            later_marker_refs.setdefault(sex, {}).setdefault(dose, []).append(
                (removed_from[(sex, dose)], fid))

    # ── Pass 3: mass-attrition footnote (dash markers) ───────────────
    # Merge all mass-attrition doses and sexes into one combined footnote,
    # matching the NIEHS reference style:
    #   "All male and female 333 and 1,000 mg/kg rats were found dead or
    #    moribund and euthanized by study day 1."
    if mass_doses:
        # Collect all doses involved in mass attrition
        all_mass_doses: set[float] = set()
        mass_terminal_day = None
        for day, doses_set in mass_doses.items():
            all_mass_doses.update(doses_set)
            # Use the latest terminal day for the footnote text
            if mass_terminal_day is None:
                mass_terminal_day = day
            else:
                day_num = int(day[2:]) if day.upper().startswith("SD") and day[2:].isdigit() else 999
                curr_num = int(mass_terminal_day[2:]) if mass_terminal_day.upper().startswith("SD") and mass_terminal_day[2:].isdigit() else 999
                if day_num > curr_num:
                    mass_terminal_day = day

        # Place the dash marker on the FIRST dash cell only (standard
        # footnote convention — the superscript introduces the footnote
        # once, the footnote text describes all affected cells).  The table
        # is read Male-then-Female, lowest-dose-first, so the first dash is
        # at the lowest mass-attrition dose in the Male SD5 row.
        marker_placed = False
        for sex in ("Male", "Female"):
            attrition = attrition_by_sex_dose.get(sex, {})
            for dose in sorted(all_mass_doses):
                if dose in attrition:
                    if not marker_placed:
                        dash_marker_refs[sex][(dose, expected_terminal_day)] = "mass_attrition"
                        marker_placed = True
                    # Remaining dashes get no marker — the footnote text
                    # ("All male and female 333 and 1,000 mg/kg...") tells
                    # the reader which cells are affected.

        # Build the combined footnote text
        sorted_mass_doses = sorted(all_mass_doses)
        dose_labels = []
        for d in sorted_mass_doses:
            d_label = f"{int(d):,}" if d == int(d) else str(d)
            dose_labels.append(d_label)
        dose_str = " and ".join(dose_labels)

        sex_list = sorted(mass_sexes)
        if len(sex_list) == 2:
            sex_str = "male and female"
        else:
            sex_str = sex_list[0].lower()

        day_num = mass_terminal_day[2:] if mass_terminal_day.upper().startswith("SD") else mass_terminal_day
        footnotes.append(lettered_footnote(
            f"All {sex_str} {dose_str} {dose_unit} {animals} were found dead "
            f"or moribund and euthanized by study day {day_num}.",
            "mass_attrition", target="cells",
        ))

    # ── Which study days are TABLE ROWS: per sex, see _display_days ─────
    # The first is the earliest day the study weighed its animals (SD0, the
    # baseline, in every NIEHS study).

    # ── Build the complete row grid per sex ──────────────────────────────
    # Python builds every row the table will contain — including the `n`
    # row.  The Typst template receives a flat list of rows and renders
    # them verbatim.  No data logic in the template.
    #
    # Row structure (matches reference Table 2):
    #   [0] n     — sample sizes per dose, "NA" in BMD cols
    #   [1] 0     — baseline body weights, empty BMD cols
    #   [2] 5     — terminal body weights, BMD/BMDL from pipeline
    #
    # Each row is a list of cell strings, one per column:
    #   [label, dose0_val, dose1_val, ..., bmd, bmdl]
    #
    # The grid approach means the Typst template is a pure renderer —
    # it iterates rows and cells, applies font/alignment/rules, done.
    # All business rules (which rows exist, what BMD shows, which cells
    # get attrition markers) are decided here in Python.

    serialized: dict[str, list[dict]] = {}

    for sex in ("Male", "Female"):
        sex_vals = raw_values.get(sex, {})
        if not sex_vals:
            continue

        sex_stats = stats_rows.get(sex, {})
        display_days = _display_days(first_day, expected_terminal_day, sex_stats)
        sex_n_marker_refs = n_row_marker_refs.get(sex, {})
        sex_dash_marker_refs = dash_marker_refs.get(sex, {})
        rows: list[dict] = []

        # ── n row (sample sizes) ─────────────────────────────────────────
        # Shows the starting Core Animals count at each dose.  Markers
        # appear ONLY when N is reduced from the expected count (individual
        # deaths that excluded animals from stats).  Mass attrition markers
        # go on the data row dashes instead (see below).
        #
        # N is the max across all display study days for each dose — this
        # gives the starting count (baseline SD0 has all surviving animals).
        n_vals: dict[str, str] = {}
        n_marker_refs: dict[str, str] = {}
        for dose in sorted_doses:
            dk = _js_dose_key(dose)
            max_n = 0
            for day in display_days:
                day_vals = sex_vals.get(day, {})
                n_at_dose = len(day_vals.get(dose, []))
                if n_at_dose > max_n:
                    max_n = n_at_dose

            # Only attach a marker ref if this dose has an individual death
            # that reduced N (marker on n-row, not on dash).  finalize_footnotes
            # turns the ref id into the displayed letter.
            ref = sex_n_marker_refs.get(dose)
            if ref:
                n_marker_refs[dk] = ref

            if max_n > 0:
                n_vals[dk] = str(max_n)
            else:
                n_vals[dk] = "\u2013"

        n_row = {
            "label": "n",
            "doses": sorted_doses,
            "values": n_vals,
            "bmd": "NA",
            "bmdl": "NA",
            "is_n_row": True,
        }
        if n_marker_refs:
            n_row["marker_refs"] = n_marker_refs
        rows.append(n_row)

        # ── Data rows (one per display study day) ────────────────────────
        for day in display_days:
            dose_vals = sex_vals.get(day, {})
            label = _study_day_label(day)
            is_baseline = (label == "0")

            # BMD/BMDL: the day's own NTP statistics — its modeled value when
            # the statistical gate (significant trend + pairwise) passed, ND
            # otherwise; same rule as the gain row.
            day_stats = sex_stats.get(day)
            bmd_text, bmdl_text = _bmd_cells(day_stats)
            values: dict[str, str] = {}
            row_marker_refs: dict[str, str] = {}
            for dose in sorted_doses:
                dk = _js_dose_key(dose)
                animals_at_dose = dose_vals.get(dose, [])

                if animals_at_dose:
                    values[dk] = _mean_se_cell(animals_at_dose, _BW_DECIMALS) + _marker(day_stats, dose)
                else:
                    # No surviving animals at this dose for this day.
                    # Show dash (–) matching NIEHS convention.
                    values[dk] = "–"
                    # Check for a dash marker ref (mass attrition footnote);
                    # finalize_footnotes turns the ref id into the letter.
                    ref = sex_dash_marker_refs.get((dose, day))
                    if ref:
                        row_marker_refs[dk] = ref

            # Row emphasis (bold): a study-day row is emphasized when its BMD
            # column holds a real modeled value (is_reportable_bmd).  The
            # n-row is built above with bmd "NA" and gets no `emphasize` key
            # at all, so it never bolds.
            entry = {
                "label": label,
                "doses": sorted_doses,
                "values": values,
                "bmd": bmd_text,
                "bmdl": bmdl_text,
                "emphasize": is_reportable_bmd(bmd_text),
                "decimals": _BW_DECIMALS,
            }
            if row_marker_refs:
                entry["marker_refs"] = row_marker_refs
            _mark_later(entry, later_marker_refs.get(sex, {}), _day_number(day))
            if day_stats is not None:
                mark_reviewed_bmd(entry, day_stats)
            rows.append(entry)
            for dose, reasons in left_out.get(sex, {}).get(_day_number(day), {}).items():
                excluded_cells.append((entry, dose, len(dose_vals.get(dose, [])), reasons))

        gain = _gain_row(per_animal.get(sex, {}), (first_day, expected_terminal_day), sorted_doses,
                         sex_stats.get(BODY_WEIGHT_GAIN))
        if gain:
            _mark_later(gain, later_marker_refs.get(sex, {}), _day_number(expected_terminal_day))
            rows.append(gain)
            # The gain is without an animal whose first or last weight was left out.
            span_left_out: dict[float, list[str]] = {}
            for span_day in {_day_number(first_day), _day_number(expected_terminal_day)}:
                for dose, reasons in left_out.get(sex, {}).get(span_day, {}).items():
                    span_left_out.setdefault(dose, []).extend(reasons)
            for dose, reasons in span_left_out.items():
                n = sum(1 for d, days in per_animal.get(sex, {}).values()
                        if d == dose and first_day in days and expected_terminal_day in days)
                excluded_cells.append((gain, dose, n, reasons))

        # A later removal in a group with no later weights left (every
        # animal gone) has no cell to mark: its note goes on the n-row.
        marked = {f for r in rows for ids in (r.get("marker_refs") or {}).values()
                  for f in ([ids] if isinstance(ids, str) else ids)}
        for dose, removals in later_marker_refs.get(sex, {}).items():
            for _, fid in removals:
                if fid not in marked:
                    add_marker_ref(n_row, _js_dose_key(dose), fid)
        serialized[sex] = rows

    has_gain = any(r.get("label") == BODY_WEIGHT_GAIN for rows in serialized.values() for r in rows)
    if has_gain or any("*" in v for rows in serialized.values() for r in rows
                       for v in r["values"].values()):
        # The gain and study-day rows carry * / ** markers — explain them (as
        # the organ weight and clinical pathology tables do).  With a gain row
        # the legend stays even when nothing is significant, as published.
        footnotes.insert(1, legend_footnote(significance_explanation(dose_unit)))

    # Assign letters to the lettered footnotes and derive every row's
    # `markers` dict from its `marker_refs` — see the typed footnote
    # model in table_builder_common.  A BMD the reviewer rejected prints with
    # its note (mark_reviewed_bmd).
    for row, dose, n, reasons in excluded_cells:
        note_excluded_cell(footnotes, row, dose, n, reasons)
    # The imputation footnote, as on the clinical pathology tables: the
    # benchmark doses were modeled on a dataset with filled-in values.
    note = imputation_footnote(imputed_cells, dose_unit)
    if note:
        footnotes.append(note)
    footnotes.extend(reviewed_bmd_footnotes(serialized))
    finalize_footnotes(footnotes, serialized)

    return {
        "title": "Animal Condition, Body Weights, and Organ Weights",
        "caption": apical_caption(CAPTION_TEMPLATE_WITH_GAIN if has_gain else CAPTION_TEMPLATE,
                                  serialized, compound_name, design),
        "compound": compound_name,
        "dose_unit": dose_unit,
        "first_col_header": "Study Day",
        "table_data": serialized,
        # Typed footnote list: definition + lettered records, letters already
        # assigned by finalize_footnotes.  The old separate bmd_definition key
        # is folded in as a `definition` record.
        "footnotes": footnotes,
    }



# find_sidecar_paths is imported from table_builder_common.py.


def _by_disposition(sex: str, dose: float, day: str, events: list[dict]) -> list[dict]:
    """One individual-attrition event per disposition among ``events`` (the
    early removals of one dose group on one day); disposition None when the
    study records none."""
    by: dict = defaultdict(int)
    for ev in events:
        by[ev.get("disposition")] += 1
    return [{"sex": sex, "dose": dose, "count": n, "day": day, "disposition": d}
            for d, n in sorted(by.items(), key=lambda kv: str(kv[0] or ""))]


def _mean_se_cell(values: list[float], decimals: int) -> str:
    """A group's mean ± SE; the mean alone for a group of one, which has no
    standard error ("295.8", NIEHS-07 Table 2)."""
    text = _format_mean_se(*_mean_se(values), decimals)
    return text if len(values) > 1 else text.split("\u00a0")[0]


_COUNT_WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")


def _count_word(n: int) -> str:
    """A count as the books write it: a word below 10 ("three"), else digits."""
    return _COUNT_WORDS[n] if 0 <= n < len(_COUNT_WORDS) else str(n)


def _mark_later(row: dict, refs: dict, day: int | None) -> None:
    """Mark ``row``'s cells (a study day's, or the gain's at its last day)
    with the notes of the animals removed before ``day`` at each dose."""
    if day is None:
        return
    for dose, removals in refs.items():
        dk = _js_dose_key(dose)
        if row["values"].get(dk, "\u2013") in ("\u2013", "–"):
            continue
        for removed_on, fid in removals:
            if removed_on < day:
                add_marker_ref(row, dk, fid)


def _day_number(label: str) -> int | None:
    m = re.fullmatch(r"SD(\d+)", label or "", re.I)
    return int(m.group(1)) if m else None


def _display_days(first: str, last: str, sex_stats: dict) -> list[str]:
    """The study days a sex's table shows: the first and last day, plus every
    day between them whose statistics are responsive (significant trend AND a
    significant pairwise test).

    The published tables follow exactly this: NIEHS-12 prints rats' day 4 and
    mice's days 2–4 (responsive) but not the days with a trend alone (rats
    1–3, mouse 1); NIEHS-13, and every earlier report, has no responsive
    intermediate day and prints the first and last only.  The rule is the
    one the reports' BMD data files use for an endpoint, so every
    intermediate row printed is one that was modeled."""
    lo, hi = _day_number(first), _day_number(last)
    middle = sorted((d for d, r in sex_stats.items()
                     if (n := _day_number(d)) is not None and lo is not None and hi is not None
                     and lo < n < hi and getattr(r, "responsive", False)),
                    key=_day_number)
    return [first, *middle, last] if first != last else [first]


def _marker(stats, dose: float) -> str:
    """The * / ** of a dose cell in a row's NTP statistics ("" if none)."""
    cell = (stats.values_by_dose.get(dose, "") or "") if stats is not None else ""
    m = re.search(r"\*+$", cell)
    return m.group(0) if m else ""


def _bmd_cells(stats) -> tuple[str, str]:
    """BMD/BMDL cells: the modeled values when the statistical gate passed, else ND."""
    if stats is None or not stats.responsive:
        return "ND", "ND"
    return stats.bmd_str or "ND", stats.bmdl_str or "ND"


def _gain_row(animals: dict, span: tuple[str, str], doses: list[float], stats) -> dict | None:
    """The "Body Weight Gain" row: per Core animal, its terminal minus its
    baseline weight (animals weighed on both days), mean ± SE per dose; the
    * / ** marker of the derived endpoint's NTP statistics (``stats``, a
    bmdx_pipe TableRow); its BMD/BMDL when the statistical gate passed, else
    ND.  None when no animal has both weights — or when the session has no
    statistics for the endpoint (ingested before bmdx-pipe derived it): an
    unmarked row would read as "no significant change"."""
    if stats is None:
        return None
    first, last = span
    by_dose: dict[float, list[float]] = {}
    for dose, days in animals.values():
        if first in days and last in days and first != last:
            by_dose.setdefault(dose, []).append(days[last] - days[first])
    if not by_dose:
        return None
    values: dict[str, str] = {}
    for dose in doses:
        vals = by_dose.get(dose, [])
        if not vals:
            values[_js_dose_key(dose)] = "\u2013"
            continue
        values[_js_dose_key(dose)] = _mean_se_cell(vals, _GAIN_DECIMALS) + _marker(stats, dose)
    bmd, bmdl = _bmd_cells(stats)
    row = {
        "label": BODY_WEIGHT_GAIN,
        "doses": doses,
        "values": values,
        "bmd": bmd,
        "bmdl": bmdl,
        "emphasize": is_reportable_bmd(bmd),
        "decimals": _GAIN_DECIMALS,
    }
    if stats is not None:
        mark_reviewed_bmd(row, stats)
    return row
