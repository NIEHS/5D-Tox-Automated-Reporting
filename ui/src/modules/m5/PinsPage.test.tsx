import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { PINS_BY_ID } from '../../api/mocks/m5'
import { renderApp } from '../../test/render'

/**
 * The Method and report definition page (M5). Everything it shows is the
 * backend's answer, so the tests assert against the fixtures, which are real
 * answers.
 */

const NOT_CHOSEN = 'DTXSID9000001'
const CHOSEN = 'DTXSID6020430_rat'
const REPORT = 'DTXSID6020430'

function served(id: string) {
  const view = PINS_BY_ID[id]
  if (!view) throw new Error(`no fixture for ${id}`)
  return view
}

/** The analysis method's page (M5). */
async function open(id: string) {
  renderApp(`/studies/${id}/pins`)
  return screen.findByRole('heading', { level: 3, name: 'Analysis method' })
}

/** The report definition's page (M7): the same read, the definition's part. */
async function openDefinition(id: string) {
  renderApp(`/studies/${id}/definition`)
  return screen.findByRole('heading', { level: 3, name: 'Report definition' })
}

describe('the analysis method', () => {
  it('says that none is chosen, and shows the proposal with its reason', async () => {
    await open(NOT_CHOSEN)
    const view = served(NOT_CHOSEN)
    expect(await screen.findByTestId('pins-summary')).toHaveTextContent(view.say)
    const proposal = screen.getByTestId('method-proposal')
    expect(proposal).toHaveTextContent(view.method?.suggestion?.name ?? '?')
    expect(proposal).toHaveTextContent(view.method?.suggestion?.why ?? '?')
  })

  it('lists every method with what it describes; the proposed one is marked, none is chosen', async () => {
    await open(NOT_CHOSEN)
    const view = served(NOT_CHOSEN)
    for (const choice of view.method?.choices ?? []) {
      const card = within(await screen.findByTestId(`method-${choice.name}`))
      expect(card.getByText(choice.describes)).toBeInTheDocument()
      expect(card.queryByText('Chosen')).toBeNull()
      expect(card.queryAllByText('Proposed').length).toBe(choice.suggested ? 1 : 0)
      expect(screen.getByTestId(`choose-${choice.name}`)).toBeEnabled()
    }
  })

  it('records a choice only after it is confirmed', async () => {
    await open(NOT_CHOSEN)
    const name = served(NOT_CHOSEN).method?.choices[1]?.name ?? '?'
    await userEvent.click(await screen.findByTestId(`choose-${name}`))
    // Asking is not choosing: the study is unchanged until the answer.
    expect(served(NOT_CHOSEN).method?.chosen).toBe(false)
    await userEvent.click(await screen.findByRole('button', { name: 'Choose it' }))
    await waitFor(() => expect(served(NOT_CHOSEN).method?.name).toBe(name))
    await waitFor(() => expect(screen.getByTestId(`choose-${name}`)).toBeDisabled())
    expect(screen.queryByTestId('method-proposal')).toBeNull()
    expect(screen.getByTestId('pins-summary')).toHaveTextContent(name)
  })

  it('offers following the newest method as a choice of its own', async () => {
    await open(NOT_CHOSEN)
    await userEvent.click(await screen.findByTestId('follow-newest'))
    await userEvent.click(await screen.findByRole('button', { name: 'Choose it' }))
    await waitFor(() => expect(served(NOT_CHOSEN).method?.mode).toBe('track'))
    await waitFor(() => expect(screen.getByTestId('follow-newest')).toHaveTextContent('Following the newest'))
  })

  it('marks the method a study is on, and does not offer it again', async () => {
    await open(CHOSEN)
    const view = served(CHOSEN)
    const name = view.method?.name ?? '?'
    expect(await screen.findByTestId('method-say')).toHaveTextContent(view.method?.say ?? '?')
    expect(within(screen.getByTestId(`method-${name}`)).getAllByText('Chosen').length).toBeGreaterThan(0)
    expect(screen.getByTestId(`choose-${name}`)).toBeDisabled()
    expect(screen.queryByTestId('method-proposal')).toBeNull()
  })
})

describe('the report definition', () => {
  it('names the definition, where it comes from, and how the report follows it', async () => {
    await openDefinition(CHOSEN)
    const definition = served(CHOSEN).definition
    const card = within(await screen.findByTestId('definition'))
    expect(card.getByText(definition.title ?? '?')).toBeInTheDocument()
    expect(card.getByText(definition.source_say ?? '?')).toBeInTheDocument()
    expect(screen.getByTestId('definition-say')).toHaveTextContent(definition.say)
    expect(screen.getByTestId('set-definition-fixed')).toBeDisabled()
    expect(screen.getByTestId('set-definition-track')).toBeEnabled()
  })

  it('sets the report to follow its definition', async () => {
    await openDefinition(CHOSEN)
    await userEvent.click(await screen.findByTestId('set-definition-track'))
    await waitFor(() => expect(served(CHOSEN).definition.mode).toBe('track'))
    await waitFor(() => expect(screen.getByTestId('set-definition-track')).toBeDisabled())
  })
})

describe('a report over several studies', () => {
  it('is told by the study’s frame that the method’s page is not offered', async () => {
    renderApp(`/studies/${REPORT}/pins`)
    expect(await screen.findByText('Analysis method is not offered here.')).toBeInTheDocument()
    expect(screen.queryByTestId('method')).toBeNull()
  })

  it('has its own report definition page, with no method on it', async () => {
    await openDefinition(REPORT)
    expect(await screen.findByTestId('definition')).toBeInTheDocument()
    expect(screen.queryByTestId('method')).toBeNull()
    expect(screen.queryByTestId('pins-summary')).toBeNull()
  })
})
