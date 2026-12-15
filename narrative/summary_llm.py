"""
narrative/summary_llm.py — the Summary, worded by a model from facts code chose.

The facts come from narrative.report_summary: the Summary built from the study's
results with fixed wording (the "draft"). A section prompt template
(narrative.prompt_templates, section "summary") asks the model to rewrite that
draft as prose; it may not add or change a fact. Every number in the output is
then checked against the numbers the model was given, and any it was not given
is reported as unmatched — shown to the author, never silently dropped.

Each generation is saved as a run record (pipeline.prompt_store) holding the
exact system and user prompt sent, so the author can see what produced a
paragraph and how the prompt has changed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from narrative import prompt_templates
from narrative.prompt_templates import RenderedPrompt, TemplateError
from narrative.test_article import abbreviation_of, naming_rule
from pipeline import prompt_store
from pipeline.study_parameters import required_unit
from styling_export.llm_helpers import llm_generate_json_async

SECTION = "summary"

# A number as prose writes it: 7.264, 0.510, 1,250, 10. Thousands separators
# are dropped before comparison; decimals are kept, so a rounded BMD differs.
_NUMBER_RE = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])\d+(?:\.\d+)?")


def _gene_sets_the_method_keeps(dtxsid: str, genomics: dict) -> dict:
    """The genomic results with the method's gene-set cutoffs applied
    (``genomics.go_display``: how many genes a set has, how many of them have
    a benchmark dose).

    The kept results hold EVERY gene set, cutoffs off, so that a change of
    cutoffs needs no extraction (pipeline.processing_helpers
    .apply_genomics_cutoffs); every reader applies the cutoffs.  The Summary
    did not until 2026-12-15, and named as the most sensitive lung gene set
    of NIEHS-13 one with two genes that have a benchmark dose, which the
    method (at least three) leaves out and the Results therefore never print.
    """
    from pipeline.method_profile import session_method
    from pipeline.processing_helpers import apply_genomics_cutoffs

    sections = {k: v for k, v in genomics.items() if isinstance(v, dict)}
    if not sections:
        return genomics
    go = session_method(dtxsid).get("genomics.go_display")
    return apply_genomics_cutoffs(sections, go_pct=go["pct"], go_min_genes=go["min_genes"],
                                  go_max_genes=go["max_genes"], go_min_bmd=go["min_bmd"])


def summary_inputs(session_dir: Path) -> dict:
    """The keyword arguments of report_summary.build_report_summary for a
    session, read from its Process caches — the same inputs as the Abstract."""
    from document_model.view_config import study_document_facts
    from pipeline.session_db import latest_cache
    from pipeline.study_design import study_design_facts
    from rendering.render_common import derive_study_sexes

    def _read(name: str) -> dict:
        try:
            return json.loads((session_dir / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    bmd = latest_cache(session_dir, "bmd_summary") or {}
    genomics = _gene_sets_the_method_keeps(
        session_dir.name, latest_cache(session_dir, "genomics") or {})
    methods = (latest_cache(session_dir, "methods") or {}).get("context") or {}
    sections = (latest_cache(session_dir, "sections") or {}).get("sections") or []
    integrated = _read("integrated.json")
    identity = _read("identity.json")
    stat_order = next((v.get("stat_order") for v in genomics.values()
                       if isinstance(v, dict) and v.get("stat_order")), None)
    return {
        "apical_bmd_summary": bmd.get("apical") or [],
        "genomics_sections": {k: v for k, v in genomics.items() if isinstance(v, dict)},
        "chemical_name": methods.get("chemical_name") or identity.get("name")
                         or session_dir.name,
        "abbreviation": abbreviation_of(identity),
        "dose_groups": methods.get("dose_groups") or [],
        "dose_unit": required_unit(methods.get("dose_unit"), "the Methods context"),
        "bmd_stat": (stat_order or [None])[0],
        "sexes": derive_study_sexes(integrated),
        "abstract_background": _read("background.json").get("abstract_background", "") or "",
        "apical_evaluated": bool(sections),
        "design": study_design_facts(integrated),
        "tissue_order": study_document_facts(session_dir.name)["tissue_order"],
    }


def template_variables(inputs: dict) -> dict:
    """The summary template's variables (prompt_templates.SECTIONS["summary"])."""
    from narrative.report_summary import build_report_summary
    from pipeline.study_design import require_design, species_plural

    design = require_design(inputs.get("design"))
    return {
        "draft_paragraphs": build_report_summary(**inputs),
        "chemical_name": inputs["chemical_name"],
        "naming": naming_rule(inputs["chemical_name"], inputs.get("abbreviation") or ""),
        "species": species_plural(design),
        "strain": design.get("strain") or "",
        "route": design.get("route") or "",
        "duration_days": design.get("duration_days") or "",
        "sexes": list(inputs.get("sexes") or []),
        "dose_unit": inputs.get("dose_unit") or "",
        "dose_groups": list(inputs.get("dose_groups") or []),
        "abstract_background": inputs.get("abstract_background") or "",
        "apical_evaluated": bool(inputs.get("apical_evaluated")),
        "has_genomics": bool(inputs.get("genomics_sections")),
    }


def available_studies() -> list[dict]:
    """The sessions a Summary prompt can be tested on — those whose Process
    results (the BMD summary or the genomics extraction) exist — with their
    chemical and, for a published study, its report:
    [{dtxsid, name, report, study}], published reports first in report order.
    A report over several studies is offered study by study (its own session
    holds no results; each member does)."""
    import common.paths as paths
    from narrative.prompt_workshop import report_of

    out = []
    root = paths.SESSIONS_DIR
    for d in sorted(root.iterdir()) if root.is_dir() else []:
        if not d.is_dir() or d.name.startswith((".", "_")):
            continue
        if not (any(d.glob("_cache_bmd_summary_*.json")) or any(d.glob("_cache_genomics_*.json"))):
            continue
        try:
            name = json.loads((d / "identity.json").read_text(encoding="utf-8")).get("name") or ""
        except (OSError, ValueError):
            name = ""
        report, study = report_of(d.name)
        out.append({"dtxsid": d.name, "name": name, "report": report, "study": study})

    def key(s: dict) -> tuple:
        r = s["report"] or ""
        series, _, num = r.partition("-")
        return (r == "", series != "RR", int(num) if num.isdigit() else 0, s["study"] or "", s["name"])
    return sorted(out, key=key)


def session_variables(dtxsid: str) -> dict:
    from pipeline.session_store import session_dir
    return template_variables(summary_inputs(session_dir(dtxsid)))


def _numbers(text: str) -> list[str]:
    return [m.group(0).replace(",", "") for m in _NUMBER_RE.finditer(text or "")]


def _dose_tokens(dose: object) -> set[str]:
    try:
        f = float(dose)
    except (TypeError, ValueError):
        return set()
    return {str(dose), f"{f:g}", str(int(f)) if f.is_integer() else f"{f:g}"}


def unmatched_numbers(paragraphs: list[str], variables: dict) -> list[str]:
    """Numbers in the output that the model was not given (in order, once
    each). The draft, the abstract background, the dose levels and the
    duration are what it was given."""
    given: set[str] = set()
    for p in variables.get("draft_paragraphs") or []:
        given.update(_numbers(p))
    given.update(_numbers(variables.get("abstract_background") or ""))
    for d in variables.get("dose_groups") or []:
        given.update(_dose_tokens(d))
    if variables.get("duration_days"):
        given.add(str(variables["duration_days"]))
    out: list[str] = []
    for n in _numbers(" ".join(paragraphs)):
        if n not in given and n not in out:
            out.append(n)
    return out


def render_for_session(dtxsid: str, text: str | None = None) -> tuple[RenderedPrompt, dict]:
    """(rendered prompt, variables) for a session — `text` is an unsaved
    template, else the current version. Raises TemplateError."""
    if text is None:
        text, _ = prompt_templates.template_text(SECTION)
    variables = session_variables(dtxsid)
    if not variables["draft_paragraphs"]:
        raise TemplateError("This session has no results to summarize yet "
                            "(run Process first).")
    return prompt_templates.render(text, variables), variables


async def generate_summary(dtxsid: str, *, text: str | None = None,
                           version: int | None = None, batch_id: str | None = None,
                           model: str | None = None, comparison_id: str | None = None,
                           repetition: int | None = None) -> dict:
    """Generate the Summary for a session and save the run; return the run
    record. `text` runs an unsaved edit; `version` a saved version; neither,
    the current version. `model` overrides the template's model (a model
    comparison); `batch_id` / `comparison_id` + `repetition` mark the run as
    part of a run on all studies or of a model comparison. Every generation
    is a fresh sample — the gateway's response cache is bypassed — so running
    the same prompt again shows how much it varies.

    Raises TemplateError (template), model_policy.ModelNotAllowed (the model
    may not receive this study's data), or the model call's exception."""
    from narrative import model_policy

    if text is None:
        text, version = prompt_templates.template_text(SECTION, version)
        label = version
    else:
        label = None  # an unsaved edit
    rendered, variables = render_for_session(dtxsid, text)
    if model:
        rendered.model = model
    model_policy.check(dtxsid, [rendered.model])
    result = await llm_generate_json_async(
        "summary-generator", rendered.user, rendered.system,
        model=rendered.model, temperature=rendered.temperature,
        max_tokens=rendered.max_tokens, no_cache=True,
    )
    if isinstance(result, dict):  # {"paragraphs": [...]} is accepted too
        result = result.get("paragraphs", [])
    paragraphs = [str(p).strip() for p in (result if isinstance(result, list) else [result])
                  if str(p).strip()]
    record = {
        "section": SECTION,
        "dtxsid": dtxsid,
        "template_version": label,
        "template": text,
        "prompt": rendered.to_dict(),
        "draft_paragraphs": variables["draft_paragraphs"],
        "paragraphs": paragraphs,
        "unmatched_numbers": unmatched_numbers(paragraphs, variables),
        "batch_id": batch_id,
        "comparison_id": comparison_id,
        "repetition": repetition,
    }
    return prompt_store.save_run(dtxsid, SECTION, record)


# The name web_routes.prompt_routes calls for every templated section.
generate = generate_summary
