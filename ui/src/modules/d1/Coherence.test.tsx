import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { COHERENCE_FINDING, setCoherenceFindings } from '../../api/mocks/coherence'
import { REVIEW_LIVE } from '../../api/mocks/fixtures/demo-review'
import { openReview } from './testing'
import { COHERENCE_ANSWER, COHERENCE_ANSWER_RECORD, COHERENCE_ANSWER_WHY, COHERENCE_CHECK, COHERENCE_TITLE } from './words'

/** The check that the report's sections agree with each other, on the Review page. */

describe('do the sections agree with each other', () => {
  it('is not checked until a person runs it, and says when nothing contradicts', async () => {
    const { user } = await openReview(REVIEW_LIVE)
    const card = within(await screen.findByTestId('coherence'))
    expect(card.getByText(COHERENCE_TITLE)).toBeInTheDocument()
    expect(card.getByTestId('coherence-say')).toHaveTextContent('have not been checked against each other')
    await user.click(card.getByRole('button', { name: COHERENCE_CHECK }))
    await waitFor(() => expect(card.getByTestId('coherence-say')).toHaveTextContent('no two statements that contradict each other'))
  }, 20000)

  it('shows each pair of statements with its section, and takes the answer that they stand, with the reason', async () => {
    setCoherenceFindings([COHERENCE_FINDING])
    const { user } = await openReview(REVIEW_LIVE)
    const card = within(await screen.findByTestId('coherence'))
    await user.click(card.getByRole('button', { name: COHERENCE_CHECK }))
    const finding = within(await screen.findByTestId(`finding-${COHERENCE_FINDING.id}`))
    expect(card.getByTestId('coherence-say')).toHaveTextContent('1 pair of statements that contradict each other; 1 has no answer. Publishing waits for each.')
    expect(finding.getByText(/Liver weight increased in males at 150 ppm\./)).toBeInTheDocument()
    expect(finding.getByText('Organ Weights:')).toBeInTheDocument()
    expect(finding.getByText(/One states an increase and the other a decrease/)).toBeInTheDocument()

    await user.click(finding.getByRole('button', { name: COHERENCE_ANSWER }))
    expect(finding.getByRole('button', { name: COHERENCE_ANSWER_RECORD })).toBeDisabled()
    await user.type(finding.getByLabelText(COHERENCE_ANSWER_WHY), 'The Summary speaks of relative weight.')
    await user.click(finding.getByRole('button', { name: COHERENCE_ANSWER_RECORD }))
    expect(await screen.findByTestId(`finding-${COHERENCE_FINDING.id}-answer`)).toHaveTextContent('The Summary speaks of relative weight.')
    await waitFor(() => expect(card.getByTestId('coherence-say')).toHaveTextContent('Each is answered.'))
  }, 30000)
})
