"""
Characterization + behavior-change test for invalidate_pool_artifacts staling
(Phase 3a). PINS the deliberate change from the old "stale everything" behavior:

  BEFORE: every bm2_*.json AND genomics_*.json got stale=True uniformly.
  AFTER:  only LLM sections (genomics_*) are staled + stamped `regenerated`;
          programmatic sections (bm2_*) are NOT staled (their numbers refresh).

This is a real behavior change across invalidate_pool_artifacts' callers
(upload x3, pool_admin, orchestrator) — pinned here so it is explicit, per the
same discipline as the Phase 1 unlock-tightening.
"""

import json

import pytest

import pipeline.session_store as session_store


@pytest.fixture
def staged_session(tmp_path, monkeypatch):
    """Point SESSIONS_DIR at a tmp dir with an approved bm2 + genomics section,
    plus the pool artifacts invalidate deletes. Returns the dtxsid + dir."""
    monkeypatch.setattr(session_store, "SESSIONS_DIR", tmp_path)
    dtxsid = "DTXSID_TEST_PHASE3"
    d = tmp_path / dtxsid
    d.mkdir()
    # An approved programmatic section and an approved LLM section.
    (d / "bm2_organ-and-body-weights.json").write_text(
        json.dumps({"approved": True, "paragraphs": ["body weight prose"]})
    )
    # The LLM section carries the FINAL/PROTECTED facts approve would have written.
    (d / "genomics_liver_male.json").write_text(
        json.dumps({"approved": True, "gene_set_narrative": ["genomics prose"],
                    "facts": ["final", "protected"]})
    )
    # A SINGLETON LLM section (summary) — must be staled + demoted on reprocess
    # just like genomics. The old bm2_*/genomics_*-only glob skipped it (F4).
    (d / "summary.json").write_text(
        json.dumps({"approved": True, "paragraphs": ["summary prose"],
                    "facts": ["final", "protected"]})
    )
    # integrated.json so the delete branch has something to do (not asserted).
    (d / "integrated.json").write_text("{}")
    return dtxsid, d


def _load(d, name):
    return json.loads((d / name).read_text())


def test_programmatic_not_staled_llm_staled(staged_session):
    from pipeline.pool_state import invalidate_pool_artifacts

    dtxsid, d = staged_session
    summary = invalidate_pool_artifacts(dtxsid)

    bm2 = _load(d, "bm2_organ-and-body-weights.json")
    gen = _load(d, "genomics_liver_male.json")

    # Programmatic bm2: NOT staled (the behavior change), content intact.
    assert "stale" not in bm2
    assert bm2["approved"] is True
    assert "bm2_organ-and-body-weights.json" not in summary["marked_stale"]

    # LLM genomics: staled AND stamped with the regenerated reason.
    assert gen["stale"] is True
    assert gen["regenerated"]["reason"] == "data_changed"
    assert gen["approved"] is True  # content preserved, just flagged
    assert "genomics_liver_male.json" in summary["marked_stale"]
    # Currency-forced demote (ADR-0015): FINAL withdrawn, PROTECTED stands.
    assert gen["facts"] == ["protected"]

    # Singleton LLM summary: staled + demoted exactly like genomics (F4 — the
    # bm2_*/genomics_*-only glob used to skip it, leaving a reprocessed report
    # still claiming its summary was FINAL/approved).
    summ = _load(d, "summary.json")
    assert summ["stale"] is True
    assert summ["regenerated"]["reason"] == "data_changed"
    assert summ["approved"] is True
    assert "summary.json" in summary["marked_stale"]
    assert summ["facts"] == ["protected"]


def test_regenerated_marker_only_on_llm(staged_session):
    from pipeline.pool_state import invalidate_pool_artifacts

    dtxsid, d = staged_session
    invalidate_pool_artifacts(dtxsid)

    assert "regenerated" not in _load(d, "bm2_organ-and-body-weights.json")
    assert "regenerated" in _load(d, "genomics_liver_male.json")


def test_pool_admin_standalone_path_matches(staged_session):
    # pool_admin.invalidate_downstream is the standalone-CLI duplicate of the same
    # logic — it must route by content-origin identically (no divergence).
    from web_routes.pool_admin import invalidate_downstream

    _dtxsid, d = staged_session
    invalidate_downstream(d)

    bm2 = _load(d, "bm2_organ-and-body-weights.json")
    gen = _load(d, "genomics_liver_male.json")
    summ = _load(d, "summary.json")
    assert "stale" not in bm2 and "regenerated" not in bm2
    assert gen["stale"] is True
    assert gen["regenerated"]["reason"] == "data_changed"
    assert gen["facts"] == ["protected"]  # same demote as pool_state
    # Singleton LLM section staled on the CLI path too (twins stay in lockstep).
    assert summ["stale"] is True
    assert summ["facts"] == ["protected"]


def test_full_ratchet_roundtrip(staged_session):
    # approve→FINAL, reprocess→demote (FINAL dropped), re-approve→FINAL again.
    from pipeline.pool_state import invalidate_pool_artifacts
    from workflow.steps import accept_section_step
    from workflow.store import DiskPoolStore

    dtxsid, d = staged_session
    store = DiskPoolStore()

    # reprocess: the up-ratchet was already at final in the fixture → demote.
    invalidate_pool_artifacts(dtxsid)
    assert _load(d, "genomics_liver_male.json")["facts"] == ["protected"]

    # human re-accepts → climbs back to final (the up-ratchet).
    accept_section_step(dtxsid, "genomics_liver_male", store)
    reblessed = _load(d, "genomics_liver_male.json")
    assert reblessed["facts"] == ["final", "protected"]
    assert "stale" not in reblessed


# --- what is said before the act is what the act does -------------------------

def _everything_invalidation_touches(d):
    """Every artifact invalidate_pool_artifacts deletes, beside the sections
    the fixture staged, and two it keeps."""
    for name in ("validation_report.json", "precedence.json", "_category_lookup.json",
                 "genomics.sidecar.json", "animal_report.json", "integration_basis.json",
                 "_cache_ntp_abc.json", "_cache_sections_abc.json", "session.duckdb",
                 ".session_db.fingerprint", ".prepare_content.fingerprint",
                 ".prepare_content.outputs.json",
                 "_cache_bmds_abc.json", "_fingerprints.json"):      # the last two stay
        (d / name).write_text("{}")
    (d / "session_parquet").mkdir()
    (d / "session_parquet" / "t.parquet").write_text("x")


def _listing(d):
    return {str(p.relative_to(d)): p.read_bytes() if p.is_file() else None
            for p in sorted(d.rglob("*"))}


def test_would_invalidate_lists_what_invalidation_does_and_changes_nothing(staged_session):
    from pipeline.pool_state import invalidate_pool_artifacts, would_invalidate

    dtxsid, d = staged_session
    _everything_invalidation_touches(d)
    before = _listing(d)
    would = would_invalidate(dtxsid)
    assert _listing(d) == before                       # a dry run: reads only

    did = invalidate_pool_artifacts(dtxsid)
    assert would == did                                # same names, same order
    assert "integrated.json" in did["deleted"] and "session_parquet/" in did["deleted"]
    assert "_cache_bmds_abc.json" not in did["deleted"]
    assert sorted(did["marked_stale"]) == ["genomics_liver_male.json", "summary.json"]
    # What the act reports is what happened on disk.
    after = _listing(d)
    gone = {n.split("/")[0] for n in before} - {n.split("/")[0] for n in after}
    assert gone == {n.rstrip("/") for n in did["deleted"]}
    # Done once, nothing is left to do, and the dry run says so.
    assert would_invalidate(dtxsid) == {"deleted": [], "marked_stale": []}


def test_would_invalidate_on_a_study_that_does_not_exist_creates_nothing(staged_session):
    from pipeline.pool_state import would_invalidate

    _, d = staged_session
    assert would_invalidate("DTXSID_NOT_THERE") == {"deleted": [], "marked_stale": []}
    assert not (d.parent / "DTXSID_NOT_THERE").exists()

