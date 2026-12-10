"""A service that could not be reached is told apart from a chemical it does
not know (narrative.chem_resolver.recording_failures)."""

import requests

from narrative import chem_resolver


class _Answer:
    def __init__(self, status, body=None):
        self.status_code = status
        self._body = body

    def json(self):
        if self._body is None:
            raise ValueError("not JSON")
        return self._body


def _answers(monkeypatch, answer):
    def get(*args, **kwargs):
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(chem_resolver.requests, "get", get)
    monkeypatch.setattr(chem_resolver.time, "sleep", lambda s: None)


def test_not_found_is_not_a_failure(monkeypatch):
    _answers(monkeypatch, _Answer(404))
    with chem_resolver.recording_failures() as failures:
        assert chem_resolver._pubchem_get("/compound/name/x/cids/JSON") is None
    assert failures == []


def test_an_unreachable_service_a_server_error_and_a_bad_body_are_each_recorded(monkeypatch):
    with chem_resolver.recording_failures() as failures:
        _answers(monkeypatch, requests.ConnectionError("down"))
        assert chem_resolver._pubchem_get("/x") is None
        _answers(monkeypatch, _Answer(503))
        assert chem_resolver._pubchem_get("/x") is None
        _answers(monkeypatch, _Answer(200))
        assert chem_resolver._pubchem_get("/x") is None
    assert failures == ["PubChem request failed: ConnectionError", "PubChem answered HTTP 503",
                        "PubChem answered with a body that is not JSON"]


def test_nothing_is_recorded_when_nobody_asked(monkeypatch):
    _answers(monkeypatch, _Answer(503))
    assert chem_resolver._pubchem_get("/x") is None       # as before: falls through
    with chem_resolver.recording_failures() as failures:
        pass
    assert failures == []


def test_forgetting_a_session_drops_what_the_process_holds_of_it(tmp_path):
    from pipeline import pool_globals as pg

    files = tmp_path / "DTXSID9000001" / "files"
    files.mkdir(parents=True)
    kept = tmp_path / "other.bm2"
    kept.write_text("x")
    gone = files / "a.bm2"
    gone.write_text("x")
    pg._bm2_uploads.update({"mine": {"temp_path": str(gone)}, "theirs": {"temp_path": str(kept)}})
    pg._pool_fingerprints["DTXSID9000001"] = {"f": {}}
    try:
        pg.forget_session("DTXSID9000001", files)
        assert "mine" not in pg._bm2_uploads and "theirs" in pg._bm2_uploads
        assert "DTXSID9000001" not in pg._pool_fingerprints
    finally:
        pg._bm2_uploads.pop("theirs", None)
        pg._bm2_uploads.pop("mine", None)
        pg._pool_fingerprints.pop("DTXSID9000001", None)
