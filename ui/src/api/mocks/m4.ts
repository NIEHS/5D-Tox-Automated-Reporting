import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { FactsView } from '../facts'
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
  DTXSID6020430_rat: { ...FACTS_STATED, id: 'DTXSID6020430_rat' },
  DTXSID9000001: { ...FACTS_MISSING, id: 'DTXSID9000001' },
  DTXSID50469320: { ...FACTS_PENDING, id: 'DTXSID50469320' },
  DTXSID6020430: FACTS_REPORT,
}

export function createM4Handlers() {
  return [
    http.get(`${API_V2}/studies/:id/facts`, ({ params }) => {
      const id = String(params.id)
      const view = FACTS_BY_ID[id]
      if (!view) {
        const body: ErrorEnvelope = {
          error: {
            code: 'study_not_found',
            status: 404,
            message: `no session ${id}`,
            say: `There is no study ${id}. It may have been deleted.`,
            fix: 'M1',
            details: {},
          },
        }
        return HttpResponse.json(body, { status: 404 })
      }
      return HttpResponse.json(view)
    }),
  ]
}
