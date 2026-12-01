import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { DATA_REVIEW_RAT, REVIEW_NOT_COMBINED, REVIEW_STUDY } from '../../api/mocks/m6'
import { DEMO_LIVE_REPORT } from '../../api/mocks/fixtures/demoData'
import { renderApp } from '../../test/render'

/**
 * Data review (M6), against the backend's own answer for the NIEHS-12 rat
 * study (before its sample sheet was brought in).
 */

async function open(id: string) {
  const r = renderApp(`/studies/${id}/data-review`)
  await screen.findByRole('heading', { level: 3, name: 'Data review' })
  return r
}

describe('a study whose files are combined', () => {
  it('says what needs a look, that the page stops nothing, and the next step', async () => {
    await open(REVIEW_STUDY)
    const summary = screen.getByTestId('review-summary')
    expect(summary).toHaveTextContent(DATA_REVIEW_RAT.say)
    expect(summary).toHaveTextContent('Nothing on this page stops the analysis.')
    expect(within(summary).getByRole('link', { name: DATA_REVIEW_RAT.next!.say })).toBeInTheDocument()
    // a page that informs has no act
    expect(screen.queryByRole('button', { name: /approve|accept|save|run/i })).not.toBeInTheDocument()
  })

  it('keeps the animals and the gene expression samples apart, and says the record does not', async () => {
    await open(REVIEW_STUDY)
    const counts = screen.getByTestId('counts')
    expect(counts).toHaveTextContent('Animals61')
    expect(counts).toHaveTextContent('Core: 40')
    expect(counts).toHaveTextContent('Biosample: 21')
    expect(counts).toHaveTextContent('198')
    expect(counts).toHaveTextContent('0 traced to an animal, 198 not')
    expect(screen.getByTestId('recorded-total')).toHaveTextContent('counts 259: it lists each gene expression sample as if it were an animal')
  })

  it('the checklist says what each step settled, and links to where the rest is settled', async () => {
    await open(REVIEW_STUDY)
    const files = screen.getByTestId('check-files')
    expect(files).toHaveAttribute('data-state', 'attention')
    expect(within(files).getByRole('link', { name: 'Go to Study files' })).toHaveAttribute('href', `/studies/${REVIEW_STUDY}/files`)
    const facts = screen.getByTestId('check-facts')
    expect(facts).toHaveAttribute('data-state', 'ok')
    expect(facts).toHaveTextContent('Settled')
    expect(within(facts).queryByRole('link')).not.toBeInTheDocument()
    expect(screen.getByTestId('check-samples')).toHaveTextContent('198 of the 198 gene expression samples are not traced to an animal')
  })

  it('shows each group, and each assay’s animals with data beside the size of the group', async () => {
    await open(REVIEW_STUDY)
    const groups = within(screen.getByRole('table', { name: 'The animals, by group' }))
    const control = groups.getByText('0 ppm').closest('tr') as HTMLElement
    expect(control).toHaveTextContent('13') // 10 core, 3 biosample
    const chem = screen.getByTestId('assay-Clinical Chemistry')
    expect(chem).toHaveTextContent('10 of 13')
    expect(chem).toHaveTextContent('5 of 8')
    // run on the core animals alone: said as that, not left to read as a hole
    expect(chem).toHaveTextContent('All 40 core animals; none of the 21 biosample animals.')
    expect(screen.getByTestId('assay-Body Weight')).toHaveTextContent('All 40 core animals; all 21 biosample animals.')
    expect(screen.getByTestId('assay-Clinical')).toHaveTextContent('Clinical Observations')
  })

  it('lists every animal, closed until opened, and finds one by its number', async () => {
    const { user } = await open(REVIEW_STUDY)
    expect(screen.getByTestId('animals-heading')).toHaveTextContent('Every animal (61)')
    expect(screen.queryByRole('table', { name: 'Every animal' })).not.toBeInTheDocument()
    await user.click(screen.getByTestId('animals-heading'))
    const table = await screen.findByRole('table', { name: 'Every animal' })
    expect(within(table).getAllByRole('row').length).toBeGreaterThan(20)
    await user.type(screen.getByRole('searchbox', { name: 'Find an animal' }), '202')
    const rows = within(screen.getByRole('table', { name: 'Every animal' })).getAllByRole('row')
    expect(rows).toHaveLength(2) // the heading and animal 202
    expect(rows[1]).toHaveTextContent('202')
  })

  it('lists the values the study’s own package left out, each with its reason and the file that names it', async () => {
    await open(REVIEW_STUDY)
    const left = screen.getByTestId('left-out')
    const one = DATA_REVIEW_RAT.left_out[0]!
    expect(left).toHaveTextContent(one.animal_id)
    expect(left).toHaveTextContent(String(one.endpoint))
    expect(left).toHaveTextContent(String(one.reason_say))
    expect(left).toHaveTextContent(String(one.stated_in))
    expect(left).toHaveTextContent('no test decides which value is an outlier')
  })
})

describe('before the files are combined, and a report', () => {
  it('says the animals are not accounted for yet, and lists none', async () => {
    await open(REVIEW_NOT_COMBINED)
    expect(screen.getByTestId('review-summary')).toHaveTextContent('The animals have not been accounted for yet.')
    expect(screen.getByTestId('not-accounted')).toBeInTheDocument()
    expect(screen.getByTestId('check-combined')).toHaveAttribute('data-state', 'not_yet')
    expect(within(screen.getByTestId('check-combined')).getByRole('link', { name: 'Go to Combined data' })).toBeInTheDocument()
    expect(screen.queryByTestId('groups')).not.toBeInTheDocument()
  })

  it('shows a choice of the studies on a report, which has no data of its own', async () => {
    renderApp(`/studies/${DEMO_LIVE_REPORT}/data-review`)
    const choice = await screen.findByTestId('study-choice')
    expect(choice).toHaveTextContent('Data review works on one study at a time.')
  })
})
