import type { KnowledgeBaseState } from '../../api/crawl'

/** The Crawl queries pages' own words; where a query or a knowledge base stands is the backend's. */

export const TITLE = 'Crawl queries and knowledge bases'
export const LEDE =
  "A crawl query is the whole recipe of a literature knowledge base: which papers to look for, how to judge them, and what to read out of each. A crawl runs a query into a named knowledge base, and a report's gene-level interpretation is grounded in the knowledge base its definition names, or in the default."

export const QUERIES_TITLE = 'Crawl queries'
export const NO_QUERIES = 'No crawl query is saved.'
export const NO_CRAWL_YET = 'No crawl of it has been run.'
export const MADE_FROM_IT = 'Knowledge bases made from it:'
export const CANT_RUN = "Can't be run"

export const COPY_TITLE = 'Start a new query from a copy'
export const COPY_WHY =
  'A query has many sections, so a new one starts as a copy of an existing one and is edited from there. The copy is saved under its own name; the query it was copied from is not changed.'
export const COPY_FROM = 'Copy the text of'
export const COPY_NAME = 'Name of the new query'
export const COPY = 'Make the copy'

export const KBS_TITLE = 'Knowledge bases'
export const NO_KBS = 'No knowledge base has been made.'
export const NO_KBS_OF_QUERY = 'No crawl of this query has been run.'
export const NOT_BUILT_TITLE = 'Not on this page'

export const STATE_WORDS: Record<KnowledgeBaseState, { tag: string; color: string }> = {
  finished: { tag: 'Finished', color: 'green' },
  running: { tag: 'Crawl running', color: 'processing' },
  stopped: { tag: 'Unfinished', color: 'red' },
  interrupted: { tag: 'Unfinished', color: 'orange' },
}
export const DEFAULT_TAG = 'Default'
export const MADE_FROM = 'Made from the query'
export const TEXT_MOVED = 'The query has been edited since: its saved text is no longer the one this knowledge base was made from.'
export const QUERY_GONE = 'The query it was made from is no longer saved.'
export const HOLDS = 'It can answer about:'
export const STAGES = 'The stages of its crawl'

export const RESUME = 'Resume its crawl'
export const RESUME_TITLE = 'Resume the crawl?'
export const RESUME_WHY =
  'The crawl continues from what was already fetched and read, with the same query text. It sends searches to Semantic Scholar and papers to a language model, runs in the background, and can take hours.'
export const MAKE_DEFAULT = 'Make it the default'
export const MAKE_DEFAULT_TITLE = 'Make this knowledge base the default?'
export const READS_DEFAULT = 'The studies that read the default:'

export const BACK = 'All crawl queries and knowledge bases'
export const EDITOR_TITLE = 'The text of the query'
export const EDITOR_WHY =
  'The text is YAML. It is checked before it is saved, and the text a save replaces is kept under Earlier texts. A crawl always runs the saved text.'
export const CHECK = 'Check the text'
export const SAVE = 'Save the text'
export const DISCARD = 'Discard the changes'
export const UNSAVED = 'There are changes that are not saved.'
export const CHECK_OK = 'A crawl can read this text.'
export const CHECK_BAD = 'This text cannot be saved'
export const PLAN_TITLE = 'What a crawl of this text does'
export const MOVED_TITLE = 'The saved text changed while this text was being edited'
export const MOVED_WHY =
  'It was saved from another window, or by someone else. The text in the editor is kept as it is. Either take the saved text, which loses the changes made here, or go on editing: a save then replaces the saved text, which is kept under Earlier texts.'
export const TAKE_SAVED = 'Take the saved text'
export const KEEP_MINE = 'Keep this text'
export const LEAVE_TITLE = 'Leave without saving?'
export const LEAVE_WHY = 'The changes to the text of this query are not saved, and leaving the page loses them.'
export const LEAVE = 'Leave and lose the changes'
export const STAY = 'Stay on the page'

export const AGENT_TITLE = 'Ask for an edit'
export const AGENT_WHY =
  'A language model reads the text in the editor and proposes a revision, with what it changed and why. Nothing is saved: a proposal is taken into the editor or left, and the editor is saved as usual. The query is not study data, and no study is known to the model.'
export const AGENT_PLACEHOLDER = 'For example: add a search for papers on kidney transporters, at most 40 papers'
export const ASK = 'Propose an edit'
export const TAKE = 'Put the proposal in the editor'
export const LEAVE_PROPOSAL = 'Leave it'
export const TAKEN = 'The proposal is in the editor. It is not saved yet.'
export const UNCHANGED = 'The proposal leaves the text as it is.'
export const EDITED_SINCE = 'The text was edited after this proposal was made, so the proposal no longer fits it. Ask again.'
export const EARLIER_TURNS = 'Asked earlier, on this visit'
export const PROPOSAL_DIFF = 'What the proposal changes'

export const RUN_TITLE = 'Run a crawl of the saved text'
export const RUN_NAME = 'Name of the knowledge base the crawl makes'
export const RUN = 'Start the crawl'
export const RUN_DIRTY = 'A crawl runs the saved text. Save the changes or discard them first.'
export const RUN_CONFIRM_TITLE = 'Start the crawl?'
export const RUN_LONG =
  'The crawl runs in the background and can take hours. It cannot be stopped from this page. Once it finishes, the knowledge base is never changed, and its name is never used again.'
export const RUN_NAME_NEEDED = 'Name the knowledge base first.'
export const NAME_TAKEN = 'A knowledge base of this name exists already. A name is used once.'

export const ARCHIVED_TITLE = 'Earlier texts'
export const NO_ARCHIVED = 'The text has not been replaced since it was first saved.'
export const SHOW = 'Show'
export const ARCHIVED_DIFF = 'How the saved text differs from this earlier one'
export const TAKE_ARCHIVED = 'Put this text in the editor'
export const ARCHIVED_TAKEN = 'The earlier text is in the editor. It is not saved yet.'
export const FORMAT_TITLE = 'The format of a query'

export function nameProblem(name: string, rule: string): string {
  return `A name has ${rule}, and starts with a letter or a digit. “${name}” does not fit.`
}
