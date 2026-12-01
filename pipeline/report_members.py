"""
pipeline/report_members.py — the studies a report over several studies covers,
when one of them is taken out.

A report over several studies (rendering.report_compose: ``studies.json`` in
the report's session, ``{study key: member session id}``) composes its member
studies. Taking a member out is one act with two effects, both derived from
the report's own files:

  * the report's list loses the member: the report then covers the studies
    that remain (none, when it was the last);
  * the text of the report a person or a model wrote over all of its studies
    is marked out of date (``studies_changed``), as a change of data marks a
    study's text: the text is kept, its approval is to be given again, and
    the publish gate waits for that.

The member's own folder is not touched here: removing it is the caller's.
"""

from __future__ import annotations

import json
import logging
import os

logger = logging.getLogger(__name__)

REASON = "studies_changed"


def written_over_the_studies(report: str) -> list[str]:
    """The keys of the report's own sections that taking a study out marks
    out of date: every one with content that is not built from the data
    (workflow.reprocess: the ones a person is to read again). Reads only."""
    from pipeline.session_store import iter_section_files, session_path
    from workflow.reprocess import ReprocessAction, classify_section_reprocess

    found = []
    for stem, path in iter_section_files(session_path(report)):
        try:
            section = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if classify_section_reprocess(stem, section) is ReprocessAction.REWRITE_LLM:
            found.append(stem)
    return sorted(found)


def release_member(report: str, member: str) -> dict:
    """Take ``member`` out of the studies ``report`` covers and mark the
    report's written text out of date.

    Returns ``{"report", "member", "key", "remaining": [(key, id)],
    "marked": [section files]}``. Raises ``ValueError`` when the report does
    not list the member."""
    from pipeline.pool_state import stale_sections
    from pipeline.session_store import session_path
    from rendering.report_compose import STUDIES_FILE, member_sessions
    from workflow.reprocess import ReprocessAction, classify_section_reprocess

    listed = member_sessions(report)
    key = next((k for k, v in listed if v == member), None)
    if key is None:
        raise ValueError(f"{report} does not list {member} among its studies ({STUDIES_FILE})")
    remaining = [(k, v) for k, v in listed if v != member]
    path = session_path(report) / STUDIES_FILE
    scratch = path.with_name(path.name + ".writing")
    scratch.write_text(json.dumps(dict(remaining), indent=2), encoding="utf-8")
    os.replace(scratch, path)
    marked = stale_sections(
        report,
        lambda stem, section: classify_section_reprocess(stem, section)
        is ReprocessAction.REWRITE_LLM,
        REASON)
    logger.info("%s no longer covers its %s study %s; marked out of date: %s",
                report, key, member, marked)
    return {"report": report, "member": member, "key": key, "remaining": remaining,
            "marked": marked}
