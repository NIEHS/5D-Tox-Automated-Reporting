import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { FactsStatement, FactsView } from '../facts'
import type { ErrorEnvelope } from '../types'
import FACTS_MISSING from './fixtures/m4/facts.missing.json'
import FACTS_PENDING from './fixtures/m4/facts.pending.json'
import FACTS_REPORT from './fixtures/m4/facts.report.json'
import FACTS_STATED from './fixtures/m4/facts.stated.json'

/**
 * The Study facts page (M4). The answers are real ones, taken from the
 * backend: a study whose facts workbook was taken by the file check, one with
 * nothing stated, one whose workbook was brought in and not checked yet, and
 * a report over several studies (which states no facts of its own).
 */

export const FACTS_BY_ID: Record<string, FactsView> = {
  DTXSID6020430_rat: { ...(FACTS_STATED as unknown as FactsView), id: 'DTXSID6020430_rat' },
  DTXSID9000001: { ...(FACTS_MISSING as unknown as FactsView), id: 'DTXSID9000001' },
  DTXSID50469320: { ...(FACTS_PENDING as unknown as FactsView), id: 'DTXSID50469320' },
  DTXSID6020430: FACTS_REPORT,
}

/** What the page saved, for the tests to read. */
export const SAVED: { id: string; statement: FactsStatement }[] = []

const NOT_FOUND = (id: string): ErrorEnvelope['error'] => ({
  code: 'study_not_found',
  status: 404,
  message: `no session ${id}`,
  say: `There is no study ${id}. It may have been deleted.`,
  fix: 'M1',
  details: {},
})

export function createM4Handlers() {
  return [
    http.get(`${API_V2}/studies/:id/facts`, ({ params }) => {
      const id = String(params.id)
      const view = FACTS_BY_ID[id]
      if (!view) return HttpResponse.json({ error: NOT_FOUND(id) }, { status: 404 })
      return HttpResponse.json(view)
    }),
    http.put(`${API_V2}/studies/:id/facts`, async ({ params, request }) => {
      const id = String(params.id)
      const view = FACTS_BY_ID[id]
      const sent = (await request.json()) as FactsStatement
      if (!view?.form) return HttpResponse.json({ error: NOT_FOUND(id) }, { status: 404 })
      if (sent.fields.dosingDays !== null && sent.fields.dosingDays !== undefined && Number(sent.fields.dosingDays) > 365) {
        const problems = 'Number of dosing days: a whole number of days between 1 and 365 is needed.'
        const body: ErrorEnvelope = {
          error: {
            code: 'study_facts_invalid',
            status: 422,
            message: 'the study design refused',
            say: `The study facts were not saved: ${problems}`,
            fix: null,
            details: { problems, items: [problems] },
          },
        }
        return HttpResponse.json(body, { status: 422 })
      }
      SAVED.push({ id, statement: sent })
      const form = {
        ...view.form,
        fields: view.form.fields.map((f) => ({ ...f, value: sent.fields[f.key] ?? null })),
        details: view.form.details.map((d) => ({ ...d, value: sent.details[d.key] ?? null })),
      }
      return HttpResponse.json({ id, changed: true, say: 'Saved: the study facts are stated.', view: { ...view, form } })
    }),
  ]
}
