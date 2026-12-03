import type { Classification, Finding, FileRow, Step } from '../../api/files'

/**
 * Plain words for what the backend serves about a study's data files. These
 * translate; they decide nothing. A value this page does not know is shown as
 * it was served, never passed off as one it knows.
 *
 * Nobody is addressed and the spelling is American (wording.test.ts).
 */

export const TITLE = 'Study files'
export const PURPOSE = 'Bring in the data files, check them, and say what each one is.'

export const LEDE =
  'The study starts here. Every file is checked against the others and against the ' +
  'study workbook, and what each one holds is confirmed before anything is combined.'

// ---------------------------------------------------------------------------
// What a file is
// ---------------------------------------------------------------------------

/** The mark on a row: what the application knows about this file's kind. */
export interface Mark {
  label: string
  tone: 'success' | 'warning' | 'error' | 'processing' | 'default'
  explain: string
}

const MARKS: Record<string, Mark> = {
  not_checked: {
    label: 'Not checked yet',
    tone: 'default',
    explain: 'The file check has not read this file yet.',
  },
  unconfirmed: {
    label: 'Recognized, not confirmed',
    tone: 'warning',
    explain:
      'The check read this from the file name. Nothing is taken as confirmed until a person says so.',
  },
  confirmed: {
    label: 'Confirmed',
    tone: 'success',
    explain: 'A person confirmed this, and the next check keeps it.',
  },
  changed: {
    label: 'Corrected',
    tone: 'processing',
    explain:
      'A person said this file is something other than the check read from its name. The correction stands.',
  },
  needs_reconfirm: {
    label: 'Changed since it was confirmed',
    tone: 'warning',
    explain:
      'The file is not the one that was confirmed. Confirm what it is again, or check the files.',
  },
  read_for_itself: {
    label: 'Read by the application',
    tone: 'default',
    explain:
      'Nobody states what this file is: it either holds this or it does not, and the check reads which.',
  },
  not_recognized: {
    label: 'Not recognized',
    tone: 'error',
    explain:
      'The check cannot tell what this file is from its name. Say what it is, or remove it.',
  },
}

export function markOf(classification: Classification): Mark {
  return (
    MARKS[classification.status] ?? {
      label: `Marked "${classification.status}"`,
      tone: 'error',
      explain:
        'The application gave a state this page does not know. Treat what this file is as unsettled.',
    }
  )
}

/** The contents of a file, as one line. */
function count(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`
}

export function contentsWords(row: FileRow): string {
  if (row.bm2_analyses) {
    const all = row.bm2_analyses.analyses
    const own = all.filter((a) => a.belongs).length
    const whose = row.bm2_analyses.needs_choice ? "this study's not settled" : `${own} of this study`
    return `${count(all.length, 'analysis', 'analyses')} · ${whose}`
  }
  if (row.bm2) {
    const parts = [count(row.bm2.experiments.length, 'experiment')]
    if (row.bm2.species) parts.push(row.bm2.species)
    if (row.bm2.genes) parts.push(count(row.bm2.genes, 'gene'))
    return parts.join(' · ')
  }
  const table = row.tables[0]
  if (!table) return NOT_RECORDED
  const parts: string[] = []
  if (table.sexes.length) parts.push(table.sexes.join(', '))
  if (table.animals) parts.push(count(table.animals, 'animal'))
  if (table.doses.length) {
    parts.push(`${count(table.doses.length, 'dose group')}${table.dose_unit ? ` (${table.dose_unit})` : ''}`)
  }
  if (table.measurements) parts.push(count(table.measurements, 'measurement'))
  return parts.length ? parts.join(' · ') : NOT_RECORDED
}

export const NOT_RECORDED = 'Not recorded'

export function sizeWords(bytes: number | null): string {
  if (bytes === null || bytes === undefined) return NOT_RECORDED
  if (bytes < 1024) return `${bytes} bytes`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} kB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

// ---------------------------------------------------------------------------
// The check
// ---------------------------------------------------------------------------

export const GROUPS: { key: Finding['group']; title: string; explain: string }[] = [
  {
    key: 'fix',
    title: 'Must be fixed',
    explain: 'The files cannot be combined until each of these is settled.',
  },
  {
    key: 'look',
    title: 'Worth a look',
    explain: 'Nothing here blocks combining the files. Each one is worth reading first.',
  },
  {
    key: 'expected',
    title: 'Expected for this kind of package',
    explain: 'These are normal for a package like this one, and are listed so nothing is hidden.',
  },
]

export function checkSummary(
  counts: { fix: number; look: number; expected: number } | undefined,
): { tone: 'error' | 'success'; say: string } {
  const fix = counts?.fix ?? 0
  const look = counts?.look ?? 0
  const expected = counts?.expected ?? 0
  if (fix) {
    return {
      tone: 'error',
      say: `${fix} ${fix === 1 ? 'problem must' : 'problems must'} be fixed before the files can be combined.`,
    }
  }
  const tail = [
    look ? `${look} ${look === 1 ? 'point is' : 'points are'} worth a look` : '',
    expected ? `${expected} ${expected === 1 ? 'is' : 'are'} expected for this kind of package` : '',
  ].filter(Boolean)
  return {
    tone: 'success',
    say: tail.length ? `Nothing blocks. ${tail.join('; ')}.` : 'Nothing blocks.',
  }
}

export const NOT_CHECKED = 'Not checked yet.'
export const CHECK_RUNNING = 'Checking the study’s files'
export const CHECK_NOTE =
  'A large BMDExpress project takes about half a minute the first time it is read.'

// ---------------------------------------------------------------------------
// Where the study stands
// ---------------------------------------------------------------------------

const STEP_STATUS: Record<string, 'finish' | 'process' | 'error' | 'wait'> = {
  done: 'finish',
  todo: 'process',
  blocked: 'error',
  waiting: 'wait',
  not_needed: 'wait',
}

export function stepStatus(step: Step): 'finish' | 'process' | 'error' | 'wait' {
  return STEP_STATUS[step.status] ?? 'wait'
}

const STEP_TITLES: Record<string, string> = {
  bring_in: 'Bring in files',
  check: 'Check them',
  confirm: 'Say what each one is',
  conflicts: 'Settle conflicts',
}

export function stepTitle(step: Step): string {
  return STEP_TITLES[step.step] ?? step.step
}

export const EMPTY_FILES = 'No files yet.'
export const EMPTY_FILES_EXPLAIN = 'Bring in the study’s data files to start.'

export const COVERAGE_TITLE = 'What the report would be built from'
export const COVERAGE_EXPLAIN =
  'One row per assay the files cover, with the files each would be built from.'

const COVERAGE_TONE: Record<string, 'success' | 'warning' | 'error'> = {
  ok: 'success',
  warn: 'warning',
  block: 'error',
}

export function coverageTone(level: string): 'success' | 'warning' | 'error' | 'default' {
  return COVERAGE_TONE[level] ?? 'default'
}

export const SETTLED_OUTSIDE =
  'The application does not choose between these files. Correct or remove one outside the application, then check the files again.'

export const NOT_BUILT_YET = 'This part of the page is not built yet.'

export const NOT_SETTLED_HERE = 'What this step does not settle'
export const NOT_SETTLED_EXPLAIN =
  'When two files disagree about the same study, the application does not choose between them: ' +
  'it says what it found and leaves the judgment to a person. Correct or remove one, then check ' +
  'the files again. A file whose contents match no assay better than the one its name claims is ' +
  'not caught either, and a BMDExpress project whose experiment names carry no test article ' +
  'cannot be checked for one.' 

// ---------------------------------------------------------------------------
// Bringing files in
// ---------------------------------------------------------------------------

export const BRING_IN_TITLE = 'Bring in files'
export const BRING_IN_EXPLAIN =
  'Every file is checked before it is written into the study: what it is named, whether it ' +
  'is already there, and whether its contents match its ending. Nothing is written until ' +
  'every file of the batch is settled.'
export const DROP_EXPLAIN = 'Drop the study’s data files here, or click to choose them'
export const DROP_HINT =
  'Several files at once, or a CEBS package as a zip. Nothing is sent until “' +
  'Bring them in” is pressed.'
export const BRING_IN_BUTTON = 'Bring them in'

export function CHOSEN(n: number): string {
  return `${count(n, 'file')} chosen.`
}

export function acceptedWords(accepted: string[] = ACCEPTED_DEFAULT): string {
  return `A study's data comes as ${accepted.join(', ')}.`
}

const ACCEPTED_DEFAULT = ['.bm2', '.csv', '.pdf', '.txt', '.xlsx', '.zip']

export const ANSWERS = {
  title: 'These need an answer first',
  explain:
    'The batch is one act: nothing is brought in until each of these is answered. Tick what ' +
    'should happen, then press “Bring them in” again.',
  question: {
    replace: 'Replace the file already in the study (the old one is kept among the removed files).',
    copy: 'Bring it in anyway, knowing the same data is already in the study under another name.',
    without_units: 'Bring it in without its units, knowing its tables will print [units pending].',
  } as Record<string, string>,
}

export const CLEARS = {
  title: 'This clears work already done on the study',
  agree: 'Clear it and what was computed from it, and bring the files in.',
}

export function broughtInWords(plan: { brought_in: string[]; replaced: string[] }): string {
  const parts = [`${count(plan.brought_in.length, 'file')} brought into the study`]
  if (plan.replaced.length) parts.push(`${count(plan.replaced.length, 'file')} replaced`)
  return `${parts.join('; ')}.`
}

export const planWords = {
  title: 'What happened to each file',
  file: 'File',
  what: 'What happened',
  say: 'Why',
  fromZip: (folder: string) => `From ${folder}`,
}

const VERDICT_MARKS: Record<string, { label: string; tone: Mark['tone'] }> = {
  add: { label: 'Brought in', tone: 'success' },
  units: { label: 'Units of a table', tone: 'success' },
  replace: { label: 'Replaces a file', tone: 'warning' },
  copy: { label: 'The same data twice', tone: 'warning' },
  units_missing: { label: 'No units', tone: 'warning' },
  unchanged: { label: 'Already there', tone: 'default' },
  refused: { label: 'Not brought in', tone: 'error' },
  left_out: { label: 'Left out of the package', tone: 'default' },
}

export function verdictMark(verdict: string): { label: string; tone: Mark['tone'] } {
  return VERDICT_MARKS[verdict] ?? { label: `Marked "${verdict}"`, tone: 'error' }
}

// ---------------------------------------------------------------------------
// The check, as an act
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Taking a file out, and where a reading came from
// ---------------------------------------------------------------------------

// Saying what a file is.
export const SAY_LABEL = 'Say what it is'
export const SAY_SAVE = 'Record it'
export const SAY_CANCEL = 'Leave it as it is'
export const SAY_KIND = 'What kind of data it holds'
export const SAY_ASSAY = 'The assay it measures'
export const SAY_TAKE_BACK = 'Take back what was said, and leave what the check read'
export const NO_ASSAY = 'This kind of data has no assay of its own.'

export function sayTitle(name: string): string {
  return `Say what ${name} is`
}

export function CONFIRM_ALL(n: number): string {
  return n === 1 ? 'Confirm the file the check read' : `Confirm all ${n} as read`
}

export const CONFIRM_ALL_EXPLAIN =
  'Confirming records a person’s word that the check read these files right. Nothing about ' +
  'the files changes — only whose word it is.'

export function waitingWords(n: number): string {
  return `${count(n, 'file')} nobody has spoken for yet.`
}

export const START_OVER = 'Start the files over'
export const START_OVER_CONFIRM = 'Take every file out'

export function startOverTitle(id: string): string {
  return `Start ${id}'s files over`
}

// A language model's guess of what a file is.
export const GUESS_LABEL = 'AI guess'
export const GUESS_USE = 'Use the AI guess'
export const GUESS_ASK = 'Ask for an AI guess'
export const GUESS_ASK_AGAIN = 'Ask for the AI guess again'
export const GUESS_NONE_YET =
  'No AI guess has been made of these files. The file check asks for one; it can also be asked for here.'
export const GUESS_AGREES = 'Agrees with the file check'
export const GUESS_DIFFERS = 'Differs from the file check'
export const GUESS_ONLY = 'The only reading'
export const GUESS_NO_ANSWER = 'No guess'
export const GUESS_CONFIRM = 'Confirm it or correct it below.'

export function leftForALook(n: number): string {
  return `${count(n, 'file')} where the AI guess differs from the file check ${n === 1 ? 'is' : 'are'} left to be looked at one by one.`
}

export const REMOVE_LABEL = 'Remove'
export const REMOVE_CONFIRM = 'Take it out of the study'

/** A reading is a reading, never a record the file itself carries. */
export const READING_PREFIX = 'A reading, not a record: '

export const CHECK_BUTTON = 'Check the files'
export const CHECK_AGAIN = 'Check the files again'
export const CHECK_RAN = 'The file check ran.'

export function checkRanWords(summary: { files?: number; fix?: number; look?: number; expected?: number }): string {
  const files = count(summary.files ?? 0, 'file')
  const fix = summary.fix ?? 0
  if (fix) return `${files} checked. ${count(fix, 'problem')} must be fixed before anything is combined.`
  return `${files} checked. Nothing blocks.`
}

/** How the computed table compared with the laboratory's summary, as the row's mark. */
export const COMPARISON_MARK: Record<'agrees' | 'differs' | 'not_made', { label: string; tone: string }> = {
  agrees: { label: 'Computed table agrees', tone: 'green' },
  differs: { label: 'Computed table differs', tone: 'red' },
  not_made: { label: 'Not compared yet', tone: 'default' },
}
