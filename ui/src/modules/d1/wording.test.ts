import { describe, expect, it } from 'vitest'
import { BOOK_REFUSED, DEMO_REVIEWS, REASON_PROCESS_AGAIN } from '../../api/mocks/fixtures/demo-review'
import { breaksWording, describeWording } from '../../test/wording'

// The glob is written out here: the bundler resolves it against this file.
const sources = import.meta.glob('./*.{ts,tsx}', { query: '?raw', import: 'default', eager: true })

describeWording(
  'the review page',
  sources,
  ['./Book.tsx', './Downloads.tsx', './HistoryDrawer.tsx', './Rail.tsx', './ReopenDialog.tsx', './ReviewPage.tsx', './save.ts', './words.ts'],
  { visibleOnly: true },
)

describe('the texts the review page is served', () => {
  it("the backend's own words on the page, and the hand-made mock texts, follow the same rules", () => {
    const served = Object.values(DEMO_REVIEWS).flatMap((r) => [
      r.book.say,
      r.asked?.say ?? '',
      r.acts.say ?? '',
      ...r.downloads.map((d) => d.title),
      ...r.groups.flatMap((g) => [g.title, ...g.sections.flatMap((s) => [s.title, s.writer_say, s.accept.say ?? ''])]),
    ])
    expect(served.length).toBeGreaterThan(100)
    expect([...new Set(served)].filter(breaksWording)).toEqual([])
    expect([REASON_PROCESS_AGAIN, BOOK_REFUSED.body.replace(/<[^>]+>/g, ' ')].filter(breaksWording)).toEqual([])
  })
})
