/**
 * Plain words for the Method and report definition page. These translate;
 * they decide nothing. Nobody is addressed and the spelling is American
 * (wording.test.ts).
 */

export const TITLE = 'Analysis method'

export const LEDE =
  'The method a study is computed under. It fixes every statistic, every benchmark dose and ' +
  'the Methods text.'

export const DEFINITION_PAGE_TITLE = 'Report definition'
export const DEFINITION_LEDE =
  'The definition a report is written in. It fixes which sections the report has, what each ' +
  'one prints and how they read.'

export const METHOD_TITLE = 'The analysis method'
export const METHOD_WHY =
  'The application proposes a method and never applies it. The choice is a person’s, and ' +
  'Process is refused until it is made.'

export const PROPOSED = 'Proposed'
export const NEWEST = 'Newest'
export const CHOSEN = 'Chosen'
export const CHOOSE = 'Choose this method'
export const CHOSEN_BUTTON = 'Chosen'
export const FOLLOW = 'Follow the newest'
export const FOLLOWING = 'Following the newest'
export const FOLLOW_TITLE = 'Always the newest method'

export function proposal(name: string, why: string): string {
  return `The application proposes ${name}: ${why}.`
}

export function confirmTitle(name: string): string {
  return `Choose ${name} for this study?`
}

export const CONFIRM_FOLLOW = 'Follow the newest method for this study?'
export const CONFIRM_PLAIN =
  'Every statistic, every benchmark dose and the Methods text are computed under it.'
export const CONFIRM_OK = 'Choose it'
export const CONFIRM_CANCEL = 'Not now'

export const MISMATCH_TITLE = 'The study’s own files record analysis settings that differ from the chosen method'
export const MISMATCH_WHY =
  'Neither side wins: the report states what each analysis recorded. A method that agrees ' +
  'with the files may be the better choice.'

export const REFERENCE = (book: string) => `Reproduced against ${book}`

export const DEFINITION_TITLE = 'The report definition'
export const DEFINITION_WHY =
  'A report is written in the definition created for it: the basic layout, with the sections ' +
  'stated below. Here it is also chosen whether the report follows its definition as it is revised.'
export const SECTIONS_TITLE = 'The sections of the report'
export const SECTIONS_SAVE = 'Save the sections'
export const SECTIONS_CREATE = 'Create the definition with these sections'
export const SECTIONS_UNDO = 'Undo the changes'
export const SECTIONS_DOWNLOAD = 'Download the report definition workbook'
export const SECTIONS_OPEN_REPORT = 'Open the report'
export const DEFINITION_NAME = 'Definition'
export const DEFINITION_FROM = 'Comes from'
export const DEFINITION_SET = 'Set it so'
export const DEFINITION_CURRENT = 'As it is now'
export const DRIFT_TITLE = 'The definition has been revised since this report was fixed on it'
export const NOT_CHOSEN_METHOD = 'Not chosen yet'
