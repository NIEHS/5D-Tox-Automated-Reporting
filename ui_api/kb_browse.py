"""
ui_api.kb_browse — the new interface's pages for looking at a knowledge base:
what it holds, its papers, one paper, and how it differs from another.

The reads are knowledge_base.browse's (the core); this module refuses what
cannot be looked at in the interface's words (a name that is no knowledge
base, one that is not finished, a paper it does not hold) and says what the
numbers mean in plain sentences.  It knows nothing of what a knowledge base
is about: a field of extracted values is named as its query named it.

  overview_view   what the knowledge base holds, with what to notice
  papers_view     a page of its papers, filtered and sorted
  paper_view      one paper
  compare_view    how another knowledge base differs from it

Everything is read; nothing is written.
"""

from __future__ import annotations

from knowledge_base import browse, registry
from safeguards.refusals import Refusal, Refused, register

BROWSE_REFUSALS: dict[str, Refusal] = {
    "kb_paper_not_found": Refusal(404, (
        "The knowledge base {name} holds no paper with this id. It may have been "
        "opened from another knowledge base."), None),
    "kb_compare_same": Refusal(422, (
        "A knowledge base is compared with another one. Choose a different one."), None),
    "kb_papers_request_invalid": Refusal(422, (
        "The list of papers was asked for in a way that can't be answered ({why}). "
        "This is a fault in the page, not in the knowledge base."), None),
}
register(BROWSE_REFUSALS)

EVIDENCE_WORDS = {"consensus": "Strong agreement", "moderate": "Moderate agreement",
                  "single": "Named in one paper"}


def _n(n: int, one: str, many: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def _pct(part: int, whole: int) -> str:
    return f"{round(100 * part / whole)}%" if whole else "0%"


def _require(name: str) -> dict:
    """The manifest of a finished knowledge base, or the refusal in plain words."""
    try:
        return registry.usable(name)
    except registry.KnowledgeBaseError as e:
        try:
            m = registry.manifest(name)
        except (registry.KnowledgeBaseError, ValueError):
            raise Refused("knowledge_base_unknown", str(e), 404, {"name": name}) from None
        missing = [s["stage"] for s in m.get("stages", [])
                   if s.get("status") not in ("ran", "skipped")]
        raise Refused("knowledge_base_unfinished", str(e), 409,
                      {"name": name, "missing": ", ".join(missing) or "the database"}) from None


def _others(name: str) -> list[str]:
    """The other finished knowledge bases, to compare with."""
    out = []
    for m in registry.list_knowledge_bases():
        other = m.get("name")
        if other and other != name and m.get("complete") \
                and (registry.kb_dir(other) / registry.DB_FILE).exists():
            out.append(other)
    return sorted(out)


def overview_view(name: str) -> dict:
    """What the knowledge base holds, and what to notice about it."""
    manifest = _require(name)
    view = browse.overview(name)
    c = view["counts"]
    papers = c["papers"]
    query = manifest.get("query") or {}

    tiles = [
        {"key": "papers", "label": "Papers", "value": papers,
         "say": f"{_n(c['seeds'], 'seed paper')}; {_n(c['reviews'], 'review')}."},
        {"key": "with_claims", "label": "Papers with claims", "value": c["with_claims"],
         "say": f"{_pct(c['with_claims'], papers)} of the papers."},
        {"key": "claims", "label": "Claims", "value": c["claims"],
         "say": "Statements a language model read out of the papers."},
        {"key": "citation_edges", "label": "Citations between its papers", "value": c["citation_edges"],
         "say": "How the crawl went from one paper to the next."},
    ]

    notice = []
    unread = papers - c["with_claims"]
    if unread:
        notice.append(f"{_n(unread, 'paper')} ({_pct(unread, papers)}) "
                      f"{'has' if unread == 1 else 'have'} no claim: nothing was read out of "
                      f"{'it' if unread == 1 else 'them'}.")
    no_abstract = papers - c["with_abstract"]
    if no_abstract:
        notice.append(f"{_n(no_abstract, 'paper')} {'has' if no_abstract == 1 else 'have'} no "
                      "abstract on record.")
    if c["without_doi"]:
        notice.append(f"{_n(c['without_doi'], 'paper')} {'has' if c['without_doi'] == 1 else 'have'} "
                      "no DOI, so a reference to "
                      f"{'it' if c['without_doi'] == 1 else 'them'} cannot be checked by DOI.")
    if view["year_unknown"]:
        notice.append(f"{_n(view['year_unknown'], 'paper')} "
                      f"{'has' if view['year_unknown'] == 1 else 'have'} no year on record.")

    rel = view["relevance"]
    threshold = rel["threshold"]
    scored = sum(b["papers"] for b in rel["bins"])
    if threshold is not None and scored:
        near = sum(b["papers"] for b in rel["bins"]
                   if b["from"] < threshold + 0.1 - 1e-9 and b["to"] > threshold + 1e-9)
        rel["say"] = (f"A crawl keeps a paper whose relevance score is at least {threshold:g}, the "
                      f"query's threshold. {_n(near, 'paper')} ({_pct(near, scored)}) scored within "
                      f"0.1 of it: the papers a small change of the threshold, or of the query's "
                      "keywords, would add or drop.")
    else:
        rel["say"] = ("The relevance score a crawl gave each paper it kept. The query states no "
                      "threshold for every crawl.")

    for s in view["by_source"]:
        s["say"] = (f"{_n(s['papers'], 'paper')}, {_n(s['seeds'], 'seed')}; "
                    f"{_n(s['with_claims'], 'paper')} with claims.")
    for f in view["fields"]:
        f["say"] = (f"{_n(f['distinct'], 'different value')} of “{f['field']}”, read out of "
                    f"{_n(f['papers'], 'paper')}. The most frequent, by the number of papers:")
    for e in view["evidence"]:
        e["label"] = EVIDENCE_WORDS.get(e["evidence"], e["evidence"])

    pair = browse.grid_fields(name)
    return {**view, "tiles": tiles, "notice": notice,
            "grid": ({"rows_field": pair["rows_field"], "cols_field": pair["cols_field"]}
                     if pair["rows_field"] else None),
            "query": {"name": query.get("name")},
            "default": registry.default_name() == name,
            "finished": manifest.get("finished"), "others": _others(name),
            "say": (f"{name} holds {_n(papers, 'paper')} from {_n(len(view['by_source']), 'crawl')} "
                    f"of the query {query.get('name')}, and {_n(c['claims'], 'claim')} read out of "
                    f"{_n(c['with_claims'], 'paper')}.")}


def papers_view(name: str, **params) -> dict:
    """A page of the knowledge base's papers (knowledge_base.browse.papers)."""
    _require(name)
    not_in = params.get("not_in")
    if not_in is not None:
        if not_in == name:
            raise Refused("kb_compare_same", "the same knowledge base", 422, {"name": name})
        _require(not_in)
    try:
        page = browse.papers(name, **params)
    except ValueError as e:
        raise Refused("kb_papers_request_invalid", str(e), 422, {"why": str(e)}) from None
    total = page["total"]
    page["say"] = ("No paper fits." if total == 0 else
                   f"{_n(total, 'paper')} {'fits' if total == 1 else 'fit'}"
                   + (f"; none of them is in {not_in}." if not_in and total > 1 else
                      f"; it is not in {not_in}." if not_in else "."))
    return page


def paper_view(name: str, paper_id: str) -> dict:
    """One paper of the knowledge base."""
    _require(name)
    try:
        p = browse.paper(name, paper_id)
    except browse.NoSuchPaper as e:
        raise Refused("kb_paper_not_found", str(e), 404, {"name": name, "paper_id": paper_id}) from None
    p["doi_url"] = f"https://doi.org/{p['doi']}" if p.get("doi") else None
    p["claims_say"] = ("No claim was read out of this paper." if not p["claims"] else
                       f"{_n(len(p['claims']), 'claim')} read out of this paper.")
    p["links_say"] = (f"Among the papers of {name}: it cites {_n(len(p['cites']), 'paper')} and is "
                      f"cited by {_n(len(p['cited_by']), 'paper')}.")
    return p


def compare_view(a: str, b: str) -> dict:
    """How the knowledge base ``b`` differs from ``a``."""
    if a == b:
        raise Refused("kb_compare_same", "the same knowledge base", 422, {"name": a})
    _require(a)
    _require(b)
    out = browse.compare(a, b)
    p = out["papers"]
    out["say"] = (f"{b} holds {_n(p['only_b'], 'paper')} that {a} does not, and lacks "
                  f"{_n(p['only_a'], 'paper')} that {a} holds. {_n(p['shared'], 'paper')} "
                  f"{'is' if p['shared'] == 1 else 'are'} in both.")
    q = out["query"]
    q["say"] = ("Both were made from the same query text." if q["same_text"] else
                (f"They were made from different texts of the query {q['a']}." if q["a"] == q["b"]
                 else f"They were made from different queries ({q['a']} and {q['b']}).")
                if q["diff"] else
                "The query text of one of them is not on record, so the texts can't be compared.")
    for f in out["fields"]:
        f["say"] = (f"“{f['field']}”: {_n(f['b'], 'value')} in {b} against {f['a']:,} in {a}; "
                    f"{f['shared']:,} in both.")
    for e in out["evidence"]:
        was = EVIDENCE_WORDS.get(e["from"], e["from"]) if e["from"] else f"Not counted in {a}"
        now = EVIDENCE_WORDS.get(e["to"], e["to"]) if e["to"] else f"Not counted in {b}"
        e["say"] = f"{was} → {now}"
    out["default"] = registry.default_name()
    return out


# ---------------------------------------------------------------------------
# The counts beside the filters, the claims, one value
# ---------------------------------------------------------------------------

BROWSE_REFUSALS_MORE: dict[str, Refusal] = {
    "kb_value_not_found": Refusal(404, (
        "No paper of the knowledge base {name} has the value “{value}” of “{field}”. "
        "It may be spelled another way there: look for it among the values on the "
        "page of what the knowledge base holds."), None),
}
register(BROWSE_REFUSALS_MORE)


def facets_view(name: str, **filters) -> dict:
    """The counts beside the paper list's filters (knowledge_base.browse.facets)."""
    _require(name)
    not_in = filters.get("not_in")
    if not_in is not None:
        if not_in == name:
            raise Refused("kb_compare_same", "the same knowledge base", 422, {"name": name})
        _require(not_in)
    try:
        return browse.facets(name, **filters)
    except ValueError as e:
        raise Refused("kb_papers_request_invalid", str(e), 422, {"why": str(e)}) from None


def claims_view(name: str, **params) -> dict:
    """A page of the claims read out of the knowledge base's papers."""
    _require(name)
    try:
        page = browse.claims(name, **params)
    except ValueError as e:
        raise Refused("kb_papers_request_invalid", str(e), 422, {"why": str(e)}) from None
    total = page["total"]
    page["say"] = ("No claim fits." if total == 0 else
                   f"{_n(total, 'claim')} {'fits' if total == 1 else 'fit'}, read out of "
                   f"{_n(page['papers'], 'paper')}. The claims of the most relevant papers "
                   "come first.")
    page["search_say"] = ("The words are looked for in the claims as they are written. A paper "
                          "may name a thing another way than the knowledge base does: a gene "
                          "by its common name, say.")
    return page


def value_view(name: str, field: str, value: str) -> dict:
    """One value read out of the papers, as its page shows it."""
    _require(name)
    try:
        v = browse.value(name, field, value)
    except browse.NoSuchValue as e:
        raise Refused("kb_value_not_found", str(e), 404,
                      {"name": name, "field": field, "value": value}) from None
    v["say"] = (f"“{value}” was read out of {_n(v['papers'], 'paper')} of {name} as one of the "
                f"“{field}”. Those papers carry {_n(v['claims'], 'claim')}.")
    for t in v["together"]:
        t["say"] = (f"Other values of “{t['field']}” read out of the same papers"
                    if t["field"] == field else
                    f"Values of “{t['field']}” read out of the same papers")
    c = v["consensus"]
    if c:
        label = EVIDENCE_WORDS.get(c["evidence"], c["evidence"]) if c["evidence"] else None
        c["label"] = label
        c["say"] = (f"{label}: counted {c['count']:,} times across the papers, with "
                    f"{_n(len(c['by']), 'different value')} of what the consensus groups by."
                    if label else
                    "The knowledge base lists it among its genes, with no count from the papers.")
    if v["go_terms"] is not None:
        v["go_say"] = (f"{_n(len(v['go_terms']), 'GO term')} annotated to it." if v["go_terms"]
                       else "No GO term is annotated to it in this knowledge base.")
    if v["pathways"] is not None:
        v["pathways_say"] = (f"It is in {_n(len(v['pathways']), 'pathway')}." if v["pathways"]
                             else "It is in no pathway of this knowledge base.")
    return v


# ---------------------------------------------------------------------------
# Two fields side by side
# ---------------------------------------------------------------------------

BROWSE_REFUSALS_GRID: dict[str, Refusal] = {
    "kb_grid_unavailable": Refusal(409, (
        "A grid sets two kinds of value side by side, and the knowledge base {name} "
        "has fewer than two read out of its papers."), None),
    "kb_grid_request_invalid": Refusal(422, (
        "The grid was asked for in a way that can't be answered ({why}). This is a "
        "fault in the page, not in the knowledge base."), None),
}
register(BROWSE_REFUSALS_GRID)


def grid_view(name: str, rows_field: str | None = None, cols_field: str | None = None, *,
              rows: int = 30, cols: int = 12, sort: str | None = None,
              evidence: list[str] | None = None) -> dict:
    """Two fields of the knowledge base side by side (knowledge_base.browse.grid)."""
    _require(name)
    if browse.grid_fields(name)["rows_field"] is None:
        raise Refused("kb_grid_unavailable", "fewer than two fields", 409, {"name": name})
    try:
        g = browse.grid(name, rows_field, cols_field, rows=rows, cols=cols, sort=sort,
                        evidence=evidence or None)
    except ValueError as e:
        raise Refused("kb_grid_request_invalid", str(e), 422, {"why": str(e)}) from None
    rf, cf = g["rows_field"], g["cols_field"]
    for r in g["rows"]:
        r["label"] = EVIDENCE_WORDS.get(r["evidence"], r["evidence"]) if r["evidence"] else None
    g["level_options"] = [{"evidence": e, "label": EVIDENCE_WORDS.get(e, e)} for e in g["levels"]]
    shown = len(g["rows"])
    which = (f"the {shown:,} read out of the most papers that also have “{g['sort']}”"
             if g["sort"] else f"the {shown:,} read out of the most papers")
    g["say"] = (f"Each cell is the number of papers a value of “{rf}” and a value of “{cf}” "
                f"were both read out of. The rows are {which}"
                + (f", of {g['rows_available']:,}" if g["rows_available"] > shown else "")
                + f"; the columns are the {len(g['cols']):,} most frequent values of “{cf}”.")
    g["cell_say"] = ("A number is a count of papers, not a finding: the papers name both values, "
                     "and may say nothing of one about the other. A cell opens its papers.")
    g["spelling_say"] = ("Values are as the papers gave them and the query's rules spelled them, "
                         "so one thing may stand in two columns under two names.")
    return g


# ---------------------------------------------------------------------------
# The GO terms as a map
# ---------------------------------------------------------------------------

BROWSE_REFUSALS_GO: dict[str, Refusal] = {
    "kb_go_unavailable": Refusal(409, (
        "The knowledge base {name} keeps no GO terms with a place on a map: its query "
        "asks for no GO annotation, or the annotation gave no terms."), None),
    "kb_go_term_not_found": Refusal(404, (
        "The knowledge base {name} keeps no GO term {go_id}."), None),
}
register(BROWSE_REFUSALS_GO)


def go_map_view(name: str) -> dict:
    """The GO terms of the knowledge base as its map (knowledge_base.browse.go_map)."""
    _require(name)
    try:
        m = browse.go_map(name)
    except browse.NoGoMap as e:
        raise Refused("kb_go_unavailable", str(e), 409, {"name": name}) from None
    for t in m["terms"]:
        t["x"], t["y"] = round(t["x"], 3), round(t["y"], 3)
    for c in m["clusters"]:
        c["x"], c["y"] = round(c["x"], 3), round(c["y"], 3)
        c["label"] = "; ".join(c["top"])
        c["say"] = f"{_n(c['terms'], 'term')}, among them: {c['label']}."
    terms = m["terms"]
    with_named = sum(1 for t in terms if t["named"])
    m["say"] = (f"{_n(len(terms), 'GO term')} in {_n(len(m['clusters']), 'cluster')}"
                + (f", and {_n(m['unclustered'], 'term')} outside every cluster" if m["unclustered"] else "")
                + f". The papers name a gene of {_n(with_named, 'term')}.")
    m["read_say"] = ("Each dot is a GO term. Terms that lie close together are alike; the two "
                     "directions of the map mean nothing by themselves. The map and its clusters "
                     "were computed once, from the terms, and are the same for every knowledge "
                     "base made with this annotation: only the shading is this knowledge base's.")
    m["shade_say"] = ("The darker a dot, the more of the genes annotated to its term the papers "
                      "name. A broad term has many genes, so it is dark in any literature: a dark "
                      "dot says the papers touch the term, not that the term matters more.")
    return m


def go_term_view(name: str, go_id: str) -> dict:
    """One GO term of the knowledge base (knowledge_base.browse.go_term)."""
    _require(name)
    try:
        t = browse.go_term(name, go_id)
    except browse.NoGoMap as e:
        try:
            browse.go_map(name)
        except browse.NoGoMap:
            raise Refused("kb_go_unavailable", str(e), 409, {"name": name}) from None
        raise Refused("kb_go_term_not_found", str(e), 404, {"name": name, "go_id": go_id}) from None
    for g in t["genes"]:
        g["label"] = EVIDENCE_WORDS.get(g["evidence"], g["evidence"]) if g["evidence"] else None
    shown = len(t["genes"])
    t["say"] = (f"{_n(t['genes_annotated'], 'gene')} annotated to it; the papers name "
                f"{t['genes_named']:,} of them."
                + (f" The {shown:,} named in the most papers are listed."
                   if shown < t["genes_named"] else ""))
    t["cluster_say"] = (f"In cluster {t['cluster']}." if t["cluster"] is not None
                        else "Outside every cluster.")
    return t
