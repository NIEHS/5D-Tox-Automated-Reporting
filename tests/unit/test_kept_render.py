"""rendering.kept_render: a rendered report is kept until what it is rendered
from changes — a file of its session or of a study it is composed of, its
report definition, the code."""

import json
import threading

import pytest

from rendering import kept_render as kr

REPORT = "DTXSID0000555"


@pytest.fixture
def report(sessions_dir):
    (sessions_dir / REPORT).mkdir()
    (sessions_dir / REPORT / "studies.json").write_text(json.dumps({"rat": f"{REPORT}_rat"}))
    (sessions_dir / f"{REPORT}_rat").mkdir()
    (sessions_dir / f"{REPORT}_rat" / "bm2_body-weight.json").write_text("{}")
    return sessions_dir


def _builder(text="page"):
    calls = []

    def build():
        calls.append(1)
        return f"{text} {len(calls)}"
    return build, calls


def test_the_copy_is_served_until_something_it_was_rendered_from_changes(report):
    build, calls = _builder()
    assert kr.kept(REPORT, "bookshelf.html", build) == ("page 1", False)
    assert kr.kept(REPORT, "bookshelf.html", build) == ("page 1", True)
    assert len(calls) == 1
    # A study of the report changes: the next request renders again.
    (report / f"{REPORT}_rat" / "bm2_body-weight.json").write_text('{"approved": true}')
    assert kr.kept(REPORT, "bookshelf.html", build) == ("page 2", False)
    # A new file in the report's own session.
    (report / REPORT / "background.json").write_text("{}")
    assert kr.kept(REPORT, "bookshelf.html", build) == ("page 3", False)
    assert kr.kept(REPORT, "bookshelf.html", build) == ("page 3", True)


def test_what_no_render_reads_does_not_count(report):
    build, calls = _builder()
    kr.kept(REPORT, "bookshelf.html", build)
    for folder in ("history", "narrative_runs", "preview"):
        (report / REPORT / folder).mkdir()
        (report / REPORT / folder / "x.json").write_text("{}")
    assert kr.kept(REPORT, "bookshelf.html", build)[1] is True and len(calls) == 1


def test_the_code_and_the_variant_count(report, monkeypatch):
    build, calls = _builder()
    kr.kept(REPORT, "bookshelf.html", build, variant="a")
    assert kr.kept(REPORT, "bookshelf.html", build, variant="b")[1] is False
    monkeypatch.setattr(kr, "_code_stamp", "other code")
    assert kr.kept(REPORT, "bookshelf.html", build, variant="b")[1] is False
    assert len(calls) == 3


def test_bytes_are_kept_as_bytes_and_a_failure_is_not_kept(report):
    assert kr.kept(REPORT, "report.docx", lambda: b"PK\x03\x04") == (b"PK\x03\x04", False)
    assert kr.kept(REPORT, "report.docx", lambda: b"other") == (b"PK\x03\x04", True)
    assert kr.kept(REPORT, "report.pdf", lambda: None) == (None, False)
    assert kr.kept(REPORT, "report.pdf", lambda: b"%PDF") == (b"%PDF", False)

    def refused():
        raise RuntimeError("run Process again")
    with pytest.raises(RuntimeError):
        kr.kept(REPORT, "other.html", refused)
    assert kr.kept(REPORT, "other.html", lambda: "now") == ("now", False)


def test_a_change_during_the_render_is_not_hidden(report):
    """The copy is kept under the fingerprint taken before the render."""
    def build():
        (report / REPORT / "summary.json").write_text("{}")  # changed while rendering
        return "rendered before the change was read"
    kr.kept(REPORT, "bookshelf.html", build)
    assert kr.kept(REPORT, "bookshelf.html", lambda: "again") == ("again", False)


def test_two_requests_render_once(report):
    started, release, calls = threading.Event(), threading.Event(), []

    def build():
        calls.append(1)
        started.set()
        release.wait(5)
        return "page"
    out = []
    first = threading.Thread(target=lambda: out.append(kr.kept(REPORT, "bookshelf.html", build)))
    first.start()
    started.wait(5)
    second = threading.Thread(target=lambda: out.append(kr.kept(REPORT, "bookshelf.html", build)))
    second.start()
    release.set()
    first.join(5)
    second.join(5)
    assert len(calls) == 1 and sorted(o[1] for o in out) == [False, True]


# ---------------------------------------------------------------------------
# kept_inputs: what every form of a report renders from, loaded once
# ---------------------------------------------------------------------------

def _settle(report):
    """The report's files as files written a while ago (a file written within
    the last two seconds is not held from: kr._settled)."""
    import os
    for path in report.rglob("*"):
        if path.is_file():
            os.utime(path, ns=(10**18, 10**18))


@pytest.fixture
def settled(report):
    kr.forget_inputs()
    _settle(report)
    yield report
    kr.forget_inputs()


def _loader():
    calls = []

    def load():
        calls.append(1)
        return {"n": len(calls), "rows": [1, 2]}, ["tree"]
    return load, calls


def test_the_inputs_are_loaded_once_for_every_form_of_an_unchanged_report(settled):
    load, calls = _loader()
    first = kr.kept_inputs(REPORT, "default", load)
    second = kr.kept_inputs(REPORT, "default", load)
    assert first == second == ({"n": 1, "rows": [1, 2]}, ["tree"]) and len(calls) == 1
    # Another view of the report is another load.
    kr.kept_inputs(REPORT, "male-only", load)
    assert len(calls) == 2


def test_a_change_to_a_session_file_loads_again(settled):
    load, calls = _loader()
    kr.kept_inputs(REPORT, "default", load)
    # A study of the report changes: nothing loaded before it is handed out.
    (settled / f"{REPORT}_rat" / "bm2_body-weight.json").write_text('{"approved": true}')
    assert kr.kept_inputs(REPORT, "default", load)[0]["n"] == 2
    # Once the changed file is no longer just written, its load is held too.
    _settle(settled)
    assert kr.kept_inputs(REPORT, "default", load)[0]["n"] == 3
    assert kr.kept_inputs(REPORT, "default", load)[0]["n"] == 3


def test_a_change_of_the_code_loads_again(settled, monkeypatch):
    load, calls = _loader()
    kr.kept_inputs(REPORT, "default", load)
    monkeypatch.setattr(kr, "_code_stamp", "other code")
    kr.kept_inputs(REPORT, "default", load)
    assert len(calls) == 2


def test_no_render_can_alter_what_another_renders_from(settled):
    load, _ = _loader()
    data, tree = kr.kept_inputs(REPORT, "default", load)
    data["rows"].append("altered by a render")
    tree.clear()
    again, tree_again = kr.kept_inputs(REPORT, "default", load)
    assert again["rows"] == [1, 2] and tree_again == ["tree"]
    again["rows"].clear()
    assert kr.kept_inputs(REPORT, "default", load)[0]["rows"] == [1, 2]


def test_two_requests_for_one_report_load_once(settled):
    started, release, calls = threading.Event(), threading.Event(), []

    def load():
        calls.append(1)
        started.set()
        release.wait(5)
        return {"data": 1}, None
    out = []
    first = threading.Thread(target=lambda: out.append(kr.kept_inputs(REPORT, "default", load)))
    first.start()
    started.wait(5)
    second = threading.Thread(target=lambda: out.append(kr.kept_inputs(REPORT, "default", load)))
    second.start()
    release.set()
    first.join(5)
    second.join(5)
    assert len(calls) == 1 and out == [({"data": 1}, None)] * 2
    assert out[0][0] is not out[1][0]                     # each its own copy


def test_a_change_during_the_load_is_not_hidden(settled):
    """The inputs are held under the fingerprint taken before the load."""
    def load():
        (settled / REPORT / "summary.json").write_text("{}")   # changed while loading
        _settle(settled)
        return {"loaded": "before the change was read"}, None
    kr.kept_inputs(REPORT, "default", load)
    assert kr.kept_inputs(REPORT, "default", lambda: ({"loaded": "again"}, None)) == (
        {"loaded": "again"}, None)


def test_a_failed_load_and_a_file_just_written_hold_nothing(settled):
    def refused():
        raise RuntimeError("run Process again")
    with pytest.raises(RuntimeError):
        kr.kept_inputs(REPORT, "default", refused)
    load, calls = _loader()
    # A file written just now can be written again within the clock's grain.
    (settled / REPORT / "background.json").write_text("{}")
    kr.kept_inputs(REPORT, "default", load)
    kr.kept_inputs(REPORT, "default", load)
    assert len(calls) == 2


def test_only_the_last_few_reports_are_held(settled, monkeypatch):
    monkeypatch.setattr(kr, "_INPUTS_HELD", 2)
    load, calls = _loader()
    for view in ("a", "b", "c"):
        kr.kept_inputs(REPORT, view, load)
    kr.kept_inputs(REPORT, "c", load)
    kr.kept_inputs(REPORT, "b", load)
    assert len(calls) == 3
    kr.kept_inputs(REPORT, "a", load)                     # the oldest was let go
    assert len(calls) == 4
