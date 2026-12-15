"""
narrative/chat_agent.py — the tool-using interpretation loop behind the
session chatbot (ADR-0022).

One `run_turn` call answers one user message: it sends the conversation plus
the tool catalogue to the model, executes whatever tools the model asks for
(through narrative/chat_tools), feeds the results back, and repeats until the
model stops asking. The loop is bounded (MAX_TOOL_ROUNDS) so a confused model
cannot spin forever, and every step is reported through `emit` so the HTTP
layer can stream progress to the browser.

Grounding is enforced AFTER the answer, not just requested in the prompt:
  * every `[Sn]` the answer cites must be a token a tool actually returned
    this thread (SourceRegistry); anything else is recorded as an unresolved
    citation through narrative/citation_check — the same layer that guards
    the report narratives — and shown to the author;
  * cited tokens are resolved to full references appended to the answer's
    metadata, so the UI can show what the answer rests on.

This module is HTTP-free and takes an optional pre-built client so tests can
drive it with a fake that returns scripted tool calls.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from collections.abc import Awaitable, Callable
from typing import Any

from narrative.chat_tools import ChatToolbox
from narrative.citation_check import find_unresolved_tokens, summarize_issues
from styling_export.llm_endpoints import build_async_anthropic_client, resolve_model_name

logger = logging.getLogger(__name__)

# Model: same default as the other narratives; overridable per deployment.
DEFAULT_CHAT_MODEL = os.environ.get("ANTHROPIC_CHAT_MODEL", "claude-sonnet-4-6")
MAX_TOOL_ROUNDS = 8
MAX_TOKENS = 2048
# How much of a tool result to echo to the UI (the model gets the full text).
PREVIEW_CHARS = 400

# Citation tokens the chat uses: [S3] or combined [S1, S4].
S_BRACKET_RE = re.compile(r"\[S\d+(?:\s*,\s*S\d+)*\]")
S_TOKEN_RE = re.compile(r"S\d+")

SYSTEM_PROMPT = """\
You are a toxicologist's analysis assistant for ONE NTP in vivo repeat dose genomic \
dose-response study on the test article {chemical}. You help interpret \
the study's data and the report generated from it.

You have tools. Use them; do not answer from memory:
- Every number you state (BMD, BMDL, LOEL, NOEL, fold change, gene/gene-set rank, \
dose, n) MUST come from a run_sql result or a report section you read this turn. \
Call list_tables before your first SQL.
- Every literature or mechanism claim MUST be supported by a knowledge-graph tool \
result, cited inline with the paper's [Sn] token exactly as returned (e.g. "... \
consistent with PPAR-alpha activation [S2]"). Cite ONLY tokens returned by tools \
in this conversation. Never invent a citation, a paper, or a token.
- When the data do not support a conclusion, say so plainly and say what would.
- Be concise and quantitative. Use the report's terminology (apical endpoint, BMD, \
BMDL, responsive, gene set). Distinguish adaptive from adverse responses when you \
interpret genomics.
- You are an EXPLORATORY assistant: your answers are not report text. Do not \
propose edits to the report; if asked, explain what the data show instead.
{gene_sets}"""

# What the chat is told of gene sets (the maintainer, 2026-12-15: it "should be
# told, and be primed to give both answers").  The study's database holds
# EVERY gene set, the method's cutoffs off (pipeline.session_db), while the
# report prints only the sets the method keeps: asked for "the most sensitive
# gene set", the two readings can differ, and an answer that gave one without
# saying which would contradict the report or hide what the data hold.
GENE_SETS_WITH_CUTOFFS = """\
- GENE SETS: the gene_set table holds EVERY gene set, including ones the study's \
analysis method leaves out of the report. The method keeps a gene set only when it \
has {min_genes} to {max_genes} genes (n_genes), at least {min_bmd} of them with a \
benchmark dose (n_genes_with_bmd), and at least {pct}% of its genes with a benchmark \
dose (100.0 * n_genes_with_bmd / n_genes >= {pct}). In SQL: n_genes BETWEEN \
{min_genes} AND {max_genes} AND n_genes_with_bmd >= {min_bmd} AND \
100.0 * n_genes_with_bmd / n_genes >= {pct}. Whenever a question is about gene sets \
(the most sensitive, the lowest BMD, a ranking, a count), give BOTH answers and label \
each: first "as the report prints it" (the method's cutoffs applied), then "among all \
gene sets in the data" (no cutoffs). When the two are the same, say so in one line. \
When they differ, say why the report leaves the other set out (give its n_genes and \
n_genes_with_bmd).
{ranking}"""
GENE_SETS_RANKING = """\
- The gene_set table has one row per gene set PER STATISTIC (column stat). The report \
ranks gene sets by stat = '{first}'{also}: use stat = '{first}' for any ranking or \
"most sensitive" answer, in both readings, and name the statistic. Never mix rows of \
different statistics in one ranking.
"""
DOSE_UNIT_KNOWN = """\
- UNITS: the doses, BMDs and BMDLs of this study are in {unit}. State that unit with \
every such number, and no other.
"""
DOSE_UNIT_UNKNOWN = """\
- UNITS: the unit of this study's doses was not stated to you. Give doses, BMDs and \
BMDLs with a unit only when a tool result this turn states it; otherwise give the \
number and say that the unit is the study's dose unit.
"""
GENE_SETS_NO_CUTOFFS = """\
- GENE SETS: the gene_set table holds EVERY gene set, including ones the study's \
analysis method may leave out of the report. The method's cutoffs could not be read \
for this study, so say with any answer about gene sets that it is among all gene \
sets in the data and may differ from what the report prints.
"""


def gene_sets_note(cutoffs: dict | None, ranking: list | None = None,
                   dose_unit: str | None = None) -> str:
    """What the system prompt says of this study's own terms: the method's
    cutoffs on gene sets (``genomics.go_display``: pct, min_genes, max_genes,
    min_bmd), or that they are not known; the statistic the report ranks gene
    sets by (``genomics.go_ranking``, the first of it); and the dose unit.
    Each was found missing in a real answer (2026-12-15): a ranking by the
    median where the report ranks by the fifth percentile, and "mg/kg" for a
    study in ppm."""
    stats = [str(s) for s in (ranking or []) if s]
    ranked = ""
    if stats:
        ranked = GENE_SETS_RANKING.format(
            first=stats[0],
            also=(f" (it also reports {', '.join(stats[1:])})" if stats[1:] else ""))
    try:
        note = GENE_SETS_WITH_CUTOFFS.format(
            pct=cutoffs["pct"], min_genes=cutoffs["min_genes"],
            max_genes=cutoffs["max_genes"], min_bmd=cutoffs["min_bmd"], ranking=ranked)
    except (KeyError, TypeError):
        note = GENE_SETS_NO_CUTOFFS + ranked
    return note + (DOSE_UNIT_KNOWN.format(unit=dose_unit) if dose_unit else DOSE_UNIT_UNKNOWN)

EmitFn = Callable[[str, dict], Awaitable[None] | None]


async def _emit(emit: EmitFn | None, event: str, data: dict) -> None:
    if emit is None:
        return
    res = emit(event, data)
    if asyncio.iscoroutine(res):
        await res


def _block_to_dict(block: Any) -> dict:
    """Serialise an SDK content block (text / tool_use) to the plain dict shape
    the messages API accepts back — so assistant turns round-trip verbatim."""
    btype = getattr(block, "type", None)
    if btype == "text":
        return {"type": "text", "text": getattr(block, "text", "") or ""}
    if btype == "tool_use":
        return {
            "type": "tool_use",
            "id": getattr(block, "id", ""),
            "name": getattr(block, "name", ""),
            "input": getattr(block, "input", {}) or {},
        }
    return {"type": "text", "text": str(block)}


def history_to_messages(history: list[dict]) -> list[dict]:
    """Prior turns as plain user/assistant text messages. Tool traces are NOT
    replayed (they are display metadata); the answers already contain what
    the model concluded from them."""
    out = []
    for m in history:
        role = m.get("role")
        text = (m.get("content") or "").strip()
        if role in ("user", "assistant") and text:
            out.append({"role": role, "content": text})
    return out


async def run_turn(
    *,
    history: list[dict],
    user_message: str,
    toolbox: ChatToolbox,
    chemical_name: str = "the test article",
    model: str | None = None,
    client: Any = None,
    emit: EmitFn | None = None,
    system_prompt: str | None = None,
    gene_set_cutoffs: dict | None = None,
    gene_set_ranking: list | None = None,
    dose_unit: str | None = None,
    max_tokens: int | None = None,
    max_rounds: int | None = None,
) -> dict:
    """Answer one user message with tool use.

    Args:
        history:       prior turns ``[{"role", "content"}, ...]``.
        user_message:  the new question.
        toolbox:       the session's ChatToolbox (executes tools, owns the
                       SourceRegistry).
        chemical_name: for the system prompt.
        model:         canonical model id (proxy remap applied here).
        client:        an AsyncAnthropic-compatible client; built via the
                       shared chokepoint (CA bundle, key) when omitted.
        emit:          ``emit(event, data)`` callback for progress streaming:
                       events are "thinking", "tool_call", "tool_result",
                       "answer".
        gene_set_cutoffs: the study's method cutoffs on gene sets
                       (``genomics.go_display``), told to the model so that it
                       answers a question about gene sets both ways.
        gene_set_ranking: the statistics the report ranks gene sets by
                       (``genomics.go_ranking``); the first is the report's.
        dose_unit:     the study's dose unit, as stated or recorded.
        system_prompt: override the chat SYSTEM_PROMPT verbatim (already
                       interpolated); defaults to the chat prompt. Used by
                       non-chat callers that reuse this loop (e.g. the totality
                       analysis writer).
        max_tokens / max_rounds: per-call budget overrides; default to the
                       module constants so the chat path is unchanged.

    Returns ``{"answer", "references", "unresolved_citations", "tool_trace",
    "model_used", "rounds"}``.
    """
    chosen = model or DEFAULT_CHAT_MODEL
    client = client or build_async_anthropic_client()
    messages = history_to_messages(history) + [{"role": "user", "content": user_message}]
    system = (system_prompt if system_prompt is not None else
              SYSTEM_PROMPT.format(chemical=chemical_name,
                                   gene_sets=gene_sets_note(gene_set_cutoffs, gene_set_ranking,
                                                            dose_unit)))
    tok_budget = max_tokens or MAX_TOKENS
    round_budget = max_rounds or MAX_TOOL_ROUNDS

    final_text: list[str] = []
    rounds = 0
    while True:
        rounds += 1
        await _emit(emit, "thinking", {"round": rounds})
        # No temperature: newer models reject the parameter and the answers
        # should be deterministic-ish anyway (data-grounded).
        create_kwargs = dict(
            model=resolve_model_name(chosen),
            system=system,
            messages=messages,
            max_tokens=tok_budget,
        )
        specs = toolbox.specs()
        if specs:  # a tool-free caller (specs == []) makes a plain completion
            create_kwargs["tools"] = specs
        response = await client.messages.create(**create_kwargs)
        blocks = [_block_to_dict(b) for b in (response.content or [])]
        text_parts = [b["text"] for b in blocks if b["type"] == "text" and b["text"].strip()]
        tool_uses = [b for b in blocks if b["type"] == "tool_use"]

        if getattr(response, "stop_reason", None) != "tool_use" or not tool_uses:
            final_text = text_parts
            break
        if rounds > round_budget:
            final_text = text_parts or [
                "I could not finish within the tool-call budget for one answer. "
                "Please narrow the question."
            ]
            break

        # Execute every requested tool, feed results back as tool_result blocks.
        messages.append({"role": "assistant", "content": blocks})
        results = []
        for tu in tool_uses:
            await _emit(emit, "tool_call", {"tool": tu["name"], "input": tu["input"]})
            out = toolbox.execute(tu["name"], tu["input"])
            await _emit(emit, "tool_result", {
                "tool": tu["name"],
                "preview": out[:PREVIEW_CHARS],
                "chars": len(out),
            })
            results.append({"type": "tool_result", "tool_use_id": tu["id"], "content": out})
        messages.append({"role": "user", "content": results})

    answer = "\n\n".join(final_text).strip()

    # Citation verification — the same discipline as the report narratives.
    valid = toolbox.registry.tokens()
    issues = find_unresolved_tokens([answer], valid, S_BRACKET_RE, S_TOKEN_RE, "chat")
    cited: list[str] = []
    for bracket in S_BRACKET_RE.findall(answer):
        for tok in S_TOKEN_RE.findall(bracket):
            if tok in valid and tok not in cited:
                cited.append(tok)
    references = []
    for tok in cited:
        src = toolbox.registry.lookup(tok) or {}
        references.append({
            "token": tok,
            "title": src.get("title", ""),
            "year": src.get("year"),
            "venue": src.get("venue", ""),
            "doi": src.get("doi", ""),
        })
    if issues:
        logger.warning("Chat answer citations: %s", summarize_issues(issues))

    result = {
        "answer": answer,
        "references": references,
        "unresolved_citations": issues,
        "tool_trace": list(toolbox.trace),
        "model_used": chosen,
        "rounds": rounds,
    }
    await _emit(emit, "answer", result)
    return result
