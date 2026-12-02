import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import type { Readiness } from '../api/types'
import { PublishReadiness } from './PublishReadiness'

const CHECKS = [
  { id: 'studies', say: 'Whether every study the report covers exists and was processed.' },
  { id: 'pending', say: 'Whether anything the report prints is still pending.' },
]

function show(readiness: Readiness) {
  render(
    <MemoryRouter>
      <PublishReadiness readiness={readiness} studyId="DTXSID1" />
    </MemoryRouter>,
  )
}

describe('PublishReadiness', () => {
  it('says nothing stops publishing only when the full check found nothing', () => {
    show({ ready: true, complete: true, checks: CHECKS, items: [] })
    expect(screen.getByTestId('publish-nothing-found')).toHaveTextContent('Nothing stops the report being published.')
    expect(screen.queryByTestId('publish-partial')).not.toBeInTheDocument()
    expect(screen.getByTestId('publish-checked')).toHaveTextContent('Whether anything the report prints is still pending.')
  })

  it('lists every block in the backend’s words, each once, with the page that clears it or none', () => {
    show({
      ready: false,
      complete: true,
      checks: CHECKS,
      items: [
        { id: 'studies.study_not_processed', level: 'block', say: 'The study has not been processed.', fix: 'P1', study: 'DTXSID1_rat' },
        { id: 'pending.text', level: 'block', section: 'methods', say: 'The Materials and Methods print a placeholder: lot.', fix: null },
        { id: 'pending.text', level: 'block', section: 'methods', say: 'The Materials and Methods print a placeholder: purity.', fix: null },
        { id: 'section.not_approved', level: 'block', section: 'summary', say: 'This section is not approved.', fix: 'D1' },
      ],
    })
    const list = screen.getByRole('list', { name: 'What stops publishing' })
    const [first, lot, purity, summary] = within(list).getAllByRole('listitem') as [HTMLElement, HTMLElement, HTMLElement, HTMLElement]
    expect(within(list).getAllByRole('listitem')).toHaveLength(4)
    // a study's block links to that study's page
    expect(within(first).getByRole('link')).toHaveAttribute('href', expect.stringContaining('DTXSID1_rat'))
    // two placeholders of one section are two rows, with no link: no page states them
    expect(lot).toHaveTextContent('placeholder: lot')
    expect(purity).toHaveTextContent('placeholder: purity')
    expect(within(lot).queryByRole('link')).not.toBeInTheDocument()
    // only a section's own block is prefixed with the section
    expect(lot).not.toHaveTextContent('methods:')
    expect(summary).toHaveTextContent('summary:')
    expect(screen.queryByTestId('publish-nothing-found')).not.toBeInTheDocument()
  })
})
