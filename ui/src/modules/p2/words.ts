import type { ImpactChange } from '../../api/impact'

/** The page's own words; everything about a study is the backend's. */

export const TITLE = 'What a change affects'
export const LEDE =
  'What each kind of change would redo or undo on this study as it stands now, to be read before the change is made. Nothing is changed on this page: each change is made on its own page, which asks again before anything is cleared.'

export const STANDING_TITLE = 'Where the study stands'
export const CHANGES_TITLE = 'The changes, and what each would do now'
export const REPORT_CHANGES_TITLE = 'Changes to the report itself'

export const CLEARED = 'Cleared'
export const RUN_AGAIN = 'To be run again'
export const APPROVALS = 'Approvals to be given again'
export const APPROVALS_LOST = 'Approvals lost'
export const APPROVALS_AT_RISK = 'Approvals withdrawn if the run changes the section'
export const OUT_OF_DATE = 'Written sections marked out of date'
export const OUT_OF_DATE_WHY = 'The text is kept. Each is to be read and approved again, and publishing waits for that.'
export const SECTIONS_REMOVED = 'Sections that go'
export const KEPT = 'Kept'
export const UNDO = 'Can it be undone'
export const CANNOT_SAY = 'What the application cannot say in advance'
export const PARTS = 'What may be deleted, and what each takes with it'
export const NOT_NOW = 'Cannot be done now'

export const NOTHING_NOW = 'Affects nothing now'
export const AFFECTS = 'Would redo or undo something'

export const UNDO_WORDS: Record<ImpactChange['undo']['possible'], string> = {
  yes: 'Yes',
  no: 'No',
  partly: 'In part',
}

export const NOT_BUILT_TITLE = 'Not on this page yet'
