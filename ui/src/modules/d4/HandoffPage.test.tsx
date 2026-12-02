import { screen, waitFor, within } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { beforeEach, describe, expect, it } from 'vitest'
import { API_V2 } from '../../api/client'
import { HANDOFF_COMPANION, HANDOFF_MEMBER, HANDOFF_NOT_PROCESSED, HANDOFF_REPORT, HANDOFF_VIEW, resetD4Db } from '../../api/mocks/d4'
import { server } from '../../api/mocks/node'
import { renderApp } from '../../test/render'
import { COMPARE, HAND_OUT_ACT, NOTHING_CHOSEN, RECORD_NONE } from './words'

/**
 * Word and Overleaf (D4, first version), against the backend's own answers
 * for the NIEHS-12 report: the hand-out and its record, the comparison of a
 * report body that comes back, and what the page says it does not do.
 */

beforeEach(() => resetD4Db())

async function open(id: string) {
  const r = renderApp(`/studies/${id}/handoff`)
  await screen.findByRole('heading', { level: 3, name: 'Word and Overleaf' })
  return r
}

function chooser() {
  const input = document.querySelector<HTMLInputElement>('[data-testid="return-latex"] input[type="file"]')
  if (!input) throw new Error('the page offers no way to choose a file')
  return input
}

const tex = (name: string, body = '%% rlm:begin node background\nEdited.\n%% rlm:end node background\n') => new File([body], name, { type: 'text/plain' })

describe('a report that can be handed out', () => {
  it('says it is a draft and why, offers both files, and compares nothing before a hand-out', async () => {
    await open(HANDOFF_REPORT)
    expect(screen.getByTestId('handoff-summary')).toHaveTextContent('The report has not been handed out yet.')
    const draft = screen.getByTestId('handoff-draft')
    expect(draft).toHaveTextContent('DRAFT. 3 things found by the checks stop the report being published.')
    expect(draft).toHaveTextContent("the file's name says so, the document itself does not")
    // the report's own item and its studies' items, each led to where it is cleared
    expect(within(draft).getAllByText('Blocks')).toHaveLength(3)
    expect(within(draft).getByTestId('publish-partial')).toBeInTheDocument()

    expect(screen.getByRole('button', { name: HAND_OUT_ACT.word })).toBeEnabled()
    expect(screen.getByRole('button', { name: HAND_OUT_ACT.latex })).toBeEnabled()
    expect(screen.getByTestId('handouts')).toHaveTextContent(RECORD_NONE)

    expect(screen.getByTestId('return-word')).toHaveTextContent('A Word document: not built')
    expect(screen.getByTestId('return-word')).toHaveTextContent('cannot be brought in yet')
    expect(screen.getByTestId('return-latex-say')).toHaveTextContent('can be compared once the LaTeX source has been handed out')
    expect(screen.queryByTestId('compare')).not.toBeInTheDocument()
  })

  it('a hand-out is recorded and its file offered under a name that says DRAFT', async () => {
    const { user } = await open(HANDOFF_REPORT)
    await user.click(screen.getByRole('button', { name: HAND_OUT_ACT.word }))
    const made = await screen.findByTestId('hand-out-made')
    expect(made).toHaveTextContent('Recorded as hand-out 1. The file is ready to download.')
    const link = within(made).getByRole('link')
    expect(link).toHaveAttribute('href', `${API_V2}/studies/${HANDOFF_REPORT}/handoff/handouts/1/file`)
    expect(link).toHaveAttribute('download', `${HANDOFF_REPORT}-report-DRAFT.docx`)

    const row = await screen.findByTestId('handout-1')
    expect(row).toHaveTextContent('Hand-out 1: Word document')
    expect(row).toHaveTextContent('DRAFT')
    expect(row).toHaveTextContent('The report has not changed since this hand-out.')
    expect(row).toHaveTextContent('Mark of the report it was made from: f559f93e')
    await waitFor(() => expect(screen.getByTestId('handoff-summary')).toHaveTextContent('The report was last handed out as a Word document.'))
    // a Word hand-out gives nothing to compare a returned version with
    expect(screen.queryByTestId('compare')).not.toBeInTheDocument()
  })

  it('a refused hand-out says why, and nothing is recorded', async () => {
    server.use(
      http.post(`${API_V2}/studies/:id/handoff/handouts`, () =>
        HttpResponse.json(
          {
            error: {
              code: 'handoff_report_changed',
              status: 409,
              message: 'changed while its word hand-out was made',
              say: 'The report changed while the hand-out was being made, so nothing was recorded. Hand it out again.',
              fix: null,
              details: {},
            },
          },
          { status: 409 },
        ),
      ),
    )
    const { user } = await open(HANDOFF_REPORT)
    await user.click(screen.getByRole('button', { name: HAND_OUT_ACT.word }))
    expect(await screen.findByText(/The report changed while the hand-out was being made/)).toBeInTheDocument()
    expect(screen.queryByTestId('hand-out-made')).not.toBeInTheDocument()
    expect(screen.getByTestId('handouts')).toHaveTextContent(RECORD_NONE)
  })

  it('a hand-out of a report that changed since offers no file', async () => {
    const [word] = HANDOFF_VIEW.handouts
    server.use(
      http.get(`${API_V2}/studies/:id/handoff`, () =>
        HttpResponse.json({
          ...HANDOFF_VIEW,
          handouts: [
            {
              ...word,
              current: false,
              file: null,
              say: 'The report has changed since this hand-out. The document as handed out can no longer be downloaded here.',
            },
          ],
        }),
      ),
    )
    await open(HANDOFF_REPORT)
    const row = screen.getByTestId('handout-2')
    expect(row).toHaveTextContent('can no longer be downloaded here')
    expect(within(row).queryByRole('link')).not.toBeInTheDocument()
  })
})

describe('a report body that comes back from Overleaf', () => {
  async function handedOut() {
    const r = await open(HANDOFF_REPORT)
    await r.user.click(screen.getByRole('button', { name: HAND_OUT_ACT.latex }))
    await screen.findByTestId('handout-1')
    await waitFor(() => expect(screen.getByTestId('compare')).toBeInTheDocument())
    return r
  }

  it('is compared part by part with the body as handed out, and the page says nothing was changed', async () => {
    const { user } = await handedOut()
    expect(screen.getByTestId('return-latex-say')).toHaveTextContent('compared with the report as handed out in hand-out 1')
    expect(screen.getByTestId('compare')).toBeDisabled()
    expect(screen.getByText(NOTHING_CHOSEN)).toBeInTheDocument()

    await user.upload(chooser(), tex('report.tex'))
    await user.click(screen.getByRole('button', { name: COMPARE }))

    const summary = await screen.findByTestId('comparison-summary')
    expect(summary).toHaveTextContent('The text of 3 parts of the report was changed.')
    expect(summary).toHaveTextContent('compared with hand-out 1')
    expect(summary).toHaveTextContent('Nothing was changed by this comparison and it is not kept')

    const background = screen.getByTestId('change-background')
    expect(background).toHaveTextContent('Background')
    expect(background).toHaveTextContent('1 line changed')
    expect(background.querySelector('ins')).toHaveTextContent('a colorless liquid')
    expect(background.querySelector('del')).toHaveTextContent('hydrocarbon.')
    const added = screen.getByTestId('change-mm-clin-obs')
    expect(added).toHaveTextContent('Clinical Observations')
    expect(added).toHaveTextContent('in Materials and Methods / Clinical Examinations and Sample Collection')
    expect(within(added).getByText('Added')).toBeInTheDocument()

    // what could not be attributed to a part is said, not absorbed
    expect(screen.getByTestId('comparison-structure')).toHaveTextContent('Table 3. Summary of Select Organ Weights')
    expect(screen.getByTestId('comparison-structure')).toHaveTextContent('its section marks are gone from the returned version')
  })

  it('a version that reads the same says so', async () => {
    const { user } = await handedOut()
    await user.upload(chooser(), tex('report.tex', '%% rlm:begin node background\nunchanged\n%% rlm:end node background\n'))
    await user.click(screen.getByRole('button', { name: COMPARE }))
    expect(await screen.findByTestId('comparison-summary')).toHaveTextContent('reads the same as the report as it was handed out')
    expect(screen.queryByTestId('comparison-structure')).not.toBeInTheDocument()
  })

  it('a file that is not the report body is refused in the backend’s words', async () => {
    const { user } = await handedOut()
    await user.upload(chooser(), tex('notes.tex', 'Some notes.'))
    await user.click(screen.getByRole('button', { name: COMPARE }))
    expect(await screen.findByText(/carries none of the section marks of the report that was handed out/)).toBeInTheDocument()
    expect(screen.queryByTestId('comparison')).not.toBeInTheDocument()
  })
})

describe('Overleaf', () => {
  it('says the automatic exchange is not available, what it needs, and how the hand-off goes by file', async () => {
    await open(HANDOFF_REPORT)
    expect(screen.getByTestId('overleaf-say')).toHaveTextContent('The automatic exchange with Overleaf is not available in this installation')
    expect(screen.getByTestId('need-repository')).toHaveTextContent('Not in place')
    expect(screen.getByTestId('need-github_command')).toHaveTextContent('In place')
    expect(screen.getByTestId('need-github_sign_in')).toHaveTextContent('The server is not signed in to GitHub')
    expect(within(screen.getByTestId('overleaf-by-file')).getAllByRole('listitem')).toHaveLength(4)
  })
})

describe('what the page does not do', () => {
  it('is named on the page', async () => {
    await open(HANDOFF_REPORT)
    const notBuilt = screen.getByTestId('handoff-not-built')
    expect(within(notBuilt).getAllByRole('listitem')).toHaveLength(4)
    expect(notBuilt).toHaveTextContent('Reading a returned Word document.')
    expect(notBuilt).toHaveTextContent('The report changelog')
  })
})

describe('a session that hands nothing out', () => {
  it('a study of a report is sent to the report', async () => {
    await open(HANDOFF_MEMBER)
    const why = screen.getByTestId('hands-nothing-out')
    expect(why).toHaveTextContent('Its text is handed out with that report')
    expect(within(why).getByRole('link', { name: `Open Word and Overleaf of the report ${HANDOFF_REPORT}` })).toHaveAttribute(
      'href',
      `/studies/${HANDOFF_REPORT}/handoff`,
    )
    expect(screen.queryByTestId('hand-out')).not.toBeInTheDocument()
    expect(screen.queryByTestId('bring-back')).not.toBeInTheDocument()
    expect(screen.getByTestId('handoff-not-built')).toBeInTheDocument()
  })

  it('a study that is not processed is sent to Process', async () => {
    await open(HANDOFF_NOT_PROCESSED)
    const why = screen.getByTestId('hands-nothing-out')
    expect(why).toHaveTextContent('There is no report to hand out yet')
    expect(within(why).getByRole('link', { name: `Go to Process of ${HANDOFF_NOT_PROCESSED}` })).toHaveAttribute(
      'href',
      `/studies/${HANDOFF_NOT_PROCESSED}/process`,
    )
    expect(screen.queryByTestId('hand-out')).not.toBeInTheDocument()
  })

  it('a published book’s content is not offered the page at all (the frame says so)', async () => {
    renderApp(`/studies/${HANDOFF_COMPANION}/handoff`)
    expect(await screen.findByText('Word and Overleaf is not offered here.')).toBeInTheDocument()
    expect(screen.queryByTestId('hand-out')).not.toBeInTheDocument()
  })
})
