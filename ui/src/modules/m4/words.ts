import type { Fact } from '../../api/facts'

/**
 * Plain words for the Study facts page. These translate; they decide nothing.
 * Nobody is addressed and the spelling is American (wording.test.ts).
 */

export const TITLE = 'Study facts'

export const LEDE =
  'What the report says about the study itself. Each fact is recorded by the study’s own ' +
  'files or stated in the study facts workbook; none is assumed, and none is typed here.'

export interface Mark {
  label: string
  tone: 'success' | 'warning' | 'error' | 'processing' | 'default'
}

const MARKS: Record<string, Mark> = {
  recorded: { label: 'Recorded by the files', tone: 'success' },
  stated: { label: 'Stated in the workbook', tone: 'processing' },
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
export const WORKBOOK_WHY =
  'A fact no data file records is data all the same. It arrives the way data does: in a file ' +
  'that belongs to the study, is checked with the study’s other files, and is changed only by ' +
  'being replaced.'

export const STEPS = [
  'Download the workbook. It is already filled with what is known, and each Value cell offers only the allowed values.',
  'Fill in the Value column in Excel, and save.',
  'Bring the file in below. To change a fact later, change the workbook and bring it in again under the same name.',
  'Check the files. The check reads the workbook and takes it as the study’s statement.',
]

export const DOWNLOAD = 'Download the study facts workbook'
export const NO_WORKBOOK = 'No study facts workbook has been taken in for this study.'

export function workbookStates(name: string, n: number): string {
  return `${name} states ${n} ${n === 1 ? 'fact' : 'facts'}.`
}

export const CHECK_BUTTON = 'Check the files'
export const CHECK_RUNNING = 'Checking the study’s files'
export const CHECK_NOTE = 'The check reads the study facts workbook with the study’s other files.'
export const CONTRADICTION_TITLE = 'The workbook and the study’s files disagree'

export const DETAILS_LABEL = 'Details the Materials and Methods print'
export const DETAIL_STATED = 'Stated in the workbook'
export const DETAIL_NOT_STATED = 'Not stated'

export function detailsTitle(stated: number, of: number): string {
  return `${DETAILS_LABEL} (${stated} of ${of} stated)`
}
