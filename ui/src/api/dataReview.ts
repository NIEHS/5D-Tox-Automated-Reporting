import { API_V2, getJson } from './client'

/**
 * The "Data review" page (M6). The backend is
 * web_routes/v2_review_data_routes.py (ui_api.data_review).
 *
 * Is the data right, before anything is computed from it. Everything is
 * derived by the backend from what the file check and the combining wrote;
 * the page informs and stops nothing.
 */

const enc = encodeURIComponent

export const dataReviewPaths = {
  review: (id: string) => `${API_V2}/studies/${enc(id)}/data-review`,
}

/** One animal of the study's workbooks. */
export interface ReviewAnimal {
  id: string
  sex: string | null
  dose: number | null
  set: string | null
  /** the set in the page's word: "Core", "Biosample" */
  set_say: string | null
  disposition: string | null
  removal_day: string | null
  /** {assay: whether any file of the assay holds data for the animal} */
  assays: Record<string, boolean>
  /** the gene expression samples traced to the animal */
  samples: string[]
}

export interface ReviewGroup {
  dose: number | null
  dose_key: string
  sex: string | null
  animals: number
  sets: Record<string, number>
}

export interface ReviewAssay {
  assay: string
  title: string
  /** animals with data, of the study's animals */
  animals: number
  of: number
  kinds: { kind: string; say: string; ids: number }[]
  by_group: { dose_key: string; sex: string | null; with_data: number; of: number }[]
  note: string | null
  /** which animals have data, by set: "All 40 core animals; none of the 21 biosample animals." */
  say: string
}

export interface LeftOutValue {
  animal_id: string
  assay: string | null
  sex: string | null
  dose: number | null
  endpoint: string | null
  day: string | null
  value: string | number | null
  reason: string | null
  reason_say: string | null
  note: string | null
  stated_in: string | null
}

export interface ChecklistItem {
  id: string
  state: 'ok' | 'attention' | 'not_yet'
  say: string
  fix: string
}

export interface DataReview {
  id: string
  phase: string | null
  /** false until the files are combined */
  accounted: boolean
  say: string
  gate_say: string
  next: { say: string; fix: string | null } | null
  study_number: string | null
  dose_unit: string | null
  summary: {
    animals: number
    sets: { set: string; animals: number }[]
    samples: number
    samples_traced: number
    /** whether the animals are the ones the study's workbooks name */
    from_workbooks: boolean
    recorded_total: number | null
  }
  groups: ReviewGroup[]
  assays: ReviewAssay[]
  animals: ReviewAnimal[]
  samples_untraced: string[]
  problems: string[]
  left_out: LeftOutValue[]
  checklist: ChecklistItem[]
}

export function getDataReview(id: string, signal?: AbortSignal): Promise<DataReview> {
  return getJson<DataReview>(dataReviewPaths.review(id), signal)
}
