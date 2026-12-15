"""
Unit tests for workflow.engine.WorkflowEngine (ADR-0014 step 3).

Driven by an in-memory FakeStore — no disk, no FastAPI. The headline case is the
DE-CONFLATION the JS caller couldn't express: with integrated.json present but
animal_report.json absent, phase must be INTEGRATED (not APPROVED). The pure
derive_phase always supported this; the engine feeds the two flags separately
because on disk they are separate files.
"""


from workflow.engine import WorkflowEngine
from workflow.phases import Action, Phase


class FakeStore:
    """In-memory PoolStore double for engine tests. Presence is controlled by the
    `present` set of artifact names + `files`/`stale` toggles + a `docs` map."""

    def __init__(self, *, files=False, stale=False, present=None, docs=None,
                 section_states=None, section_dicts=None, processed=False,
                 citations_checked=True, session="DTX", results=None):
        # The session the engine is asked about (a bare document name is its),
        # and the Process results in its folder ({file name: content}).
        self._session = session
        self._results = results or {}
        # The citation check has passed on the report as it stands, unless a
        # test says otherwise: the tests of the other publish conditions are
        # about those conditions.
        self._citations_checked = citations_checked
        self._files = files
        self._stale = stale
        self._present = set(present or ())
        self._docs = docs or {}
        self._section_states = section_states or {}
        self._processed = processed
        # Full section dicts for publish_readiness; defaults to deriving trivial
        # {approved} dicts from section_states so existing tests need no change.
        self._section_dicts = section_dicts or {
            k: {"approved": v} for k, v in self._section_states.items()
        }

    # session_dir backs the engine's `processed` resource check (is_processed
    # globs `_cache_ntp_*.json`). Return a real temp dir, seeding the NTP cache
    # marker when this store is flagged processed.
    def session_dir(self, dtxsid):
        import tempfile
        from pathlib import Path
        if not hasattr(self, "_sdir"):
            self._sdir = Path(tempfile.mkdtemp(prefix="fakestore_"))
            if self._processed:
                (self._sdir / "_cache_ntp_deadbeef.json").write_text("{}")
            import json
            for name, content in self._results.items():
                (self._sdir / name).write_text(json.dumps(content))
        return self._sdir

    # presence checks used by gather_artifacts
    def has_files(self, dtxsid):
        return self._files

    def has_stale_sections(self, dtxsid):
        return self._stale

    def artifact_exists(self, dtxsid, name):
        return name in self._present

    def read_json(self, dtxsid, name):
        # (session, name) for another session's document; a bare name is DTX's.
        found = self._docs.get((dtxsid, name),
                               self._docs.get(name) if dtxsid == self._session else None)
        if found is None and name == "citations_check.json" and self._citations_checked:
            from rendering.kept_render import content_fingerprint
            return {"passed": True, "content_fingerprint": content_fingerprint(dtxsid)}
        if found is None and name == "coherence_check.json":
            # the sections were checked against each other, and agree
            from rendering.kept_render import content_fingerprint
            return {"findings": [], "content_fingerprint": content_fingerprint(dtxsid)}
        return found

    def read_section_states(self, dtxsid):
        return dict(self._section_states)

    def read_section_dicts(self, dtxsid):
        return dict(self._section_dicts)

    # unused-by-engine store surface (present so it satisfies duck typing)
    def write_json(self, dtxsid, name, data):
        self._docs[name] = data


def _clean_report(coverage=None):
    return {"issues": [], "coverage_matrix": coverage or {}}


def test_empty_when_no_files():
    st = WorkflowEngine("DTX", FakeStore(files=False)).state()
    assert st.phase is Phase.EMPTY
    assert st.legal_actions == frozenset({Action.ADD_FILES})


def test_uploaded_when_files_but_no_validation():
    st = WorkflowEngine("DTX", FakeStore(files=True)).state()
    assert st.phase is Phase.UPLOADED
    assert Action.VALIDATE in st.legal_actions


def test_validated_when_clean_report_no_integration():
    store = FakeStore(files=True, docs={"validation_report.json": _clean_report()})
    st = WorkflowEngine("DTX", store).state()
    assert st.phase is Phase.VALIDATED
    assert Action.INTEGRATE in st.legal_actions


def test_integrated_not_approved_is_the_deconfliction():
    # integrated.json present, animal_report.json ABSENT → INTEGRATED.
    # The JS caller (chemical.js) collapsed both flags to !!animal_report and
    # could never represent this state; deriving from disk does.
    store = FakeStore(
        files=True,
        present={"integrated.json"},
        docs={"validation_report.json": _clean_report()},
    )
    st = WorkflowEngine("DTX", store).state()
    assert st.phase is Phase.INTEGRATED
    assert st.artifacts["hasIntegrated"] is True
    assert st.artifacts["hasAnimalReport"] is False
    assert Action.APPROVE in st.legal_actions


def test_approved_when_both_present():
    store = FakeStore(
        files=True,
        present={"integrated.json", "animal_report.json"},
        docs={"validation_report.json": _clean_report()},
    )
    st = WorkflowEngine("DTX", store).state()
    assert st.phase is Phase.APPROVED


def test_a_stale_section_does_not_move_the_phase():
    # C1 D2: staleness is a section matter (currency, the publish gate). A file
    # change already deletes the validation report (UPLOADED by rule 3).
    store = FakeStore(
        files=True,
        stale=True,
        present={"integrated.json", "animal_report.json"},
        docs={"validation_report.json": _clean_report()},
    )
    st = WorkflowEngine("DTX", store).state()
    assert st.phase is Phase.APPROVED
    assert st.artifacts["hasStale"] is True


def test_validation_errors_phase():
    store = FakeStore(
        files=True,
        docs={"validation_report.json": {"issues": [{"severity": "error"}], "coverage_matrix": {}}},
    )
    st = WorkflowEngine("DTX", store).state()
    assert st.phase is Phase.VALIDATION_ERRORS


def test_completeness_surfaced_from_coverage_matrix():
    store = FakeStore(
        files=True,
        docs={"validation_report.json": _clean_report(
            coverage={"Body Weight|tox_study": {"xlsx": None, "txt_csv": ["f1"], "bm2": "f2"}}
        )},
    )
    st = WorkflowEngine("DTX", store).state()
    assert st.completeness["Body Weight"]["complete"] is True


def test_to_dict_is_json_shaped():
    store = FakeStore(files=True, present={"integrated.json"},
                      docs={"validation_report.json": _clean_report()})
    d = WorkflowEngine("DTX", store).state().to_dict()
    assert d["phase"] == "INTEGRATED"
    assert isinstance(d["legal_actions"], list)
    assert all(isinstance(a, str) for a in d["legal_actions"])
    assert d["artifacts"]["hasIntegrated"] is True
    # validationReport (a potentially large blob) is excluded from the wire form
    assert "validationReport" not in d["artifacts"]


def test_state_is_rederived_not_cached():
    store = FakeStore(files=True, docs={"validation_report.json": _clean_report()})
    eng = WorkflowEngine("DTX", store)
    assert eng.state().phase is Phase.VALIDATED
    # Mutate the world; the engine must reflect it without any explicit refresh.
    store._present.add("integrated.json")
    assert eng.state().phase is Phase.INTEGRATED


# --- section readiness (Phase 1) -------------------------------------------

def test_summary_locked_until_background_or_result_approved():
    # Summary synthesizes approved content → approval-gated.
    store = FakeStore(files=True, section_states={})
    r = WorkflowEngine("DTX", store).derive_section_readiness()
    assert r["summary"]["enabled"] is False


def test_summary_unlocks_on_background_approval():
    store = FakeStore(files=True, section_states={"background": True})
    r = WorkflowEngine("DTX", store).derive_section_readiness()
    assert r["summary"]["enabled"] is True


def test_summary_unlocks_on_result_approval():
    store = FakeStore(files=True, section_states={"bm2_liver": True})
    r = WorkflowEngine("DTX", store).derive_section_readiness()
    assert r["summary"]["enabled"] is True


def test_methods_gated_on_processed_not_approval():
    # ★ M&M unlocks on the `processed` resource (study metadata exists post-Process),
    # NOT on approval (ADR-0018). Unprocessed → blocked even with background approved.
    unprocessed = FakeStore(files=True, section_states={"background": True}, processed=False)
    assert WorkflowEngine("DTX", unprocessed).derive_section_readiness()["methods"]["enabled"] is False
    # Processed → enabled even with nothing approved.
    processed = FakeStore(files=True, section_states={}, processed=True)
    assert WorkflowEngine("DTX", processed).derive_section_readiness()["methods"]["enabled"] is True


def test_section_readiness_is_rederived_not_cached():
    # Summary flips live when background is approved out-of-band.
    store = FakeStore(files=True, section_states={})
    eng = WorkflowEngine("DTX", store)
    assert eng.derive_section_readiness()["summary"]["enabled"] is False
    store._section_states["background"] = True
    assert eng.derive_section_readiness()["summary"]["enabled"] is True


# --- publish readiness (Phase 3a currency BLOCK) ---------------------------

# Each test below is about one condition of the gate, so it starts from a study
# where every other one is settled (tests/unit/publishable.py): processed under
# a method a person chose, its sections approved, its authors stated.
PUB = "DTXSID9000001"


def _publishable(section_dicts=None, docs=None, **kw):
    from tests.unit.publishable import (process_results, publishable_docs,
                                        publishable_sections)
    return FakeStore(files=True, session=PUB, processed=True, results=process_results(),
                     docs={**publishable_docs(), **(docs or {})},
                     section_dicts={**publishable_sections(), **(section_dicts or {})}, **kw)


def test_publish_readiness_ok_when_no_stale_llm():
    store = _publishable(section_dicts={
        "genomics_liver_male": {"approved": True},
        "bm2_liver": {"approved": True},
    })
    r = WorkflowEngine(PUB, store).publish_readiness()
    assert r["can_publish"] is True
    assert r["blocking"] == []


def test_publish_readiness_blocks_on_stale_llm_with_reason():
    store = _publishable(section_dicts={
        "genomics_liver_male": {
            "approved": True, "stale": True,
            "regenerated": {"reason": "data_changed"},
        },
        "bm2_liver": {"approved": True, "stale": True},  # programmatic — must NOT block
    })
    r = WorkflowEngine(PUB, store).publish_readiness()
    assert r["can_publish"] is False
    assert r["blocking"] == [
        {"section_key": "genomics_liver_male", "reason": "data_changed"}
    ]


def test_publish_readiness_clears_after_reaccept():
    store = _publishable(section_dicts={
        "genomics_liver_male": {"approved": True, "stale": True},
    })
    eng = WorkflowEngine(PUB, store)
    assert eng.publish_readiness()["can_publish"] is False
    # Re-accept clears stale (Phase 1 accept_section_step) — live re-derive.
    store._section_dicts["genomics_liver_male"] = {"approved": True, "stale": False}
    assert eng.publish_readiness()["can_publish"] is True


def test_publish_readiness_waits_for_bmd_review_and_its_process():
    # pipeline.bmd_review: a flagged BMD blocks until a reviewer decides it,
    # then until Process applies the decision.
    flag = {"key": "Male|Clinical Chemistry|Cholesterol", "bmd": "0.5", "decision": None}
    store = _publishable(docs={"bmd_flags.json": {"flags": [flag]}})
    eng = WorkflowEngine(PUB, store)
    assert eng.publish_readiness()["blocking"] == [
        {"section_key": "bmd_review:Male|Clinical Chemistry|Cholesterol",
         "reason": "bmd_review_pending"}]
    store._docs["bmd_reviews.json"] = {"decisions": {flag["key"]: {
        "decision": "unreliable", "reason": "fit artifact", "bmd": "0.5"}}}
    assert eng.publish_readiness()["blocking"][0]["reason"] == "bmd_review_not_applied"
    store._docs["bmd_flags.json"] = {"flags": [{**flag, "decision": "unreliable"}]}
    assert eng.publish_readiness() == {"can_publish": True, "blocking": []}


def test_a_report_over_several_studies_waits_for_each_members_bmd_review():
    # NIEHS-12/13: the report session lists a rat and a mouse study
    # (studies.json); a flag in either member blocks the report.
    flag = {"key": "Female|Hormones|Thyroid Stimulating Hormone", "bmd": "1.0", "decision": None}
    from tests.unit.publishable import chosen_method
    store = _publishable(docs={
        "studies.json": {"rat": "DTX_rat", "mouse": "DTX_mouse"},
        ("DTX_mouse", "bmd_flags.json"): {"flags": [flag]},
        # Each study was processed under a method a person chose for it.
        ("DTX_rat", "method_profile.json"): chosen_method(),
        ("DTX_mouse", "method_profile.json"): chosen_method(),
    })
    eng = WorkflowEngine(PUB, store)
    assert eng.publish_readiness() == {"can_publish": False, "blocking": [{
        "section_key": "bmd_review:DTX_mouse:Female|Hormones|Thyroid Stimulating Hormone",
        "reason": "bmd_review_pending", "session": "DTX_mouse"}]}
    store._docs[("DTX_mouse", "bmd_reviews.json")] = {"decisions": {flag["key"]: {
        "decision": "reliable", "reason": "plausible", "bmd": "1.0"}}}
    store._docs[("DTX_mouse", "bmd_flags.json")] = {"flags": [{**flag, "decision": "reliable"}]}
    assert eng.publish_readiness()["can_publish"] is True


def test_publish_readiness_waits_for_a_citation_check_that_holds_and_passed():
    # rendering.citations_validate (ADR-0038): the check is the last act
    # before publishing; whether its record holds is derived, never stored.
    from rendering.kept_render import content_fingerprint

    def blocking(record):
        store = _publishable(citations_checked=False,
                             docs={"citations_check.json": record} if record else {})
        return WorkflowEngine(PUB, store).publish_readiness()

    assert blocking(None) == {"can_publish": False, "blocking": [
        {"section_key": "citations", "reason": "citations_not_checked"}]}
    assert blocking({"passed": True, "content_fingerprint": "another state"})["blocking"] == [
        {"section_key": "citations", "reason": "citations_out_of_date"}]
    now = content_fingerprint(PUB)
    assert blocking({"passed": False, "content_fingerprint": now})["blocking"] == [
        {"section_key": "citations", "reason": "citations_failed"}]
    assert blocking({"passed": True, "content_fingerprint": now}) == {
        "can_publish": True, "blocking": []}


def test_publish_readiness_waits_for_a_persons_verdict_on_every_reference():
    # rendering.reference_verdicts (ADR-0043): what the citation check does
    # not judge is a person's, read from the check that holds.
    from rendering.kept_render import content_fingerprint
    import pytest

    from rendering.reference_verdicts import sentence_id
    from safeguards.publish import require_publishable
    from safeguards.refusals import Refused

    ref = {"number": 1, "slug": "smith2020", "entry": "Smith J. A paper. 2020.",
           "cited": 1, "sentences": ["The liver was affected."]}
    record = {"passed": True, "content_fingerprint": content_fingerprint(PUB),
              "references": [ref]}

    def blocking(verdicts=None, **more):
        docs = {"citations_check.json": {**record, **more}}
        if verdicts is not None:
            docs["reference_verdicts.json"] = verdicts
        store = _publishable(citations_checked=False, docs=docs)
        return WorkflowEngine(PUB, store).publish_readiness()["blocking"], store

    assert blocking()[0] == [{"section_key": "references", "reason": "references_not_validated",
                              "count": 2, "of": 2}]
    given = {"verdict": "validated", "at": "2026-12-08T00:00:00Z"}
    whole = {"references": {"smith2020": {**given, "entry": ref["entry"]}},
             "sentences": {"smith2020": {sentence_id(ref["sentences"][0]): given}}}
    assert blocking(whole)[0] == []
    # the entry reads otherwise now: the verdict on it no longer holds
    stale = {**whole, "references": {"smith2020": {**given, "entry": "Smith J. 2019."}}}
    assert blocking(stale)[0][0]["count"] == 1
    rejected = {**whole, "references": {"smith2020": {
        **given, "verdict": "rejected", "note": "Not this work.", "entry": ref["entry"]}}}
    found, store = blocking(rejected)
    assert found == [{"section_key": "references", "reason": "references_rejected", "count": 1}]
    with pytest.raises(Refused) as refused:
        require_publishable(PUB, store)
    assert refused.value.code == "references_rejected"
    # a check that does not hold says so itself; the references wait behind it
    assert blocking(content_fingerprint="another state")[0] == [
        {"section_key": "citations", "reason": "citations_out_of_date"}]


# --- a study of a report: the report's Background stands for it -------------

class _PerSessionStates(FakeStore):
    """A FakeStore whose section states differ by session."""

    def __init__(self, states_by_session, **kw):
        super().__init__(**kw)
        self._by_session = states_by_session

    def read_section_states(self, dtxsid):
        return dict(self._by_session.get(dtxsid, {}))


def _member_of(monkeypatch, report):
    import document_model.document_definition as dd
    monkeypatch.setattr(dd, "report_of_member", lambda dtxsid: report if dtxsid == "DTX_rat" else None)


def test_a_reports_approved_background_unlocks_its_studys_summary(monkeypatch):
    _member_of(monkeypatch, "DTX")
    store = _PerSessionStates({"DTX": {"background": True}, "DTX_rat": {"bm2_liver": False}}, files=True)
    r = WorkflowEngine("DTX_rat", store).derive_section_readiness()
    assert r["summary"]["enabled"] is True
    # It unlocks only: the study gains no approved Background of its own.
    assert r["background"]["approved"] is False


def test_a_reports_unapproved_background_does_not_unlock_its_studys_summary(monkeypatch):
    _member_of(monkeypatch, "DTX")
    store = _PerSessionStates({"DTX": {"background": False}, "DTX_rat": {}}, files=True)
    r = WorkflowEngine("DTX_rat", store).derive_section_readiness()
    assert r["summary"]["enabled"] is False
    assert r["summary"]["blocked_by"] == ["background", "results"]


def test_a_study_with_its_own_background_does_not_take_its_reports(monkeypatch):
    _member_of(monkeypatch, "DTX")
    store = _PerSessionStates({"DTX": {"background": True}, "DTX_rat": {"background": False}}, files=True)
    assert WorkflowEngine("DTX_rat", store).derive_section_readiness()["summary"]["enabled"] is False


def test_a_study_no_report_composes_is_unchanged(monkeypatch):
    _member_of(monkeypatch, "DTX")
    store = _PerSessionStates({"DTX": {"background": True}, "OTHER": {}}, files=True)
    assert WorkflowEngine("OTHER", store).derive_section_readiness()["summary"]["enabled"] is False


def test_a_broken_definition_pin_does_not_stop_the_state_from_being_derived(monkeypatch):
    # The knowledge base is named by the report definition; when that cannot
    # be read, none is named, and the state is still derived.
    import knowledge_base.registry as registry
    from document_model.definition_pin import DefinitionPinError

    def broken(dtxsid, needs=None):
        raise DefinitionPinError("DTX: document_definition.yaml no longer matches its pin")

    monkeypatch.setattr(registry, "kb_or_none", broken)
    eng = WorkflowEngine("DTX", FakeStore(files=True))
    assert eng.state().phase == Phase.UPLOADED
    assert eng.derive_section_readiness()["summary"]["enabled"] is False
