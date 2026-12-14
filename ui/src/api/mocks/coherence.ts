import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { CoherenceFinding, CoherenceView } from '../coherence'
import { refusal } from './respond'

/**
 * The check that a report's sections agree with each other. Every study
 * answers "not checked" until a test says what the next check finds
 * (setCoherenceFindings); the mock keeps the answers a test gives.
 */

const WHAT =
  "A report is written by several hands, and a person's change stands over a model's text, so two sections can come to state one finding differently. A language model reads the report as printed and lists the pairs of statements that cannot both be true as written. Only statements found word for word in the report are listed. Each finding is settled by a person: the text is changed and the check run again, or the answer says why the two stand."

export const COHERENCE_FINDING: CoherenceFinding = {
  id: 'f000000000000001',
  a: { section: 'Summary', quote: 'Liver weight increased in males at 150 ppm.' },
  b: { section: 'Organ Weights', quote: 'Absolute liver weight was decreased in males at 150 ppm.' },
  why: 'One states an increase and the other a decrease of the same weight, sex and dose.',
  answer: null,
}

let next: CoherenceFinding[] = []
const checked = new Map<string, CoherenceFinding[]>()

export function resetCoherenceDb() {
  next = []
  checked.clear()
}

/** What the next check of any study finds. */
export function setCoherenceFindings(findings: CoherenceFinding[]) {
  next = structuredClone(findings)
}

function viewOf(id: string): CoherenceView {
  const found = checked.get(id)
  const base = { id, kind: 'study', what_say: WHAT, act: { allowed: true, say: null } }
  if (!found) return { ...base, state: 'not_checked', say: "The report's sections have not been checked against each other.", findings: [] }
  if (found.length === 0) return { ...base, state: 'agrees', say: 'The check found no two statements that contradict each other.', findings: [], sections_read: 12, dropped: 0 }
  const open = found.filter((f) => !f.answer).length
  return {
    ...base,
    state: 'disagrees',
    say: `The check found ${found.length} pair${found.length === 1 ? '' : 's'} of statements that contradict each other; ${open} ${open === 1 ? 'has' : 'have'} no answer.${open ? ' Publishing waits for each.' : ' Each is answered.'}`,
    findings: structuredClone(found),
    checked_at: '2026-12-14T10:00:00Z',
    model: 'claude-sonnet-4-6',
    sections_read: 12,
    dropped: 0,
  }
}

export function createCoherenceHandlers() {
  return [
    http.get(`${API_V2}/studies/:id/coherence`, ({ params }) => HttpResponse.json(viewOf(String(params.id)))),

    http.post(`${API_V2}/studies/:id/coherence/check`, ({ params }) => {
      checked.set(String(params.id), structuredClone(next))
      return HttpResponse.json({ ok: true, findings: next.length, sections: 12, say: `12 sections were read. ${next.length ? `${next.length} pair of statements contradict each other.` : 'No two statements contradict each other.'}` })
    }),

    http.put(`${API_V2}/studies/:id/coherence/findings/:finding/answer`, async ({ params, request }) => {
      const body = (await request.json()) as { note?: string }
      const finding = checked.get(String(params.id))?.find((f) => f.id === String(params.finding))
      if (!body.note?.trim()) return refusal('coherence_answer_needs_reason', 422, 'The answer says why the two statements stand as written.')
      if (!finding) return refusal('coherence_finding_unknown', 422, 'The last check has no such finding.')
      finding.answer = { note: body.note.trim(), at: '2026-12-14T10:05:00Z', by: 'person' }
      return HttpResponse.json({ ok: true, say: 'Recorded: the two statements stand as written.' })
    }),

    http.delete(`${API_V2}/studies/:id/coherence/findings/:finding/answer`, ({ params }) => {
      const finding = checked.get(String(params.id))?.find((f) => f.id === String(params.finding))
      if (!finding?.answer) return refusal('coherence_answer_not_given', 404, 'There is no answer to take back.')
      finding.answer = null
      return HttpResponse.json({ ok: true, say: 'The answer is taken back.' })
    }),
  ]
}
