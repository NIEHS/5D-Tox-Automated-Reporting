import { screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { peopleOn, resetPeopleDb } from '../../api/mocks/people'
import { whoIAm } from '../../api/whoIAm'
import { renderApp } from '../../test/render'
import { PEOPLE_TITLE, WHO_TITLE, WORKING_AS } from './words'

/**
 * People, assignments and who did what (ADR-0044): nothing of it shows while
 * the server does not keep track of people; on, a person picks a name, a step
 * is assigned, and an act by someone else is shown as such.
 */

const ID = 'DTXSID6020430'
const ANA = { id: 'p1', name: 'Ana Silva' }
const BEN = { id: 'p2', name: 'Ben Okafor' }

beforeEach(() => {
  resetPeopleDb()
  whoIAm.set(null)
})

describe('while people are not kept track of', () => {
  it('shows no chooser and no menu entry, and the pages say it is off', async () => {
    renderApp(`/studies/${ID}/people`)
    expect(await screen.findByTestId('people-off')).toHaveTextContent('not switched on')
    expect(screen.queryByTestId('who-am-i')).toBeNull()
    expect(screen.queryByRole('link', { name: WHO_TITLE })).toBeNull()
  })
})

describe('where people are kept track of', () => {
  it('lets a name be picked, and sends it with what follows', async () => {
    peopleOn({ people: [ANA, BEN] })
    const { user } = renderApp(`/studies/${ID}/people`)
    expect(await screen.findByTestId('nobody-picked')).toBeInTheDocument()
    await user.click(await screen.findByRole('combobox', { name: WORKING_AS }))
    await user.click((await screen.findAllByText('Ben Okafor')).at(-1)!)
    expect(whoIAm.get()).toBe('p2')
    // the server now takes the requests to be Ben's
    await waitFor(() => expect(screen.queryByTestId('nobody-picked')).toBeNull())
    expect(screen.getByRole('heading', { level: 3, name: WHO_TITLE })).toBeInTheDocument()
  }, 20000)

  it('assigns a step, and shows an act by someone other than the assigned person', async () => {
    peopleOn({
      people: [ANA, BEN],
      acts: [{ at: '2026-12-08T10:00:00Z', person: BEN, step: 'sections', act: 'Approve a section' }],
    })
    const { user } = renderApp(`/studies/${ID}/people`)
    expect(await screen.findByTestId('who-say')).toHaveTextContent('3 of 3 steps are assigned to nobody.')
    expect(within(screen.getByTestId('steps-build')).getByText('Run the analysis')).toBeInTheDocument()
    const done = screen.getByTestId('done-sections')
    expect(done).toHaveTextContent('Ben Okafor: 1')
    expect(done).not.toHaveTextContent('by someone else')

    await user.click(screen.getByRole('combobox', { name: 'Assigned to: Approve the sections' }))
    await user.click((await screen.findAllByText('Ana Silva')).at(-1)!)
    await waitFor(() => expect(screen.getByTestId('who-say')).toHaveTextContent('2 of 3 steps are assigned to nobody.'))
    expect(screen.getByTestId('done-sections')).toHaveTextContent('1 by someone else')
    expect(within(screen.getByTestId('acts')).getByText('Approve a section')).toBeInTheDocument()
  }, 20000)

  it('adds a person and sets one aside on the People page', async () => {
    peopleOn({ people: [ANA] })
    const { user } = renderApp('/people')
    await screen.findByRole('heading', { level: 3, name: PEOPLE_TITLE })
    await user.type(await screen.findByTestId('person-name'), 'Ben Okafor')
    await user.click(screen.getByTestId('person-add'))
    expect(await within(screen.getByTestId('people-list')).findByText('Ben Okafor')).toBeInTheDocument()
    await user.click(screen.getByTestId('person-toggle-p1'))
    await waitFor(() => expect(screen.getByTestId('person-toggle-p1')).toHaveTextContent('Bring back'))
  }, 20000)
})
