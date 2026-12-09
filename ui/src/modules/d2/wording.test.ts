import { describe, expect, it } from 'vitest'
import {
  REFUSAL_BACKGROUND_SOURCES_UNREACHABLE,
  STREAM_BACKGROUND_OK,
  STREAM_SUMMARY_OK,
} from '../../api/mocks/fixtures/demo-writing'
import { breaksWording, describeWording } from '../../test/wording'

// The glob is written out here: the bundler resolves it against this file.
const sources = import.meta.glob('./*.{ts,tsx}', { query: '?raw', import: 'default', eager: true })

describeWording(
  'the Written sections page',
  sources,
  ['./Citations.tsx', './PartView.tsx', './WritingPage.tsx', './WrittenSections.tsx', './marks.tsx', './queries.ts', './words.ts'],
  { visibleOnly: true },
)

describe('the texts the Written sections page is served', () => {
  it('the hand-made mock texts follow the same rules', () => {
    const texts = [
      REFUSAL_BACKGROUND_SOURCES_UNREACHABLE.error.say,
      ...[...STREAM_BACKGROUND_OK, ...STREAM_SUMMARY_OK].flatMap((e) => (e.event === 'step' ? [e.say] : [])),
    ]
    expect(texts.filter(breaksWording)).toEqual([])
  })
})
