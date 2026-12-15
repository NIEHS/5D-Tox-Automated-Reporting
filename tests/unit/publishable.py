"""
What a study that is a report by itself holds when nothing blocks publishing
(workflow.publish_gate), for tests of the publish gate: a test that is about
one condition starts from a study where every other one is settled, instead
of from an empty folder the gate would refuse for ten reasons.

Not a test module (no ``test_`` prefix): imported by the gate's tests.

``publishable_docs()`` are the session's JSON documents by file name;
``publishable_sections()`` its saved sections; ``PROCESS_RESULTS`` the Process
results the gate looks for. ``write_publishable(session_dir)`` writes all of
them into a session folder (and the record of a passed citation check, when
asked: it is made on the report as it stands, so last).
"""

from __future__ import annotations

import json
from pathlib import Path


def chosen_method() -> dict:
    """A method pin a person made, on the newest profile as it is now."""
    from pipeline import method_profile as mp

    name = mp.newest_profile()
    return {"name": name, "hash": mp.content_hash(mp.profile_path(name)), "mode": "fixed",
            "series": mp.DEFAULT_SERIES, "pinned_at": "2026-12-02T00:00:00+00:00",
            "pinned_by": "user"}


def publishable_docs() -> dict:
    return {
        "identity.json": {"dtxsid": "DTXSID9000001", "name": "Testium", "casrn": "50-00-0"},
        "front_matter.json": {
            "authors": [{"name": "A. Author", "role": "Study Scientist",
                         "affiliation": "Institute", "contribution": ""}],
            "contributors": [{"name": "C. Contributor", "role": "Reviewer",
                              "affiliation": "Institute", "contribution": ""}]},
        "method_profile.json": chosen_method(),
    }


def publishable_sections() -> dict:
    """The sections approved one by one that the default definition prints
    for a study with no results tables: both approved."""
    return {"background": {"paragraphs": ["Background."], "approved": True},
            "summary": {"paragraphs": ["Summary."], "approved": True}}


def process_results() -> dict:
    """{file name: content} of the Process results the gate reads: the mark
    that the study was processed, and the text Process keeps (the Methods,
    written under the chosen method; the apical BMD summary)."""
    return {
        "_cache_ntp_0000000000000000.json": {},
        "_cache_methods_0000000000000000.json": {
            "sections": [{"heading": "Study Design", "paragraphs": ["Design."]}],
            "context": {"method_profile": chosen_method()["name"]}},
        "_cache_bmd_summary_0000000000000000.json": {"apical": [], "bmds": []},
    }


def write_publishable(session_dir, *, citations_checked: bool = False) -> Path:
    """Write a publishable study into ``session_dir`` (created). With
    ``citations_checked``, also the record of a citation check that passed on
    the study as written here (the caller's later changes make it out of date,
    as they would in the application)."""
    d = Path(session_dir)
    d.mkdir(parents=True, exist_ok=True)
    for name, doc in {**publishable_docs(), **process_results()}.items():
        (d / name).write_text(json.dumps(doc), encoding="utf-8")
    for key, section in publishable_sections().items():
        (d / f"{key}.json").write_text(json.dumps(section), encoding="utf-8")
    if citations_checked:
        record_citation_check(d)
    return d


def record_citation_check(session_dir, passed: bool = True) -> None:
    """The record of a citation check made on the session as it stands."""
    from rendering.citations_validate import RECORD_FILE
    from rendering.kept_render import content_fingerprint

    d = Path(session_dir)
    (d / RECORD_FILE).write_text(json.dumps(
        {"passed": passed, "content_fingerprint": content_fingerprint(d.name)}))
    record_coherence_check(d)


def record_coherence_check(session_dir) -> None:
    """The record of a check that the sections agree with each other, made on
    the session as it stands, that found nothing (narrative.coherence_check).
    Recorded with the citation check: both are made last, on the report as it
    stands, and publishing waits for both."""
    from narrative.coherence_check import RECORD_FILE
    from rendering.kept_render import content_fingerprint

    d = Path(session_dir)
    (d / RECORD_FILE).write_text(json.dumps(
        {"findings": [], "content_fingerprint": content_fingerprint(d.name)}))
