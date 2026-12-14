import { screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { REFERENCES_MEMBER, REFERENCES_REPORT, REFERENCES_UNCHECKED, addSourceNotNamingTheChemical, resetD7Db } from '../../api/mocks/d7'
import { renderApp } from '../../test/render'
import { CHEMICAL_WHY, READING_ASK, REJECT_WHY, TITLE, TO_CHECK, TO_REPORT } from './words'

/**
 * Validate the references (D7): the work the citation check lists, a person's
 * verdict on each reference and on each sentence citing it, and what the page
 * says when there is no work to show.
 */

beforeEach(() => resetD7Db())

async function open(id: string) {
  const r = renderApp(`/studies/${id}/references`)
  await screen.findByRole('heading', { level: 3, name: TITLE })
  await screen.findByTestId('what')
  return r
}

describe('a report whose citations were checked', () => {
  it('lists what is still to do, opens a reference, and records a verdict on it and on its sentences', async () => {
    const { user } = await open(REFERENCES_REPORT)
    expect(await screen.findByTestId('validation-say')).toHaveTextContent('0 of 5 verdicts given (0 of 2 references complete)')
    expect(screen.getByTestId('row-smith2020')).toHaveTextContent('[1]')
    expect(screen.getByTestId('row-smith2020')).toHaveTextContent('0 of 3')

    await user.click(screen.getByTestId('row-smith2020'))
    const ref = await screen.findByTestId('reference-smith2020')
    expect(within(ref).getByTestId('open-smith2020')).toHaveAttribute('href', 'https://doi.org/10.1000/smith2020')
    expect(within(ref).getByTestId('open-smith2020')).toHaveAttribute('target', '_blank')
    expect(within(ref).getByTestId('from-smith2020')).toHaveTextContent('A paper of the knowledge base baseline-2026-05')
    expect(within(ref).getByTestId('from-smith2020')).toHaveTextContent('CYP1A1')
    expect(within(ref).getByTestId('statements-smith2020')).toHaveTextContent('CYP1A1 is induced in the liver of exposed rats.')

    await user.click(within(ref).getByTestId('verdict-smith2020-validate'))
    await waitFor(() => expect(screen.getByTestId('verdict-smith2020-state')).toHaveTextContent('Validated'))
    expect(screen.getByTestId('validation-say')).toHaveTextContent('1 of 5 verdicts given')

    await user.click(screen.getByTestId('verdict-smith2020-aaaa000000000001-validate'))
    await user.click(await screen.findByTestId('verdict-smith2020-aaaa000000000002-validate'))
    // the reference is complete: it leaves the list of what is still to do
    await waitFor(() => expect(screen.queryByTestId('row-smith2020')).toBeNull())
    expect(screen.getByTestId('validation-say')).toHaveTextContent('3 of 5 verdicts given (1 of 2 references complete)')
  }, 20000)

  it('asks what is wrong before a rejection, shows it, and lets it be taken back', async () => {
    const { user } = await open(REFERENCES_REPORT)
    await user.click(await screen.findByTestId('row-williams1971'))
    const ref = await screen.findByTestId('reference-williams1971')
    expect(within(ref).getByTestId('statements-williams1971')).toHaveTextContent('There are no extracted statements for this source')

    await user.click(within(ref).getByTestId('verdict-williams1971-reject'))
    expect(within(ref).getByTestId('verdict-williams1971-reject-go')).toBeDisabled()
    await user.type(within(ref).getByLabelText(REJECT_WHY), 'The year is 1972.')
    await user.click(within(ref).getByTestId('verdict-williams1971-reject-go'))
    await waitFor(() => expect(screen.getByTestId('verdict-williams1971-note')).toHaveTextContent('The year is 1972.'))
    expect(screen.getByTestId('validation-say')).toHaveTextContent('1 verdict is a rejection')
    expect(screen.getByTestId('row-williams1971')).toHaveTextContent('Rejected')

    await user.click(screen.getByTestId('verdict-williams1971-take-back'))
    await waitFor(() => expect(screen.getByTestId('verdict-williams1971-state')).toHaveTextContent('No verdict yet'))
  }, 20000)
})

describe('a source that does not name the test article', () => {
  it('carries a third question, and either answer to it says why', async () => {
    addSourceNotNamingTheChemical()
    const { user } = await open(REFERENCES_REPORT)
    // the question is one more verdict to give
    expect(await screen.findByTestId('validation-say')).toHaveTextContent('0 of 8 verdicts given (0 of 3 references complete)')
    expect(screen.getByTestId('row-iris1990')).toHaveTextContent('0 of 3')
    await user.click(screen.getByTestId('row-iris1990'))
    const section = within(await screen.findByTestId('chemical-iris1990'))
    expect(section.getByText('This source does not name the test article.')).toBeInTheDocument()
    expect(section.getByText(/Looked for: 1,4-Dichlorobenzene \(name\), 106-46-7 \(CAS number\)/)).toBeInTheDocument()
    expect(section.getByText(/a program cannot tell, so the question is asked here/)).toBeInTheDocument()

    // validating asks why too
    await user.click(section.getByTestId('verdict-iris1990-chemical-validate'))
    expect(section.getByTestId('verdict-iris1990-chemical-reject-go')).toBeDisabled()
    await user.type(section.getByLabelText(CHEMICAL_WHY), 'The limit it states is also the 1,4 isomer’s.')
    await user.click(section.getByTestId('verdict-iris1990-chemical-reject-go'))
    await waitFor(() => expect(screen.getByTestId('verdict-iris1990-chemical-state')).toHaveTextContent('Validated'))
    expect(screen.getByTestId('verdict-iris1990-chemical-note')).toHaveTextContent('The limit it states is also the 1,4 isomer’s.')
    expect(screen.getByTestId('validation-say')).toHaveTextContent('1 of 8 verdicts given')

    await user.click(screen.getByTestId('verdict-iris1990-chemical-take-back'))
    await waitFor(() => expect(screen.getByTestId('verdict-iris1990-chemical-state')).toHaveTextContent('No verdict yet'))
    await user.click(screen.getByTestId('verdict-iris1990-chemical-reject'))
    await user.type(screen.getByLabelText(CHEMICAL_WHY), 'It is the summary of the 1,2 isomer.')
    await user.click(screen.getByTestId('verdict-iris1990-chemical-reject-go'))
    await waitFor(() => expect(screen.getByTestId('row-iris1990')).toHaveTextContent('Rejected'))
  }, 30000)

  it('shows a model’s reading of the sentences as a reading, and counts it as no verdict', async () => {
    addSourceNotNamingTheChemical()
    const { user } = await open(REFERENCES_REPORT)
    await user.click(await screen.findByTestId('row-iris1990'))
    const ask = within(await screen.findByTestId('reading-iris1990'))
    expect(ask.getByText(/Its reading is a suggestion/)).toBeInTheDocument()
    await user.click(ask.getByRole('button', { name: READING_ASK }))
    const reading = await screen.findByTestId('reading-cccc000000000001')
    expect(reading).toHaveTextContent('A model’s reading, not a verdict')
    expect(reading).toHaveTextContent('Not about the test article, according to the source')
    expect(reading).toHaveTextContent('1,2-Dichlorobenzene (CASRN 95-50-1)')
    // nothing was validated or rejected by it
    expect(screen.getByTestId('verdict-iris1990-cccc000000000001-state')).toHaveTextContent('No verdict yet')
    expect(screen.getByTestId('validation-say')).toHaveTextContent('0 of 8 verdicts given')
  }, 30000)

  it('does not ask the question of a source of another origin', async () => {
    const { user } = await open(REFERENCES_REPORT)
    await user.click(await screen.findByTestId('row-williams1971'))
    await screen.findByTestId('reference-williams1971')
    expect(screen.queryByTestId('chemical-williams1971')).toBeNull()
    expect(screen.queryByTestId('reading-williams1971')).toBeNull()
  }, 20000)
})

describe('when there is no work to show', () => {
  it('leads to the citation check while none holds', async () => {
    await open(REFERENCES_UNCHECKED)
    const waits = await screen.findByTestId('validation-waits')
    expect(waits).toHaveTextContent('Check the citations first')
    expect(within(waits).getByRole('link', { name: TO_CHECK })).toHaveAttribute('href', `/studies/${REFERENCES_UNCHECKED}/writing?tab=citations`)
    expect(screen.queryByTestId('references')).toBeNull()
  })

  it("leads a study of a report to the report's page", async () => {
    await open(REFERENCES_MEMBER)
    const of = await screen.findByTestId('validation-of-report')
    expect(within(of).getByRole('link', { name: TO_REPORT })).toHaveAttribute('href', `/studies/${REFERENCES_REPORT}/references`)
  })
})
