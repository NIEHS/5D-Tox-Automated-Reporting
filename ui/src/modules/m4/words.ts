import type { Fact } from '../../api/facts'

/**
 * Plain words for the Study facts page. These translate; they decide nothing.
 * Nobody is addressed and the spelling is American (wording.test.ts).
 */

export const TITLE = 'Study facts'

export const LEDE =
  'What the report says about the study itself. Each fact is recorded by the study’s own ' +
  'files or filled in below; none is assumed.'

export interface Mark {
  label: string
  tone: 'success' | 'warning' | 'error' | 'processing' | 'default'
}

const MARKS: Record<string, Mark> = {
  recorded: { label: 'Recorded by the files', tone: 'success' },
  stated: { label: 'Stated', tone: 'processing' },
  inferred: { label: 'Read by a language model', tone: 'warning' },
  missing: { label: 'Missing', tone: 'error' },
  conflicting: { label: 'The files disagree', tone: 'error' },
  not_applicable: { label: 'Does not apply', tone: 'default' },
}

export function markOf(fact: Fact): Mark {
  return MARKS[fact.status] ?? { label: `Marked "${fact.status}"`, tone: 'error' }
}

export const NO_VALUE = 'Not settled'

export const WORKBOOK_TITLE = 'The study facts workbook'
export const DOWNLOAD = 'Download the study facts workbook'
export const DOWNLOAD_SAY =
  'The facts of this study as a workbook, to read in a spreadsheet: what is stated is filled in. Downloading changes nothing.'
export const IMPORT = 'Import a study facts workbook'
export const IMPORT_LATER = 'Not available yet. It is for a study team that provides the study facts as a workbook.'

export const FORM_TITLE = 'Fill in the study facts'
export const FORM_WHY =
  'What no data file of the study records. A fact the study’s own files record is shown and not asked for. ' +
  'Everything here is saved together, as one statement.'
export const NOT_STATED = 'Not stated'
export const SAVE = 'Save the study facts'
export const SAVE_NOTE = 'A study already processed is processed again for a change to take effect.'
export const NOT_SAVED = 'The study facts were not saved'

export function recordedSay(value: string | number): string {
  return `The study’s own files record this: ${String(value)}.`
}

export function workbookStates(name: string, n: number): string {
  return `${name} states ${n} ${n === 1 ? 'fact' : 'facts'}.`
}

export const CHECK_BUTTON = 'Check the files'
export const CHECK_RUNNING = 'Checking the study’s files'
export const CHECK_NOTE = 'The check reads every file of the study again.'
export const CONTRADICTION_TITLE = 'The statement and the study’s files disagree'

export const DETAILS_LABEL = 'Details the Materials and Methods print'

export function detailsTitle(stated: number, of: number): string {
  return `${DETAILS_LABEL} (${stated} of ${of} stated)`
}

export const DESIGNATION_ONLY = 'Its supplier designation, which the title prints, is chosen here.'
