import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { KbComparison, KbOverview, PaperDetail, PaperRow } from '../kbBrowse'
import type { ErrorEnvelope } from '../types'
import { KB_DEFAULT, KB_OTHER, KB_STOPPED } from './crawl'

/**
 * Looking at a knowledge base. CONSTRUCTED in the backend's shape and words
 * (ui_api.kb_browse): the default knowledge base with six papers, and a newer
 * one that dropped a paper and gained two. The mock filters, sorts and pages
 * its papers as the backend does.
 */

type Paper = PaperRow & { abstract: string | null; claimsText: string[]; values: Record<string, string[]>; cites: string[] }

const paper = (
  id: string,
  title: string,
  year: number | null,
  source: string,
  score: number | null,
  claims: string[],
  values: Record<string, string[]> = {},
  cites: string[] = [],
  extra: Partial<Paper> = {},
): Paper => ({
  paper_id: id,
  title,
  year,
  venue: 'Toxicological Sciences',
  doi: `10.1000/${id}`,
  citation_count: 10,
  relevance_score: score,
  is_seed: false,
  is_review: false,
  source,
  claims: claims.length,
  abstract: `Abstract of ${title}.`,
  claimsText: claims,
  values,
  cites,
  ...extra,
})

const BASE: Paper[] = [
  paper('p1', 'Liver transcriptomics of a solvent', 2021, 'toxicogenomics', 0.92, ['The solvent induces Cyp1a1 in liver.', 'Effects are dose dependent.'], { genes: ['CYP1A1'], organs: ['liver'] }, ['p2'], { is_seed: true, citation_count: 120 }),
  paper('p2', 'Kidney transporters and toxicity', 2019, 'toxicogenomics', 0.55, ['Transporters mediate renal injury.'], { genes: ['SLC22A6'], organs: ['kidney'] }),
  paper('p3', 'A review of dose response modeling', 2023, 'toxicogenomics', 0.31, [], {}, ['p1'], { is_review: true }),
  paper('p4', 'Cardiac gene expression after exposure', 2020, 'heart', 0.44, ['Nppa rises with dose.'], { genes: ['NPPA'], organs: ['heart'] }),
  paper('p5', 'Heart failure markers', 2018, 'heart', 0.38, ['Nppb marks injury.'], { genes: ['NPPB', 'NPPA'], organs: ['heart'] }),
  paper('p6', 'An old paper with nothing on record', null, 'heart', 0.33, [], {}, [], { doi: null, abstract: null }),
]
const NEWER: Paper[] = [
  ...BASE.filter((p) => p.paper_id !== 'p6'),
  paper('p7', 'Kidney injury molecule in rats', 2025, 'kidney', 0.71, ['Havcr1 rises early.'], { genes: ['HAVCR1'], organs: ['kidney'] }),
  paper('p8', 'Renal lipocalin after dosing', 2025, 'kidney', 0.62, ['Lcn2 tracks injury.'], { genes: ['LCN2', 'HAVCR1'], organs: ['kidney'] }),
]
const PAPERS: Record<string, Paper[]> = { [KB_DEFAULT]: BASE, [KB_OTHER]: NEWER }

function envelope(code: string, status: number, say: string): Response {
  const body: ErrorEnvelope = { error: { code, status, message: code, say, fix: null, details: {} } }
  return HttpResponse.json(body, { status })
}

function refusedKb(name: string): Response | null {
  if (PAPERS[name]) return null
  if (name === KB_STOPPED) {
    return envelope(
      'knowledge_base_unfinished',
      409,
      `The knowledge base ${name} is not finished: its crawl did not run every stage (crawl, build), so it is not used for any report. Resume its crawl where its sources can be reached.`,
    )
  }
  return envelope('knowledge_base_unknown', 404, `There is no knowledge base named ${name}. Choose one from the list of knowledge bases, or run a crawl to make it.`)
}

const n = (count: number, one: string, many = `${one}s`) => `${count.toLocaleString('en-US')} ${count === 1 ? one : many}`

function topValues(papers: Paper[], field: string) {
  const counts = new Map<string, number>()
  for (const p of papers) for (const v of p.values[field] ?? []) counts.set(v, (counts.get(v) ?? 0) + 1)
  return [...counts].map(([value, count]) => ({ value, papers: count })).sort((x, y) => y.papers - x.papers || x.value.localeCompare(y.value))
}

function overview(name: string): KbOverview {
  const papers = PAPERS[name]!
  const withClaims = papers.filter((p) => p.claims > 0).length
  const claims = papers.reduce((sum, p) => sum + p.claims, 0)
  const sources = [...new Set(papers.map((p) => p.source))]
  const years = [...new Set(papers.map((p) => p.year).filter((y): y is number => y !== null))].sort()
  const bins = Array.from({ length: 10 }, (_, i) => ({
    from: i / 10,
    to: (i + 1) / 10,
    papers: papers.filter((p) => p.relevance_score !== null && Math.min(Math.floor(p.relevance_score * 10), 9) === i).length,
  }))
  const unread = papers.length - withClaims
  return {
    name,
    say: `${name} holds ${n(papers.length, 'paper')} from ${n(sources.length, 'crawl')} of the query baseline, and ${n(claims, 'claim')} read out of ${n(withClaims, 'paper')}.`,
    tiles: [
      { key: 'papers', label: 'Papers', value: papers.length, say: '1 seed paper; 1 review.' },
      { key: 'with_claims', label: 'Papers with claims', value: withClaims, say: `${Math.round((100 * withClaims) / papers.length)}% of the papers.` },
      { key: 'claims', label: 'Claims', value: claims, say: 'Statements a language model read out of the papers.' },
      { key: 'citation_edges', label: 'Citations between its papers', value: 2, say: 'How the crawl went from one paper to the next.' },
    ],
    notice: unread > 0 ? [`${n(unread, 'paper')} (${Math.round((100 * unread) / papers.length)}%) have no claim: nothing was read out of them.`] : [],
    query: { name: 'baseline' },
    default: name === KB_DEFAULT,
    finished: '2026-05-05',
    others: Object.keys(PAPERS).filter((k) => k !== name),
    by_source: sources.map((source) => {
      const mine = papers.filter((p) => p.source === source)
      const seeds = mine.filter((p) => p.is_seed).length
      const read = mine.filter((p) => p.claims > 0).length
      return { source, papers: mine.length, seeds, with_claims: read, say: `${n(mine.length, 'paper')}, ${n(seeds, 'seed')}; ${n(read, 'paper')} with claims.` }
    }),
    by_year: years.map((year) => ({ year, papers: papers.filter((p) => p.year === year).length })),
    year_unknown: papers.filter((p) => p.year === null).length,
    relevance: {
      bins,
      unknown: 0,
      threshold: 0.3,
      say: "A crawl keeps a paper whose relevance score is at least 0.3, the query's threshold. 3 papers (50%) scored within 0.1 of it: the papers a small change of the threshold, or of the query's keywords, would add or drop.",
    },
    fields: ['genes', 'organs'].map((field) => {
      const top = topValues(papers, field)
      const from = papers.filter((p) => (p.values[field] ?? []).length > 0).length
      return { field, distinct: top.length, papers: from, top, say: `${n(top.length, 'different value')} of “${field}”, read out of ${n(from, 'paper')}. The most frequent, by the number of papers:` }
    }),
    evidence: [
      { evidence: 'consensus', label: 'Strong agreement', values: 1 },
      { evidence: 'single', label: 'Named in one paper', values: 3 },
    ],
    holds: ['claims', 'genes', 'go', 'organs', 'papers', 'pathways'],
  }
}

function detail(name: string, p: Paper): PaperDetail {
  const all = PAPERS[name]!
  const link = (id: string) => {
    const q = all.find((x) => x.paper_id === id)!
    return { paper_id: q.paper_id, title: q.title, year: q.year }
  }
  const cites = p.cites.filter((id) => all.some((x) => x.paper_id === id)).map(link)
  const citedBy = all.filter((x) => x.cites.includes(p.paper_id)).map((x) => link(x.paper_id))
  const { claimsText, values, cites: _cites, claims: _claims, ...row } = p
  void _cites
  void _claims
  return {
    ...row,
    name,
    reference_count: 30,
    claims: claimsText,
    values: Object.entries(values).map(([field, vs]) => ({ field, values: vs })),
    cites,
    cited_by: citedBy,
    doi_url: p.doi ? `https://doi.org/${p.doi}` : null,
    claims_say: claimsText.length === 0 ? 'No claim was read out of this paper.' : `${n(claimsText.length, 'claim')} read out of this paper.`,
    links_say: `Among the papers of ${name}: it cites ${n(cites.length, 'paper')} and is cited by ${n(citedBy.length, 'paper')}.`,
  }
}

function comparison(a: string, b: string): KbComparison {
  const pa = PAPERS[a]!
  const pb = PAPERS[b]!
  const inB = new Set(pb.map((p) => p.paper_id))
  const inA = new Set(pa.map((p) => p.paper_id))
  const shared = pa.filter((p) => inB.has(p.paper_id)).length
  const sources = [...new Set([...pa, ...pb].map((p) => p.source))]
  const side = (papers: Paper[], other: Set<string>, source: string) => {
    const mine = papers.filter((p) => p.source === source)
    return mine.length ? { papers: mine.length, shared: mine.filter((p) => other.has(p.paper_id)).length } : null
  }
  const fields = ['genes', 'organs'].map((field) => {
    const va = topValues(pa, field)
    const vb = topValues(pb, field)
    const namesA = new Set(va.map((v) => v.value))
    const namesB = new Set(vb.map((v) => v.value))
    const both = va.filter((v) => namesB.has(v.value)).length
    return {
      field,
      a: va.length,
      b: vb.length,
      shared: both,
      only_a: va.filter((v) => !namesB.has(v.value)),
      only_b: vb.filter((v) => !namesA.has(v.value)),
      say: `“${field}”: ${n(vb.length, 'value')} in ${b} against ${va.length} in ${a}; ${both} in both.`,
    }
  })
  return {
    a,
    b,
    say: `${b} holds ${n(pb.length - shared, 'paper')} that ${a} does not, and lacks ${n(pa.length - shared, 'paper')} that ${a} holds. ${n(shared, 'paper')} are in both.`,
    default: KB_DEFAULT,
    papers: { a: pa.length, b: pb.length, shared, only_a: pa.length - shared, only_b: pb.length - shared },
    by_source: sources.map((source) => ({ source, a: side(pa, inB, source), b: side(pb, inA, source) })),
    fields,
    evidence: [{ from: null, to: 'moderate', values: 1, examples: ['HAVCR1'], say: `Not counted in ${a} → Moderate agreement` }],
    tables: [
      { table: 'paper_claims', a: pa.reduce((s, p) => s + p.claims, 0), b: pb.reduce((s, p) => s + p.claims, 0) },
      { table: 'papers', a: pa.length, b: pb.length },
    ],
    query: {
      a: 'baseline',
      b: 'baseline',
      same_text: false,
      diff: `--- ${a}\n+++ ${b}\n+  - name: kidney\n`,
      say: 'They were made from different texts of the query baseline.',
    },
  }
}

const SORTS: Record<string, (p: Paper) => number | string | null> = {
  relevance: (p) => p.relevance_score,
  year: (p) => p.year,
  citations: (p) => p.citation_count,
  title: (p) => (p.title ?? '').toLowerCase(),
  claims: (p) => p.claims,
}

export function createKbBrowseHandlers() {
  return [
    http.get(`${API_V2}/knowledge-bases/:name/overview`, ({ params }) => {
      const name = String(params.name)
      return refusedKb(name) ?? HttpResponse.json(overview(name))
    }),

    http.get(`${API_V2}/knowledge-bases/:name/papers`, ({ params, request }) => {
      const name = String(params.name)
      const refused = refusedKb(name)
      if (refused) return refused
      const q = new URL(request.url).searchParams
      const term = (q.get('search') ?? '').toLowerCase()
      const other = q.get('not_in')
      const exclude = new Set((other ? PAPERS[other] ?? [] : []).map((p) => p.paper_id))
      let rows = PAPERS[name]!.filter(
        (p) =>
          (!term || `${p.title} ${p.venue} ${p.doi} ${p.claimsText.join(' ')}`.toLowerCase().includes(term)) &&
          (!q.get('source') || p.source === q.get('source')) &&
          (!q.get('year_from') || (p.year !== null && p.year >= Number(q.get('year_from')))) &&
          (!q.get('year_to') || (p.year !== null && p.year <= Number(q.get('year_to')))) &&
          (!q.get('field') || (p.values[q.get('field')!] ?? []).includes(q.get('value') ?? '')) &&
          (q.get('with_claims') === null || p.claims > 0 === (q.get('with_claims') === 'true')) &&
          (q.get('seeds') === null || p.is_seed === (q.get('seeds') === 'true')) &&
          !exclude.has(p.paper_id),
      )
      const key = SORTS[q.get('sort') ?? 'relevance'] ?? SORTS.relevance!
      const down = q.get('descending') !== 'false'
      rows = [...rows].sort((x, y) => {
        const a = key(x)
        const b = key(y)
        if (a === null) return 1
        if (b === null) return -1
        return (a < b ? -1 : a > b ? 1 : 0) * (down ? -1 : 1)
      })
      const offset = Number(q.get('offset') ?? 0)
      const limit = Number(q.get('limit') ?? 50)
      const total = rows.length
      const say = total === 0 ? 'No paper fits.' : `${n(total, 'paper')} ${total === 1 ? 'fits' : 'fit'}${other ? (total > 1 ? `; none of them is in ${other}.` : `; it is not in ${other}.`) : '.'}`
      return HttpResponse.json({
        name,
        total,
        offset,
        limit,
        say,
        rows: rows.slice(offset, offset + limit).map(({ abstract: _a, claimsText: _c, values: _v, cites: _x, ...row }) => {
          void _a
          void _c
          void _v
          void _x
          return row
        }),
      })
    }),

    http.get(`${API_V2}/knowledge-bases/:name/papers/:id`, ({ params }) => {
      const name = String(params.name)
      const refused = refusedKb(name)
      if (refused) return refused
      const p = PAPERS[name]!.find((x) => x.paper_id === String(params.id))
      return p
        ? HttpResponse.json(detail(name, p))
        : envelope('kb_paper_not_found', 404, `The knowledge base ${name} holds no paper with this id. It may have been opened from another knowledge base.`)
    }),

    http.get(`${API_V2}/knowledge-bases/:name/compare/:other`, ({ params }) => {
      const a = String(params.name)
      const b = String(params.other)
      return refusedKb(a) ?? refusedKb(b) ?? HttpResponse.json(comparison(a, b))
    }),
  ]
}
