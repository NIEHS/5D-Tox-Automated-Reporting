"""
ui_api.report_readiness — whether a report is a draft: one rule.

Two pages hand a report to a person and must say whether it is a draft: the
preview with its downloads, and the hand-out to Word and Overleaf.  Both ask
the same thing of the same checks, so both ask here, and cannot disagree.

  * ``whole_report`` puts beside the report's own publish items those of each
    study it covers, each naming its study, and each once: a study's item the
    report already lists (the gate folds a study's blockers into its report)
    is not listed a second time.
  * ``draft_status`` is the rule: a report is a draft while anything stops it
    being published, and also while the checks that are made are not yet a
    full check of the report (``complete``).  Only then is it final.

Each page keeps its own words for the three outcomes; what the outcome is, and
how many things stop publishing, is decided here.  Derived on every read.
"""

from __future__ import annotations

BLOCKED, NOT_FULLY_CHECKED, FINAL = "blocked", "not_fully_checked", "final"


def _mark(item: dict) -> tuple:
    return (item.get("id"), item.get("section"), item.get("study"), item.get("reason"))


def whole_report(own: dict | None, members: list[dict] | None) -> dict:
    """The report's publish readiness with each covered study's items folded
    in: the read model's shape (``ready``, ``complete``, ``checks``,
    ``items``).  ``own``: the report's readiness; ``members``: its studies as
    the read model lists them (``members_state``), None or empty for a study
    that is a report by itself."""
    own = own or {"ready": False, "complete": False, "checks": [], "items": []}
    items = list(own.get("items") or [])
    seen = {_mark(item) for item in items}
    for member in members or []:
        found = ((member.get("readiness") or {}).get("publish") or {}).get("items") or []
        for item in found:
            item = {**item, "study": item.get("study") or member["id"]}
            if _mark(item) not in seen:
                seen.add(_mark(item))
                items.append(item)
    return {**own, "ready": not _blocks(items), "complete": bool(own.get("complete")),
            "checks": list(own.get("checks") or []), "items": items}


def _blocks(items: list[dict]) -> int:
    return sum(1 for item in items if item.get("level") == "block")


def draft_status(readiness: dict) -> dict:
    """``{status, is_draft, blocks}``: ``blocked`` (``blocks`` things stop the
    report being published), ``not_fully_checked`` (nothing stops it, and the
    checks are not yet a full check), or ``final``."""
    blocks = _blocks(readiness.get("items") or [])
    if blocks:
        status = BLOCKED
    elif not readiness.get("complete"):
        status = NOT_FULLY_CHECKED
    else:
        status = FINAL
    return {"status": status, "is_draft": status != FINAL, "blocks": blocks}
