import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { DataReview } from '../dataReview'
import REVIEW_RAT from './fixtures/m6/data-review.rat.json'

/**
 * Data review (M6). The answer is a real one, taken from the backend for the
 * NIEHS-12 rat study as it stood before its sample sheet was brought in (so
 * its 198 gene expression samples are not traced to an animal). Every other
 * study answers as one whose files are not combined yet.
 */

export const REVIEW_STUDY = 'DTXSID6020430_rat'
export const REVIEW_NOT_COMBINED = 'DTXSID9000001'
export const DATA_REVIEW_RAT = REVIEW_RAT as unknown as DataReview

function notCombined(id: string): DataReview {
  return {
    ...DATA_REVIEW_RAT,
    id,
    phase: 'VALIDATED',
    accounted: false,
    say: "The animals have not been accounted for yet. That is done when the study's files are combined.",
    next: { say: 'Combine the files into one dataset', fix: 'M3' },
    summary: { animals: 0, sets: [], samples: 0, samples_traced: 0, from_workbooks: false, recorded_total: null },
    groups: [],
    assays: [],
    animals: [],
    samples_untraced: [],
    problems: [],
    left_out: [],
    checklist: [
      { id: 'files', state: 'ok', say: 'The file check found nothing to fix.', fix: 'M2' },
      { id: 'combined', state: 'not_yet', say: 'The files have not been combined into one dataset.', fix: 'M3' },
      { id: 'animals', state: 'not_yet', say: 'The animals have not been accounted for: that is done when the files are combined.', fix: 'M3' },
    ],
  }
}

export function createM6Handlers() {
  return [
    http.get(`${API_V2}/studies/:id/data-review`, ({ params }) => {
      const id = String(params.id)
      return HttpResponse.json(id === REVIEW_STUDY ? { ...DATA_REVIEW_RAT, id } : notCombined(id))
    }),
  ]
}
