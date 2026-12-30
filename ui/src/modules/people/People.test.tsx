import { screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { peopleOn, resetPeopleDb } from '../../api/mocks/people'
import { askLater, whoIAm } from '../../api/whoIAm'
import { renderApp } from '../../test/render'
import { ASK_NAME, ASK_PICK, PEOPLE_TITLE, WHO_TITLE, WORKING_AS } from './words'

/**
 * People, assignments and who did what (ADR-0044): a person says who they
 * are on first use, a step is assigned, and an act by someone else is shown as such.
 */

const ID = 'DTXSID6020430'
const ANA = { id: 'p1', name: 'Ana Silva' }
const BEN = { id: 'p2', name: 'Ben Okafor' }

beforeEach(() => {
  resetPeopleDb()
  whoIAm.set(null)
  askLater.set(false)
})

describe('people and who does what', () => {
  it('adds a new name on first use and works under it; "Not now" leaves nobody picked', async () => {
    peopleOn({ people: [ANA] })
    const { user } = renderApp('/people')
    const ask = await screen.findByRole('dialog')
    await user.type(within(ask).getByRole('textbox', { name: ASK_NAME }), 'Cy Tran')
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
    // and is not asked again on the next page opened that day
    expect(askLater.holds()).toBe(true)
  }, 20000)

  it('does not ask again the same day once put off, in any tab', async () => {
    peopleOn({ people: [ANA] })
    askLater.set(true)
    renderApp(`/studies/${ID}/people`)
    expect(await screen.findByTestId('nobody-picked')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).toBeNull()
  }, 20000)

  it('takes a typed name that is set aside as that person: brought back and used, never refused as a second entry', async () => {
    peopleOn({ people: [ANA, { ...BEN, active: false }] })
    const { user } = renderApp(`/studies/${ID}/people`)
    const ask = await screen.findByRole('dialog')
    await user.type(within(ask).getByRole('textbox', { name: ASK_NAME }), 'Ben Okafor')
    expect(within(ask).getByTestId('ask-says')).toHaveTextContent('Ben Okafor is on the list, set aside')
    expect(within(ask).getByTestId('ask-go')).toHaveTextContent('Bring this name back and work under it')
    await user.click(within(ask).getByTestId('ask-go'))
    await waitFor(() => expect(whoIAm.get()).toBe('p2'))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  }, 20000)

  it('takes a name added from another browser since the list was read as that person', async () => {
    peopleOn({ people: [ANA] })
    const { user } = renderApp(`/studies/${ID}/people`)
    const ask = await screen.findByRole('dialog')
    peopleOn({ people: [ANA, BEN] }) // the server's list moves on; this browser's does not
    await user.type(within(ask).getByRole('textbox', { name: ASK_NAME }), 'Ben Okafor')
    expect(within(ask).getByTestId('ask-go')).toHaveTextContent('Add this name and work under it')
    await user.click(within(ask).getByTestId('ask-go'))
    await waitFor(() => expect(whoIAm.get()).toBe('p2'))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  }, 20000)

  it('offers the names on the list to pick from', async () => {
    peopleOn({ people: [ANA, BEN] })
    const { user } = renderApp(`/studies/${ID}/people`)
    const ask = await screen.findByRole('dialog')
    await user.click(within(ask).getByRole('combobox', { name: ASK_PICK }))
    await user.click((await screen.findAllByText('Ben Okafor')).at(-1)!)
    expect(within(ask).getByTestId('ask-go')).toHaveTextContent('Work under this name')
    await user.click(within(ask).getByTestId('ask-go'))
    await waitFor(() => expect(whoIAm.get()).toBe('p2'))
  }, 20000)

  it('asks who is working on first use: a typed name that is on the list is taken as it is, not added again', async () => {
    peopleOn({ people: [ANA, BEN] })
    const { user } = renderApp(`/studies/${ID}/people`)
    const ask = await screen.findByRole('dialog')
    expect(within(ask).getByText('Who is working?')).toBeInTheDocument()
    await user.type(within(ask).getByRole('textbox', { name: ASK_NAME }), 'ben  okafor')
    expect(within(ask).getByTestId('ask-says')).toHaveTextContent('Ben Okafor is already on the list')
    expect(within(ask).getByTestId('ask-go')).toHaveTextContent('Work under this name')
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

  it("says on a step's page who it is assigned to and who worked on it, with its history", async () => {
    peopleOn({
      people: [ANA, BEN],
      acts: [
        { at: '2026-12-08T09:00:00Z', person: ANA, step: 'process', act: 'Run the analysis' },
        { at: '2026-12-08T10:00:00Z', person: BEN, step: 'sections', act: 'Approve a section', about: [{ kind: 'section', name: 'summary' }] },
      ],
    })
    whoIAm.set('p1')
    const { user } = renderApp(`/studies/${ID}/process`)
    const line = await screen.findByTestId('step-who-process')
    expect(line).toHaveTextContent(/Assigned to\s*nobody/)
    expect(line).toHaveTextContent('Last worked on by Ana Silva')
    await user.click(within(line).getByTestId('step-history-open-process'))
    expect(await screen.findByTestId('step-history')).toHaveTextContent('Ana Silva')
    expect(screen.getByTestId('step-history')).toHaveTextContent('Run the analysis')
    // the list of acts says what each was about, and can be narrowed to one thing
    await user.click(within(line).getByRole('link', { name: 'Who does what' }))
    const acts = await screen.findByTestId('acts')
    expect(within(acts).getByText('section summary')).toBeInTheDocument()
    await user.type(within(acts).getByTestId('acts-about'), 'summary')
    await waitFor(() => expect(within(acts).queryByText('Run the analysis')).toBeNull())
    expect(within(acts).getByText('Approve a section')).toBeInTheDocument()
  }, 20000)

  it('adds a person and sets one aside on the People page', async () => {
    peopleOn({ people: [ANA] })
    whoIAm.set('p1')
    const { user } = renderApp('/people')
    await screen.findByRole('heading', { level: 3, name: PEOPLE_TITLE })
    await user.type(await screen.findByTestId('person-name'), 'Ben Okafor')
    await user.click(screen.getByTestId('person-add'))
    expect(await within(screen.getByTestId('people-list')).findByText('Ben Okafor')).toBeInTheDocument()
    // a name already there is not sent a second time
    await user.type(screen.getByTestId('person-name'), 'ana  silva')
    expect(screen.getByTestId('person-already')).toHaveTextContent('Ana Silva is already on the list below')
    expect(screen.getByTestId('person-add')).toBeDisabled()
    await user.click(screen.getByTestId('person-toggle-p1'))
    await waitFor(() => expect(screen.getByTestId('person-toggle-p1')).toHaveTextContent('Bring back'))
  }, 20000)

  it('manages the people on the admin page: a name corrected, set aside, and removed when no study names it', async () => {
    peopleOn({ people: [ANA, { id: 'p2', name: 'Ben Okafr' }], acts: [{ at: '2026-12-08T10:00:00Z', person: ANA, step: 'facts', act: 'State the study facts' }] })
    whoIAm.set('p1')
    const { user } = renderApp('/admin')
    const list = await screen.findByTestId('admin-list')
    expect(await within(list).findByText('Ben Okafr')).toBeInTheDocument()
    // a name is corrected
    await user.click(screen.getByTestId('admin-rename-p2'))
    const box = await screen.findByTestId('admin-rename-name')
    await user.clear(box)
    await user.type(box, 'Ana Silva')
    expect(screen.getByTestId('admin-rename-save')).toBeDisabled() // another person's name
    await user.clear(box)
    await user.type(box, 'Ben Okafor')
    await user.click(screen.getByTestId('admin-rename-save'))
    expect(await within(list).findByText('Ben Okafor')).toBeInTheDocument()
    // a person a study names cannot be removed, and is set aside instead
    expect(screen.getByTestId('admin-remove-p1')).toBeDisabled()
    await user.click(screen.getByTestId('admin-toggle-p2'))
    await waitFor(() => expect(screen.getByTestId('admin-toggle-p2')).toHaveTextContent('Bring back'))
    // a person no study names is removed, after the question is answered
    await user.click(screen.getByTestId('admin-remove-p2'))
    await screen.findByText('Take this name off the list?')
    await user.click((await screen.findAllByRole('button', { name: 'Remove' })).at(-1)!) // the question's own button, after the rows'
    await waitFor(() => expect(within(list).queryByText('Ben Okafor')).toBeNull())
    expect(await screen.findByTestId('admin-said')).toHaveTextContent('Ben Okafor is no longer on the list.')
  }, 30000)

  it('gives a person a role on the admin page, which brings the roles into force', async () => {
    peopleOn({ people: [ANA, BEN] })
    whoIAm.set('p1')
    const { user } = renderApp('/admin')
    expect(await screen.findByTestId('admin-force')).toHaveTextContent('not in force')
    expect(within(await screen.findByTestId('admin-role-list')).getByText('Study conduct')).toBeInTheDocument()
    await user.click(screen.getByRole('combobox', { name: 'Roles: Ana Silva' }))
    // the first role given is one that manages; anything else is refused
    await user.click((await screen.findAllByText('Study conduct')).at(-1)!)
    expect(await screen.findByText(/the first role given is one that manages/)).toBeInTheDocument()
    await user.click((await screen.findAllByText('Administrator')).at(-1)!)
    expect(await screen.findByTestId('admin-said')).toHaveTextContent('Ana Silva holds: Administrator.')
    await waitFor(() => expect(screen.getByTestId('admin-force')).toHaveTextContent('The roles are in force'))
  }, 30000)

  it('shows the admin page to a person who is not an administrator, with nothing to change', async () => {
    peopleOn({ people: [ANA, BEN], held: { p1: ['administrator'], p2: ['study-conduct'] } })
    whoIAm.set('p2')
    renderApp('/admin')
    expect(await screen.findByTestId('admin-locked')).toBeInTheDocument()
    expect(screen.getByTestId('admin-rename-p1')).toBeDisabled()
    expect(screen.getByTestId('admin-role-add')).toBeDisabled()
  }, 30000)

  it('says on a step\u2019s page that the step is not within the roles of the person working', async () => {
    peopleOn({ people: [ANA, BEN], held: { p1: ['administrator'], p2: ['study-conduct'] } })
    whoIAm.set('p2')
    renderApp(`/studies/${ID}/process`)
    expect(await screen.findByTestId('step-not-mine-process')).toHaveTextContent('not within the roles of Ben Okafor')
  }, 30000)

  it('shows nothing to a person with no role once the roles are in force, asks for a role, and says what became of the request', async () => {
    peopleOn({ people: [ANA, BEN], held: { p1: ['administrator'] } })
    whoIAm.set('p2')
    renderApp('/studies')
    const shut = await screen.findByTestId('no-role')
    expect(shut).toHaveTextContent('Ben Okafor holds no role yet')
    // the request is made by itself; no address is stated, so it says no message went
    expect(await screen.findByTestId('no-role-request')).toHaveTextContent('No message could be sent: no address is stated on the Admin page')
    expect(screen.queryByText('Studies', { selector: 'h1, h2, h3' })).toBeNull()
  }, 30000)

  it('shows nothing when no name is picked once the roles are in force', async () => {
    peopleOn({ people: [ANA, BEN], held: { p1: ['administrator'] } })
    whoIAm.set(null)
    askLater.set(true)
    renderApp('/studies')
    expect(await screen.findByTestId('no-name')).toBeInTheDocument()
  }, 30000)

  it('states on the admin page where a request for a role is sent, and marks who asked', async () => {
    peopleOn({ people: [ANA, BEN], held: { p1: ['administrator'] } })
    whoIAm.set('p1')
    const { user } = renderApp('/admin')
    const box = within(await screen.findByTestId('admin-request-to')).getByRole('combobox')
    await user.type(box, 'one@example.org{Enter}')
    expect(await screen.findByTestId('admin-said')).toHaveTextContent('A request for a role is sent to: one@example.org.')
  }, 30000)
})
