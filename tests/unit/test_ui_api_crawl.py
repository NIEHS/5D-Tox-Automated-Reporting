"""The new interface's Crawl queries pages (ui_api.crawl): every state is
derived from the query files, the manifests and the crawls running here; a
save never silently replaces another person's; a crawl runs only the saved
text, under a name that is free; the agent proposes and saves nothing."""

from __future__ import annotations

import json
import textwrap

import duckdb
import pytest

from knowledge_base import crawl_queries, registry
from safeguards.refusals import Refused
from ui_api import crawl
from ui_api.refusals import explain

QUERY = textwrap.dedent("""\
    format: 1
    description: A query about rivers.
    relevance:
      keywords: [river, sediment]
    crawls:
      - name: rivers
        seeds: ['DOI:10.1/river', 'DOI:10.1/delta']
        searches: [{query: river sediment transport, limit: 5}]
    extract:
      system: You read papers about rivers.
      fields:
        - {name: claims, type: list, describe: the paper's findings}
        - {name: rivers, type: list, describe: rivers named}
    """)
EDITED = QUERY.replace("A query about rivers.", "A query about rivers and deltas.")
TIED = QUERY.replace("river sediment transport", "BPAF NFE2L2 liver")

GENOMICS_TABLES = {"papers": 1, "paper_claims": 1, "genes": 1, "paper_genes": 1,
                   "paper_organs": 1, "go_terms": 1, "gene_go_terms": 1, "pathways": 1}


@pytest.fixture()
def stores(tmp_path, monkeypatch, sessions_dir):
    queries, kbs = tmp_path / "crawl_queries", tmp_path / "knowledge_bases"
    queries.mkdir()
    kbs.mkdir()
    monkeypatch.setattr(crawl_queries, "QUERIES_DIR", queries)
    monkeypatch.setattr(registry, "KB_ROOT", kbs)
    monkeypatch.setattr(crawl, "_running", set())
    monkeypatch.setattr(crawl, "_started", {})
    (queries / "rivers.yaml").write_text(QUERY)
    return queries, kbs


def _kb(name, *, tables=None, complete=True, stages=(), text=QUERY, query="rivers"):
    d = registry.kb_dir(name)
    d.mkdir(parents=True)
    if tables is not None:
        con = duckdb.connect(str(d / registry.DB_FILE))
        for table, rows in tables.items():
            con.execute(f'CREATE TABLE "{table}" (x INTEGER)')
            for i in range(rows):
                con.execute(f'INSERT INTO "{table}" VALUES ({i})')
        con.close()
    registry.write_manifest(name, {
        "query": {"name": query, "hash": crawl_queries.text_hash(text), "text": text},
        "complete": complete, "stages": list(stages), "started": "2026-12-01T10:00:00Z"})


def _code(exc) -> str:
    return explain(exc.value)["error"]["code"]


def _by_name(items):
    return {i["name"]: i for i in items}


# ---------------------------------------------------------------------------
# The reads
# ---------------------------------------------------------------------------

def test_the_page_lists_each_query_and_where_each_knowledge_base_stands(stores):
    queries, _ = stores
    (queries / "broken.yaml").write_text("format: 1\ncrawls: []\n")
    _kb("finished", tables=GENOMICS_TABLES)
    _kb("thin", tables={"papers": 1})
    _kb("stopped", complete=False, stages=[
        {"stage": "crawl", "status": "could_not_run", "detail": "Semantic Scholar unreachable"},
        {"stage": "build", "status": "not_run", "detail": "after crawl"}])
    _kb("cut-off", complete=False, stages=[{"stage": "crawl", "status": "ran", "papers": 12}])
    registry.set_default("finished")

    view = crawl.page_view()
    qs = _by_name(view["queries"])
    assert qs["rivers"]["usable"] and qs["rivers"]["description"] == "A query about rivers."
    assert set(qs["rivers"]["knowledge_bases"]) == {"finished", "thin", "stopped", "cut-off"}
    assert not qs["broken"]["usable"] and qs["broken"]["problem"]

    kbs = _by_name(view["knowledge_bases"])
    assert kbs["finished"]["state"] == "finished" and kbs["finished"]["default"]
    assert kbs["finished"]["acts"]["make_default"] == {"allowed": False,
                                                        "say": "It is the default already."}
    assert kbs["thin"]["state"] == "finished" and "genes" in kbs["thin"]["lacking"]
    assert not kbs["thin"]["acts"]["make_default"]["allowed"]
    assert "holds no" in kbs["thin"]["say"]
    assert kbs["stopped"]["state"] == "stopped"
    assert "Find the papers" in kbs["stopped"]["say"]
    assert "Semantic Scholar unreachable" in kbs["stopped"]["say"]
    assert kbs["stopped"]["acts"]["resume"]["allowed"]
    assert kbs["cut-off"]["state"] == "interrupted" and "restarted" in kbs["cut-off"]["say"]
    assert kbs["cut-off"]["stages"][0]["counts"] == ["12 papers"]
    assert view["default"] == "finished" and "finished" in view["default_say"]
    assert view["running"] is False


def test_with_no_default_the_page_says_what_follows(stores):
    assert crawl.page_view()["default"] is None
    assert "No knowledge base is the default" in crawl.page_view()["default_say"]


def test_a_query_page_says_what_a_run_does_without_reading_its_content(stores):
    view = crawl.query_view("rivers")
    assert view["text"] == QUERY and view["hash"] == crawl_queries.text_hash(QUERY)
    assert view["check"]["valid"] and view["acts"]["run"]["allowed"]
    stages = {s["stage"]: s for s in view["check"]["plan"]}
    assert "1 crawl, from 2 seed papers and 1 search" in stages["crawl"]["say"]
    assert stages["extract"]["runs"] and "2 fields" in stages["extract"]["say"]
    assert not stages["consensus"]["runs"] and not stages["annotate"]["runs"]
    assert stages["build"]["runs"]
    assert "sediment" not in json.dumps(view["check"])        # counted, never quoted


def test_an_unknown_query_and_a_name_that_is_not_one_are_refused_in_plain_words(stores):
    with pytest.raises(Refused) as e:
        crawl.query_view("nothing")
    assert _code(e) == "crawl_query_not_found"
    with pytest.raises(Refused) as e:
        crawl.query_view("../etc")
    assert _code(e) == "crawl_name_invalid"


def test_a_resume_is_offered_only_from_the_text_the_crawl_was_started_from(stores):
    queries, _ = stores
    _kb("half", complete=False, stages=[{"stage": "crawl", "status": "ran"},
                                        {"stage": "extract", "status": "failed", "detail": "x"}])
    assert _by_name(crawl.query_view("rivers")["knowledge_bases"])["half"]["acts"]["resume"]["allowed"]
    (queries / "rivers.yaml").write_text(EDITED)
    resume = _by_name(crawl.query_view("rivers")["knowledge_bases"])["half"]["acts"]["resume"]
    assert not resume["allowed"] and "earlier text" in resume["say"]


# ---------------------------------------------------------------------------
# Checking and saving
# ---------------------------------------------------------------------------

def test_a_text_that_is_not_a_query_is_said_so_and_has_no_plan(stores):
    out = crawl.check_text("rivers", "format: 1\ncrawls: [\n")
    assert out["valid"] is False and out["plan"] == []
    assert out["problem"].startswith("The crawl query can't be used")


def test_the_check_finds_a_test_article_beside_genes_before_the_save_does(stores, monkeypatch):
    import safeguards.knowledge as k
    monkeypatch.setattr(k, "_gene_symbols", lambda: {"NFE2L2"})
    d = stores[0].parent / "sessions" / "DTXSID7037717"
    d.mkdir(parents=True)
    (d / "identity.json").write_text(json.dumps({"name": "Bisphenol AF", "abbreviation": "BPAF"}))
    out = crawl.check_text("rivers", TIED)
    assert out["valid"] is False and "names a test article (bpaf)" in out["problem"]
    with pytest.raises(Refused) as e:
        crawl.save_text("rivers", TIED, read_hash=crawl_queries.text_hash(QUERY))
    assert _code(e) == "crawl_query_ties_article_to_genes"
    assert crawl_queries.read("rivers") == QUERY


def test_a_save_archives_the_text_it_replaces(stores):
    out = crawl.save_text("rivers", EDITED, read_hash=crawl_queries.text_hash(QUERY))
    assert out["changed"] and "Earlier texts" in out["say"]
    assert crawl_queries.read("rivers") == EDITED
    archived = out["view"]["archived"]
    from datetime import datetime
    assert len(archived) == 1 and datetime.fromisoformat(archived[0]["replaced_at"])
    old = crawl.archived_text("rivers", archived[0]["entry"])
    assert old["text"] == QUERY and "+description: A query about rivers and deltas." in old["diff"]
    with pytest.raises(Refused) as e:
        crawl.archived_text("rivers", "2020.yaml")
    assert _code(e) == "crawl_archived_not_found"


def test_saving_the_same_text_changes_nothing(stores):
    out = crawl.save_text("rivers", QUERY, read_hash=crawl_queries.text_hash(QUERY))
    assert out["changed"] is False and out["view"]["archived"] == []


def test_a_save_over_a_text_saved_meanwhile_is_refused_and_nothing_is_lost(stores):
    read = crawl_queries.text_hash(QUERY)
    crawl.save_text("rivers", EDITED, read_hash=read)                 # another window
    with pytest.raises(Refused) as e:
        crawl.save_text("rivers", QUERY + "# mine\n", read_hash=read)
    assert _code(e) == "crawl_query_changed"
    assert crawl_queries.read("rivers") == EDITED


def test_a_new_query_takes_a_free_name_only(stores):
    with pytest.raises(Refused) as e:
        crawl.save_text("rivers", EDITED, new=True)
    assert _code(e) == "crawl_query_exists" and crawl_queries.read("rivers") == QUERY
    with pytest.raises(Refused) as e:
        crawl.save_text("no spaces", QUERY, new=True)
    assert _code(e) == "crawl_name_invalid"
    out = crawl.save_text("deltas", EDITED, new=True)
    assert out["changed"] and out["view"]["name"] == "deltas"
    assert {q["name"] for q in crawl.page_view()["queries"]} == {"rivers", "deltas"}


# ---------------------------------------------------------------------------
# The agent
# ---------------------------------------------------------------------------

def test_a_proposal_is_checked_and_saves_nothing(stores, monkeypatch):
    from knowledge_base import query_agent
    seen = {}

    def propose(text, request, *, earlier=None, endpoint=None):
        seen.update(text=text, request=request, earlier=earlier)
        return {"text": EDITED, "explanation": "Widened to deltas.", "changed": True,
                "diff": crawl_queries.diff(text, EDITED), "valid": True, "problem": None}
    monkeypatch.setattr(query_agent, "propose", propose)
    out = crawl.propose_edit("rivers", QUERY, " include deltas ",
                             [{"request": "a", "explanation": "b"}])
    assert seen["text"] == QUERY and seen["earlier"] == [{"request": "a", "explanation": "b"}]
    assert out["request"] == "include deltas" and out["changed"] and out["check"]["valid"]
    assert out["check"]["plan"] and crawl_queries.read("rivers") == QUERY


def test_an_answer_that_is_not_a_query_leaves_no_proposal_to_take(stores, monkeypatch):
    from knowledge_base import query_agent
    monkeypatch.setattr(query_agent, "propose", lambda text, request, **_: {
        "text": text, "explanation": "", "changed": False, "diff": "", "valid": False,
        "problem": "the reply held no <query> block"})
    out = crawl.propose_edit("rivers", QUERY, "anything")
    assert out["check"]["valid"] is False and "no proposal to take" in out["check"]["problem"]


def test_an_empty_request_and_a_model_that_does_not_answer_are_refused(stores, monkeypatch):
    from knowledge_base import query_agent
    with pytest.raises(Refused) as e:
        crawl.propose_edit("rivers", QUERY, "   ")
    assert _code(e) == "crawl_request_empty"

    def down(*a, **k):
        raise ConnectionError("gateway")
    monkeypatch.setattr(query_agent, "propose", down)
    with pytest.raises(Refused) as e:
        crawl.propose_edit("rivers", QUERY, "add deltas")
    assert _code(e) == "crawl_agent_unavailable"
    assert "can still be edited by hand" in explain(e.value)["error"]["say"]


# ---------------------------------------------------------------------------
# Starting a crawl
# ---------------------------------------------------------------------------

def test_a_crawl_starts_from_the_saved_text_and_shows_as_running_at_once(stores):
    spawned = []
    out = crawl.start_crawl("rivers", "rivers-1", read_hash=crawl_queries.text_hash(QUERY),
                            spawn=lambda: spawned.append(1))
    assert spawned == [1] and out["started"] and "rivers-1" in out["say"]
    kb = _by_name(out["view"]["knowledge_bases"])["rivers-1"]       # no manifest yet
    assert kb["state"] == "running" and "finding the papers" in kb["say"]
    assert out["view"]["running"] and "rivers-1" in out["view"]["names_taken"]
    assert crawl.page_view()["running"]
    with pytest.raises(Refused) as e:
        crawl.start_crawl("rivers", "rivers-1", spawn=lambda: spawned.append(2))
    assert _code(e) == "crawl_running" and spawned == [1]


def test_a_crawl_is_refused_before_it_starts(stores):
    spawned = []
    spawn = lambda: spawned.append(1)                                # noqa: E731
    _kb("done", tables=GENOMICS_TABLES)
    cases = [
        (dict(query="rivers", name="rivers-1", read_hash="not-the-saved-text"), "crawl_text_not_saved"),
        (dict(query="rivers", name="a name"), "crawl_name_invalid"),
        (dict(query="nothing", name="rivers-1"), "crawl_query_not_found"),
        (dict(query="rivers", name="done"), "knowledge_base_name_taken"),
    ]
    for kwargs, code in cases:
        with pytest.raises(Refused) as e:
            crawl.start_crawl(kwargs.pop("query"), kwargs.pop("name"), spawn=spawn, **kwargs)
        assert _code(e) == code, kwargs
    assert spawned == [] and crawl._running == set()


def test_the_thread_frees_the_name_when_the_crawl_ends(stores, monkeypatch):
    from knowledge_base import run_crawl
    monkeypatch.setattr(run_crawl, "run", lambda q, n, r: {"complete": False})
    crawl._running.add("rivers-1")
    crawl._started["rivers-1"] = {"query": "rivers", "started": "t"}
    crawl._crawl_thread("rivers", "rivers-1", False)
    assert crawl._running == set() and crawl._started == {}


# ---------------------------------------------------------------------------
# The default
# ---------------------------------------------------------------------------

def test_making_a_knowledge_base_the_default_says_which_studies_read_it(stores):
    sessions = stores[0].parent / "sessions"
    for sid in ("DTXSID0000901", "DTXSID0000902"):
        (sessions / sid).mkdir(parents=True)
        (sessions / sid / "meta.json").write_text("{}")
    _kb("first", tables=GENOMICS_TABLES)
    _kb("second", tables=GENOMICS_TABLES)
    registry.set_default("first")

    preview = crawl.default_preview("second")
    assert preview["default_now"] == "first"
    assert preview["studies"] == ["DTXSID0000901", "DTXSID0000902"]
    assert preview["say"].startswith("2 studies on this machine name no knowledge base")
    out = crawl.make_default("second")
    assert out["changed"] and out["say"] == "second is now the default (it was first)."
    assert registry.default_name() == "second" and out["view"]["default"] == "second"
    assert crawl.make_default("second")["changed"] is False


def test_a_knowledge_base_that_cannot_ground_a_report_is_not_made_the_default(stores):
    _kb("thin", tables={"papers": 1})
    _kb("half", complete=False)
    for name, code in (("thin", "knowledge_base_cannot_serve"), ("half", "knowledge_base_unfinished"),
                       ("nothing", "knowledge_base_unknown")):
        with pytest.raises(Refused) as e:
            crawl.make_default(name)
        assert _code(e) == code
        with pytest.raises(Refused):
            crawl.default_preview(name)
    assert registry.default_name() is None


# ---------------------------------------------------------------------------
# Over HTTP
# ---------------------------------------------------------------------------

def test_the_routes_answer_the_views_and_the_error_envelope(stores, client, monkeypatch):
    from web_routes import knowledge_graph_routes as older
    monkeypatch.setattr(older, "_running", set())
    crawl.share_running(older._running, older._running_lock)

    assert [q["name"] for q in client.get("/api/v2/crawl-queries").json()["queries"]] == ["rivers"]
    view = client.get("/api/v2/crawl-queries/rivers").json()
    assert view["text"] == QUERY

    r = client.get("/api/v2/crawl-queries/nothing")
    assert r.status_code == 404 and r.json()["error"]["code"] == "crawl_query_not_found"

    r = client.post("/api/v2/crawl-queries/rivers/check", json={"text": "format: 2\n"})
    assert r.status_code == 200 and r.json()["valid"] is False

    r = client.put("/api/v2/crawl-queries/rivers", json={"text": EDITED, "read_hash": "stale"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "crawl_query_changed"
    r = client.put("/api/v2/crawl-queries/rivers", json={"text": EDITED, "read_hash": view["hash"]})
    assert r.status_code == 200 and r.json()["changed"]

    monkeypatch.setattr(crawl, "_crawl_thread", lambda *a: None)
    r = client.post("/api/v2/crawl-queries/rivers/crawls",
                    json={"name": "rivers-1", "read_hash": view["hash"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "crawl_text_not_saved"
    r = client.post("/api/v2/crawl-queries/rivers/crawls", json={"name": "rivers-1"})
    assert r.status_code == 202 and "rivers-1" in older._running    # one set for both front ends

    r = client.put("/api/v2/knowledge-bases/default", json={"name": "nothing"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "knowledge_base_unknown"
