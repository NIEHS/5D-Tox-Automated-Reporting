import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { RUN_THROUGH_NO_METHOD, RUN_THROUGH_READY, RUN_THROUGH_REPORT, RUN_THROUGH_STOPPED, setRunThroughEnd, setRunThroughPlan } from '../../api/mocks/runThrough'
import { RUN_THROUGH_BUTTON, RUN_THROUGH_DONE } from './RunThrough'
import { openStudyPage } from './testing'

/** "Run the steps through" on a study's page. */

const STUDY = 'DTXSID50469320'

describe('run the steps through', () => {
  it('has nothing to run on a study whose steps are done, and says so', async () => {
    await openStudyPage(STUDY)
    const card = within(await screen.findByTestId('run-through'))
    expect(await card.findByTestId('run-step-process')).toHaveAttribute('data-state', 'done')
    expect(card.getByRole('button', { name: RUN_THROUGH_BUTTON })).toBeDisabled()
    expect(card.getByTestId('run-through-why-not')).toHaveTextContent('Every step is done: there is nothing to run.')
  }, 20000)

  it('says before the run what will stop it, with the page that settles it', async () => {
    setRunThroughPlan(RUN_THROUGH_NO_METHOD)
    await openStudyPage(STUDY)
    const card = within(await screen.findByTestId('run-through'))
    const process = within(await card.findByTestId('run-step-process'))
    expect(process.getByText('waits for a person')).toBeInTheDocument()
    expect(process.getByText(/No person has chosen the analysis method/)).toBeInTheDocument()
    expect(process.getByRole('link', { name: /Go to/ })).toHaveAttribute('href', expect.stringContaining(STUDY))
    // a person's word is not given by the run, and the page where it is given is named
    const confirm = within(card.getByTestId('run-step-confirm'))
    expect(confirm.getByText('not part of the run')).toBeInTheDocument()
    expect(confirm.getByRole('link', { name: /Go to/ })).toBeInTheDocument()
    // the steps before it can still be run
    expect(card.getByRole('button', { name: RUN_THROUGH_BUTTON })).toBeEnabled()
  }, 20000)

  it('goes on to the report: the Background, the two checks and the Word file', async () => {
    setRunThroughPlan(RUN_THROUGH_READY)
    await openStudyPage(STUDY)
    const card = within(await screen.findByTestId('run-through'))
    for (const step of ['background', 'citations', 'coherence', 'word']) {
      expect(await card.findByTestId(`run-step-${step}`)).toHaveAttribute('data-state', 'will_run')
    }
  }, 20000)

  it('on a report over several studies, names each study and leads to the one that waits', async () => {
    setRunThroughPlan(RUN_THROUGH_REPORT)
    await openStudyPage(STUDY)
    const card = within(await screen.findByTestId('run-through'))
    expect(await card.findByTestId('run-step-study:R_rat')).toHaveAttribute('data-state', 'will_run')
    const mouse = within(card.getByTestId('run-step-study:R_mouse'))
    expect(mouse.getByText('waits for a person')).toBeInTheDocument()
    expect(mouse.getByRole('link', { name: /Go to/ })).toHaveAttribute('href', expect.stringContaining('R_mouse'))
    expect(card.getByTestId('run-step-word')).toHaveAttribute('data-state', 'after')
    expect(card.getByRole('button', { name: RUN_THROUGH_BUTTON })).toBeEnabled()
  }, 20000)

  it('runs the steps and says that a person reads what was made', async () => {
    setRunThroughPlan(RUN_THROUGH_READY)
    const { user } = await openStudyPage(STUDY)
    const card = within(await screen.findByTestId('run-through'))
    await user.click(await card.findByRole('button', { name: RUN_THROUGH_BUTTON }))
    const done = await screen.findByTestId('run-through-done', {}, { timeout: 8000 })
    expect(done).toHaveTextContent(RUN_THROUGH_DONE)
    expect(done).toHaveTextContent('Nothing the run makes is approved by it.')
    await waitFor(() => expect(card.getByTestId('run-step-process')).toHaveAttribute('data-state', 'done'))
  }, 30000)

  it('stops at the step that is refused and shows that refusal', async () => {
    setRunThroughPlan(RUN_THROUGH_READY)
    setRunThroughEnd(RUN_THROUGH_STOPPED)
    const { user } = await openStudyPage(STUDY)
    const card = within(await screen.findByTestId('run-through'))
    await user.click(await card.findByRole('button', { name: RUN_THROUGH_BUTTON }))
    expect(await screen.findByText('No person has chosen the analysis method of this study.', {}, { timeout: 8000 })).toBeInTheDocument()
    expect(screen.queryByTestId('run-through-done')).toBeNull()
  }, 30000)
})
