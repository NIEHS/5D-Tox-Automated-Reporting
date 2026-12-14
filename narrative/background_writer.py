"""
LLM-based background section writer for toxicology studies.

Takes a BackgroundData object (from data_gatherer.py) and generates a
structured 6-paragraph background/introduction section suitable for
"5 Day Genomic Dose Response" study reports.

Paragraph structure (matches Scott Auerbach's template):
  1. Chemical identity & uses (CASRN, DTXSID, CID, EC#, class, industrial uses)
  2. Regulatory limits (OSHA PEL, NIOSH REL, ACGIH TLV, SDWA MCL/MCLG, IRIS RfD)
  3. Exposure routes & ADME (absorption, distribution, metabolism, excretion)
  4. Toxicological effects by duration (acute, subchronic, chronic, carcinogenicity)
  5. Mechanism of toxicity (reactive intermediates, oxidative stress, etc.)
  6. Study purpose (linking to the specific genomic dose-response study)

LLM selection:
  All models are served through the LiteLLM proxy's Anthropic-format endpoint
  via AnthropicEndpoint — Claude, Gemini, Llama, and ollama-* alike.  The model
  id is the only routing input; the caller picks it (defaulting to
  DEFAULT_CLAUDE_MODEL).

Usage:
    # Usually called from background_server.py, but can be run standalone:
    python background_writer.py "95-50-1"
"""

import logging
import re
import sys

from narrative.chem_resolver import resolve_chemical
from narrative.data_gatherer import BackgroundData, gather_all
from narrative.test_article import naming_rule


# ---------------------------------------------------------------------------
# Import LLM endpoints from existing codebase
# ---------------------------------------------------------------------------

# AnthropicEndpoint wraps the proxy's Anthropic-format endpoint (reads
# ANTHROPIC_API_KEY / ANTHROPIC_BASE_URL from env).  Every model — Claude,
# Gemini, Llama, ollama-* — is served through it, so there is one code path.
from narrative.interpret import AnthropicEndpoint
from narrative.citation_check import sentence_containing, summarize_issues
from narrative.sources import NUMBERED_RE, format_entry

# Module logger. The abstract-distillation fallback below logged through a
# `logger` name that was never defined (NameError on the failure path);
# defined here so that path degrades to a warning as intended.
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Default Claude model for background generation — Claude produces the best
# formal scientific prose for this use case
DEFAULT_CLAUDE_MODEL = "claude-sonnet-4-6"

# Maximum tokens for the background generation response — 6 paragraphs with
# inline references typically runs 2000-3000 tokens
MAX_TOKENS = 8192

# Temperature for generation — lower = more factual/conservative, which is
# what we want for regulatory/toxicological text
GENERATION_TEMPERATURE = 0.3


# ---------------------------------------------------------------------------
# Style reference — Scott Auerbach's 1,2-DCB example
# (Included in the prompt so the LLM matches this exact style)
# ---------------------------------------------------------------------------

STYLE_EXAMPLE = """
STYLE REFERENCE (1,2-Dichlorobenzene background, by Scott Auerbach):

1,2-Dichlorobenzene (CASRN: 95-50-1; DTXSID: DTXSID6020430; PubChem CID: 7239;
EC Number: 202-425-9) is a chlorinated aromatic hydrocarbon. It is used as an
industrial solvent, fumigant, and chemical intermediate in the production of dyes,
herbicides, and pharmaceuticals [1]. It is also found as a component of some
consumer products, including deodorizers and cleaning agents [2].

The Occupational Safety and Health Administration (OSHA) has established a
permissible exposure limit (PEL) for 1,2-dichlorobenzene of 50 ppm (300 mg/m³)
as an 8-hour time-weighted average (TWA). The National Institute for Occupational
Safety and Health (NIOSH) recommends an exposure limit (REL) of 25 ppm (150 mg/m³)
as a 10-hour TWA. The American Conference of Governmental Industrial Hygienists
(ACGIH) has assigned a threshold limit value (TLV) of 25 ppm (150 mg/m³) as an
8-hour TWA [3]. Under the Safe Drinking Water Act, the EPA has established a
maximum contaminant level (MCL) of 0.6 mg/L and a maximum contaminant level goal
(MCLG) of 0.6 mg/L for 1,2-dichlorobenzene [4]. The EPA Integrated Risk
Information System (IRIS) has established an oral reference dose (RfD) of
0.09 mg/kg-day based on a NOAEL of 9 mg/kg-day from a subchronic study in rats,
with an uncertainty factor of 100 [5].

NOTE: The above is a partial example showing the target style. Your output should
follow this same formal, citation-heavy, regulatory-focused prose style. The
example's values and reference numbers are illustrations of the style only:
never take a value or a number from it.
""".strip()


# ---------------------------------------------------------------------------
# Prompt assembly — builds the complete LLM prompt from gathered data
# ---------------------------------------------------------------------------

def build_prompt(data: BackgroundData) -> str:
    """
    Assemble the complete LLM prompt from gathered toxicological data.

    The prompt includes:
      1. The target 6-paragraph structure with explicit descriptions
      2. All structured regulatory/tox data with source attribution
      3. Raw ATSDR/IRIS text for the LLM to mine for ADME/mechanism facts
      4. Scott's example as a style reference
      5. Instructions for inline [N] references and reference list

    Args:
        data: BackgroundData containing all gathered toxicological info

    Returns the complete prompt string ready to send to the LLM.
    """
    identity = data.identity

    # Build the structured data section
    structured_data = _format_structured_data(data)

    # Build the reference inventory section
    ref_inventory = _format_reference_inventory(data)

    # What each document says, under its reference number
    raw_sections = _format_documents(data)

    # Build the mechanism papers section
    # Papers continue the inventory numbering so EVERY citable source has one
    # [N] number the model must use (and that we can verify afterwards).
    papers_section = _format_mechanism_papers(data, start=len(data.references) + 1)

    prompt = f"""You are a senior toxicologist writing a background/introduction section for a
"5 Day Genomic Dose Response" study report. Write formal
scientific prose with inline numbered references in [N] format.

CHEMICAL: {identity.name} (CASRN: {identity.casrn})
{naming_rule(identity.name, identity.abbreviation)}

{STYLE_EXAMPLE}

=== STRUCTURED DATA (from regulatory databases) ===

{structured_data}

=== REFERENCE SOURCES AVAILABLE ===

{ref_inventory}

{raw_sections}

{papers_section}

=== INSTRUCTIONS ===

Write exactly 7 paragraphs following this structure:

PARAGRAPH 1 — Chemical Identity, Uses, Products & Exposure Settings
- Start with the full chemical name and all identifiers in parentheses:
  (CASRN: {identity.casrn}; DTXSID: {identity.dtxsid}; PubChem CID: {identity.pubchem_cid}; EC Number: {identity.ec_number})
- State the chemical class (e.g., "chlorinated aromatic hydrocarbon",
  "organophosphate ester", "phthalate diester")
- INDUSTRIAL USES — be specific about which industries and what role:
  name the specific industrial processes (e.g., "used as a solvent in metal
  degreasing operations", "serves as a chemical intermediate in the synthesis
  of agrochemicals", "employed as a heat transfer fluid in closed-loop systems")
- MANUFACTURING INGREDIENT — describe what products it is used to make:
  (e.g., "used as an intermediate in the production of 1,4-dichlorobenzene,
  dyes, herbicides, and pharmaceuticals", "serves as a feedstock for polymer
  production", "incorporated as a plasticizer in PVC formulations")
- INDUSTRIAL PRODUCTS containing this chemical — name them:
  (e.g., "component of industrial solvents and degreasing formulations",
  "present in dielectric fluids", "used in metal cleaning solutions")
- CONSUMER PRODUCTS containing this chemical — name specific product types:
  (e.g., "found in household deodorizers, moth control products, and
  drain cleaning formulations", "present in consumer-grade adhesives,
  paints, and lacquers", "used in automotive care products")
- EXPOSURE SETTINGS — describe specific occupational, residential, and
  environmental settings that create potential for human exposure:
  * Occupational: workers in which industries? (e.g., "chemical manufacturing
    plant operators", "metal degreasing workers", "pesticide applicators")
  * Residential/consumer: how does the general public encounter it?
    (e.g., "use of consumer products containing the chemical in enclosed
    spaces", "residential proximity to manufacturing facilities")
  * Environmental: contamination pathways? (e.g., "volatilization from
    industrial wastewater into ambient air", "leaching into groundwater
    from contaminated soil at disposal sites")
- If EPA CPDat functional use categories are available, incorporate them
- Cite sources for each use and exposure claim

PARAGRAPH 2 — Regulatory Limits
- OSHA PEL (with units, TWA period)
- NIOSH REL (with units, TWA period)
- ACGIH TLV (with units, or note if unavailable)
- EPA SDWA MCL and MCLG (with units)
- EPA IRIS oral RfD with NOAEL, critical study, and uncertainty factor
- Each regulatory value must cite its source

PARAGRAPH 3 — Exposure Routes & ADME
- Routes of exposure (inhalation, oral, dermal)
- Absorption characteristics
- Distribution to organs/tissues
- Metabolism (enzymes involved, key metabolites)
- Excretion routes and half-lives
- Cite ATSDR ToxProfile or primary literature

PARAGRAPH 4 — Toxicological Effects by Duration
- Acute effects (single/short-term exposure)
- Subacute/subchronic effects (weeks to months)
- Chronic effects (long-term/lifetime)
- Carcinogenicity classification (EPA, IARC if available)
- Cite specific studies where possible

PARAGRAPH 5 — Mechanism of Toxicity
- Known or proposed mechanism(s) of action
- Reactive intermediates, oxidative stress, receptor interactions
- Key molecular targets and pathways
- Cite primary literature or ATSDR/IRIS assessments

PARAGRAPH 6 — Data Gap Analysis (Hazard Characterization & Risk Assessment)
- Systematically identify what toxicological and regulatory data is MISSING
  or INSUFFICIENT for a complete hazard characterization and risk assessment
- Organize by domain: exposure characterization, hazard identification,
  dose-response assessment, risk characterization
- For each gap, explain WHY it matters (e.g., "No inhalation RfC has been
  established, precluding derivation of health-based inhalation exposure limits")
- Note which data domains ARE well-characterized (e.g., "Oral dose-response
  data are adequate based on the IRIS RfD...")
- Mention if key assessments (ATSDR ToxProfile, IRIS assessment) are absent
- Be specific: name the missing data type, the regulatory implication,
  and whether surrogate or read-across data might be available
- Use the DATA GAP INVENTORY provided below to write this paragraph
- Write it as statements about the chemical and what is known of it. Never
  mention the inventory, a count of items, a checklist or these instructions

PARAGRAPH 7 — Study Purpose
- One to two sentences connecting all the above to the specific study
- Template: "Given the [uses/exposure potential] of [chemical], its
  [key tox effects], and the [identified data gaps], this short-term in vivo
  genomic dose-response study was conducted to
  [characterize gene expression changes / identify molecular targets /
  fill specific knowledge gaps / etc.]."

=== FORMAT REQUIREMENTS ===

- Use inline numbered references: [1], [2], [3], etc. The numbers MUST be the
  [N] numbers of the REFERENCE SOURCES / PEER-REVIEWED PAPERS listed above.
  Never renumber them, and never cite a source that is not listed above.
- Cite each statement to the document it is taken from: the document whose
  text (WHAT THE DOCUMENTS SAY, or a paper's abstract) states it. A limit or a
  classification is cited to the document of the body that set it (the OSHA
  table for the OSHA limit, the IARC monograph for the IARC group), not to a
  database that repeats it. A value marked [N] in the structured data comes
  from document [N].
- State a value exactly as its document gives it (number, unit, and what kind
  of limit it is: a ceiling is not a time-weighted average).
- Cite a paper only for what its abstract says.
- After the 7 paragraphs, include a "References" section listing every source
  you cited, one per line, each starting with its [N] number from the lists above
- Each reference should include: [N] Author/Organization. "Title." Source/URL. Year.
- Write in third person, past tense for completed studies, present tense for
  established facts
- If data is unavailable for a section, note the gap briefly (e.g.,
  "No ATSDR ToxProfile is available for this chemical.")
- Do NOT invent data — only use what is provided above
- Match the formal, regulatory-focused tone of the style reference

Output ONLY the 7 paragraphs followed by the References section. No preamble,
no commentary, no markdown headers (just paragraph text and a "References" label).
"""

    return prompt


def _format_structured_data(data: BackgroundData) -> str:
    """Format all structured regulatory/tox data into a readable block."""
    identity = data.identity
    lines = []

    # Chemical identity
    lines.append("Chemical Identity:")
    lines.append(f"  Name: {identity.name}")
    lines.append(f"  CASRN: {identity.casrn}")
    lines.append(f"  DTXSID: {identity.dtxsid}")
    lines.append(f"  PubChem CID: {identity.pubchem_cid}")
    lines.append(f"  EC Number: {identity.ec_number}")
    lines.append(f"  Molecular Formula: {identity.molecular_formula}")
    lines.append(f"  Molecular Weight: {identity.molecular_weight} g/mol")
    lines.append(f"  IUPAC Name: {identity.iupac_name}")
    lines.append(f"  Chemical Class: {identity.chemical_class}")
    if identity.functional_uses:
        lines.append(f"  Functional Uses (CTX): {', '.join(identity.functional_uses)}")
    lines.append("")

    # Regulatory limits
    lines.append("Regulatory Limits:")
    lines.append(f"  OSHA PEL: {data.osha_pel or 'Not found'}")
    lines.append(f"  NIOSH REL: {data.niosh_rel or 'Not found'}")
    lines.append(f"  ACGIH TLV: {data.acgih_tlv or 'Not found'}")
    lines.append(f"  EPA MCL: {data.epa_mcl or 'Not found'}")
    lines.append(f"  EPA MCLG: {data.epa_mclg or 'Not found'}")
    lines.append(f"  EPA IRIS RfD: {data.iris_rfd or 'Not found'}")
    lines.append(f"  EPA IRIS NOAEL: {data.iris_noael or 'Not found'}")
    lines.append(f"  EPA IRIS UF: {data.iris_uf or 'Not found'}")
    lines.append(f"  EPA IRIS RfC (inhalation): {data.iris_rfc or 'Not found'}")
    lines.append(f"  Cancer Classification: {data.cancer_class or 'Not found'}")
    lines.append("")

    # Uses (detailed by context)
    lines.append("Uses & Products:")
    if data.uses:
        lines.append(f"  General: {data.uses[:1500]}")
    if data.industrial_uses:
        lines.append(f"  Industrial uses: {data.industrial_uses[:1500]}")
    if data.manufacturing_uses:
        lines.append(f"  Manufacturing ingredient/feedstock: {data.manufacturing_uses[:1500]}")
    if data.consumer_products:
        lines.append(f"  Consumer products containing this chemical: {data.consumer_products[:1500]}")
    if data.cpdat_uses:
        lines.append(f"  EPA CPDat functional use categories: {', '.join(data.cpdat_uses)}")
    if not any([data.uses, data.industrial_uses, data.manufacturing_uses,
                data.consumer_products, data.cpdat_uses]):
        lines.append("  No use/product data found")
    lines.append("")

    # Exposure settings and environmental fate
    lines.append("Exposure Settings & Environmental Fate:")
    if data.exposure_settings:
        lines.append(f"  Exposure scenarios: {data.exposure_settings[:1500]}")
    else:
        lines.append("  Exposure scenarios: Not found — LLM should infer likely "
                     "occupational and consumer exposure settings from the use data above")
    if data.environmental_fate:
        lines.append(f"  Environmental fate/transport: {data.environmental_fate[:1500]}")
    else:
        lines.append("  Environmental fate: Not found")
    lines.append("")

    # ADME (if gathered directly)
    if any([data.absorption_routes, data.distribution,
            data.metabolism, data.excretion]):
        lines.append("ADME:")
        if data.absorption_routes:
            lines.append(f"  Absorption: {data.absorption_routes}")
        if data.distribution:
            lines.append(f"  Distribution: {data.distribution}")
        if data.metabolism:
            lines.append(f"  Metabolism: {data.metabolism}")
        if data.excretion:
            lines.append(f"  Excretion: {data.excretion}")
        lines.append("")

    # Tox effects
    if any([data.acute_effects, data.subchronic_effects, data.chronic_effects]):
        lines.append("Toxicological Effects:")
        if data.acute_effects:
            lines.append(f"  Acute: {data.acute_effects[:500]}")
        if data.subchronic_effects:
            lines.append(f"  Subchronic: {data.subchronic_effects[:500]}")
        if data.chronic_effects:
            lines.append(f"  Chronic: {data.chronic_effects[:500]}")
        lines.append("")

    # Mechanism
    if data.mechanism_summary:
        lines.append("Mechanism of Toxicity:")
        lines.append(f"  {data.mechanism_summary[:500]}")
        lines.append("")

    # Gathering notes (warnings from data collection)
    if data.notes:
        lines.append("Gathering Notes:")
        for note in data.notes:
            lines.append(f"  - {note}")
        lines.append("")

    # Data gap inventory — structured checklist for the data gap analysis paragraph
    if data.data_gaps:
        lines.append("=== DATA GAP INVENTORY (for Paragraph 6) ===")
        lines.append("Use this inventory to write the data gap analysis paragraph.")
        lines.append("Focus on MISSING items and their risk assessment impact.")
        lines.append("")

        # Group by domain
        current_domain = ""
        missing_count = 0
        available_count = 0
        for gap in data.data_gaps:
            domain = gap["domain"]
            if domain != current_domain:
                lines.append(f"  [{domain}]")
                current_domain = domain

            status = gap["status"]
            item = gap["item"]
            if status == "available":
                lines.append(f"    [OK] {item}")
                available_count += 1
            elif status == "unknown":
                # Not queried (source unreachable / not gathered): NOT a gap.
                lines.append(f"    [NOT CHECKED] {item} — do not describe as missing")
            else:
                lines.append(f"    [MISSING] {item}")
                lines.append(f"            Impact: {gap['risk_impact']}")
                missing_count += 1

        lines.append("")
        lines.append(f"  Summary: {available_count} data items available, "
                     f"{missing_count} missing or insufficient")

    return "\n".join(lines)


def _is_record(ref: dict) -> bool:
    """A reference kept as a source record (narrative.sources fields), as the
    gatherer keeps the documents it read; a legacy entry has only a title, an
    address and a type."""
    return bool(ref.get("kind"))


def _format_reference_inventory(data: BackgroundData) -> str:
    """Format all collected references into a numbered inventory."""
    if not data.references:
        return "No references collected."

    lines = ["Available references (use these for inline citations):"]
    for i, ref in enumerate(data.references, 1):
        if _is_record(ref):
            lines.append(f"  [{i}] {format_entry(ref)}")
            continue
        title = ref.get("title", "")
        url = ref.get("url", "")
        source_type = ref.get("source_type", "")
        lines.append(f"  [{i}] {title} ({source_type}) — {url}")
    if data.pubchem_reference:
        lines.append(f"  (The uses, exposure and hazard descriptions in the structured data are "
                     f"from PubChem's summary, [{data.pubchem_reference}].)")

    return "\n".join(lines)


def _format_documents(data: BackgroundData) -> str:
    """What each document read says, under its reference number."""
    if not data.documents:
        return ""
    parts = ["=== WHAT THE DOCUMENTS SAY ===",
             "(Each block is the text read from the reference of that number. Write from "
             "these, and cite the number of the block a statement is taken from.)", ""]
    for doc in data.documents:
        parts.append(f"--- DOCUMENT [{doc['n']}]: {doc['label']} ---")
        parts.append(doc["text"])
        parts.append("")
    return "\n".join(parts)


def _format_mechanism_papers(data: BackgroundData, start: int = 1) -> str:
    """Format the papers into a citable, NUMBERED list, each with its abstract.

    `start` is the first [N] number to use — the caller passes
    len(data.references) + 1 so the papers continue the inventory numbering
    rather than forming a second, unnumbered list the model would cite by
    author-year (which cannot be verified back to a source)."""
    if not data.mechanism_papers:
        return ""

    lines = ["=== PEER-REVIEWED PAPERS ON TOXICITY, METABOLISM AND KINETICS ==="]
    lines.append("(Cite these by their [N] number exactly like the sources above)")
    for n, p in enumerate(data.mechanism_papers, start):
        if _is_record(p):
            lines.append(f"  [{n}] {format_entry(p)}")
        else:
            authors = ", ".join(p.get("authors", []))
            lines.append(f"  [{n}] {authors} ({p.get('year', '')}). {p.get('title', '')}. {p.get('venue', '')}.")
        if p.get("abstract"):
            lines.append(f"      Abstract: {p['abstract']}")

    return "\n".join(lines)


_DOCUMENT_HEAD = re.compile(r"(?m)^--- DOCUMENT \[(\d+)\]: .*? ---$")
_SECTION_HEAD = re.compile(r"(?m)^=== .* ===$")
_PAPER_LINE = re.compile(r"(?m)^  \[(\d+)\] ")
_PAPERS_HEAD = "=== PEER-REVIEWED PAPERS ON TOXICITY, METABOLISM AND KINETICS ==="


def documents_said(prompt: str) -> dict[int, str]:
    """What the writer was given of each numbered source, read back from the
    prompt as it was sent and recorded: {the source's number: its text}.

    The text of a document read (``_format_documents``: the block under
    "--- DOCUMENT [n]: … ---") and the abstract of a paper
    (``_format_mechanism_papers``: "Abstract: …" under its "[n]" line).  A
    source the writer was given the entry of and nothing more is absent.
    This is the inverse of those two formatters and is kept beside them; a
    test holds the three together."""
    prompt = str(prompt or "")
    out: dict[int, str] = {}
    heads = list(_DOCUMENT_HEAD.finditer(prompt))
    for i, head in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(prompt)
        closing = _SECTION_HEAD.search(prompt, head.end(), end)
        text = prompt[head.end():closing.start() if closing else end].strip()
        if text:
            out[int(head.group(1))] = text
    start = prompt.find(_PAPERS_HEAD)
    if start >= 0:
        closing = _SECTION_HEAD.search(prompt, start + len(_PAPERS_HEAD))
        block = prompt[start:closing.start() if closing else len(prompt)]
        lines = list(_PAPER_LINE.finditer(block))
        for i, line in enumerate(lines):
            entry = block[line.end():lines[i + 1].start() if i + 1 < len(lines) else len(block)]
            found = re.search(r"(?m)^      Abstract: (.*)$", entry)
            if found and found.group(1).strip():
                out[int(line.group(1))] = found.group(1).strip()
    return out


# ---------------------------------------------------------------------------
# LLM generation — Claude primary, Ollama fallback
# ---------------------------------------------------------------------------

def generate_background(data: BackgroundData,
                        model: str = "") -> dict:
    """
    Generate the 6-paragraph background section using an LLM.

    Args:
        data: BackgroundData from data_gatherer.py
        model: Model id to generate with (routed through the proxy via
            AnthropicEndpoint).  Falls back to DEFAULT_CLAUDE_MODEL when empty.

    Returns:
        Dict with keys:
          - "text": The full generated background text
          - "paragraphs": List of 7 paragraph strings (body)
          - "references": Extracted reference list
          - "abstract_background": 2-sentence distillation for the
            Abstract section (the deterministic study-purpose sentence
            is appended later by the export pipeline; this is just the
            chemical-class + knowledge-state sentences).  Empty string
            when the LLM omits the block.
          - "model_used": Which LLM model was used
          - "prompt_tokens_approx": Approximate input token count
          - "prompt": {"system", "user"} — the exact text sent to the model
            (kept with the run: background_run_record)
    """
    prompt = build_prompt(data)
    system = (
        "You are a senior toxicologist and technical writer. "
        "Write precise, citation-heavy regulatory prose. "
        "Never fabricate data. If information is not provided, note the gap."
    )

    # Approximate token count (rough: 1 token ≈ 4 chars)
    prompt_tokens_approx = len(prompt) // 4

    # Every model — including ollama-* ids — is served through the proxy's
    # Anthropic-format endpoint, so a single AnthropicEndpoint path covers all.
    chosen_model = model or DEFAULT_CLAUDE_MODEL
    endpoint = AnthropicEndpoint(
        name="background-writer",
        model=chosen_model,
        max_tokens=MAX_TOKENS,
        temperature=GENERATION_TEMPERATURE,
    )
    response = endpoint.generate(prompt, system=system)
    model_used = chosen_model

    if not response:
        raise RuntimeError(f"LLM ({model_used}) returned empty response")

    # Parse the response into paragraphs and the model's own reference lines,
    # then RECONCILE against the inventory we gave it: the reference list the
    # report carries is rebuilt from our source data (never the model's text),
    # and every inline [N] or reference line that does not map to a source is
    # recorded in `citation_report` for the author to see.
    paragraphs, llm_reference_lines = _parse_response(response)
    inventory = build_citation_inventory(data)
    references, citation_report = verify_background_citations(
        paragraphs, llm_reference_lines, inventory,
    )
    sources = cited_source_records(references, inventory)
    if citation_report["issues"]:
        logger.warning(
            "Background citations: %s",
            summarize_issues(citation_report["issues"]),
        )

    # Second pass: distill the body into a 2-sentence Abstract Background.
    # This is a separate focused LLM call rather than a tail block in the
    # main response, because the body-generation prompt is too dense for
    # the model to reliably emit a delimited abstract section.  Failure
    # here is non-fatal — the export pipeline falls back to the
    # deterministic study-purpose sentence alone.
    chemical_display_name = data.identity.name or "the test article"
    abstract_background = distill_abstract_background(
        body_text=response,
        chemical_name=chemical_display_name,
        model=chosen_model,
        abbreviation=data.identity.abbreviation,
    )

    return {
        "text": response,
        "paragraphs": paragraphs,
        "references": references,
        # The same list as records (narrative.sources fields), keyed by the
        # number the text cites: what the report's reference list is built from.
        "sources": sources,
        # Verification record: which inventory sources were cited and every
        # citation that could not be resolved (see verify_background_citations).
        "citation_report": citation_report,
        "abstract_background": abstract_background,
        "model_used": model_used,
        "prompt_tokens_approx": prompt_tokens_approx,
        "prompt": {"system": system, "user": prompt},
        # The names the sources were gathered by: what a check that a source
        # names the test article searches for (rendering.reference_chemical).
        "chemical_names": _chemical_names(data),
    }


def _chemical_names(data: BackgroundData) -> list[str]:
    """The names the chemical was resolved to (its name, its IUPAC name, the
    synonyms its public record lists), once each."""
    identity = getattr(data, "identity", None)
    names = [getattr(identity, "name", ""), getattr(identity, "iupac_name", ""),
             *(getattr(identity, "synonyms", None) or [])]
    return list(dict.fromkeys(str(n).strip() for n in names if str(n or "").strip()))


def background_run_record(dtxsid: str, result: dict, *, version: int | None = None) -> dict:
    """The record of one Background generation, to keep beside the section
    (pipeline.prompt_store.save_run(dtxsid, "background", …)): the exact prompt
    sent, the model, the text it wrote, the references the text was reconciled
    to and the citation check's report.  ``version``: the section version the
    text was saved as, when it was saved."""
    return {
        "section": "background",
        "dtxsid": dtxsid,
        "prompt": result.get("prompt"),
        "model_used": result.get("model_used"),
        "paragraphs": result.get("paragraphs") or [],
        "references": result.get("references") or [],
        "sources": result.get("sources") or [],
        "chemical_names": result.get("chemical_names") or [],
        "citation_report": result.get("citation_report"),
        "section_version": version,
    }


def _parse_response(text: str) -> tuple[list[str], list[str]]:
    """
    Parse the LLM response into paragraphs and references.

    Expected format: 7 body paragraphs separated by double newlines,
    followed by a "References" header and [N] citation entries.
    """
    # Find the references section
    ref_split = re.split(r'\n\s*References?\s*\n', text, flags=re.IGNORECASE)

    prose_text = ref_split[0].strip()
    ref_text = ref_split[1].strip() if len(ref_split) > 1 else ""

    # Split prose into paragraphs (on double newline)
    raw_paragraphs = re.split(r'\n\s*\n', prose_text)
    paragraphs = [p.strip() for p in raw_paragraphs if p.strip()]

    # Parse references
    references = []
    if ref_text:
        ref_lines = ref_text.strip().split("\n")
        for line in ref_lines:
            line = line.strip()
            if line and (line[0] == '[' or line[0].isdigit()):
                references.append(line)

    return paragraphs, references


# ---------------------------------------------------------------------------
# Citation verification (2026-09-21)
# ---------------------------------------------------------------------------
# The prompt hands the model a numbered inventory (regulatory sources first,
# then peer-reviewed papers, one [N] each). Everything the model cites must map
# back to that inventory. These helpers rebuild the report's reference list
# FROM THE INVENTORY for the numbers actually cited — the model's own reference
# lines are only used to detect renumbering/mismatch — and record anything
# that does not resolve so the author can decide.

# A single number inside a bracket (ranges are expanded separately).
_INLINE_NUM_RE = re.compile(r"\d+")
# A model-written reference line: optional "[", the number, optional "]"/"."/")".
_REF_LINE_RE = re.compile(r"^\[?(\d+)\]?[.):]?\s*(.*)$")
_WORD_RE = re.compile(r"[A-Za-z0-9]{4,}")


def build_citation_inventory(data: BackgroundData) -> list[dict]:
    """The numbered source list the prompt shows, as dicts with an `n` key —
    regulatory `data.references` first (as _format_reference_inventory numbers
    them), then `data.mechanism_papers` continuing the sequence (as
    _format_mechanism_papers numbers them). The two formatters and this
    function MUST agree on numbering; that is the whole basis of verification."""
    inventory: list[dict] = []
    for i, ref in enumerate(data.references, 1):
        inventory.append({
            "n": i,
            "kind": "source",
            "title": ref.get("title", "") or "",
            "url": ref.get("url", "") or "",
            "source_type": ref.get("source_type", "") or "",
            "record": dict(ref) if _is_record(ref) else None,
        })
    for j, p in enumerate(data.mechanism_papers, len(data.references) + 1):
        inventory.append({
            "n": j,
            "kind": "paper",
            "title": p.get("title", "") or "",
            "authors": ", ".join(p.get("authors", []) or []),
            "year": p.get("year", "") or "",
            "venue": p.get("venue", "") or p.get("container", "") or "",
            "url": p.get("url", "") or "",
            "record": {k: v for k, v in p.items() if k != "abstract"} if _is_record(p) else None,
        })
    return inventory


def format_inventory_entry(entry: dict) -> str:
    """Canonical reference text for an inventory entry — built from OUR data so
    the References section never carries model-invented bibliographic detail."""
    n = entry["n"]
    if entry.get("record"):
        return f"[{n}] {format_entry(entry['record'])}"
    if entry.get("kind") == "paper":
        head = f"{entry.get('authors') or 'Unknown authors'} ({entry.get('year') or 'n.d.'})"
        tail = f" {entry.get('venue')}." if entry.get("venue") else ""
        return f"[{n}] {head}. {entry.get('title')}.{tail}".strip()
    src = entry.get("source_type", "").replace("_", " ")
    src_txt = f" ({src})" if src else ""
    url = f" {entry['url']}" if entry.get("url") else ""
    return f"[{n}] {entry.get('title')}{src_txt}.{url}".strip()


def _expand_bracket(bracket: str) -> list[int]:
    """"1, 4" -> [1, 4]; "2-5" -> [2, 3, 4, 5]; mixed forms handled left to right."""
    out: list[int] = []
    for part in re.split(r"\s*,\s*", bracket.strip()):
        m = re.fullmatch(r"(\d+)\s*[\-–]\s*(\d+)", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a <= b and b - a <= 50:
                out.extend(range(a, b + 1))
            else:
                out.extend([a, b])
        else:
            out.extend(int(x) for x in _INLINE_NUM_RE.findall(part))
    return out


def _line_matches_entry(line_text: str, entry: dict) -> bool:
    """Does the model's reference line plausibly describe inventory entry `n`?
    True when the line carries the source's URL, or shares at least half of the
    distinctive words of its title. Used only to detect renumbering: a model
    that lists "[2] ATSDR profile" when our [2] is the IRIS assessment has
    silently shifted every citation."""
    text = line_text.lower()
    url = (entry.get("url") or "").lower()
    if url:
        # Compare on host+path so "https://" vs "http://" or a trailing slash
        # never counts as a mismatch.
        core = re.sub(r"^https?://", "", url).rstrip("/")
        if core and core in text:
            return True
    title_words = {w.lower() for w in _WORD_RE.findall(entry.get("title") or "")}
    if not title_words:
        return True  # nothing to compare against — don't flag
    line_words = {w.lower() for w in _WORD_RE.findall(line_text)}
    return len(title_words & line_words) / len(title_words) >= 0.5


def verify_background_citations(
    paragraphs: list[str],
    llm_reference_lines: list[str],
    inventory: list[dict],
) -> tuple[list[str], dict]:
    """Reconcile the model's citations against the inventory it was given.

    Returns ``(references, report)``:
      * ``references`` — canonical reference strings (see format_inventory_entry)
        for every inventory number cited inline OR listed by the model, in
        numeric order. Numbers keep their inventory values so the inline [N]
        markers in the prose still point at the right entry.
      * ``report`` — ``{"inventory_size", "cited": [n, ...], "issues": [...],
        "unresolved_count"}`` where each issue is a citation_check issue dict:
          - "unresolved_citation": an inline [N] outside the inventory;
          - "unresolved_reference_line": a model reference line with no number
            or a number outside the inventory (an invented source);
          - "reference_line_mismatch": the model's line for [N] does not
            describe our [N] (renumbering — the prose citations are suspect).
    The prose itself is NOT modified; the author sees the issues and decides.
    """
    by_n = {e["n"]: e for e in inventory}
    valid = {str(n) for n in by_n}
    issues: list[dict] = []

    # Inline citations: expand every bracket, flag numbers outside the inventory.
    cited: list[int] = []
    for para in paragraphs:
        if not isinstance(para, str):
            continue
        for m in NUMBERED_RE.finditer(para):
            for n in _expand_bracket(m.group(1)):
                if str(n) in valid:
                    if n not in cited:
                        cited.append(n)
                else:
                    issues.append({
                        "where": "background",
                        "token": f"[{n}]",
                        "issue": "unresolved_citation",
                        "sentence": sentence_containing(para, m.group(0)),
                    })

    # The model's own reference lines: only a cross-check, never the source of
    # the list. In-range numbers are matched against the inventory entry; a
    # missing/out-of-range number is an invented source.
    listed: list[int] = []
    for line in llm_reference_lines:
        m = _REF_LINE_RE.match(line.strip())
        n = int(m.group(1)) if m else None
        if n is None or n not in by_n:
            issues.append({
                "where": "background",
                "token": f"[{n}]" if n is not None else "[?]",
                "issue": "unresolved_reference_line",
                "sentence": line.strip(),
            })
            continue
        if n not in listed:
            listed.append(n)
        if not _line_matches_entry(m.group(2), by_n[n]):
            issues.append({
                "where": "background",
                "token": f"[{n}]",
                "issue": "reference_line_mismatch",
                "sentence": line.strip(),
            })

    use = sorted(set(cited) | set(listed))
    references = [format_inventory_entry(by_n[n]) for n in use]
    report = {
        "inventory_size": len(inventory),
        "cited": cited,
        "issues": issues,
        "unresolved_count": len(issues),
    }
    return references, report


def cited_source_records(references: list[str], inventory: list[dict]) -> list[dict]:
    """The references the text keeps, as records with the number ``n`` the
    text cites each by (only those the gatherer kept as records)."""
    by_n = {e["n"]: e for e in inventory}
    out: list[dict] = []
    for line in references:
        m = re.match(r"^\[(\d+)\]", line.strip())
        entry = by_n.get(int(m.group(1))) if m else None
        if entry and entry.get("record"):
            out.append({**entry["record"], "n": entry["n"]})
    return out


def distill_abstract_background(
    body_text: str,
    chemical_name: str,
    model: str = "",
    abbreviation: str = "",
) -> str:
    """
    Second-pass LLM call: distill the body Background into a 2-sentence
    Abstract → Background block.

    Why a second pass? The body generation prompt is too dense for the LLM
    to reliably emit a delimited side-block — it focuses on the 7 paragraphs
    and tends to ignore tail-end format requirements.  A focused second
    call with a tight JSON schema is much more reliable.

    The deterministic study-purpose sentence ("A short-term, in vivo
    transcriptomic study was used to assess...") is appended LATER by the
    export pipeline using MethodsContext, so this function returns ONLY
    the chemistry/exposure + knowledge-state sentences.

    Args:
        body_text:     The full LLM response from generate_background (the
                       7 paragraphs + References section as one string).
        chemical_name: Test article name for use in the distillation.
        model:         Optional model override.
        abbreviation:  The study's recorded abbreviation ("" when none):
                       sentence 1 introduces it; the model never coins one.

    Returns:
        Two-sentence string, or "" if the distillation fails (non-fatal —
        the export pipeline still emits the deterministic boilerplate).
    """
    if not body_text or not body_text.strip():
        return ""

    system = (
        "You distill long technical regulatory prose into precise, "
        "fact-grounded abstract sentences.  Return ONLY valid JSON."
    )

    introduced = f"{chemical_name} ({abbreviation})" if abbreviation else chemical_name
    prompt = f"""Below is the body Background section of a NIEHS toxicology report.
Distill it into a 2-sentence Abstract → Background block.

=== BODY BACKGROUND ===
{body_text}
=== END BODY BACKGROUND ===

Return ONLY a JSON object of this exact shape:

{{"abstract_background": "<sentence 1> <sentence 2>"}}

Sentence 1 template (chemistry / exposure):
  "{introduced} is a member of
   the [chemical class verbatim from body Paragraph 1] of compounds to
   which [1-clause exposure context — humans, environment, occupational]."

Sentence 2 template (knowledge state):
  "Toxicological information on [this class | this compound] is
   [sparse | limited | well-characterized]."

Rules:
- {naming_rule(chemical_name, abbreviation)}
- Use ONLY facts that appear in the body Background.  Do not introduce
  new claims, doses, mechanisms, or regulatory citations.
- The chemical class wording must match what Paragraph 1 of the body says.
- The knowledge-state word must be consistent with the data-gap paragraph
  (Paragraph 6).  Use "sparse" when significant regulatory/mechanistic
  gaps exist, "limited" for moderate gaps, "well-characterized" only when
  comprehensive ATSDR/IRIS-style assessments exist.
- Do NOT include any inline reference markers like [1], [2].
- Do NOT add a study-purpose sentence — the system appends one separately.
- Both sentences in one string, separated by a single space.
"""

    try:
        # Reuse the centralized JSON-mode helper.  Default model matches
        # the body Background generator (claude-sonnet-4-6) — distillation
        # doesn't need the strongest model.
        from styling_export.llm_helpers import llm_generate_json
        kwargs = {"max_tokens": 1024, "temperature": 0.1}
        if model:
            kwargs["model"] = model
        result = llm_generate_json(
            "abstract-background-distiller", prompt, system, **kwargs,
        )
    except Exception as e:
        logger.warning("Abstract Background distillation failed: %s", e)
        return ""

    if isinstance(result, dict):
        text = result.get("abstract_background", "")
        if isinstance(text, str):
            return text.strip()
    return ""


# ---------------------------------------------------------------------------
# CLI — standalone testing
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python background_writer.py <identifier> [--model MODEL]")
        print()
        print("Examples:")
        print('  python background_writer.py "95-50-1"')
        print('  python background_writer.py "95-50-1" --model claude-opus-4-8')
        print('  python background_writer.py "95-50-1" --model ollama-gemma3-27b')
        sys.exit(1)

    query = sys.argv[1]
    model = ""
    if "--model" in sys.argv:
        idx = sys.argv.index("--model")
        if idx + 1 < len(sys.argv):
            model = sys.argv[idx + 1]

    # Step 1: Resolve
    print(f"Resolving '{query}'...")
    identity = resolve_chemical(query)
    print(f"  -> {identity.name} (CID={identity.pubchem_cid}, CASRN={identity.casrn})")

    # Step 2: Gather
    print("\nGathering data...")
    bg_data = gather_all(identity)

    # Step 3: Generate
    print(f"\nGenerating background ({model or DEFAULT_CLAUDE_MODEL})...")
    result = generate_background(bg_data, model=model)

    # Print output
    print("\n" + "=" * 70)
    print("GENERATED BACKGROUND")
    print("=" * 70)
    print(result["text"])
    print("\n" + "=" * 70)
    print(f"Model: {result['model_used']}")
    print(f"Paragraphs: {len(result['paragraphs'])}")
    print(f"References: {len(result['references'])}")
    print(f"Approx prompt tokens: {result['prompt_tokens_approx']}")
