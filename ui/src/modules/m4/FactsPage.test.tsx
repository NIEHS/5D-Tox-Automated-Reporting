import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FACTS_BY_ID, SAVED } from '../../api/mocks/m4'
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
    expect(screen.getByTestId('fact-mark-dosing_days')).toHaveTextContent('Stated')
    expect(screen.getByTestId('fact-mark-vehicle')).toHaveTextContent('Does not apply')
    expect(screen.getByTestId('facts-summary')).toHaveTextContent(view.say)
  })

  it('offers each fact a person may state, with its allowed values, already filled with what is stated', async () => {
    await open(STATED)
    const form = within(await screen.findByTestId('facts-form'))
    const view = served(STATED)
    for (const f of view.form?.fields ?? []) expect(form.getByTestId(`fill-${f.key}`)).toHaveTextContent(f.label)
    expect(form.getByRole('spinbutton', { name: 'Number of dosing days' })).toHaveValue('5')
    expect(form.getByTestId('fill-dosingSchedule')).toHaveTextContent('6 hours plus T90 per day')
    // the details the Methods print are filled in with them
    expect(form.getByText(/Details the Materials and Methods print \(1 of 3 stated\)/)).toBeInTheDocument()
    expect(form.getByText(/holds publishing/)).toBeInTheDocument()
    expect(form.getByRole('textbox', { name: 'Animal source' })).toHaveValue(
      'Animals were obtained from the supplier named in the study records.',
    )
    expect(form.getByRole('textbox', { name: 'Dose selection rationale' })).toHaveValue('')
  })

  it('lists each strain with its supplier designation in full, and saves the strain and the designation', async () => {
    const user = userEvent.setup()
    await open(STATED)
    const form = within(await screen.findByTestId('facts-form'))
    // the fixture states the plain strain, with no designation on record
    await user.click(form.getByRole('combobox', { name: 'Strain' }))
    await user.click(await screen.findByTitle('Sprague Dawley (Hsd:Sprague Dawley® SD®)'))
    await user.click(form.getByTestId('facts-save'))
    expect(await screen.findByTestId('facts-saved')).toBeInTheDocument()
    const sent = SAVED[SAVED.length - 1]
    expect(sent?.statement.fields.strain).toBe('Sprague-Dawley')
    expect(sent?.statement.designation).toBe('(Hsd:Sprague Dawley® SD®)')
  })

  it('saves the facts and the details together, as one statement', async () => {
    const user = userEvent.setup()
    await open(STATED)
    const form = within(await screen.findByTestId('facts-form'))
    await user.type(form.getByRole('textbox', { name: 'Dose selection rationale' }), 'The top concentration was the limit.')
    await user.click(form.getByTestId('facts-save'))
    expect(await screen.findByTestId('facts-saved')).toHaveTextContent('Saved')
    const sent = SAVED[SAVED.length - 1]
    expect(sent?.id).toBe(STATED)
    expect(sent?.statement.fields.dosingDays).toBe(5)
    expect(sent?.statement.details.doseRationale).toBe('The top concentration was the limit.')
    expect(sent?.statement.details.animalSource).toMatch(/^Animals were obtained/)
    expect(sent?.statement.details.dataAccession).toBeNull()
  })

  it('holds the number of dosing days to its range, so what is sent is usable', async () => {
    const user = userEvent.setup()
    await open(MISSING)
    const form = within(await screen.findByTestId('facts-form'))
    const days = form.getByRole('spinbutton', { name: 'Number of dosing days' })
    await user.type(days, '400')
    await user.click(form.getByTestId('facts-save'))
    expect(await screen.findByTestId('facts-saved')).toBeInTheDocument()
    expect(Number(SAVED[SAVED.length - 1]?.statement.fields.dosingDays)).toBeLessThanOrEqual(365)
  })

  it('names a fact that is not settled, and says it is filled in below', async () => {
    await open(MISSING)
    expect(await screen.findByTestId('fact-dosing_days')).toHaveTextContent('Not settled')
    expect(screen.getByTestId('fact-mark-dosing_days')).toHaveTextContent('Missing')
    expect(within(screen.getByTestId('facts')).getAllByText(/Fill it in below/).length).toBeGreaterThan(0)
    // the table of facts only shows; the form below is where a fact is stated
    expect(within(screen.getByTestId('facts')).queryByRole('textbox')).toBeNull()
  })

  it('shows the import of a study facts workbook as not available yet', async () => {
    await open(MISSING)
    const control = await screen.findByTestId('facts-import')
    expect(control).toBeDisabled()
    expect(control).toHaveTextContent('Import a study facts workbook')
    expect(screen.getByTestId('facts-import-say')).toHaveTextContent(served(MISSING).form?.import.say ?? '?')
    // the workbook can be downloaded to read; bringing one in is what is not offered
    expect(screen.getByTestId('facts-download')).toHaveAttribute('href', `/api/v2/studies/${MISSING}/facts/workbook`)
    expect(within(screen.getByTestId('facts-workbook')).queryByTestId('dropzone')).toBeNull()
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
    // A report has the page (it is where a study starts); the page says whose facts they are.
    renderApp(`/studies/${REPORT}/facts`)
    expect(await screen.findByTestId('facts-do-not-apply')).toHaveTextContent(/each of its studies does/)
    expect(screen.queryByTestId('facts-form')).toBeNull()
    expect(screen.queryByTestId('facts-workbook')).toBeNull()
  })
})
