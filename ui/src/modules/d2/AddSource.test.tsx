import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { App } from 'antd'
import { HttpResponse, http } from 'msw'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { server } from '../../api/mocks/node'
import { AddSource } from './AddSource'

/** Adding a source by hand: the form sends the parts of the entry; the backend says whether it is complete. */

const ID = 'DTXSID9000001'

function show(props: Partial<Parameters<typeof AddSource>[0]> = {}) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <App>
          <AddSource studyId={ID} {...props} />
        </App>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('adding a source by hand', () => {
  it('sends the entry and shows what text cites the source by', async () => {
    const sent: unknown[] = []
    server.use(
      http.post(`/api/v2/studies/${ID}/sources`, async ({ request }) => {
        sent.push(await request.json())
        return HttpResponse.json({
          ok: true,
          slug: 's0123456789',
          token: '[[cite:s0123456789]]',
          entry: 'Doe J. A paper. J Tox. 2020.',
          added: true,
          say: 'The source is recorded. It is listed in the references once printed text cites it.',
        })
      }),
    )
    show()
    const user = userEvent.setup()
    await user.click(screen.getByTestId('add-source'))
    await user.type(await screen.findByLabelText('Authors'), 'Doe J')
    await user.type(screen.getByLabelText('Title'), 'A paper')
    await user.type(screen.getByLabelText('Year'), '2020')
    await user.click(screen.getByRole('button', { name: 'Record the source' }))
    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]).toMatchObject({ kind: 'paper', authors: 'Doe J', title: 'A paper', year: '2020' })
    const added = await screen.findByTestId('source-added')
    expect(added).toHaveTextContent('The source is recorded.')
    expect(added).toHaveTextContent('[[cite:s0123456789]]')
  })

  it('starts from what is recorded of a listed source, and keeps the name the text cites it by', async () => {
    const sent: unknown[] = []
    server.use(
      http.post(`/api/v2/studies/${ID}/sources`, async ({ request }) => {
        sent.push(await request.json())
        return HttpResponse.json({ ok: true, slug: 'doe2020', token: '[[cite:doe2020]]', entry: 'Doe J. A paper. 2020.', added: true, say: 'The source is recorded.' })
      }),
    )
    show({ initial: { kind: 'paper', title: 'A paper', year: '2020', slug: 'doe2020' }, label: 'Add this source', testid: 'add-this' })
    const user = userEvent.setup()
    await user.click(screen.getByTestId('add-this'))
    expect(await screen.findByLabelText('Title')).toHaveValue('A paper')
    expect(screen.getByText('[[cite:doe2020]]')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Authors'), 'Doe J')
    await user.click(screen.getByRole('button', { name: 'Record the source' }))
    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]).toMatchObject({ kind: 'paper', title: 'A paper', year: '2020', authors: 'Doe J', slug: 'doe2020' })
  })

  it('shows the refusal in the words of the backend when the entry is not complete', async () => {
    server.use(
      http.post(`/api/v2/studies/${ID}/sources`, () =>
        HttpResponse.json(
          { error: { code: 'source_incomplete', status: 422, message: 'the entry lacks authors, container', say: 'The source was not recorded: its entry lacks authors, container.', fix: null, details: {} } },
          { status: 422 },
        ),
      ),
    )
    show()
    const user = userEvent.setup()
    await user.click(screen.getByTestId('add-source'))
    await user.type(await screen.findByLabelText('Title'), 'A paper')
    await user.click(screen.getByRole('button', { name: 'Record the source' }))
    expect(await screen.findByText(/its entry lacks authors, container/)).toBeInTheDocument()
    expect(screen.queryByTestId('source-added')).not.toBeInTheDocument()
  })
})
