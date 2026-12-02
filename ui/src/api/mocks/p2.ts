import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { ImpactView } from '../impact'
import NOTHING_MADE from './fixtures/p2/impact.nothing-made.json'
import PUBLISHED from './fixtures/p2/impact.published.json'
import RAT from './fixtures/p2/impact.rat.json'
import REPORT from './fixtures/p2/impact.report.json'

/**
 * What a change affects (P2). The answers are real ones, taken from the
 * backend (ui_api.impact) for the finished NIEHS-12 report: its rat study
 * (checked, combined, processed, every section approved), the report over its
 * two studies, a published book's content, and a study with one file that has
 * not been checked. Every other study answers as the last.
 */

export const IMPACT_STUDY = 'DTXSID6020430_rat'
export const IMPACT_REPORT = 'DTXSID6020430'
export const IMPACT_PUBLISHED = 'DTXSID50469320_published'
export const IMPACT_NOTHING_MADE = 'DTXSID9000001'

export const IMPACT_RAT = RAT as unknown as ImpactView
export const IMPACT_OF_REPORT = REPORT as unknown as ImpactView
export const IMPACT_OF_PUBLISHED = PUBLISHED as unknown as ImpactView
export const IMPACT_OF_NOTHING_MADE = NOTHING_MADE as unknown as ImpactView

const BY_ID: Record<string, ImpactView> = {
  [IMPACT_STUDY]: IMPACT_RAT,
  [IMPACT_REPORT]: IMPACT_OF_REPORT,
  [IMPACT_PUBLISHED]: IMPACT_OF_PUBLISHED,
}

export function createP2Handlers() {
  return [
    http.get(`${API_V2}/studies/:id/impact`, ({ params }) => {
      const id = String(params.id)
      return HttpResponse.json({ ...(BY_ID[id] ?? IMPACT_OF_NOTHING_MADE), id })
    }),
  ]
}
