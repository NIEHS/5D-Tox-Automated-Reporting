"""
ui_api.crawl — the new interface's "Crawl queries" pages: the named crawl
queries, the knowledge bases made from them, and the acts on both (ADR-0034).

A crawl query is named YAML text (knowledge_base.crawl_queries): the whole
recipe of a knowledge base.  A person edits the text directly or asks the
query agent for a proposed edit (knowledge_base.query_agent, which saves
nothing); a named crawl runs the saved text into a named knowledge base
(knowledge_base.run_crawl), in the background, and its progress is the
knowledge base's manifest (knowledge_base.registry).  Nothing here knows what
a query is about: the pages count the sections of the format, they never read
their content.

  page_view        every query and every knowledge base, and where each stands
  query_view       one query: its saved text, what a run of it does, its
                   archived texts, the knowledge bases made from it
  check_text       whether a text can be saved, and what a run of it would do
  save_text        save a text (the old one archived); a new query refuses a
                   name in use, an edit refuses when the saved text moved
  archived_text    one archived text, and how it differs from the saved one
  propose_edit     the query agent's proposal, checked like any text
  start_crawl      run the saved text into a named knowledge base
  default_preview  what making a knowledge base the default changes
  make_default     make it the default

Every state is derived from what is on disk (the query files, the manifests)
and from the crawls this process is running.  The acts go through
safeguards.guarded.  Not here: which knowledge base one study's report reads
(named in its report definition), stopping a running crawl, removing an
unfinished knowledge base.
"""

from __future__ import annotations

import logging
import threading

from common.clock import now_iso
from knowledge_base import crawl_queries, registry
from safeguards.refusals import Refusal, Refused, register

logger = logging.getLogger(__name__)

#: The refusals of these pages' own making; the rest are the shared catalog's
#: (safeguards.refusals: crawl_query_invalid, knowledge_base_name_taken, …).
CRAWL_REFUSALS: dict[str, Refusal] = {
    "crawl_query_not_found": Refusal(404, (
        "There is no crawl query named {name}. Choose one from the list of crawl "
        "queries."), None),
    "crawl_query_exists": Refusal(409, (
        "A crawl query named {name} exists already. Nothing was saved. Choose another "
        "name, or open that query and edit it."), None),
    "crawl_query_changed": Refusal(409, (
        "The saved text of {name} changed after this page read it: it was saved from "
        "another window, or by someone else. Nothing was saved, and the text in the "
        "editor is kept. Compare it with the saved text before saving again."), None),
    "crawl_name_invalid": Refusal(422, (
        "“{name}” can't be the name of a {what}. A name has letters, digits, '.', '_' "
        "and '-', starts with a letter or a digit, and is at most 64 characters long."),
        None),
    "crawl_text_not_saved": Refusal(409, (
        "A crawl runs the saved text of a query, and the saved text of {name} is not "
        "the one this page shows. Nothing was started. Read the saved text again, or "
        "save the text in the editor, then start the crawl."), None),
    "crawl_request_empty": Refusal(422, (
        "Nothing was asked. Say what the query should find, add or leave out."), None),
    "crawl_archived_not_found": Refusal(404, (
        "The query {name} has no archived text {entry}."), None),
    "crawl_agent_unavailable": Refusal(502, (
        "The language model that proposes edits gave no answer ({why}). Nothing was "
        "changed. The text can still be edited by hand; try the request again in a "
        "minute."), None),
}
register(CRAWL_REFUSALS)

SENT_SAY = ("A crawl sends the query's searches to Semantic Scholar, a public service, "
            "and sends each paper it finds to a language model. A query is broadly "
            "scoped: it never names a test article beside genes, and never holds a "
            "study's own results.")
NOT_BUILT = ("Which knowledge base one study's report reads is named in that report's "
             "definition; this page sets only the default. A running crawl cannot be "
             "stopped from here, and an unfinished knowledge base cannot be removed "
             "from here.")

# ---------------------------------------------------------------------------
# The crawls this process is running
# ---------------------------------------------------------------------------

# One run per knowledge base name.  The old routes keep the same kind of set
# (web_routes.knowledge_graph_routes); the v2 routes hand it over
# (``share_running``), so the two front ends cannot start the same crawl twice.
_running: set[str] = set()
_running_lock = threading.Lock()
# What this process knows of the crawls it started: {kb name: {query, started}}.
_started: dict[str, dict] = {}


def share_running(running: set[str], lock) -> None:
    """Use another front end's set of running crawls, and its lock."""
    global _running, _running_lock
    _running, _running_lock = running, lock


# ---------------------------------------------------------------------------
# The stages of a crawl, in plain words
# ---------------------------------------------------------------------------

STAGES: dict[str, str] = {
    "crawl": "Find the papers",
    "extract": "Read each paper",
    "consensus": "Count what the papers agree on",
    "follow_on": "Find more papers from what was counted",
    "follow_on.extract": "Read the papers found next",
    "follow_on.consensus": "Count again, over every paper",
    "annotate": "Fetch the annotations",
    "build": "Build the database",
}
STATUS_SAY: dict[str, str] = {
    "ran": "Done",
    "skipped": "Not asked for by the query",
    "could_not_run": "Could not run",
    "failed": "Failed",
    "not_run": "Not reached",
}
_COUNT_WORDS = {"crawls": "crawls", "papers": "papers", "merged": "papers in all",
                "strong": "with strong agreement", "moderate": "with moderate agreement",
                "go_rows": "GO annotation rows", "pathway_rows": "pathway rows"}


def _n(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def plan(query: dict) -> list[dict]:
    """What a run of ``query`` does, stage by stage: whether the query has the
    section the stage reads, and what the section holds, counted (never its
    content)."""
    crawls = query.get("crawls") or []
    seeds = sum(len(c.get("seeds") or []) for c in crawls)
    searches = sum(len(c.get("searches") or []) for c in crawls)
    extract = query.get("extract") or {}
    follow = query.get("follow_on") or []
    ann = query.get("annotate") or {}
    kinds = [w for k, w in (("go", "GO terms"), ("pathways", "pathways")) if ann.get(k)]
    rows = [
        ("crawl", True,
         f"{_n(len(crawls), 'crawl')}, from {_n(seeds, 'seed paper')} and "
         f"{_n(searches, 'search', 'searches')}. Sent to Semantic Scholar; each crawl follows "
         "the citations of the papers it keeps."),
        ("extract", bool(extract),
         f"A language model reads each paper for {_n(len(extract.get('fields') or []), 'field')}."),
        ("consensus", bool(query.get("consensus")),
         f"Counts the values of “{(query.get('consensus') or {}).get('field', '')}” across the papers."),
        ("follow_on", bool(follow),
         f"{_n(len(follow), 'follow-on crawl')}, from what the papers agree on or from what "
         "the query states."),
        ("annotate", bool(ann), f"Fetches {' and '.join(kinds) or 'nothing'} from their public sources."),
        ("build", True, "Builds the knowledge base's database from everything found."),
    ]
    return [{"stage": s, "label": STAGES[s], "runs": runs,
             "say": say if runs else "Skipped: the query has no section for it."}
            for s, runs, say in rows]


def _stage_rows(stages: list[dict]) -> list[dict]:
    out = []
    for s in stages or []:
        counts = [f"{v} {_COUNT_WORDS.get(k, k)}" for k, v in s.items()
                  if k not in ("stage", "status", "detail") and isinstance(v, (int, float))]
        out.append({"stage": s.get("stage"), "label": STAGES.get(s.get("stage"), s.get("stage")),
                    "status": s.get("status"),
                    "status_say": STATUS_SAY.get(s.get("status"), s.get("status")),
                    "detail": s.get("detail") or "", "counts": counts})
    return out


# ---------------------------------------------------------------------------
# The knowledge bases
# ---------------------------------------------------------------------------

def _saved_hashes() -> dict[str, str]:
    return {q["name"]: q["hash"] for q in crawl_queries.list_queries()}


def _crawls_done(name: str) -> int:
    crawl_dir = registry.kb_dir(name) / registry.CRAWL_DIR
    return sum(1 for p in crawl_dir.glob("*/papers.json")) if crawl_dir.exists() else 0


def _kb_item(m: dict, default: str | None, running: set[str], saved: dict[str, str]) -> dict:
    name = m.get("name")
    q = m.get("query") or {}
    stages = _stage_rows(m.get("stages") or [])
    caps = sorted(m.get("capabilities") or [])
    lacking = sorted(set(registry.GENOMICS_NEEDS) - set(caps))
    complete = bool(m.get("complete"))
    is_running = name in running
    stopped = next((s for s in stages if s["status"] in ("could_not_run", "failed")), None)
    same_text = saved.get(q.get("name")) == q.get("hash") if q.get("name") in saved else None

    if is_running:
        state = "running"
        done = _crawls_done(name)
        at = stages[-1]["label"] if stages else STAGES["crawl"]
        say = (f"Its crawl is running. Last stage finished: {at}." if stages else
               f"Its crawl is running: finding the papers ({_n(done, 'crawl')} finished so far). "
               "This stage can take hours.")
    elif complete:
        state = "finished"
        say = ("Finished. It is never changed, and its name is never used again."
               + ("" if not lacking else
                  f" It can't be a report's knowledge base: it holds no {', '.join(lacking)}."))
    elif stopped:
        state = "stopped"
        say = (f"Unfinished, so no report reads it. The stage “{stopped['label']}” "
               f"{stopped['status_say'].lower()}: {stopped['detail'] or 'no reason was recorded'}.")
    else:
        state = "interrupted"
        say = ("Unfinished, so no report reads it. Its crawl stopped without a record of why: "
               "the application was restarted while it ran.")

    if complete:
        resume = {"allowed": False, "say": "It is finished."}
    elif is_running:
        resume = {"allowed": False, "say": "Its crawl is running."}
    elif same_text is None:
        resume = {"allowed": False,
                  "say": f"The query it was started from ({q.get('name')}) is no longer saved."}
    elif not same_text:
        resume = {"allowed": False,
                  "say": (f"It was started from an earlier text of {q.get('name')}, and a crawl is "
                          "resumed only from the text it was started from. Start a crawl of the "
                          "saved text under a new name.")}
    else:
        resume = {"allowed": True, "say": "Continues from what was already fetched and read."}

    if name == default:
        make_default = {"allowed": False, "say": "It is the default already."}
    elif not complete:
        make_default = {"allowed": False, "say": "Only a finished knowledge base can be the default."}
    elif lacking:
        make_default = {"allowed": False,
                        "say": f"It can't ground a report's interpretation: it holds no {', '.join(lacking)}."}
    else:
        make_default = {"allowed": True, "say": None}

    return {"name": name, "state": state, "say": say, "default": name == default,
            "query": {"name": q.get("name"), "saved_text_is_its": same_text},
            "started": m.get("started"), "finished": m.get("finished"),
            "stages": stages, "holds": caps, "lacking": lacking,
            "tables": m.get("tables") or {}, "note": m.get("note") or "",
            "acts": {"resume": resume, "make_default": make_default}}


def _knowledge_bases(only_query: str | None = None) -> list[dict]:
    default = registry.default_name()
    running = set(_running)
    saved = _saved_hashes()
    manifests = registry.list_knowledge_bases()
    known = {m.get("name") for m in manifests}
    # A crawl that has not finished its first stage has no manifest yet.
    for name in sorted(running - known):
        started = _started.get(name) or {}
        manifests.append({"name": name, "stages": [], "complete": False,
                          "started": started.get("started"),
                          "query": {"name": started.get("query"),
                                    "hash": saved.get(started.get("query"))}})
    items = [_kb_item(m, default, running, saved) for m in manifests]
    if only_query is not None:
        items = [k for k in items if k["query"]["name"] == only_query]
    return items


# ---------------------------------------------------------------------------
# The reads
# ---------------------------------------------------------------------------

def page_view() -> dict:
    """Every crawl query and every knowledge base, and where each stands."""
    kbs = _knowledge_bases()
    queries = []
    for q in crawl_queries.list_queries():
        try:
            crawl_queries.parse(crawl_queries.read(q["name"]))
            problem = None
        except crawl_queries.QueryError as e:
            problem = str(e)
        made = [k["name"] for k in kbs if k["query"]["name"] == q["name"]]
        queries.append({"name": q["name"], "description": q["description"],
                        "usable": problem is None, "problem": problem,
                        "knowledge_bases": made})
    default = registry.default_name()
    return {"queries": queries, "knowledge_bases": kbs, "default": default,
            "default_say": (f"A report whose definition names no knowledge base reads {default}."
                            if default else
                            "No knowledge base is the default: a report whose definition names "
                            "none has no literature to ground its gene-level interpretation."),
            "running": any(k["state"] == "running" for k in kbs),
            "name_rule": crawl_queries.NAME_RULE, "sent_say": SENT_SAY, "not_built": NOT_BUILT}


def _read(name: str) -> str:
    if not crawl_queries.is_name(name):
        raise Refused("crawl_name_invalid", f"{name!r} is not a query name", 422,
                      {"name": name, "what": "crawl query"})
    try:
        return crawl_queries.read(name)
    except crawl_queries.QueryError as e:
        raise Refused("crawl_query_not_found", str(e), 404, {"name": name}) from None


def _archived(name: str) -> list[dict]:
    out = []
    for entry in reversed(crawl_queries.history(name)):
        day, _, clock = entry.removesuffix(".yaml").partition("T")
        out.append({"entry": entry, "replaced_at": f"{day}T{clock.replace('-', ':')}"})
    return out


def _checked(name: str, text: str) -> dict:
    """Whether ``text`` can be saved as ``name``, in plain words, and what a
    run of it does.  The shape check, then the safeguard (a test article beside
    genes): the same two a save makes."""
    from safeguards.knowledge import require_query_may_be_saved
    from ui_api.refusals import explain
    try:
        query = crawl_queries.parse(text)
    except crawl_queries.QueryError as e:
        return {"valid": False, "plan": [],
                "problem": explain(Refused("crawl_query_invalid", str(e), 422,
                                           {"problem": str(e)}))["error"]["say"]}
    try:
        require_query_may_be_saved(name, query)
    except Refused as e:
        return {"valid": False, "problem": explain(e)["error"]["say"], "plan": plan(query)}
    return {"valid": True, "problem": None, "plan": plan(query)}


def query_view(name: str) -> dict:
    """One query: its saved text, whether a crawl can read it, what a run of
    it does, its archived texts, and the knowledge bases made from it."""
    text = _read(name)
    check = _checked(name, text)
    kbs = _knowledge_bases(only_query=name)
    taken = sorted(m.get("name") for m in registry.list_knowledge_bases()) + sorted(_running)
    return {"name": name, "text": text, "hash": crawl_queries.text_hash(text),
            "check": check, "archived": _archived(name), "knowledge_bases": kbs,
            "names_taken": sorted(set(taken)),
            "running": any(k["state"] == "running" for k in kbs),
            "format": crawl_queries.FORMAT_DOC, "name_rule": crawl_queries.NAME_RULE,
            "sent_say": SENT_SAY,
            "acts": {"run": ({"allowed": True, "say": None} if check["valid"] else
                             {"allowed": False,
                              "say": "The saved text can't be run until what is wrong with it is corrected."})}}


def check_text(name: str, text: str) -> dict:
    """Whether a text can be saved as ``name`` (nothing is saved)."""
    return {"name": name, "hash": crawl_queries.text_hash(text), **_checked(name, text)}


def archived_text(name: str, entry: str) -> dict:
    """One archived text of a query, and how the saved text differs from it."""
    saved = _read(name)
    if entry not in crawl_queries.history(name):
        raise Refused("crawl_archived_not_found", f"no archived text {entry!r} of {name!r}", 404,
                      {"name": name, "entry": entry})
    path = crawl_queries.QUERIES_DIR / crawl_queries.HISTORY_DIR / name / entry
    text = path.read_text(encoding="utf-8")
    return {"name": name, "entry": entry, "text": text,
            "diff": crawl_queries.diff(text, saved, "archived", "saved")}


# ---------------------------------------------------------------------------
# The acts
# ---------------------------------------------------------------------------

def save_text(name: str, text: str, *, read_hash: str | None = None, new: bool = False) -> dict:
    """Save ``text`` as the query ``name``.  ``new``: the name must be free.
    Otherwise ``read_hash`` is the hash of the saved text the page read, and
    the save is refused when the saved text is no longer that one.  The text
    it replaces is archived."""
    from safeguards.guarded import save_crawl_query
    if not crawl_queries.is_name(name):
        raise Refused("crawl_name_invalid", f"{name!r} is not a query name", 422,
                      {"name": name, "what": "crawl query"})
    exists = any(q["name"] == name for q in crawl_queries.list_queries())
    if new and exists:
        raise Refused("crawl_query_exists", f"query {name!r} exists", 409, {"name": name})
    if not new:
        saved = _read(name)
        if read_hash != crawl_queries.text_hash(saved):
            raise Refused("crawl_query_changed", f"query {name!r} changed since it was read", 409,
                          {"name": name})
        if saved == text:
            return {"name": name, "changed": False, "say": "Nothing was changed.",
                    "view": query_view(name)}
    result = save_crawl_query(name, text)
    say = (f"Saved as the new query {name}." if new else
           "Saved. The text it replaced is kept under Earlier texts.")
    return {"name": name, "changed": True, "archived": result.get("archived"), "say": say,
            "view": query_view(name)}


def propose_edit(name: str, text: str, request: str, earlier: list[dict] | None = None) -> dict:
    """The query agent's proposed edit of ``text`` (the editor's, saved or
    not), checked as a save would check it.  Nothing is saved."""
    from knowledge_base.query_agent import propose
    if not (request or "").strip():
        raise Refused("crawl_request_empty", "no request", 422)
    try:
        result = propose(text, request, earlier=earlier or [])
    except Refused:
        raise
    except Exception as e:  # noqa: BLE001 — the gateway: unreachable, blocked, timed out
        logger.warning("The query agent gave no answer: %s", e, exc_info=e)
        raise Refused("crawl_agent_unavailable", f"{type(e).__name__}: {e}", 502,
                      {"why": type(e).__name__}) from None
    check = _checked(name, result["text"]) if result["valid"] else {
        "valid": False, "plan": [],
        "problem": ("The model's answer was not a query a crawl can read "
                    f"({result['problem']}), so there is no proposal to take. "
                    "Ask again, in other words.")}
    return {"request": request.strip(), "explanation": result["explanation"],
            "text": result["text"], "diff": result["diff"], "changed": result["changed"],
            "check": check}


def _crawl_thread(query: str, name: str, resume: bool) -> None:
    from knowledge_base.run_crawl import run
    try:
        m = run(query, name, resume)
        logger.info("Crawl %s → %s finished: complete=%s", query, name, m.get("complete"))
    except Exception:  # noqa: BLE001 — recorded on its stage by the run; the traceback is the log's
        logger.exception("Crawl %s → %s failed", query, name)
    finally:
        with _running_lock:
            _running.discard(name)
            _started.pop(name, None)


def start_crawl(query: str, name: str, *, resume: bool = False, read_hash: str | None = None,
                spawn=None) -> dict:
    """Run the saved text of ``query`` into the knowledge base ``name``, in
    the background.  Refused before it starts when the page did not show the
    saved text, a name is not a name, the knowledge base's name is taken, or
    the query ties a test article to genes (safeguards.guarded)."""
    from safeguards.guarded import require_crawl_run
    for value, what in ((query, "crawl query"), (name, "knowledge base")):
        if not crawl_queries.is_name(value):
            raise Refused("crawl_name_invalid", f"{value!r} is not a name", 422,
                          {"name": value, "what": what})
    saved = _read(query)
    if read_hash is not None and read_hash != crawl_queries.text_hash(saved):
        raise Refused("crawl_text_not_saved", f"query {query!r} is not the text shown", 409,
                      {"name": query})
    require_crawl_run(query, name, resume)
    with _running_lock:
        if name in _running:
            raise Refused("crawl_running", f"a crawl into {name!r} is running", 409, {"name": name})
        _running.add(name)
        _started[name] = {"query": query, "started": now_iso()}
    spawn = spawn or (lambda: threading.Thread(target=_crawl_thread, args=(query, name, resume),
                                               name=f"crawl-{name}", daemon=True).start())
    spawn()
    return {"started": True, "query": query, "name": name, "resumed": bool(resume),
            "say": (f"The crawl into {name} was {'resumed' if resume else 'started'}. It runs in "
                    "the background; this page shows each stage as it finishes."),
            "view": query_view(query)}


def _reads_default() -> list[str]:
    """The studies whose report names no knowledge base, so reads the default."""
    import common.paths
    from common.dtxsid import is_valid_dtxsid
    root = common.paths.SESSIONS_DIR
    out = []
    for d in sorted(root.iterdir()) if root.exists() else []:
        if d.is_dir() and is_valid_dtxsid(d.name) and (d / "meta.json").exists():
            try:
                if registry.assigned_name(d.name)[1] != "definition":
                    out.append(d.name)
            except Exception:  # noqa: BLE001 — a broken definition is that study's page's to say
                continue
    return out


def default_preview(name: str) -> dict:
    """What making ``name`` the default changes: the default now, and the
    studies whose reports read the default."""
    from safeguards.knowledge import require_serves_genomics
    require_serves_genomics(name)
    now = registry.default_name()
    studies = _reads_default()
    return {"name": name, "default_now": now, "studies": studies,
            "say": (f"{name} is the default already." if now == name else
                    f"{_n(len(studies), 'study', 'studies')} on this machine "
                    f"{'names' if len(studies) == 1 else 'name'} no knowledge base in "
                    f"{'its' if len(studies) == 1 else 'their'} report definition, so "
                    f"{'reads' if len(studies) == 1 else 'read'} the default"
                    f"{f' (now {now})' if now else ''}. From the next Process of each, the "
                    f"gene-level interpretation is written again from {name}, and the sections "
                    "written from the old one wait to be accepted again before publishing. "
                    "Nothing changes until a study is processed.")}


def make_default(name: str) -> dict:
    """Make ``name`` the knowledge base of every report that names none."""
    from safeguards.guarded import set_default_knowledge_base
    before = registry.default_name()
    if before == name:
        return {"default": name, "changed": False, "say": f"{name} is the default already.",
                "view": page_view()}
    set_default_knowledge_base(name)
    return {"default": name, "changed": True,
            "say": f"{name} is now the default" + (f" (it was {before})." if before else "."),
            "view": page_view()}
