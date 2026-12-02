"""A guard only checks (safeguards.acts, .inputs, .publish).

It reads what is on record and passes or refuses; it never creates, converts
or rewrites anything.  The guard of Process used to fingerprint the study's
files again to learn their dose unit (pipeline.study_parameters.
recorded_dose_units → ensure_fingerprints): in a process that did not hold the
fingerprints it rewrote ``_fingerprints.json``, converted the long-format files
again and rewrote their sidecars, whatever store it was handed.  And a guard
asked about a study that does not exist left an empty session folder behind.
"""

import hashlib
import json

import pytest

from workflow.phases import Action, Phase
from workflow.store import DiskPoolStore

ID = "DTXSID50469320"

DESIGN = {"species": "rat", "strain": "Sprague-Dawley", "articleRoute": "oral",
          "administrationMeans": "gavage", "articleVehicle": "corn oil", "studyDuration": "5d"}


class RefusingStore(DiskPoolStore):
    """A store that reads and refuses every write, noting the attempt: what a
    front end hands a guard when the read must leave no trace."""

    def __init__(self):
        self.attempted = []

    def session_dir(self, dtxsid):
        from pipeline.session_store import session_path
        return session_path(dtxsid)

    def _refuse(name):
        def refuse(self, *args, **kwargs):
            self.attempted.append(name)
            raise AssertionError(f"a guard called the store's {name}")
        return refuse

    ensure_fingerprints = _refuse("ensure_fingerprints")
    set_fingerprints = _refuse("set_fingerprints")
    set_integrated = _refuse("set_integrated")
    write_json = _refuse("write_json")
    save_section = _refuse("save_section")
    archive_section = _refuse("archive_section")
    delete_section = _refuse("delete_section")
    record_version_event = _refuse("record_version_event")
    del _refuse


def snapshot(root):
    """Every folder and file under ``root``: (size, mtime_ns, sha256) of a file."""
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_dir():
            out[str(p.relative_to(root))] = "folder"
        else:
            st = p.stat()
            out[str(p.relative_to(root))] = (
                st.st_size, st.st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
    return out


@pytest.fixture
def study(reference_session):
    """A study ready for Process, through the real ingest (long-format files
    converted, sidecars and ``_fingerprints.json`` written by the file check),
    in a process that no longer holds its fingerprints: a server restarted."""
    from tests.conftest import _clear_server_state

    session = reference_session("NIEHS-10", ID)
    integrated = {
        "name": ID, "_meta": {"dtxsid": ID, "integrated_at": "2026-11-16", "source_files": {}},
        "doseResponseExperiments": [{"name": "e0", "experimentDescription": dict(DESIGN),
                                     "treatments": [], "probeResponses": []}]}
    (session / "validation_report.json").write_text(json.dumps({"issues": []}))
    (session / "integrated.json").write_text(json.dumps(integrated))
    (session / "animal_report.json").write_text("{}")
    (session / "study_design.json").write_text(json.dumps(
        {"fields": {"dosingDays": 5, "dosingSchedule": "once daily"}}))
    (session / "method_profile.json").write_text(json.dumps(
        {"profile": "ntp-5day-2023", "pinned_by": "user", "mode": "fixed"}))
    _clear_server_state()
    return session


@pytest.fixture
def scans(monkeypatch):
    """Every fingerprinting of a file and every write of the fingerprint
    record, noted (and still carried out)."""
    import pipeline.pool_fingerprints as pf

    seen = []
    for name in ("fingerprint_and_store", "_save_fingerprints_to_disk"):
        real = getattr(pf, name)

        def noting(*args, _real=real, _name=name, **kwargs):
            seen.append(_name)
            return _real(*args, **kwargs)
        monkeypatch.setattr(pf, name, noting)
    return seen


@pytest.mark.parametrize("make_store", [DiskPoolStore, RefusingStore, lambda: None],
                         ids=["disk store", "refusing store", "no store"])
def test_the_guard_of_process_leaves_the_study_as_it_found_it(study, scans, make_store):
    from safeguards import acts

    # The file check recorded the dose unit: that record is what is read.
    record = json.loads((study / "_fingerprints.json").read_text())
    assert {fp.get("dose_unit") for fp in record.values()} - {None}

    store = make_store()
    before = snapshot(study.parent)
    state = acts.require(ID, Action.PROCESS, store, method=True)
    assert state.phase is Phase.APPROVED
    assert snapshot(study.parent) == before
    assert scans == []
    assert getattr(store, "attempted", []) == []


def test_the_parameters_are_read_from_the_file_check_s_record(study, scans):
    from pipeline import study_parameters
    from pipeline.pool_globals import get_pool_fingerprints

    record = json.loads((study / "_fingerprints.json").read_text())
    units = sorted({fp["dose_unit"] for fp in record.values() if fp.get("dose_unit")})
    assert sorted(set(study_parameters.recorded_dose_units(ID))) == units
    params = study_parameters.load(ID)
    assert params.complete and params.sources["dose_unit"] == "recorded"
    # Nothing was fingerprinted to learn it, and the process's pool is as it was.
    assert scans == [] and ID not in get_pool_fingerprints()


def test_files_never_checked_record_no_unit_and_are_not_checked_by_the_guard(study, scans):
    """The phase refuses Process on such a study before its parameters are
    asked; asked directly, the answer is that no unit is recorded."""
    from pipeline import study_parameters
    from safeguards.inputs import require_study_parameters
    from safeguards.refusals import Refused

    (study / "_fingerprints.json").unlink()
    before = snapshot(study.parent)
    assert study_parameters.recorded_dose_units(ID) == []
    with pytest.raises(Refused) as refused:
        require_study_parameters(ID, DiskPoolStore())
    assert refused.value.details["parameters"] == ["dose_unit"]
    assert snapshot(study.parent) == before and scans == []


def test_a_record_that_cannot_be_read_is_not_read_as_nothing_recorded(study):
    from common.session_files import UnreadableSessionFile
    from pipeline import study_parameters

    (study / "_fingerprints.json").write_text("{ not json")
    with pytest.raises(UnreadableSessionFile):
        study_parameters.recorded_dose_units(ID)


@pytest.mark.parametrize("make_store", [DiskPoolStore, lambda: None],
                         ids=["disk store", "no store"])
def test_a_guard_asked_about_a_study_that_does_not_exist_creates_no_folder(
        sessions_dir, make_store):
    from safeguards import acts, publish
    from safeguards.refusals import PhaseRefusal, Refused

    sessions_dir.mkdir(parents=True, exist_ok=True)
    with pytest.raises(PhaseRefusal):
        acts.require("DTXSID9000009", Action.PROCESS, make_store(), method=True)
    with pytest.raises(Refused):
        publish.require_publishable("DTXSID9000009", make_store())
    assert list(sessions_dir.iterdir()) == []


def test_every_guard_of_an_act_leaves_the_study_as_it_found_it(study, scans):
    from safeguards import acts, inputs, publish
    from workflow.errors import StepError as Refused

    before = snapshot(study.parent)
    for act in Action:
        for store in (DiskPoolStore(), None):
            try:
                acts.require(ID, act, store, method=act is Action.PROCESS)
            except Refused:
                pass
    for guard in (lambda: publish.require_publishable(ID),
                  lambda: acts.require_deletable(ID),
                  lambda: inputs.require_valid_design(ID, {"dosingDays": 5}),
                  lambda: inputs.require_valid_experiment_metadata(ID, {})):
        try:
            guard()
        except Refused:
            pass
    assert snapshot(study.parent) == before and scans == []
