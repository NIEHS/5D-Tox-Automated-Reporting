import { Tooltip } from 'antd'
import type { ReferenceEntry } from '../../api/demoWriting'

/**
 * A paragraph with its citations marked, for "Highlight sources in text".
 * A citation is found by its form only: a token ([[cite:name]]), a number of
 * the Background's own list ([3], [1, 4]) or a paper offered to a model
 * ([P2]). What each names is looked up among the sources the backend served
 * for the part; one that names none of them is marked as that.
 */

const MARK = /\[\[cite:[A-Za-z0-9_.-]+\]\](?:[ ,]{0,2}\[\[cite:[A-Za-z0-9_.-]+\]\])*|\[\d+(?:\s*[,\-–]\s*\d+)*\]|\[P\d+(?:\s*,\s*P\d+)*\]/g
const TOKEN = /\[\[cite:([A-Za-z0-9_.-]+)\]\]/g

function namesOf(mark: string): string[] {
  const tokens = [...mark.matchAll(TOKEN)].map((m) => m[1] as string)
  if (tokens.length) return tokens
  // "[P1, P3]": papers offered to the model, by the names its text cites them by
  if (/^\[P/.test(mark)) return mark.slice(1, -1).split(',').map((x) => x.trim())
  // "[1, 4]" and "[2-4]": the Background's own numbers
  const numbers: number[] = []
  for (const piece of mark.slice(1, -1).split(',')) {
    const [from, to] = piece.split(/[-–]/).map((x) => Number(x.trim()))
    if (from === undefined || Number.isNaN(from)) continue
    for (let n = from; n <= (to && !Number.isNaN(to) ? to : from); n += 1) numbers.push(n)
  }
  return numbers.map((n) => `background-${n}`)
}

export function Highlighted({ text, sources }: { text: string; sources: Map<string, ReferenceEntry> }) {
  const pieces: React.ReactNode[] = []
  let at = 0
  for (const found of text.matchAll(MARK)) {
    const start = found.index ?? 0
    if (start > at) pieces.push(text.slice(at, start))
    const names = namesOf(found[0])
    const known = names.map((n) => sources.get(n)).filter((e): e is ReferenceEntry => Boolean(e))
    const unknown = names.length > 0 && known.length < names.length
    const says =
      known.length > 0
        ? known.map((e) => e.entry ?? ([e.title, e.venue, e.year].filter(Boolean).join('. ') || e.text || e.slug)).join(' · ')
        : 'This citation names no recorded source'
    pieces.push(
      <Tooltip key={start} title={says}>
        <mark
          data-testid="cited-mark"
          data-unknown={unknown || undefined}
          style={{ background: unknown ? '#ffd8bf' : '#fff1b8', padding: '0 2px', borderRadius: 3, cursor: 'help' }}
        >
          {found[0]}
        </mark>
      </Tooltip>,
    )
    at = start + found[0].length
  }
  if (at === 0) return <>{text}</>
  if (at < text.length) pieces.push(text.slice(at))
  return <>{pieces}</>
}
