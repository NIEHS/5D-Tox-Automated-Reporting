import type { Given, ReferenceToValidate } from '../../api/references'
import { formatWhen } from '../../kit/format'

/** The page's own words. What the backend says of the report is shown as it comes. */

export const TITLE = 'Validate the references'
export const TO_CHECK = 'Go to the citation check'
export const TO_REPORT = "Go to the report's references"
export const SHOW_TODO = 'Still to do'
export const SHOW_REJECTED = 'Rejected'
export const SHOW_ALL = 'All'
export const NONE_TO_SHOW = 'No reference is in this list.'
export const REFERENCE_TITLE = '1. The reference'
export const SENTENCES_TITLE = '2. The sentences that cite it'
export const CHEMICAL_TITLE = 'The test article'
export const CHEMICAL_FLAG = 'This source does not name the test article.'
export const VALIDATE_CHEMICAL = 'It is rightly cited for this chemical'
export const REJECT_CHEMICAL = 'It is the wrong source for this chemical'
export const CHEMICAL_WHY = 'Why'
export const CHEMICAL_RECORD = 'Record the answer'
export const READING_ASK = 'Ask a model to read these sentences against the source'
export const READING_ASK_AGAIN = 'Ask the model again'
export const READING_WHAT =
  'A language model is given the names of the test article, the text the writer was given of this source and the sentences below, and says of each whether what it states is about the test article according to the source. Its reading is a suggestion, shown beside the sentence: the verdict is given by a person.'
export const READING_LABEL = 'A model’s reading, not a verdict'
export const READING_ABOUT: Record<string, { label: string; color: string }> = {
  yes: { label: 'About the test article, according to the source', color: 'green' },
  no: { label: 'Not about the test article, according to the source', color: 'red' },
  cannot_tell: { label: 'The text given does not settle it', color: 'gold' },
}
export const OPEN_SOURCE = 'Open the source in a new tab'
export const NO_LINK = 'The entry has no DOI and no address: the work is looked up by its title.'
export const STATEMENTS_TITLE = 'What the knowledge base took from this paper'
export const STATEMENTS_NOTE = 'These were extracted by a model and given to the model that wrote the sentence. They show what the writer worked from, not what the paper says.'
export const STATEMENTS_NONE = 'There are no extracted statements for this source: each sentence is compared with the source itself.'
export const VALIDATE_REFERENCE = 'It is this work'
export const VALIDATE_SENTENCE = 'The source supports it'
export const REJECT = 'Reject'
export const REJECT_WHY = 'What is wrong'
export const REJECT_RECORD = 'Record the rejection'
export const CANCEL = 'Cancel'
export const TAKE_BACK = 'Take back'
export const OUT_OF_DATE = 'Given on an earlier entry: the entry reads otherwise now'

export const STATE_TAG: Record<string, { label: string; color: string }> = {
  validated: { label: 'Validated', color: 'green' },
  rejected: { label: 'Rejected', color: 'red' },
  not_given: { label: 'No verdict yet', color: 'default' },
  out_of_date: { label: 'To give again', color: 'gold' },
}

/** How far one reference is: its own verdict, its sentences', and the one on its use for this chemical where that is asked. */
export function progressOf(r: ReferenceToValidate): { label: string; color: string } {
  const all: Given[] = [r.identity, ...r.sentences, ...(r.chemical ? [r.chemical] : [])]
  const done = all.filter((g) => g.state === 'validated').length
  if (r.rejected) return { label: 'Rejected', color: 'red' }
  if (r.settled) return { label: 'Validated', color: 'green' }
  return { label: `${done} of ${all.length}`, color: done ? 'blue' : 'default' }
}

export function whenWords(at: string | null | undefined): string {
  return formatWhen(at)
}

/** Where a source came from, which decides what stands behind it. */
export function fromWords(r: ReferenceToValidate): string {
  switch (r.kind) {
    case 'paper': {
      const genes = r.genes.length > 0 ? ` It was offered to the model for: ${r.genes.join(', ')}.` : ''
      return `A paper of the knowledge base${r.knowledge_base ? ` ${r.knowledge_base}` : ''}, found by the literature search.${genes}`
    }
    case 'background_source':
      return 'A public source gathered when the Background was written.'
    case 'boilerplate':
      return "A source of the report definitions' library: what a report of this kind cites whatever the study."
    case 'person_source':
      return 'A source a person added by hand.'
    default:
      return 'A source given with the report.'
  }
}
