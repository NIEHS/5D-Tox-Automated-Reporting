import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { Given, ReferenceToValidate, ValidationView, VerdictToGive } from '../references'
import { refusal } from './respond'

/**
 * Validating the references (D7). A report with two references and three
 * citing sentences, in the backend's words (ui_api.reference_validation);
 * the mock keeps the verdicts a test gives and counts as the backend does.
 */

export const REFERENCES_REPORT = 'DTXSID6020430'
export const REFERENCES_MEMBER = 'DTXSID6020430_rat'
export const REFERENCES_UNCHECKED = 'DTXSID9000001'

const SAYS = {
  what_say:
    "The citation check settles what a program can: every citation names a recorded source, its entry is complete, its DOI is registered or its address answers. Two things it does not judge are a person's to say, here, for every reference the report lists.",
  identity_say: 'The reference: the entry describes the work its DOI or address leads to. Open the link and compare the authors, year, title, journal and pages.',
  support_say:
    'Each sentence that cites it: the source supports the sentence. Compare the sentence with the statements taken from the paper and, where it matters, with the paper itself.',
  chemical_say:
    'A source gathered for the Background, or added by a person, is searched for the names of the test article: in its entry and in the text the writer was given of it. A source that names it nowhere may still be rightly cited, or may be about another chemical: a program cannot tell, so the question is asked here, and either answer says why.',
  holds_say:
    "A verdict holds while what it was given on stands: a reference's while its entry reads the same, a sentence's while that sentence is still printed citing that source. A sentence written again in other words is asked again.",
}

const none = (): Given => ({ state: 'not_given' })

function fresh(): ReferenceToValidate[] {
  return [
    {
      n: 1,
      slug: 'smith2020',
      kind: 'paper',
      entry: 'Smith J, Doe A. Liver effects of a chlorinated benzene. Toxicol Sci. 2020;1:1-10.',
      title: 'Liver effects of a chlorinated benzene',
      url: 'https://doi.org/10.1000/smith2020',
      doi: '10.1000/smith2020',
      knowledge_base: 'baseline-2026-05',
      genes: ['CYP1A1'],
      statements: ['CYP1A1 is induced in the liver of exposed rats.'],
      identity: none(),
      sentences: [
        { id: 'aaaa000000000001', text: 'CYP1A1 induction is a known response of the liver.', ...none() },
        { id: 'aaaa000000000002', text: 'The response was also reported in the kidney.', ...none() },
      ],
      settled: false,
      rejected: false,
    },
    {
      n: 2,
      slug: 'williams1971',
      kind: 'boilerplate',
      entry: 'Williams DA. A test for differences between treatment means. Biometrics. 1971;27:103-117.',
      title: 'A test for differences between treatment means',
      url: 'https://doi.org/10.2307/2528930',
      doi: '10.2307/2528930',
      knowledge_base: null,
      genes: [],
      statements: null,
      identity: none(),
      sentences: [{ id: 'bbbb000000000001', text: 'Trends were tested by the Williams test.', ...none() }],
      settled: false,
      rejected: false,
    },
  ]
}

let references = fresh()

export function resetD7Db() {
  references = fresh()
}

/**
 * Add a source gathered for the Background that does not name the test
 * article: it carries the third question, and a model can be asked to read
 * its one citing sentence (tests of that question; the other tests keep two
 * references).
 */
export function addSourceNotNamingTheChemical() {
  references.push({
    n: 3,
    slug: 'iris1990',
    kind: 'background_source',
    entry: 'U.S. Environmental Protection Agency. IRIS Summary: 1,2-Dichlorobenzene. 1990.',
    title: 'IRIS Summary: 1,2-Dichlorobenzene',
    url: 'https://example.org/iris',
    doi: null,
    knowledge_base: null,
    genes: [],
    statements: null,
    identity: none(),
    sentences: [{ id: 'cccc000000000001', text: 'The kidney is the critical target.', ...none(), reading: null }],
    names_test_article: {
      named: false,
      by: [],
      searched: ['its entry', 'the text the writer was given of it'],
      text_on_record: true,
      say: 'Does not name the test article. Searched: its entry and the text the writer was given of it. Looked for: 1,4-Dichlorobenzene (name), 106-46-7 (CAS number), DTXSID1020431 (DTXSID).',
    },
    chemical: none(),
    reading: { allowed: true, say: null },
    settled: false,
    rejected: false,
  })
}

function plural(n: number, one: string, many: string) {
  return `${n} ${n === 1 ? one : many}`
}

function viewOf(id: string): ValidationView {
  const base = { id, kind: 'report', ...SAYS, references: [], counts: null, act: { allowed: false, say: null } }
  if (id === REFERENCES_MEMBER) {
    return {
      ...base,
      kind: 'member',
      state: 'of_report',
      report: { id: REFERENCES_REPORT },
      say: "The reference list is the report's: a study of a report prints none of its own. The references are validated on the report's page.",
    }
  }
  if (id !== REFERENCES_REPORT) {
    return {
      ...base,
      state: 'waits',
      check_state: 'not_checked',
      say: 'The references are listed by the citation check, and the citations of this report have not been checked yet. Check the citations first.',
    }
  }
  for (const r of references) {
    const states = [r.identity.state, ...r.sentences.map((s) => s.state), ...(r.chemical ? [r.chemical.state] : [])]
    r.rejected = states.includes('rejected')
    r.settled = states.every((s) => s === 'validated')
  }
  const all = references.flatMap((r) => [r.identity.state, ...r.sentences.map((s) => s.state), ...(r.chemical ? [r.chemical.state] : [])])
  const counts = {
    references: references.length,
    references_settled: references.filter((r) => r.settled).length,
    verdicts: all.length,
    validated: all.filter((s) => s === 'validated').length,
    rejected: all.filter((s) => s === 'rejected').length,
    to_give: all.filter((s) => s !== 'validated' && s !== 'rejected').length,
  }
  const say = counts.rejected
    ? `${plural(counts.rejected, 'verdict is a rejection', 'verdicts are rejections')}; ${counts.validated} of ${counts.verdicts} validated. A rejection holds publishing until what it is about is corrected.`
    : counts.to_give
      ? `${counts.validated} of ${counts.verdicts} verdicts given (${counts.references_settled} of ${plural(counts.references, 'reference', 'references')} complete). Publishing waits for the rest.`
      : `Every reference and every sentence that cites one is validated (${plural(counts.references, 'reference', 'references')}, ${counts.verdicts} verdicts).`
  return {
    ...base,
    state: counts.rejected ? 'rejected' : counts.to_give ? 'to_give' : 'complete',
    check_state: 'passed',
    say,
    check_failed_say: null,
    references: structuredClone(references),
    counts,
    act: { allowed: true, say: null },
  }
}

function target(slug: string, sentence?: string | null, question?: string | null): Given | null {
  const ref = references.find((r) => r.slug === slug)
  if (!ref) return null
  if (question === 'chemical') return ref.chemical ?? null
  return sentence ? (ref.sentences.find((s) => s.id === sentence) ?? null) : ref.identity
}

export function createD7Handlers() {
  return [
    http.get(`${API_V2}/studies/:id/references/validation`, ({ params }) => HttpResponse.json(viewOf(String(params.id)))),

    http.put(`${API_V2}/studies/:id/references/verdicts`, async ({ params, request }) => {
      const body = (await request.json()) as VerdictToGive
      if (String(params.id) !== REFERENCES_REPORT) return refusal('references_wait_for_check', 409, "A verdict can't be given now.")
      if (body.verdict === 'rejected' && !body.note?.trim()) {
        return refusal('verdict_needs_reason', 422, 'A rejection says what is wrong, so that whoever corrects it knows. State the reason, then reject.')
      }
      if (body.question === 'chemical' && !body.note?.trim()) {
        return refusal('verdict_needs_reason', 422, 'The source does not name the test article: the answer says why it is rightly cited for this chemical.')
      }
      const on = target(body.slug, body.sentence, body.question)
      if (!on) return refusal('verdict_reference_unknown', 422, "The report's reference list has no such source.")
      Object.assign(on, { state: body.verdict, verdict: body.verdict, note: body.note?.trim() || null, at: '2026-12-08T10:00:00Z', by: 'person' })
      return HttpResponse.json({ ok: true, say: 'Recorded.' })
    }),

    http.post(`${API_V2}/studies/:id/references/:slug/reading`, ({ params }) => {
      const ref = references.find((r) => r.slug === String(params.slug))
      if (!ref?.reading?.allowed) {
        return refusal('reading_not_possible', 409, 'The text of this source is not on record, so a model has nothing to read the sentences against.')
      }
      for (const s of ref.sentences) {
        s.reading = { about: 'no', why: 'The source is of “1,2-Dichlorobenzene (CASRN 95-50-1)”.', model: 'claude-haiku-4-5', at: '2026-12-14T10:00:00Z' }
      }
      return HttpResponse.json({
        ok: true,
        asked: ref.sentences.length,
        answered: ref.sentences.length,
        model: 'claude-haiku-4-5',
        say: `A model read ${ref.sentences.length} of ${ref.sentences.length} sentence against the source. Its reading is shown beside each sentence. It is a suggestion: the verdict is given by a person.`,
      })
    }),

    http.delete(`${API_V2}/studies/:id/references/verdicts/:slug`, ({ params, request }) => {
      const q = new URL(request.url).searchParams
      const on = target(String(params.slug), q.get('sentence'), q.get('question'))
      if (!on || on.state === 'not_given') return refusal('verdict_not_given', 404, 'There is no verdict to take back. It may already have been taken back.')
      for (const key of ['verdict', 'note', 'at', 'by'] as const) delete on[key]
      on.state = 'not_given'
      return HttpResponse.json({ ok: true, say: 'The verdict is taken back.' })
    }),
  ]
}
