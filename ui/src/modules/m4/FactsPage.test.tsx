import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FACTS_BY_ID } from '../../api/mocks/m4'
import { renderApp } from '../../test/render'

/**
 * The Study facts page (M4). Everything it shows is the backend's answer, so
 * the tests assert against the fixtures, which are real answers.
 */

const STATED = 'DTXSID6020430_rat'
const MISSING = 'DTXSID9000001'
const PENDING = 'DTXSID50469320'
const REPORT = 'DTXSID6020430'

function served(id: string) {
  const view = FACTS_BY_ID[id]
  if (!view) throw new Error(`no fixture for ${id}`)
  return view
}

async function open(id: string) {
  renderApp(`/studies/${id}/facts`)
  return screen.findByRole('heading', { level: 3, name: 'Study facts' })
}

describe('the study’s facts', () => {
  it('shows every fact with its value and where it comes from', async () => {
    await open(STATED)
    const view = served(STATED)
    const table = within(await screen.findByTestId('facts'))
    for (const fact of view.facts) {
      expect(table.getByText(fact.label)).toBeInTheDocument()
      if (fact.value_say) expect(screen.getByTestId(`fact-${fact.key}`)).toHaveTextContent(fact.value_say)
      expect(table.getAllByText(fact.source_say).length).toBeGreaterThan(0)
    }
    expect(screen.getByTestId('fact-mark-dosing_days')).toHaveTextContent('Stated in the workbook')
    expect(screen.getByTestId('fact-mark-vehicle')).toHaveTextContent('Does not apply')
    expect(screen.getByTestId('facts-summary')).toHaveTextContent(view.say)
  })

  it('lists the details the Methods print, stated or not, with nowhere to type them', async () => {
    await open(STATED)
    const card = within(await screen.findByTestId('facts-details'))
    expect(card.getByText(/Details the Materials and Methods print \(1 of 3 stated\)/)).toBeInTheDocument()
    expect(card.getByText(/holds publishing/)).toBeInTheDocument()
    expect(screen.getByTestId('detail-animalSource')).toHaveTextContent('Animals were obtained from the supplier')
    expect(screen.getByTestId('detail-mark-animalSource')).toHaveTextContent('Stated in the workbook')
    // one not stated says what to enter, in the workbook
    expect(screen.getByTestId('detail-doseRationale')).toHaveTextContent('Why the top dose')
    expect(screen.getByTestId('detail-mark-doseRationale')).toHaveTextContent('Not stated')
    expect(card.queryByRole('textbox')).not.toBeInTheDocument()
  })

  it('names a fact that is not settled, and offers nowhere to type it', async () => {
    await open(MISSING)
    expect(await screen.findByTestId('fact-dosing_days')).toHaveTextContent('Not settled')
    expect(screen.getByTestId('fact-mark-dosing_days')).toHaveTextContent('Missing')
    expect(screen.getByTestId('facts-no-workbook')).toBeInTheDocument()
    // A fact is data: it arrives in a file. The page has no field for one.
    expect(within(screen.getByTestId('facts')).queryByRole('textbox')).toBeNull()
    expect(within(screen.getByTestId('facts')).queryByRole('combobox')).toBeNull()
  })

  it('hands the workbook out as a download and takes files in', async () => {
    await open(MISSING)
    const view = served(MISSING)
    const link = await screen.findByTestId('facts-download')
    expect(link).toHaveAttribute('href', view.download?.path)
    expect(within(screen.getByTestId('facts-workbook')).getByTestId('dropzone')).toBeInTheDocument()
  })

  it('says what the workbook taken in states', async () => {
    await open(STATED)
    const view = served(STATED)
    const taken = await screen.findByTestId('facts-workbook-taken')
    expect(taken).toHaveTextContent(view.workbook?.name ?? '?')
    for (const one of view.workbook?.states ?? []) expect(taken).toHaveTextContent(one.label)
  })

  it('offers the file check when a workbook was brought in and not yet taken', async () => {
    await open(PENDING)
    expect(await screen.findByTestId('facts-summary')).toHaveTextContent(served(PENDING).say)
    await userEvent.click(screen.getByTestId('facts-check'))
    // The check runs in the wait and the page is read again when it ends.
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(screen.getByTestId('facts-summary')).toBeInTheDocument()
  })

  it('offers no check when nothing waits on one', async () => {
    await open(STATED)
    await screen.findByTestId('facts-summary')
    expect(screen.queryByTestId('facts-check')).toBeNull()
  })

  it('is not offered for a report over several studies, whose studies state their own facts', async () => {
    // The study's frame answers before the page does (the shell's rule for a report).
    renderApp(`/studies/${REPORT}/facts`)
    expect(await screen.findByText('Study facts is not offered here.')).toBeInTheDocument()
    expect(screen.queryByTestId('facts-workbook')).toBeNull()
  })
})
