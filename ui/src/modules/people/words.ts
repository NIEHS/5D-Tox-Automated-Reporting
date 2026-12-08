/** The pages' own words. What the backend says is shown as it comes. */

export const WORKING_AS = 'Working as'
export const NOBODY = 'Nobody picked'
export const PEOPLE_LINK = 'People'
export const PEOPLE_TITLE = 'People'
export const PEOPLE_LEDE = 'The people who work on reports here. A person is added once and is never deleted: what they did stays recorded under their name.'
export const ADD_NAME = 'Name'
export const ADD = 'Add'
export const SET_ASIDE = 'Set aside'
export const BRING_BACK = 'Bring back'
export const ACTIVE = 'Active'
export const ASIDE = 'Set aside'
export const NO_PEOPLE = 'Nobody is on the list yet.'
export const WHO_TITLE = 'Who does what'
export const WHO_MENU = 'Who does what'
export const BUILDING = 'Building the report'
export const APPROVING = 'Approving the report'
export const ASSIGNED_TO = 'Assigned to'
export const ASSIGN_NOBODY = 'Nobody'
export const ACTS_TITLE = 'What was done, the latest first'
export const NO_ACTS = 'Nothing has been recorded yet. An act is recorded from the moment keeping track of people is switched on.'
export const NOBODY_IN_PARTICULAR = 'Nobody in particular'
export const BY_OTHERS = 'by someone else'
export const PICK_FIRST = 'No name is picked at the top of the page: what is done now is recorded under nobody in particular.'
export const ADD_PEOPLE_FIRST = 'Nobody is on the list yet. People are added on the People page.'

export function whenWords(at: string | null | undefined): string {
  if (!at) return ''
  const d = new Date(at)
  return Number.isNaN(d.getTime()) ? at : d.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })
}

export const ASK_TITLE = 'Who is working?'
export const ASK_LEDE =
  'This server keeps track of who does what. A name is typed once: one already on the list is offered while typing, and a new one is added. The name is remembered in this browser and recorded with every act.'
export const ASK_NAME = 'First and last name'
export const ASK_USE = 'Work under this name'
export const ASK_ADD = 'Add this name and work under it'
export const ASK_NOT_NOW = 'Not now'
export const ASK_ON_LIST = 'This name is on the list.'

/** What an act was about, in words: "file a.txt; section summary". */
export function aboutWords(about: { kind: string; name: string }[] | undefined): string {
  return (about ?? []).map((a) => `${a.kind} ${a.name}`).join('; ')
}
export const ABOUT_FILTER = 'Show only acts about (a file, a section, a reference)'
