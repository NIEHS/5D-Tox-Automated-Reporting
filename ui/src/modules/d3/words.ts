import type { DeliverablesLabel, KeptState } from '../../api/preview'

/** The Preview and downloads page's own words; everything about a report is the backend's. */

export const TITLE = 'Preview and downloads'
export const LEDE =
  'Is this what goes out: the report in each form it is delivered in, to read here and to download. Every one of them is marked a draft or final.'

export const DELIVERABLES_TITLE = 'The report, in each form it is delivered in'
export const WHY_DRAFT_TITLE = 'What makes it a draft'
export const REVIEW_LINK = 'Go to Review the report'
export const NOT_BUILT_TITLE = 'Not on this page yet'
export const WAITS_TITLE = 'What it waits for'

export const KEPT_WORDS: Record<KeptState, { label: string; color: string }> = {
  current: { label: 'Ready now', color: 'green' },
  out_of_date: { label: 'Rendered again when asked for', color: 'gold' },
  none: { label: 'Rendered when asked for', color: 'default' },
}

export const LABEL_COLOR: Record<DeliverablesLabel['status'], string> = {
  draft: 'orange',
  final: 'green',
  published: 'blue',
}
export const LABEL_ALERT: Record<DeliverablesLabel['status'], 'warning' | 'success' | 'info'> = {
  draft: 'warning',
  final: 'success',
  published: 'info',
}

export const DOWNLOAD = 'Download'
export const RENDER_AND_DOWNLOAD = 'Render and download'
export const OPEN_PAGE = 'Open in a new tab'
export const SHOW_HERE = 'Show it on this page'
export const RENDER_AND_SHOW = 'Render and show it on this page'
export const HIDE = 'Hide it'
export const RENDERING = 'Rendering'
export const RENDERING_WHY =
  'The file is being rendered from the report as it stands. The render goes on if this page is left, and its copy is kept.'
export const PAGE_RENDERS = 'The page is rendered when it is opened, so it may take a while to appear.'
export const RENDER_FAILED = 'The file could not be rendered'

export function sizeWords(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}
