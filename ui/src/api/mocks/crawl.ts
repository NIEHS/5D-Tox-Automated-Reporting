import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import { NAME, type CrawlPageView, type KnowledgeBase, type PlannedStage, type QueryView, type TextCheck } from '../crawl'
import type { ErrorEnvelope } from '../types'

/**
 * The Crawl queries pages. CONSTRUCTED in the backend's shape and words
 * (ui_api.crawl): two queries (one a crawl can read, one it cannot) and three
 * knowledge bases (the finished default, a finished one, one whose crawl
 * stopped). The mock keeps what is saved and what is started, and refuses as
 * the backend does: a save over a text saved meanwhile, a name in use, a text
 * that is not a query, a test article beside genes.
 */

export const QUERY_BASELINE = 'baseline'
export const QUERY_BROKEN = 'broken'
export const KB_DEFAULT = 'baseline-2026-05'
export const KB_OTHER = 'baseline-2026-11'
export const KB_STOPPED = 'baseline-try'

export const BASELINE_TEXT = `format: 1
description: Toxicogenomics of the liver and the kidney.
crawls:
  - name: toxicogenomics
    seeds: ['DOI:10.1/a', 'DOI:10.1/b']
    searches: [{query: toxicogenomics dose response, limit: 50}]
extract:
  system: Read the paper.
  fields:
    - {name: claims, type: list, describe: the findings}
    - {name: genes, type: list, describe: genes named}
consensus: {field: genes, by: organs, strong: 3, moderate: 2}
`
const BROKEN_TEXT = 'format: 1\ndescription: Started and left.\ncrawls: []\n'
const FORMAT = 'Format 1 (every key optional unless marked):\n\n    format: 1    # required\n    crawls:      # required, at least one\n'
const NAME_RULE = "letters, digits, '.', '_', '-'; at most 64 characters"
const SENT =
  "A crawl sends the query's searches to Semantic Scholar, a public service, and sends each paper it finds to a language model. A query is broadly scoped: it never names a test article beside genes, and never holds a study's own results."
const TIED =
  'The crawl query names a test article (bpaf) and also genes (NFE2L2). Its searches go to Semantic Scholar, a public service, and together they would tie those genes to the study. A crawl is broadly scoped and names no test article; a crawl about a test article is kept separate and names no genes. Take one or the other out.'

/** A stand-in for the backend's hash: equal texts, equal hashes. */
export function hashOf(text: string): string {
  let h = 0
  for (let i = 0; i < text.length; i++) h = (Math.imul(h, 31) + text.charCodeAt(i)) | 0
  return `h${h}:${text.length}`
}

function envelope(code: string, status: number, say: string, details: Record<string, unknown> = {}): Response {
  const body: ErrorEnvelope = { error: { code, status, message: code, say, fix: null, details } }
  return HttpResponse.json(body, { status })
}

function checkOf(text: string): TextCheck {
  if (!/^format: 1$/m.test(text) || /^crawls: \[\]$/m.test(text) || !/^crawls:/m.test(text)) {
    return {
      valid: false,
      problem:
        "The crawl query can't be used: a query needs at least one crawl. The query's text is YAML; the details say where it does not have the form the crawl reads.",
      plan: [],
    }
  }
  const has = (key: string) => new RegExp(`^${key}:`, 'm').test(text)
  const stage = (s: string, label: string, runs: boolean, say: string): PlannedStage => ({
    stage: s,
    label,
    runs,
    say: runs ? say : 'Skipped: the query has no section for it.',
  })
  const plan = [
    stage('crawl', 'Find the papers', true, '1 crawl, from 2 seed papers and 1 search. Sent to Semantic Scholar; each crawl follows the citations of the papers it keeps.'),
    stage('extract', 'Read each paper', has('extract'), 'A language model reads each paper for 2 fields.'),
    stage('consensus', 'Count what the papers agree on', has('consensus'), 'Counts the values of “genes” across the papers.'),
    stage('follow_on', 'Find more papers from what was counted', has('follow_on'), '1 follow-on crawl, from what the papers agree on or from what the query states.'),
    stage('annotate', 'Fetch the annotations', has('annotate'), 'Fetches GO terms from their public sources.'),
    stage('build', 'Build the database', true, "Builds the knowledge base's database from everything found."),
  ]
  if (/BPAF/.test(text) && /NFE2L2/.test(text)) return { valid: false, problem: TIED, plan }
  return { valid: true, problem: null, plan }
}

interface Kept {
  text: string
  archived: { entry: string; replaced_at: string; text: string }[]
}

interface Db {
  queries: Record<string, Kept>
  kbs: KnowledgeBase[]
  kbHash: Record<string, string>
  default: string | null
}

const RAN = (stage: string, label: string, counts: string[] = []) => ({ stage, label, status: 'ran', status_say: 'Done', detail: '', counts })

function start(): Db {
  const finished = (name: string, isDefault: boolean): KnowledgeBase => ({
    name,
    state: 'finished',
    say: 'Finished. It is never changed, and its name is never used again.',
    default: isDefault,
    query: { name: QUERY_BASELINE, saved_text_is_its: true },
    started: '2026-05-01T09:00:00+00:00',
    finished: '2026-05-05T17:30:00+00:00',
    stages: [RAN('crawl', 'Find the papers', ['16 crawls', '4961 papers']), RAN('extract', 'Read each paper', ['4961 papers']), RAN('build', 'Build the database')],
    holds: ['claims', 'genes', 'go', 'organs', 'papers', 'pathways'],
    lacking: [],
    tables: { papers: 4961, paper_claims: 9727, genes: 22194 },
    note: '',
    acts: {
      resume: { allowed: false, say: 'It is finished.' },
      make_default: isDefault ? { allowed: false, say: 'It is the default already.' } : { allowed: true, say: null },
    },
  })
  return {
    queries: {
      [QUERY_BASELINE]: { text: BASELINE_TEXT, archived: [] },
      [QUERY_BROKEN]: { text: BROKEN_TEXT, archived: [] },
    },
    kbs: [
      finished(KB_DEFAULT, true),
      finished(KB_OTHER, false),
      {
        name: KB_STOPPED,
        state: 'stopped',
        say: 'Unfinished, so no report reads it. The stage “Find the papers” could not run: Semantic Scholar unreachable: ConnectTimeout.',
        default: false,
        query: { name: QUERY_BASELINE, saved_text_is_its: true },
        started: '2026-12-01T10:00:00+00:00',
        finished: null,
        stages: [
          { stage: 'crawl', label: 'Find the papers', status: 'could_not_run', status_say: 'Could not run', detail: 'Semantic Scholar unreachable: ConnectTimeout', counts: [] },
          { stage: 'build', label: 'Build the database', status: 'not_run', status_say: 'Not reached', detail: 'after crawl', counts: [] },
        ],
        holds: [],
        lacking: ['claims', 'genes', 'go', 'papers', 'pathways'],
        tables: {},
        note: '',
        acts: {
          resume: { allowed: true, say: 'Continues from what was already fetched and read.' },
          make_default: { allowed: false, say: 'Only a finished knowledge base can be the default.' },
        },
      },
    ],
    kbHash: { [KB_DEFAULT]: hashOf(BASELINE_TEXT), [KB_OTHER]: hashOf(BASELINE_TEXT), [KB_STOPPED]: hashOf(BASELINE_TEXT) },
    default: KB_DEFAULT,
  }
}

let db = start()

/** Forget everything saved and started in the mock; called between tests. */
export function resetCrawlDb(): void {
  db = start()
}

function kbsOf(query: string | null): KnowledgeBase[] {
  return db.kbs
    .filter((k) => query === null || k.query.name === query)
    .map((k) => {
      const kept = k.query.name ? db.queries[k.query.name] : undefined
      const same = kept ? hashOf(kept.text) === db.kbHash[k.name] : null
      const resume =
        k.state === 'stopped' && same === false
          ? {
              allowed: false,
              say: `It was started from an earlier text of ${k.query.name}, and a crawl is resumed only from the text it was started from. Start a crawl of the saved text under a new name.`,
            }
          : k.acts.resume
      const isDefault = k.name === db.default
      const makeDefault = isDefault ? { allowed: false, say: 'It is the default already.' } : k.state === 'finished' ? { allowed: true, say: null } : k.acts.make_default
      return { ...k, default: isDefault, query: { ...k.query, saved_text_is_its: same }, acts: { resume, make_default: makeDefault } }
    })
}

function pageView(): CrawlPageView {
  const kbs = kbsOf(null)
  return {
    queries: Object.entries(db.queries).map(([name, kept]) => {
      const check = checkOf(kept.text)
      return {
        name,
        description: /^description: (.*)$/m.exec(kept.text)?.[1] ?? '',
        usable: check.valid,
        problem: check.valid ? null : 'a query needs at least one crawl',
        knowledge_bases: kbs.filter((k) => k.query.name === name).map((k) => k.name),
      }
    }),
    knowledge_bases: kbs,
    default: db.default,
    default_say: db.default
      ? `A report whose definition names no knowledge base reads ${db.default}.`
      : 'No knowledge base is the default: a report whose definition names none has no literature to ground its gene-level interpretation.',
    running: kbs.some((k) => k.state === 'running'),
    name_rule: NAME_RULE,
    sent_say: SENT,
    not_built:
      "Which knowledge base one study's report reads is named in that report's definition; this page sets only the default. A running crawl cannot be stopped from here, and an unfinished knowledge base cannot be removed from here.",
  }
}

function queryView(name: string): QueryView {
  const kept = db.queries[name]!
  const check = checkOf(kept.text)
  const kbs = kbsOf(name)
  return {
    name,
    text: kept.text,
    hash: hashOf(kept.text),
    check,
    archived: [...kept.archived].reverse().map(({ entry, replaced_at }) => ({ entry, replaced_at })),
    knowledge_bases: kbs,
    names_taken: db.kbs.map((k) => k.name).sort(),
    running: kbs.some((k) => k.state === 'running'),
    format: FORMAT,
    name_rule: NAME_RULE,
    sent_say: SENT,
    acts: { run: check.valid ? { allowed: true, say: null } : { allowed: false, say: "The saved text can't be run until what is wrong with it is corrected." } },
  }
}

function notFound(name: string): Response {
  return envelope('crawl_query_not_found', 404, `There is no crawl query named ${name}. Choose one from the list of crawl queries.`, { name })
}

function badName(name: string, what: string): Response {
  return envelope(
    'crawl_name_invalid',
    422,
    `“${name}” can't be the name of a ${what}. A name has letters, digits, '.', '_' and '-', starts with a letter or a digit, and is at most 64 characters long.`,
    { name, what },
  )
}

function lineDiff(from: string, to: string): string {
  const a = from.split('\n')
  const b = new Set(to.split('\n'))
  const kept = new Set(a)
  const out = ['--- current', '+++ proposed']
  for (const line of a) if (!b.has(line)) out.push(`-${line}`)
  for (const line of to.split('\n')) if (!kept.has(line)) out.push(`+${line}`)
  return out.join('\n') + '\n'
}

export function createCrawlHandlers() {
  return [
    http.get(`${API_V2}/crawl-queries`, () => HttpResponse.json(pageView())),

    http.get(`${API_V2}/crawl-queries/:name`, ({ params }) => {
      const name = String(params.name)
      return db.queries[name] ? HttpResponse.json(queryView(name)) : notFound(name)
    }),

    http.post(`${API_V2}/crawl-queries/:name/check`, async ({ params, request }) => {
      const { text } = (await request.json()) as { text: string }
      return HttpResponse.json({ name: String(params.name), hash: hashOf(text), ...checkOf(text) })
    }),

    http.put(`${API_V2}/crawl-queries/:name`, async ({ params, request }) => {
      const name = String(params.name)
      const body = (await request.json()) as { text: string; read_hash?: string | null; new?: boolean }
      if (!NAME.test(name)) return badName(name, 'crawl query')
      const kept = db.queries[name]
      if (body.new && kept) {
        return envelope('crawl_query_exists', 409, `A crawl query named ${name} exists already. Nothing was saved. Choose another name, or open that query and edit it.`, { name })
      }
      if (!body.new) {
        if (!kept) return notFound(name)
        if (body.read_hash !== hashOf(kept.text)) {
          return envelope(
            'crawl_query_changed',
            409,
            `The saved text of ${name} changed after this page read it: it was saved from another window, or by someone else. Nothing was saved, and the text in the editor is kept. Compare it with the saved text before saving again.`,
            { name },
          )
        }
        if (kept.text === body.text) return HttpResponse.json({ name, changed: false, say: 'Nothing was changed.', view: queryView(name) })
      }
      const check = checkOf(body.text)
      if (!check.valid) {
        const tied = check.problem === TIED
        return envelope(tied ? 'crawl_query_ties_article_to_genes' : 'crawl_query_invalid', 422, check.problem ?? '', {})
      }
      if (kept) {
        const n = kept.archived.length + 1
        kept.archived.push({ entry: `2026-12-04T10-0${n}-00+00-00.yaml`, replaced_at: `2026-12-04T10:0${n}:00+00:00`, text: kept.text })
        kept.text = body.text
      } else {
        db.queries[name] = { text: body.text, archived: [] }
      }
      return HttpResponse.json({
        name,
        changed: true,
        say: body.new ? `Saved as the new query ${name}.` : 'Saved. The text it replaced is kept under Earlier texts.',
        view: queryView(name),
      })
    }),

    http.get(`${API_V2}/crawl-queries/:name/archived/:entry`, ({ params }) => {
      const name = String(params.name)
      const kept = db.queries[name]
      const old = kept?.archived.find((a) => a.entry === String(params.entry))
      if (!kept || !old) {
        return envelope('crawl_archived_not_found', 404, `The query ${name} has no archived text ${String(params.entry)}.`, {})
      }
      return HttpResponse.json({ name, entry: old.entry, text: old.text, diff: lineDiff(old.text, kept.text) })
    }),

    http.post(`${API_V2}/crawl-queries/:name/proposal`, async ({ request }) => {
      const body = (await request.json()) as { request: string; text: string; earlier: unknown[] }
      const asked = body.request.trim()
      if (!asked) return envelope('crawl_request_empty', 422, 'Nothing was asked. Say what the query should find, add or leave out.')
      if (/no answer/.test(asked)) {
        return envelope(
          'crawl_agent_unavailable',
          502,
          'The language model that proposes edits gave no answer (ConnectionError). Nothing was changed. The text can still be edited by hand; try the request again in a minute.',
        )
      }
      if (/nonsense/.test(asked)) {
        return HttpResponse.json({
          request: asked,
          explanation: '',
          text: body.text,
          diff: '',
          changed: false,
          check: {
            valid: false,
            problem:
              "The model's answer was not a query a crawl can read (the reply held no <query> block), so there is no proposal to take. Ask again, in other words.",
            plan: [],
          },
        })
      }
      if (/\?$/.test(asked)) {
        return HttpResponse.json({ request: asked, explanation: 'The query has one crawl.', text: body.text, diff: '', changed: false, check: checkOf(body.text) })
      }
      const text = body.text.replace(/limit: 50\}\]/, `limit: 50}, {query: ${asked}, limit: 25}]`)
      return HttpResponse.json({
        request: asked,
        explanation: `Added a search for “${asked}” to the toxicogenomics crawl. Earlier turns seen: ${body.earlier.length}.`,
        text,
        diff: lineDiff(body.text, text),
        changed: text !== body.text,
        check: checkOf(text),
      })
    }),

    http.post(`${API_V2}/crawl-queries/:name/crawls`, async ({ params, request }) => {
      const query = String(params.name)
      const body = (await request.json()) as { name: string; resume?: boolean; read_hash?: string | null }
      const kept = db.queries[query]
      if (!NAME.test(body.name)) return badName(body.name, 'knowledge base')
      if (!kept) return notFound(query)
      if (body.read_hash && body.read_hash !== hashOf(kept.text)) {
        return envelope(
          'crawl_text_not_saved',
          409,
          `A crawl runs the saved text of a query, and the saved text of ${query} is not the one this page shows. Nothing was started. Read the saved text again, or save the text in the editor, then start the crawl.`,
          { name: query },
        )
      }
      const existing = db.kbs.find((k) => k.name === body.name)
      if (existing && !(body.resume && existing.state !== 'finished' && existing.state !== 'running')) {
        return envelope(
          existing.state === 'running' ? 'crawl_running' : 'knowledge_base_name_taken',
          409,
          existing.state === 'running'
            ? `A crawl into ${body.name} is running already. Wait for it to finish; its progress is in the knowledge base's record.`
            : `A knowledge base named ${body.name} exists already. A finished one is never replaced, and an unfinished one is resumed only from the query text it was started from. Choose a new name, or resume it.`,
          { name: body.name },
        )
      }
      const running: KnowledgeBase = {
        name: body.name,
        state: 'running',
        say: 'Its crawl is running: finding the papers (0 crawls finished so far). This stage can take hours.',
        default: false,
        query: { name: query, saved_text_is_its: true },
        started: '2026-12-04T11:00:00+00:00',
        finished: null,
        stages: [],
        holds: [],
        lacking: ['claims', 'genes', 'go', 'papers', 'pathways'],
        tables: {},
        note: '',
        acts: { resume: { allowed: false, say: 'Its crawl is running.' }, make_default: { allowed: false, say: 'Only a finished knowledge base can be the default.' } },
      }
      db.kbs = [...db.kbs.filter((k) => k.name !== body.name), running]
      db.kbHash[body.name] = hashOf(kept.text)
      return HttpResponse.json(
        {
          started: true,
          query,
          name: body.name,
          resumed: Boolean(body.resume),
          say: `The crawl into ${body.name} was ${body.resume ? 'resumed' : 'started'}. It runs in the background; this page shows each stage as it finishes.`,
          view: queryView(query),
        },
        { status: 202 },
      )
    }),

    http.get(`${API_V2}/knowledge-bases/:name/default`, ({ params }) => {
      const name = String(params.name)
      return HttpResponse.json({
        name,
        default_now: db.default,
        studies: ['DTXSID6020430', 'DTXSID9000001'],
        say: `2 studies on this machine name no knowledge base in their report definition, so read the default (now ${db.default}). From the next Process of each, the gene-level interpretation is written again from ${name}, and the sections written from the old one wait to be accepted again before publishing. Nothing changes until a study is processed.`,
      })
    }),

    http.put(`${API_V2}/knowledge-bases/default`, async ({ request }) => {
      const { name } = (await request.json()) as { name: string }
      const before = db.default
      db.default = name
      return HttpResponse.json({ default: name, changed: before !== name, say: `${name} is now the default (it was ${before}).`, view: pageView() })
    }),
  ]
}
