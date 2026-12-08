import { screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { peopleOn, resetPeopleDb } from '../../api/mocks/people'
import { whoIAm } from '../../api/whoIAm'
import { renderApp } from '../../test/render'
import { ASK_NAME, PEOPLE_TITLE, WHO_TITLE, WORKING_AS } from './words'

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
  it('adds a new name on first use and works under it; "Not now" leaves nobody picked', async () => {
    peopleOn({ people: [ANA] })
    const { user } = renderApp('/people')
    const ask = await screen.findByRole('dialog')
    await user.type(within(ask).getByRole('combobox', { name: ASK_NAME }), 'Cy Tran')
    expect(within(ask).getByTestId('ask-says')).toHaveTextContent('is not on the list yet')
    expect(within(ask).getByTestId('ask-go')).toHaveTextContent('Add this name and work under it')
    await user.click(within(ask).getByTestId('ask-go'))
    await waitFor(() => expect(whoIAm.get()).toBe('p2'))
    expect(await within(screen.getByTestId('people-list')).findByText('Cy Tran')).toBeInTheDocument()
    // clearing the name does not ask again at once
    await user.click(screen.getByRole('combobox', { name: WORKING_AS }))
    expect(screen.queryByRole('dialog')).toBeNull()
  }, 20000)

  it('can be put off', async () => {
    peopleOn({ people: [ANA] })
    const { user } = renderApp(`/studies/${ID}/people`)
    await user.click(await screen.findByTestId('ask-later'))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(await screen.findByTestId('nobody-picked')).toBeInTheDocument()
    expect(whoIAm.get()).toBeNull()
  }, 20000)

  it('asks who is working on first use: a name on the list is taken as it is', async () => {
    peopleOn({ people: [ANA, BEN] })
    const { user } = renderApp(`/studies/${ID}/people`)
    const ask = await screen.findByRole('dialog')
    expect(within(ask).getByText('Who is working?')).toBeInTheDocument()
    await user.type(within(ask).getByRole('combobox', { name: ASK_NAME }), 'ben  okafor')
    expect(within(ask).getByTestId('ask-says')).toHaveTextContent('This name is on the list.')
    await user.click(within(ask).getByTestId('ask-go'))
    await waitFor(() => expect(whoIAm.get()).toBe('p2'))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    // the server now takes the requests to be Ben's
    await waitFor(() => expect(screen.queryByTestId('nobody-picked')).toBeNull())
    expect(screen.getByRole('heading', { level: 3, name: WHO_TITLE })).toBeInTheDocument()
  }, 20000)

  it('assigns a step, and shows an act by someone other than the assigned person', async () => {
    peopleOn({
      people: [ANA, BEN],
      acts: [{ at: '2026-12-08T10:00:00Z', person: BEN, step: 'sections', act: 'Approve a section' }],
    })
    whoIAm.set('p1')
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
    whoIAm.set('p1')
    const { user } = renderApp('/people')
    await screen.findByRole('heading', { level: 3, name: PEOPLE_TITLE })
    await user.type(await screen.findByTestId('person-name'), 'Ben Okafor')
    await user.click(screen.getByTestId('person-add'))
    expect(await within(screen.getByTestId('people-list')).findByText('Ben Okafor')).toBeInTheDocument()
    await user.click(screen.getByTestId('person-toggle-p1'))
    await waitFor(() => expect(screen.getByTestId('person-toggle-p1')).toHaveTextContent('Bring back'))
  }, 20000)
})
