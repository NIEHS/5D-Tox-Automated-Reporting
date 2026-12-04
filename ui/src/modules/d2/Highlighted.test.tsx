import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { ReferenceEntry } from '../../api/demoWriting'
import { Highlighted } from './Highlighted'
import { sourcesBySlug } from './sourcesBySlug'

/** "Highlight sources in text": each citation is marked and names its source. */

const entry = (slug: string, text: string) => ({ slug, entry: text }) as ReferenceEntry
const SOURCES = sourcesBySlug([
  entry('jonckheere1954', 'Jonckheere AR. Biometrika. 1954.'),
  entry('background-2', 'ATSDR Toxicological Profile.'),
  { slug: 'abc123', token: 'P1', entry: null, title: 'Nrf2 in the liver', venue: 'Redox Biology', year: 2024 } as unknown as ReferenceEntry,
])

describe('highlighting the sources in a text', () => {
  it('marks tokens, numbers and offered papers, and leaves the words as they are', async () => {
    const { container } = render(
      <Highlighted
        text="Trends were tested [[cite:jonckheere1954]]. It is a toxicant [2]. Nrf2 rose [P1, P3]. Odd [[cite:nosuch]]."
        sources={SOURCES}
      />,
    )
    const marks = screen.getAllByTestId('cited-mark')
    expect(marks.map((m) => m.textContent)).toEqual(['[[cite:jonckheere1954]]', '[2]', '[P1, P3]', '[[cite:nosuch]]'])
    expect(container.textContent).toBe('Trends were tested [[cite:jonckheere1954]]. It is a toxicant [2]. Nrf2 rose [P1, P3]. Odd [[cite:nosuch]].')
    expect(marks[3]).toHaveAttribute('data-unknown', 'true')
    expect(marks[0]).not.toHaveAttribute('data-unknown')
    await userEvent.hover(marks[0] as HTMLElement)
    expect(await screen.findByText('Jonckheere AR. Biometrika. 1954.')).toBeInTheDocument()
    await userEvent.hover(marks[1] as HTMLElement)
    expect(await screen.findByText('ATSDR Toxicological Profile.')).toBeInTheDocument()
    // a paper offered to the model is named by its token; one of the two here is not among the sources
    await userEvent.hover(marks[2] as HTMLElement)
    expect(await screen.findByText('Nrf2 in the liver. Redox Biology. 2024')).toBeInTheDocument()
    expect(marks[2]).toHaveAttribute('data-unknown', 'true')
  })

  it('leaves a text with no citation unmarked', () => {
    const { container } = render(<Highlighted text="Nothing is cited here (n = 5)." sources={SOURCES} />)
    expect(screen.queryByTestId('cited-mark')).not.toBeInTheDocument()
    expect(container.textContent).toBe('Nothing is cited here (n = 5).')
  })
})
