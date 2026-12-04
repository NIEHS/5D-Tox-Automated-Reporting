import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { App } from 'antd'
import { HttpResponse, http } from 'msw'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import type { Placing } from '../../api/demoWriting'
import { server } from '../../api/mocks/node'
import { PlaceCitation } from './PlaceCitation'

/** Placing a citation at a sentence: the page chooses among what the backend offers. */

const ID = 'DTXSID9000001'

const PLACING: Placing = {
  say: 'A source can be cited at a sentence of this section.',
  allowed: true,
  why_not: null,
  sources: [{ slug: 'jonckheere1954', label: 'A distribution-free k-sample test', kind: 'boilerplate' }],
  sentences: ['The liver was the target.', 'It was mild.'],
  placed: [],
}

function show(placing: Placing) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <App>
          <PlaceCitation studyId={ID} part="summary" placing={placing} />
        </App>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('placing a citation at a sentence', () => {
  it('sends the part, the sentence and the source chosen', async () => {
    const sent: unknown[] = []
    server.use(
      http.post(`/api/v2/studies/${ID}/citations/placed`, async ({ request }) => {
        sent.push(await request.json())
        return HttpResponse.json({ ok: true, id: 'p1', added: true, say: 'The citation is placed.' })
      }),
    )
    show(PLACING)
    const user = userEvent.setup()
    expect(screen.getByTestId('place-citation-go')).toBeDisabled()
    await user.click(screen.getByRole('combobox', { name: 'The source to cite' }))
    await user.click(await screen.findByText('A distribution-free k-sample test'))
    await user.click(screen.getByRole('combobox', { name: 'The sentence that cites it' }))
    await user.click((await screen.findAllByText('It was mild.')).at(-1) as HTMLElement)
    await user.click(screen.getByTestId('place-citation-go'))
    await waitFor(() => expect(sent).toEqual([{ part: 'summary', sentence: 'It was mild.', slug: 'jonckheere1954' }]))
    expect(await screen.findByTestId('place-said')).toHaveTextContent('The citation is placed.')
  })

  it('lists the citations placed, says when one is not printed, and takes one back', async () => {
    const removed: string[] = []
    server.use(
      http.delete(`/api/v2/studies/${ID}/citations/placed/:pid`, ({ params }) => {
        removed.push(String(params.pid))
        return HttpResponse.json({ ok: true, say: 'The citation was taken back.' })
      }),
    )
    show({
      ...PLACING,
      placed: [
        { id: 'p1', slug: 'jonckheere1954', sentence: 'The liver was the target.', source: 'Jonckheere 1954', by: 'person', at: 't', applied: true },
        { id: 'p2', slug: 'jonckheere1954', sentence: 'A sentence that is gone.', source: 'Jonckheere 1954', by: 'person', at: 't', applied: false },
      ],
    })
    expect(screen.getByText('Citations placed by hand in this section (2)')).toBeInTheDocument()
    expect(screen.getAllByText('Not printed: this sentence is no longer in the text')).toHaveLength(1)
    await userEvent.click(screen.getByTestId('take-back-p2'))
    await waitFor(() => expect(removed).toEqual(['p2']))
  })

  it('says why when the section cannot take a citation', () => {
    show({ ...PLACING, allowed: false, why_not: 'This section has no text yet.' })
    expect(screen.getByTestId('place-not-allowed')).toHaveTextContent('This section has no text yet.')
    expect(screen.queryByTestId('place-citation-go')).not.toBeInTheDocument()
  })

  it('says that an approved section stays approved with the change', () => {
    show({ ...PLACING, approved_say: 'This section is approved. The section stays approved with that change.' })
    expect(screen.getByTestId('place-approved')).toHaveTextContent('stays approved')
    expect(screen.getByTestId('place-citation-go')).toBeInTheDocument()
  })
})
