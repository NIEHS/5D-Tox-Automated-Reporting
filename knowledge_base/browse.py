"""
knowledge_base/browse.py — reading a finished knowledge base to look at it:
what it holds, its papers one page at a time, one paper, and how two
knowledge bases differ.

A knowledge base is the product of a crawl query (ADR-0034).  These reads say
what a crawl produced, so a person can judge it before a report reads it:

  overview(name)        papers per crawl, per year, per relevance score; the
                        values extracted from the papers, most frequent first;
                        the agreement of the consensus
  papers(name, …)       the papers, filtered, sorted and paged
  facets(name, …)       the counts beside the paper list's filters
  paper(name, id)       one paper: its abstract, its claims, the values
                        extracted from it, the papers it cites and is cited by
  claims(name, …)       the claims read out of the papers, searched and paged
  value(name, f, v)     one extracted value: its papers per crawl and year,
                        the values read out of the same papers, and for a
                        gene its consensus, GO terms and pathways
  compare(a, b)         the papers the two share and the ones only one holds,
                        per crawl; the extracted values gained and lost; the
                        consensus that changed; the two query texts

Nothing here knows what a knowledge base is about.  The values extracted from
the papers are read by the name the query gave their field: the generic table
``paper_entities`` (field, value) where the database has it, and the tables of
the contract (``paper_genes``, ``paper_organs``) for a field it does not.  A
table a database lacks is left out of the answer, never assumed.

Read-only: every connection is opened read-only, and a knowledge base that is
not finished is refused by the registry (``registry.db_path``).
"""

from __future__ import annotations

from contextlib import contextmanager

import duckdb

from knowledge_base import crawl_queries, registry


class NoSuchPaper(LookupError):
    """The knowledge base holds no paper of that id."""


# The contract's tables that hold a field's values per paper, for a database
# without paper_entities (or without that field in it): field -> (table, column).
_CONTRACT_FIELDS = {"genes": ("paper_genes", "gene_symbol"), "organs": ("paper_organs", "organ")}

SORTS = {"relevance": "p.relevance_score", "year": "p.year", "citations": "p.citation_count",
         "title": "lower(p.title)", "claims": "claims"}
PAGE_MAX = 200
_BINS = 10


@contextmanager
def _open(name: str, other: str | None = None):
    """A read-only connection to ``name``'s database; ``other``'s attached as
    ``other`` (read-only) when given."""
    con = duckdb.connect(str(registry.db_path(name)), read_only=True)
    try:
        if other is not None:
            path = str(registry.db_path(other)).replace("'", "''")
            con.execute(f"ATTACH '{path}' AS other (READ_ONLY)")
        yield con
    finally:
        con.close()


def _tables(con, schema: str | None = None) -> set[str]:
    if schema is None:
        return {t for (t,) in con.execute("SHOW TABLES").fetchall()}
    return {t for (t,) in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_catalog = ?",
        [schema]).fetchall()}


def _entities_sql(con, schema: str | None = None) -> str | None:
    """A SELECT of (paper_id, field, value) over every place the database
    keeps a paper's extracted values; None when it keeps none."""
    prefix = f"{schema}." if schema else ""
    tables = _tables(con, schema)
    parts, generic = [], set()
    if "paper_entities" in tables:
        generic = {f for (f,) in con.execute(
            f"SELECT DISTINCT field FROM {prefix}paper_entities").fetchall()}
        if generic:
            parts.append(f"SELECT paper_id, field, value FROM {prefix}paper_entities")
    for field, (table, column) in _CONTRACT_FIELDS.items():
        if table in tables and field not in generic:
            parts.append(f"SELECT paper_id, '{field}' AS field, {column} AS value FROM {prefix}{table}")
    return " UNION ALL ".join(parts) if parts else None


def _threshold(manifest: dict) -> float | None:
    """The relevance threshold the query states for every crawl, if it reads."""
    import yaml
    try:
        query = yaml.safe_load((manifest.get("query") or {}).get("text") or "") or {}
        value = (query.get("crawler") or {}).get("relevance_threshold")
        return float(value) if value is not None else None
    except (yaml.YAMLError, AttributeError, TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# What a knowledge base holds
# ---------------------------------------------------------------------------

def overview(name: str, top: int = 15) -> dict:
    """What the knowledge base ``name`` holds (see the module's docstring)."""
    manifest = registry.manifest(name)
    with _open(name) as con:
        tables = _tables(con)
        has_claims = "paper_claims" in tables
        claimed = ("(SELECT DISTINCT paper_id FROM paper_claims)" if has_claims
                   else "(SELECT NULL AS paper_id WHERE false)")
        row = con.execute(f"""
            SELECT count(*), count(*) FILTER (WHERE is_seed), count(*) FILTER (WHERE is_review),
                   count(*) FILTER (WHERE abstract IS NOT NULL AND abstract <> ''),
                   count(*) FILTER (WHERE doi IS NULL OR doi = ''),
                   count(c.paper_id)
            FROM papers p LEFT JOIN {claimed} c ON c.paper_id = p.paper_id""").fetchone()
        counts = dict(zip(("papers", "seeds", "reviews", "with_abstract", "without_doi",
                           "with_claims"), row))
        counts["claims"] = (con.execute("SELECT count(*) FROM paper_claims").fetchone()[0]
                            if has_claims else 0)
        counts["citation_edges"] = (con.execute("SELECT count(*) FROM citation_edges").fetchone()[0]
                                    if "citation_edges" in tables else 0)

        by_source = [dict(zip(("source", "papers", "seeds", "with_claims"), r)) for r in con.execute(f"""
            SELECT p.source, count(*), count(*) FILTER (WHERE p.is_seed), count(c.paper_id)
            FROM papers p LEFT JOIN {claimed} c ON c.paper_id = p.paper_id
            GROUP BY p.source ORDER BY count(*) DESC, p.source""").fetchall()]
        order = {s: i for i, s in enumerate(manifest.get("sources") or [])}
        by_source.sort(key=lambda r: (order.get(r["source"], len(order)),))

        by_year = [{"year": y, "papers": n} for y, n in con.execute(
            "SELECT year, count(*) FROM papers WHERE year IS NOT NULL GROUP BY year ORDER BY year"
        ).fetchall()]
        year_unknown = con.execute("SELECT count(*) FROM papers WHERE year IS NULL").fetchone()[0]

        binned = dict(con.execute(f"""
            SELECT least(floor(relevance_score * {_BINS})::INTEGER, {_BINS - 1}), count(*)
            FROM papers WHERE relevance_score IS NOT NULL GROUP BY 1""").fetchall())
        relevance = {
            "bins": [{"from": i / _BINS, "to": (i + 1) / _BINS, "papers": binned.get(i, 0)}
                     for i in range(_BINS)],
            "unknown": con.execute(
                "SELECT count(*) FROM papers WHERE relevance_score IS NULL").fetchone()[0],
            "threshold": _threshold(manifest)}

        fields = []
        ents = _entities_sql(con)
        if ents:
            for field, distinct, papers in con.execute(f"""
                    SELECT field, count(DISTINCT value), count(DISTINCT paper_id)
                    FROM ({ents}) GROUP BY field ORDER BY field""").fetchall():
                values = con.execute(f"""
                    SELECT value, count(DISTINCT paper_id) AS n FROM ({ents})
                    WHERE field = ? GROUP BY value ORDER BY n DESC, value LIMIT ?""",
                                     [field, top]).fetchall()
                fields.append({"field": field, "distinct": distinct, "papers": papers,
                               "top": [{"value": v, "papers": n} for v, n in values]})

        evidence = []
        if "genes" in tables:
            evidence = [{"evidence": e, "values": n} for e, n in con.execute("""
                SELECT evidence, count(*) FROM genes WHERE evidence IS NOT NULL
                GROUP BY evidence ORDER BY count(*) DESC""").fetchall()]

    return {"name": name, "counts": counts, "by_source": by_source, "by_year": by_year,
            "year_unknown": year_unknown, "relevance": relevance, "fields": fields,
            "evidence": evidence, "holds": sorted(manifest.get("capabilities") or [])}


# ---------------------------------------------------------------------------
# The papers
# ---------------------------------------------------------------------------

def _condition(con, *, search: str = "", source: str | None = None,
               year_from: int | None = None, year_to: int | None = None,
               field: str | None = None, value: str | None = None,
               with_claims: bool | None = None, seeds: bool | None = None,
               not_in: str | None = None) -> tuple[str, list]:
    """The WHERE condition over ``papers p`` of a set of filters, with its
    parameters.  ``not_in`` reads the database attached as ``other``."""
    if (field is None) != (value is None):
        raise ValueError("a field and its value are given together")
    has_claims = "paper_claims" in _tables(con)
    where, params = ["true"], []
    term = (search or "").strip()
    if term:
        like = f"%{term}%"
        clause = "(p.title ILIKE ? OR p.venue ILIKE ? OR p.doi ILIKE ?"
        params += [like, like, like]
        if has_claims:
            clause += (" OR p.paper_id IN (SELECT paper_id FROM paper_claims "
                       "WHERE claim ILIKE ?)")
            params.append(like)
        where.append(clause + ")")
    if source is not None:
        where.append("p.source = ?")
        params.append(source)
    if year_from is not None:
        where.append("p.year >= ?")
        params.append(int(year_from))
    if year_to is not None:
        where.append("p.year <= ?")
        params.append(int(year_to))
    if field is not None:
        ents = _entities_sql(con)
        if not ents:
            where.append("false")
        else:
            where.append(f"p.paper_id IN (SELECT paper_id FROM ({ents}) "
                         "WHERE field = ? AND value = ?)")
            params += [field, value]
    if with_claims is not None:
        if has_claims:
            where.append(f"p.paper_id {'IN' if with_claims else 'NOT IN'} "
                         "(SELECT paper_id FROM paper_claims)")
        elif with_claims:
            where.append("false")
    if seeds is not None:
        where.append("coalesce(p.is_seed, false) = ?")
        params.append(bool(seeds))
    if not_in is not None:
        where.append("p.paper_id NOT IN (SELECT paper_id FROM other.papers)")
    return " AND ".join(where), params


def papers(name: str, *, search: str = "", source: str | None = None,
           year_from: int | None = None, year_to: int | None = None,
           field: str | None = None, value: str | None = None,
           with_claims: bool | None = None, seeds: bool | None = None,
           not_in: str | None = None, sort: str = "relevance", descending: bool = True,
           offset: int = 0, limit: int = 50) -> dict:
    """A page of the papers of ``name``.  ``search`` is looked for in the
    title, the venue, the DOI and the claims; ``field`` + ``value`` keep the
    papers a value was extracted from; ``not_in`` keeps the papers another
    knowledge base does not hold.  Returns ``{total, offset, limit, rows}``."""
    if sort not in SORTS:
        raise ValueError(f"papers are sorted by one of {sorted(SORTS)}, not {sort!r}")
    limit = max(1, min(int(limit), PAGE_MAX))
    offset = max(0, int(offset))
    with _open(name, not_in) as con:
        has_claims = "paper_claims" in _tables(con)
        condition, params = _condition(con, search=search, source=source, year_from=year_from,
                                       year_to=year_to, field=field, value=value,
                                       with_claims=with_claims, seeds=seeds, not_in=not_in)

        total = con.execute(f"SELECT count(*) FROM papers p WHERE {condition}", params).fetchone()[0]
        claims = ("(SELECT count(*) FROM paper_claims c WHERE c.paper_id = p.paper_id)"
                  if has_claims else "0")
        direction = "DESC" if descending else "ASC"
        columns = ("paper_id", "title", "year", "venue", "doi", "citation_count",
                   "relevance_score", "is_seed", "is_review", "source", "claims")
        rows = con.execute(f"""
            SELECT p.paper_id, p.title, p.year, p.venue, p.doi, p.citation_count,
                   p.relevance_score, coalesce(p.is_seed, false), coalesce(p.is_review, false),
                   p.source, {claims} AS claims
            FROM papers p WHERE {condition}
            ORDER BY {SORTS[sort]} {direction} NULLS LAST, p.paper_id
            LIMIT ? OFFSET ?""", params + [limit, offset]).fetchall()
    return {"name": name, "total": total, "offset": offset, "limit": limit,
            "rows": [dict(zip(columns, r)) for r in rows]}


def paper(name: str, paper_id: str) -> dict:
    """One paper of ``name``: what the database keeps of it, its claims, the
    values extracted from it by field, and the papers of this knowledge base
    it cites and is cited by."""
    with _open(name) as con:
        tables = _tables(con)
        columns = ("paper_id", "title", "year", "abstract", "venue", "doi", "citation_count",
                   "reference_count", "relevance_score", "is_seed", "is_review", "source")
        row = con.execute(f"SELECT {', '.join(columns)} FROM papers WHERE paper_id = ?",
                          [paper_id]).fetchone()
        if row is None:
            raise NoSuchPaper(f"knowledge base {name!r} holds no paper {paper_id!r}")
        out = dict(zip(columns, row))
        out["claims"] = ([c for (c,) in con.execute(
            "SELECT claim FROM paper_claims WHERE paper_id = ?", [paper_id]).fetchall()]
            if "paper_claims" in tables else [])
        values: dict[str, list[str]] = {}
        ents = _entities_sql(con)
        if ents:
            for field, value in con.execute(
                    f"SELECT DISTINCT field, value FROM ({ents}) WHERE paper_id = ? "
                    "ORDER BY field, value", [paper_id]).fetchall():
                values.setdefault(field, []).append(value)
        out["values"] = [{"field": f, "values": v} for f, v in values.items()]
        linked = {"cites": [], "cited_by": []}
        if "citation_edges" in tables:
            for key, here, there in (("cites", "source_id", "target_id"),
                                     ("cited_by", "target_id", "source_id")):
                linked[key] = [{"paper_id": i, "title": t, "year": y} for i, t, y in con.execute(f"""
                    SELECT p.paper_id, p.title, p.year FROM citation_edges e
                    JOIN papers p ON p.paper_id = e.{there}
                    WHERE e.{here} = ? ORDER BY p.year DESC NULLS LAST, p.title""",
                                                                                  [paper_id]).fetchall()]
        out.update(linked)
    return {"name": name, **out}


def facets(name: str, top: int = 12, **filters) -> dict:
    """The counts beside the filters of the paper list: how many of the
    papers the filters keep each crawl, each most frequent value of each field,
    and each choice (claims, seeds) would leave.  A filter's own counts are
    taken with that filter lifted, so the other choices of it stay visible.
    ``filters`` are those of ``papers``."""
    not_in = filters.get("not_in")
    with _open(name, not_in) as con:
        tables = _tables(con)

        def without(*keys: str) -> tuple[str, list]:
            return _condition(con, **{k: v for k, v in filters.items() if k not in keys})

        condition, params = _condition(con, **filters)
        total = con.execute(f"SELECT count(*) FROM papers p WHERE {condition}", params).fetchone()[0]

        cond, par = without("source")
        sources = [{"source": s, "papers": n} for s, n in con.execute(
            f"SELECT p.source, count(*) FROM papers p WHERE {cond} GROUP BY p.source "
            "ORDER BY count(*) DESC, p.source", par).fetchall()]

        fields = []
        ents = _entities_sql(con)
        if ents:
            cond, par = without("field", "value")
            names = [f for (f,) in con.execute(
                f"SELECT DISTINCT field FROM ({ents}) ORDER BY field").fetchall()]
            for field in names:
                values = con.execute(f"""
                    SELECT e.value, count(DISTINCT e.paper_id) AS n
                    FROM ({ents}) e JOIN papers p ON p.paper_id = e.paper_id
                    WHERE e.field = ? AND {cond}
                    GROUP BY e.value ORDER BY n DESC, e.value LIMIT ?""",
                                     [field] + par + [top]).fetchall()
                fields.append({"field": field,
                               "values": [{"value": v, "papers": n} for v, n in values]})

        cond, par = without("with_claims")
        if "paper_claims" in tables:
            with_claims = con.execute(
                f"SELECT count(*) FROM papers p WHERE {cond} AND p.paper_id IN "
                "(SELECT paper_id FROM paper_claims)", par).fetchone()[0]
        else:
            with_claims = 0
        every = con.execute(f"SELECT count(*) FROM papers p WHERE {cond}", par).fetchone()[0]

        cond, par = without("seeds")
        seeds = con.execute(
            f"SELECT count(*) FROM papers p WHERE {cond} AND coalesce(p.is_seed, false)",
            par).fetchone()[0]

        cond, par = without("year_from", "year_to")
        low, high = con.execute(
            f"SELECT min(p.year), max(p.year) FROM papers p WHERE {cond}", par).fetchone()
    return {"name": name, "total": total, "sources": sources, "fields": fields,
            "claims": {"with": with_claims, "without": every - with_claims},
            "seeds": seeds, "years": {"from": low, "to": high}}


# ---------------------------------------------------------------------------
# The claims
# ---------------------------------------------------------------------------

def claims(name: str, *, search: str = "", source: str | None = None,
           field: str | None = None, value: str | None = None,
           offset: int = 0, limit: int = 50) -> dict:
    """A page of the claims read out of the papers of ``name``, each with its
    paper.  ``search`` is looked for in the claim's own words; ``field`` +
    ``value`` keep the claims of the papers that value was read out of;
    ``source`` those of one crawl.  The most relevant papers come first.
    Returns ``{total, papers, offset, limit, rows}``."""
    limit = max(1, min(int(limit), PAGE_MAX))
    offset = max(0, int(offset))
    with _open(name) as con:
        if "paper_claims" not in _tables(con):
            return {"name": name, "total": 0, "papers": 0, "offset": offset, "limit": limit,
                    "rows": []}
        condition, params = _condition(con, source=source, field=field, value=value)
        term = (search or "").strip()
        if term:
            condition += " AND c.claim ILIKE ?"
            params.append(f"%{term}%")
        joined = f"FROM paper_claims c JOIN papers p ON p.paper_id = c.paper_id WHERE {condition}"
        total, papers_n = con.execute(
            f"SELECT count(*), count(DISTINCT c.paper_id) {joined}", params).fetchone()
        columns = ("paper_id", "claim", "title", "year", "source", "relevance_score")
        rows = con.execute(f"""
            SELECT c.paper_id, c.claim, p.title, p.year, p.source, p.relevance_score {joined}
            ORDER BY p.relevance_score DESC NULLS LAST, c.paper_id, c.claim
            LIMIT ? OFFSET ?""", params + [limit, offset]).fetchall()
    return {"name": name, "total": total, "papers": papers_n, "offset": offset, "limit": limit,
            "rows": [dict(zip(columns, r)) for r in rows]}


# ---------------------------------------------------------------------------
# One value read out of the papers
# ---------------------------------------------------------------------------

class NoSuchValue(LookupError):
    """No paper of the knowledge base has that value of that field."""


def value(name: str, field: str, value: str, top: int = 12) -> dict:
    """One value of one field (a gene, an organ, whatever the query named):
    the papers it was read out of (how many, per crawl, per year), how many
    claims those papers carry, and the values of every field most often read
    out of the same papers.  For a value of ``genes`` in a database of the
    toxicogenomics contract: its place in the consensus, its GO terms and its
    pathways."""
    with _open(name) as con:
        tables = _tables(con)
        ents = _entities_sql(con)
        if not ents:
            raise NoSuchValue(f"knowledge base {name!r} keeps no values read out of its papers")
        mine = f"(SELECT DISTINCT paper_id FROM ({ents}) WHERE field = ? AND value = ?)"
        key = [field, value]
        n = con.execute(f"SELECT count(*) FROM {mine}", key).fetchone()[0]
        if n == 0:
            raise NoSuchValue(f"no paper of {name!r} has the value {value!r} of {field!r}")

        by_source = [{"source": s, "papers": c} for s, c in con.execute(
            f"SELECT p.source, count(*) FROM papers p JOIN {mine} m USING (paper_id) "
            "GROUP BY p.source ORDER BY count(*) DESC, p.source", key).fetchall()]
        by_year = [{"year": y, "papers": c} for y, c in con.execute(
            f"SELECT p.year, count(*) FROM papers p JOIN {mine} m USING (paper_id) "
            "WHERE p.year IS NOT NULL GROUP BY p.year ORDER BY p.year", key).fetchall()]
        claims_n = (con.execute(
            f"SELECT count(*) FROM paper_claims c JOIN {mine} m USING (paper_id)", key).fetchone()[0]
            if "paper_claims" in tables else 0)

        together = []
        names = [f for (f,) in con.execute(
            f"SELECT DISTINCT field FROM ({ents}) ORDER BY field").fetchall()]
        for other in names:
            rows = con.execute(f"""
                SELECT e.value, count(DISTINCT e.paper_id) AS c
                FROM ({ents}) e JOIN {mine} m USING (paper_id)
                WHERE e.field = ? AND NOT (e.field = ? AND e.value = ?)
                GROUP BY e.value ORDER BY c DESC, e.value LIMIT ?""",
                               key + [other, field, value, top]).fetchall()
            if rows:
                together.append({"field": other, "top": [{"value": v, "papers": c} for v, c in rows]})

        out = {"name": name, "field": field, "value": value, "papers": n, "claims": claims_n,
               "by_source": by_source, "by_year": by_year, "together": together,
               "consensus": None, "go_terms": None, "pathways": None}
        if field == "genes":
            if "genes" in tables:
                row = con.execute("SELECT evidence, mention_count, organs FROM genes "
                                  "WHERE gene_symbol = ?", [value]).fetchone()
                if row:
                    out["consensus"] = {"evidence": row[0], "count": row[1],
                                        "by": list(row[2] or [])}
            if {"gene_go_terms", "go_terms"} <= tables:
                out["go_terms"] = [{"go_id": i, "go_term": t} for i, t in con.execute("""
                    SELECT DISTINCT g.go_id, t.go_term FROM gene_go_terms g
                    LEFT JOIN go_terms t USING (go_id)
                    WHERE g.gene_symbol = ? ORDER BY t.go_term, g.go_id""", [value]).fetchall()]
            if "pathways" in tables:
                out["pathways"] = [{"db": d, "id": i, "name": nm, "species": sp}
                                   for d, i, nm, sp in con.execute("""
                    SELECT DISTINCT pathway_db, pathway_id, pathway_name, species FROM pathways
                    WHERE gene_symbol = ? ORDER BY pathway_db, pathway_name, pathway_id""",
                                                                   [value]).fetchall()]
    return out


# ---------------------------------------------------------------------------
# Two knowledge bases
# ---------------------------------------------------------------------------

def compare(a: str, b: str, top: int = 10) -> dict:
    """How the knowledge base ``b`` differs from ``a``: the papers shared and
    the ones only one holds (overall and per crawl), the extracted values
    only one holds (most frequent first), the consensus that changed, the
    rows per table, and the two query texts."""
    if a == b:
        raise ValueError("a knowledge base is compared with another one")
    ma, mb = registry.manifest(a), registry.manifest(b)
    with _open(a, b) as con:
        shared = con.execute(
            "SELECT count(*) FROM papers p JOIN other.papers o USING (paper_id)").fetchone()[0]
        total_a = con.execute("SELECT count(*) FROM papers").fetchone()[0]
        total_b = con.execute("SELECT count(*) FROM other.papers").fetchone()[0]

        sources: dict[str, dict] = {}
        for side, mine, theirs in (("a", "papers", "other.papers"), ("b", "other.papers", "papers")):
            for source, n, both in con.execute(f"""
                    SELECT m.source, count(*), count(t.paper_id)
                    FROM {mine} m LEFT JOIN {theirs} t USING (paper_id)
                    GROUP BY m.source""").fetchall():
                sources.setdefault(source, {"source": source, "a": None, "b": None})[side] = {
                    "papers": n, "shared": both}
        # The crawls in the order of ``a``, then the ones only ``b`` has.
        order: dict[str, int] = {}
        for s in list(ma.get("sources") or []) + list(mb.get("sources") or []):
            order.setdefault(s, len(order))
        by_source = sorted(sources.values(), key=lambda r: (order.get(r["source"], len(order)),
                                                            str(r["source"])))

        fields = []
        ea, eb = _entities_sql(con), _entities_sql(con, "other")
        if ea or eb:
            none = "SELECT NULL AS paper_id, NULL AS field, NULL AS value WHERE false"
            ea, eb = ea or none, eb or none
            con.execute(f"""CREATE TEMP TABLE va AS SELECT field, value, count(DISTINCT paper_id) AS n
                            FROM ({ea}) GROUP BY field, value""")
            con.execute(f"""CREATE TEMP TABLE vb AS SELECT field, value, count(DISTINCT paper_id) AS n
                            FROM ({eb}) GROUP BY field, value""")
            names = [f for (f,) in con.execute(
                "SELECT DISTINCT field FROM (SELECT field FROM va UNION ALL SELECT field FROM vb) "
                "ORDER BY field").fetchall()]
            for field in names:
                na, nb, both = con.execute("""
                    SELECT (SELECT count(*) FROM va WHERE field = $f),
                           (SELECT count(*) FROM vb WHERE field = $f),
                           (SELECT count(*) FROM va JOIN vb USING (field, value) WHERE field = $f)""",
                                           {"f": field}).fetchone()

                def only(mine: str, theirs: str) -> list[dict]:
                    return [{"value": v, "papers": n} for v, n in con.execute(f"""
                        SELECT m.value, m.n FROM {mine} m
                        WHERE m.field = ? AND NOT EXISTS (
                            SELECT 1 FROM {theirs} t WHERE t.field = m.field AND t.value = m.value)
                        ORDER BY m.n DESC, m.value LIMIT ?""", [field, top]).fetchall()]
                fields.append({"field": field, "a": na, "b": nb, "shared": both,
                               "only_a": only("va", "vb"), "only_b": only("vb", "va")})

        evidence = []
        if "genes" in _tables(con) and "genes" in _tables(con, "other"):
            for was, now, n, examples in con.execute("""
                    SELECT a.evidence, b.evidence, count(*),
                           list(coalesce(a.gene_symbol, b.gene_symbol)
                                ORDER BY coalesce(a.gene_symbol, b.gene_symbol))
                    FROM (SELECT * FROM genes WHERE evidence IS NOT NULL) a
                    FULL JOIN (SELECT * FROM other.genes WHERE evidence IS NOT NULL) b
                      ON a.gene_symbol = b.gene_symbol
                    WHERE a.evidence IS DISTINCT FROM b.evidence
                    GROUP BY a.evidence, b.evidence ORDER BY count(*) DESC""").fetchall():
                evidence.append({"from": was, "to": now, "values": n, "examples": examples[:top]})

    names = sorted(set(ma.get("tables") or {}) | set(mb.get("tables") or {}))
    tables = [{"table": t, "a": (ma.get("tables") or {}).get(t), "b": (mb.get("tables") or {}).get(t)}
              for t in names]
    qa, qb = ma.get("query") or {}, mb.get("query") or {}
    ta, tb = qa.get("text") or "", qb.get("text") or ""
    return {"a": a, "b": b,
            "papers": {"a": total_a, "b": total_b, "shared": shared,
                       "only_a": total_a - shared, "only_b": total_b - shared},
            "by_source": by_source, "fields": fields, "evidence": evidence, "tables": tables,
            "query": {"a": qa.get("name"), "b": qb.get("name"),
                      "same_text": bool(ta) and ta == tb,
                      "diff": crawl_queries.diff(ta, tb, a, b) if ta and tb and ta != tb else ""}}
