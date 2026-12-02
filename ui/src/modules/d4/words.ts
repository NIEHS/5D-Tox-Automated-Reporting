import type { HandoutKind } from '../../api/handoff'

/** The Word and Overleaf page's own words; everything about a report is the backend's. */

export const TITLE = 'Word and Overleaf'
export const LEDE =
  'The report is not edited in this application. It is handed out as a file, edited in Word or in Overleaf, and brought back. This page hands the report out, keeps a record of each hand-out, and shows what was changed in a version that comes back.'

export const HAND_OUT_TITLE = 'Hand the report out'
export const HAND_OUT_WHY =
  'Each hand-out is recorded: when it was made, and a mark of the report it was made from, so that a version that comes back can be set against what was handed out. Handing out changes nothing in the report.'
export const HAND_OUT_ACT: Record<HandoutKind, string> = {
  word: 'Hand out as a Word document',
  latex: 'Hand out the LaTeX source',
}
export const MAKING = 'The file is being made.'
export const DOWNLOAD = 'Download the file'

export const RECORD_TITLE = 'Hand-outs on record'
export const RECORD_NONE = 'No hand-out is on record.'
export const DRAFT_TAG = 'DRAFT'
export const READINESS_TITLE = 'What the checks found'

export const RETURN_TITLE = 'Bring an edited version back'
export const RETURN_WORD_TITLE = 'A Word document: not built'
export const RETURN_LATEX_TITLE = 'The report body from Overleaf'
export const CHOOSE = 'Choose the returned file'
export const COMPARE = 'Compare with the report as handed out'
export const COMPARING = 'The returned version is being compared.'
export const CHANGES_TITLE = 'What changed, part by part'
export const STRUCTURE_TITLE = 'What could not be compared part by part'
export const NOTHING_CHOSEN = 'No file is chosen.'

export const OVERLEAF_TITLE = 'Overleaf'
export const OVERLEAF_BY_FILE = 'By file, without it'
export const OVERLEAF_NEEDS = 'What the automatic exchange needs'
export const IN_PLACE = 'In place'
export const NOT_IN_PLACE = 'Not in place'

export const NOT_BUILT_TITLE = 'Not on this page yet'

export const OP_WORDS = { changed: 'Changed', removed: 'Removed', added: 'Added' } as const

/** When a hand-out was made, as a person reads it. */
export function whenWords(at: string | null): string {
  const t = at ? Date.parse(at) : Number.NaN
  return Number.isNaN(t) ? 'at a time not recorded' : new Date(t).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })
}

export function sizeWords(bytes: number | null): string | null {
  if (bytes == null) return null
  return bytes >= 1024 * 1024 ? `${(bytes / (1024 * 1024)).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} kB`
}
