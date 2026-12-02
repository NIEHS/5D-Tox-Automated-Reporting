import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { IMPACT_NOTHING_MADE, IMPACT_OF_NOTHING_MADE, IMPACT_OF_PUBLISHED, IMPACT_OF_REPORT, IMPACT_PUBLISHED, IMPACT_RAT, IMPACT_REPORT, IMPACT_STUDY } from '../../api/mocks/p2'
import { renderApp } from '../../test/render'

/**
 * What a change affects (P2), against the backend's own answers for the
 * finished NIEHS-12 report: its rat study, the report, a published book's
 * content, and a study whose one file has not been checked.
 */

async function open(id: string) {
  const r = renderApp(`/studies/${id}/impact`)
  await screen.findByRole('heading', { level: 3, name: 'What a change affects' })
  return r
}

const change = (id: string) => screen.getByTestId(`change-${id}`)

describe('a study that has been processed', () => {
  it('lists every kind of change with the page it is made on, and has no act', async () => {
    await open(IMPACT_STUDY)
    expect(screen.getByTestId('impact-summary')).toHaveTextContent(IMPACT_RAT.say)
    expect(IMPACT_RAT.changes.map((c) => c.id)).toEqual(['bring_in', 'remove_file', 'start_over', 'fact', 'method', 'definition', 'process', 'delete'])
    for (const c of IMPACT_RAT.changes) expect(change(c.id)).toHaveTextContent(c.say)
    expect(within(screen.getByTestId('where-bring_in')).getByRole('link', { name: 'Study files' })).toHaveAttribute('href', `/studies/${IMPACT_STUDY}/files`)
    expect(within(screen.getByTestId('where-fact')).getByRole('link', { name: 'Study facts' })).toHaveAttribute('href', `/studies/${IMPACT_STUDY}/facts`)
    expect(within(screen.getByTestId('where-method')).getByRole('link', { name: 'Method and report definition' })).toHaveAttribute('href', `/studies/${IMPACT_STUDY}/pins`)
    expect(within(screen.getByTestId('where-process')).getByRole('link', { name: 'Process' })).toHaveAttribute('href', `/studies/${IMPACT_STUDY}/process`)
    expect(within(screen.getByTestId('where-delete')).getByRole('link', { name: 'Studies' })).toHaveAttribute('href', '/studies')
    // the page informs: nothing on it changes the study
    for (const c of IMPACT_RAT.changes) expect(within(change(c.id)).queryByRole('button')).not.toBeInTheDocument()
  })

  it('says where the study stands', async () => {
    await open(IMPACT_STUDY)
    expect(screen.getByTestId('standing-combined')).toHaveAttribute('data-there', 'true')
    expect(screen.getByTestId('standing-processed')).toHaveTextContent('The analysis has been run.')
    expect(screen.getByTestId('standing-sections')).toHaveTextContent('6 sections of the report have text; 6 approved, 1 marked out of date.')
  })

  it('a file brought in: what is cleared, what is run again, what is kept, whether it is undone', async () => {
    await open(IMPACT_STUDY)
    expect(change('bring_in')).toHaveAttribute('data-affects', 'true')
    const cleared = screen.getByTestId('cleared-bring_in')
    expect(cleared).toHaveTextContent('The combined dataset.')
    expect(cleared).toHaveTextContent('The accounting of the animals.')
    expect(cleared).toHaveTextContent('The results of the analysis.')
    const again = within(screen.getByTestId('run-again-bring_in'))
    expect(again.getByRole('link', { name: 'Study files' })).toBeInTheDocument()
    expect(again.getByRole('link', { name: 'Combined data' })).toBeInTheDocument()
    expect(again.getByRole('link', { name: 'Process' })).toBeInTheDocument()
    expect(screen.getByTestId('kept-bring_in')).toHaveTextContent('The benchmark dose computations already made')
    expect(screen.getByTestId('undo-bring_in')).toHaveTextContent('In part.')
    // a study of a report: what the application does not do to the report is said
    expect(screen.getByTestId('cannot-say-bring_in')).toHaveTextContent('This study is part of the report DTXSID6020430.')
  })

  it('starting over names the approvals lost and says the files cannot be brought back', async () => {
    await open(IMPACT_STUDY)
    const approvals = screen.getByTestId('approvals-start_over')
    expect(approvals).toHaveTextContent('Approvals lost')
    for (const title of ['Body Weight', 'Clinical Chemistry', 'Summary']) expect(approvals).toHaveTextContent(title)
    expect(screen.getByTestId('undo-start_over')).toHaveTextContent('No. The data files are DELETED, not kept')
  })

  it('Process again names the approvals a changed section would lose, and what it cannot say', async () => {
    await open(IMPACT_STUDY)
    const risk = screen.getByTestId('at-risk-process')
    expect(risk).toHaveTextContent('Approvals withdrawn if the run changes the section')
    expect(within(risk).getAllByRole('listitem')).toHaveLength(5)
    expect(screen.getByTestId('cannot-say-process')).toHaveTextContent('Whether a run changes any number cannot be said before it is made.')
  })

  it('deleting a study of a report says the report then covers one fewer', async () => {
    await open(IMPACT_STUDY)
    const cleared = screen.getByTestId('cleared-delete')
    expect(cleared).toHaveTextContent('the report then covers the mouse study only')
    expect(cleared).toHaveTextContent('the report’s written text (Background) is marked out of date'.replace('’', "'"))
    expect(screen.getByTestId('undo-delete')).toHaveTextContent('No.')
  })

  it('says what is not built', async () => {
    await open(IMPACT_STUDY)
    const not = screen.getByTestId('impact-not-built')
    expect(not).toHaveTextContent('Not on this page yet')
    for (const line of IMPACT_RAT.not_built) expect(not).toHaveTextContent(line)
  })
})

describe('a study with nothing made from its files', () => {
  it('says each change affects nothing now, and why Process cannot be run', async () => {
    await open(IMPACT_NOTHING_MADE)
    expect(screen.getByTestId('impact-summary')).toHaveTextContent(IMPACT_OF_NOTHING_MADE.say)
    for (const id of ['bring_in', 'remove_file', 'fact', 'method', 'process']) {
      expect(change(id)).toHaveAttribute('data-affects', 'false')
      expect(change(id)).toHaveTextContent('Affects nothing now')
    }
    expect(screen.queryByTestId('cleared-bring_in')).not.toBeInTheDocument()
    const cannot = screen.getByTestId('cannot-process')
    expect(cannot).toHaveTextContent('Cannot be done now')
    expect(cannot).toHaveTextContent(IMPACT_OF_NOTHING_MADE.changes.find((c) => c.id === 'process')!.can.say!)
  })
})

describe('a report over several studies', () => {
  it('offers its studies, and lists what can be changed on the report itself', async () => {
    await open(IMPACT_REPORT)
    expect(screen.getByTestId('impact-summary')).toHaveTextContent(IMPACT_OF_REPORT.say)
    const choice = within(screen.getByTestId('study-choice'))
    expect(choice.getByRole('link', { name: /of the rat study/ })).toHaveAttribute('href', '/studies/DTXSID6020430_rat/impact')
    expect(screen.queryByTestId('standing')).not.toBeInTheDocument()
    expect(screen.queryByTestId('change-bring_in')).not.toBeInTheDocument()
    expect(change('definition')).toBeInTheDocument()
    const rat = screen.getByTestId('part-DTXSID6020430_rat')
    expect(rat).toHaveTextContent('The rat study DTXSID6020430_rat')
    expect(rat).toHaveTextContent('Approvals lost: Body Weight')
    expect(screen.getByTestId('part-DTXSID6020430')).toHaveTextContent('the report covers the remaining studies only')
  })
})

describe('a published book’s content', () => {
  it('is not offered the page: nothing in it can be changed', async () => {
    renderApp(`/studies/${IMPACT_PUBLISHED}/impact`)
    expect(await screen.findByText('What a change affects is not offered here.')).toBeInTheDocument()
    expect(screen.getByText(/published book's own content/)).toBeInTheDocument()
    expect(screen.queryByTestId(/^change-/)).not.toBeInTheDocument()
    // the backend says the same, for a page that asks it
    expect(IMPACT_OF_PUBLISHED.applies.allowed).toBe(false)
    expect(IMPACT_OF_PUBLISHED.changes).toEqual([])
  })
})
