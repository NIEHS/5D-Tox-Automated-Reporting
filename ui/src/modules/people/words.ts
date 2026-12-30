import { formatWhen } from '../../kit/format'

/** The pages' own words. What the backend says is shown as it comes. */

export const WORKING_AS = 'Working as'
export const NOBODY = 'Nobody picked'
export const PEOPLE_LINK = 'People'
export const PEOPLE_TITLE = 'People'
export const PEOPLE_LEDE = 'The people who work on reports here. A person is added once. What they did stays recorded under their name.'
export const ADD_NAME = 'Name'
export const ADD = 'Add'
export const SET_ASIDE = 'Set aside'
export const BRING_BACK = 'Bring back'
export const ACTIVE = 'Active'
export const ASIDE = 'Set aside'
export const NO_PEOPLE = 'Nobody is on the list yet.'
export const ADMIN_LINK = 'Admin'
export const ADMIN_TITLE = 'Admin: the people'
export const ADDED = 'Added'
export const STATE = 'State'
export const ASSIGNED_STEPS = 'Steps assigned'
export const ACTS_RECORDED = 'Acts recorded'
export const LAST_ACT = 'Last act'
export const RENAME = 'Correct the name'
export const RENAME_TITLE = 'Correct a name'
export const RENAME_SAVE = 'Save the name'
export const RENAME_SAY = 'The person stays the same person. What was already recorded keeps the name it was recorded under.'
export const REMOVE = 'Remove'
export const REMOVE_ASK = 'Take this name off the list?'
export const REMOVE_SAY = 'No study names this person, so nothing is lost. The name can be added again later.'
export const REMOVE_NOT = 'A study names this person, so the name stays on the list. It can be set aside.'
export const CANCEL = 'Cancel'
export const SHOW_ASIDE = 'Show the names set aside'
export const WHO_TITLE = 'Who does what'
export const WHO_MENU = 'Who does what'
export const BUILDING = 'Building the report'
export const APPROVING = 'Approving the report'
export const ASSIGNED_TO = 'Assigned to'
export const ASSIGN_NOBODY = 'Nobody'
export const ACTS_TITLE = 'What was done, the latest first'
export const NO_ACTS = 'Nothing has been recorded yet. Every change made to this study from here on is listed, with who made it.'
export const NOBODY_IN_PARTICULAR = 'Nobody in particular'
export const BY_OTHERS = 'by someone else'
export const PICK_FIRST = 'No name is picked at the top of the page: what is done now is recorded under nobody in particular.'
export const ADD_PEOPLE_FIRST = 'Nobody is on the list yet. People are added on the People page.'

export function whenWords(at: string | null | undefined): string {
  return formatWhen(at)
}

export const ASK_TITLE = 'Who is working?'
export const ASK_LEDE =
  'This server keeps track of who does what. A name already on the list is picked from it; a name that is not there is typed once and added. The name is remembered in this browser and recorded with every act.'
export const ASK_NAME = 'First and last name'
export const ASK_USE = 'Work under this name'
export const ASK_ADD = 'Add this name and work under it'
export const ASK_BACK = 'Bring this name back and work under it'
export const ASK_NOT_NOW = 'Not now'
export const ASK_PICK = 'A name on the list'
export const ASK_PICK_HINT = 'Pick a name'
export const ASK_NEW = 'Not on the list? A new name'
export const ASK_FIRST = 'No name can be picked yet. A name'

/** What an act was about, in words: "file a.txt; section summary". */
export function aboutWords(about: { kind: string; name: string }[] | undefined): string {
  return (about ?? []).map((a) => `${a.kind} ${a.name}`).join('; ')
}
export const ABOUT_FILTER = 'Show only acts about (a file, a section, a reference)'
