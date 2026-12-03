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

describe('the sections of the report', () => {
  const chosen = (id: string) =>
    (served(id).definition.sections?.groups ?? []).flatMap((g) => g.sections.filter((s) => s.chosen).map((s) => s.id))

  it('lists what a report may have, with the basic layout ticked and nothing else', async () => {
    await openDefinition(REPORT)
    const card = within(await screen.findByTestId('definition-sections'))
    expect(card.getByRole('checkbox', { name: 'Apical Endpoint Analysis' })).toBeChecked()
    expect(card.getByRole('checkbox', { name: 'Clinical Pathology' })).toBeChecked()
    expect(card.getByRole('checkbox', { name: 'Internal Dose Assessment' })).not.toBeChecked()
    expect(card.getByRole('checkbox', { name: 'Foreword' })).not.toBeChecked()
    expect(screen.getByTestId('save-sections')).toBeDisabled()
    expect(screen.getByTestId('definition-download')).toHaveAttribute('href', `/api/v2/studies/${REPORT}/pins/definition/workbook`)
  })

  it('saves the sections ticked; a part goes with the section it is within', async () => {
    await openDefinition(REPORT)
    const card = within(await screen.findByTestId('definition-sections'))
    await userEvent.click(card.getByRole('checkbox', { name: 'Internal Dose Assessment' }))
    await userEvent.click(card.getByRole('checkbox', { name: 'Apical Endpoint Analysis' }))
    expect(card.getByRole('checkbox', { name: 'Clinical Pathology' })).not.toBeChecked()
    await userEvent.click(screen.getByTestId('save-sections'))
    await waitFor(() => expect(chosen(REPORT)).toEqual(['gene-sets', 'appendix-a']))
  })

  it('creates a definition for a report that has none', async () => {
    await openDefinition(NOT_CHOSEN)
    const save = await screen.findByTestId('save-sections')
    expect(save).toHaveTextContent('Create the definition with these sections')
    expect(save).toBeEnabled()
    await userEvent.click(save)
    await waitFor(() => expect(served(NOT_CHOSEN).definition.sections?.stated).toBe(true))
  })

  it('is the report’s to state: a study of a report shows them and links to the report', async () => {
    await openDefinition(CHOSEN)
    const card = within(await screen.findByTestId('definition-sections'))
    expect(card.getByTestId('sections-not-allowed')).toHaveTextContent('stated for the report')
    expect(card.getByRole('checkbox', { name: 'Foreword' })).toBeDisabled()
    expect(card.getByRole('link', { name: 'Open the report' })).toHaveAttribute('href', `/studies/${REPORT}/definition`)
    expect(screen.queryByTestId('save-sections')).toBeNull()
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
