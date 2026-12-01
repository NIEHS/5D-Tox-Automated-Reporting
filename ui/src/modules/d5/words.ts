import type { Roster } from '../../api/setup'

/** The Report setup page's own words; everything about a study is the backend's. */

export const TITLE = 'Report setup'
export const LEDE =
  'Who wrote the report and how it is published. No data file records these, so they are typed here. They are details of the report: changing them changes nothing that was computed.'

export const ROSTER_WORDS: Record<Roster, { title: string; one: string; add: string; none: string; order: string }> = {
  authors: {
    title: 'Authors',
    one: 'author',
    add: 'Add an author',
    none: 'No author is listed.',
    order: 'The report lists the authors in this order.',
  },
  contributors: {
    title: 'Contributors',
    one: 'contributor',
    add: 'Add a contributor',
    none: 'No contributor is listed.',
    order: 'The report lists the contributors in this order.',
  },
}

export const PUBLICATION_TITLE = 'Publication details'
export const PUBLICATION_WHY =
  'The report number and the DOI are assigned at publication. Until they are stated the report prints "to be assigned upon publication".'
export const STRAIN_TITLE = 'Strain designation'
export const PRINTED_TITLE = 'What the report prints'
export const PRINTED_WHY =
  'From what is saved, as the Word document lists them. Changes made above show here once they are saved. The Bookshelf view lists the same people by affiliation and contribution.'
export const SAVE = 'Save the details'
export const DISCARD = 'Discard the changes'
export const UNSAVED = 'There are changes that are not saved.'
export const NOTHING_TO_SAVE = 'Nothing was changed.'
export const NOT_BUILT_TITLE = 'Not on this page yet'
export const TO_BE_ASSIGNED = 'to be assigned upon publication'
