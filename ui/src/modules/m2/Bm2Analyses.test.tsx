import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { HttpResponse, http } from 'msw'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import type { Bm2Analyses, FilesView } from '../../api/files'
import { server } from '../../api/mocks/node'
import { Bm2AnalysesPanel } from './Bm2Analyses'

/** A study team's non-genomic project: what it holds, and the choice when the files do not decide. */

const ID = 'DTXSID9000001'
const NAME = 'x_NonGenomic.bm2'

function analysis(number: string, belongs: boolean | null, kind: string, endpoint: string) {
  return {
    name: `${number}_Input_BMD`,
    experiment: `${number}_Input`,
    study_number: number,
    belongs,
    kinds: [kind],
    unnamed: 0,
    endpoints: [{ name: endpoint, kind }],
  }
}

function held(chosen: string | null): Bm2Analyses {
  return {
    say: chosen
      ? `1 of its 2 analyses are of this study (${chosen}): Body Weight.`
      : "It holds analyses of 108020004 and 108020005. Which are this study's is not settled.",
    kept_say: "Its analyses of this study are combined with the study's data.",
    check_again_say: chosen ? 'The choice was made after the last file check, which recorded none. Check the files again for it to take effect.' : null,
    chosen,
    basis: chosen ? 'stated' : null,
    basis_say: chosen ? "A person said these are this study's." : null,
    needs_choice: !chosen,
    choices: [
      { study_number: '108020004', analyses: 1, own: false },
      { study_number: '108020005', analyses: 1, own: false },
    ],
    kinds: ['Body Weight'],
    analyses: [
      analysis('108020004', chosen ? chosen === '108020004' : null, 'Clinical Chemistry', 'Cholesterol'),
      analysis('108020005', chosen ? chosen === '108020005' : null, 'Body Weight', 'Body Weight Gain'),
    ],
    act: { allowed: true, code: null, say: null },
  }
}

function show(value: Bm2Analyses) {
  const view = { id: ID, files_token: 't1' } as FilesView
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Bm2AnalysesPanel name={NAME} held={value} view={view} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return within(screen.getByTestId(`analyses-${NAME}`))
}

describe('a project of benchmark dose analyses', () => {
  it('shows each analysis with its study number, its kinds and its endpoints, and asks when it is not settled', async () => {
    const sent: unknown[] = []
    server.use(
      http.put(`/api/v2/studies/${ID}/files/${NAME}/analyses-study`, async ({ request }) => {
        sent.push(await request.json())
        return HttpResponse.json({ files: [NAME], say: 'Recorded.', files_token: 't2' })
      }),
    )
    const panel = show(held(null))
    expect(panel.getByTestId('analyses-say')).toHaveTextContent('is not settled')
    expect(panel.getAllByText('Not settled')).toHaveLength(2)
    expect(panel.getByText('Cholesterol (Clinical Chemistry)')).toBeInTheDocument()
    expect(panel.getByTestId('analyses-state')).toBeDisabled()
    expect(panel.queryByTestId('analyses-check-again')).toBeNull()

    const user = userEvent.setup()
    await user.click(panel.getByRole('combobox', { name: "The study number of this study's analyses" }))
    await user.click(await screen.findByText('108020005 (1 analysis)'))
    await user.click(panel.getByTestId('analyses-state'))
    await waitFor(() => expect(sent).toEqual([{ study_number: '108020005', files_token: 't1' }]))
  })

  it('says whose each analysis is once it is settled, and lets a stated choice be taken back', async () => {
    const sent: unknown[] = []
    server.use(
      http.put(`/api/v2/studies/${ID}/files/${NAME}/analyses-study`, async ({ request }) => {
        sent.push(await request.json())
        return HttpResponse.json({ files: [NAME], say: 'Taken back.', files_token: 't2' })
      }),
    )
    const panel = show(held('108020005'))
    expect(panel.queryByTestId('analyses-choose')).toBeNull()
    expect(panel.getByText("This study's")).toBeInTheDocument()
    expect(panel.getByText('Set aside')).toBeInTheDocument()
    expect(panel.getByText("A person said these are this study's.")).toBeInTheDocument()
    expect(panel.getByTestId('analyses-check-again')).toHaveTextContent('Check the files again')
    await userEvent.click(panel.getByTestId('analyses-take-back'))
    await waitFor(() => expect(sent).toEqual([{ study_number: null, files_token: 't1' }]))
  })
})
