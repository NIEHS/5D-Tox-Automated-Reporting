import { screen, waitFor, within } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { describe, expect, it } from 'vitest'
import { M1_STUDIES } from '../../api/mocks/fixtures'
import type { StudiesList } from '../../api/types'
import { emptyM1Db } from '../../api/mocks/m1'
import { server } from '../../api/mocks/node'
import { renderApp } from '../../test/render'
import { DAMAGED_NOTE, expand, openList, queryRow, row } from './testing'

/** S1 Studies list: M1 spec §12 criteria 1, 3–11 (2 needs the real backend). */

/** The chemicals the list shows: those with a study, a report, or a study of a report. */
const LISTED = M1_STUDIES.chemicals.filter((c) => c.sessions.some((s) => s.kind !== 'companion' && s.kind !== 'other'))
const every = M1_STUDIES.chemicals.flatMap((c) => c.sessions)

/** Open one of the two sections under the list, which are closed until opened. */
async function openSection(user: Awaited<ReturnType<typeof openList>>['user'], key: 'orphaned' | 'published') {
  await user.click(screen.getByTestId(`section-${key}`))
  return screen.findByRole('table', { name: key === 'orphaned' ? 'Orphaned studies' : 'Published studies' })
}

describe('S1 the studies list', () => {
  it('AC1: one row per chemical, in the backend\'s order, and a last group for sessions tied to no chemical', async () => {
    await openList()
    const tops = [...document.querySelectorAll('tr.m1-chemical-row')].map((r) => r.getAttribute('data-row-key'))
    expect(tops).toEqual([...LISTED.map((c) => `chem:${c.dtxsid}`), 'unassigned'])
    expect(row('unassigned')).toHaveTextContent('Sessions not tied to a chemical')
    expect(row('unassigned')).toHaveTextContent('+ 1 orphaned study')
    expect(document.body).not.toHaveTextContent('_prompts')
  })

  it('AC3: the words on a row are the backend\'s, the same the study page shows', async () => {
    const { user } = await openList()
    const triclosan = M1_STUDIES.chemicals.find((c) => c.dtxsid === 'DTXSID5032498')!.sessions[0]!
    expect(within(row('chem:DTXSID5032498')).getByTestId('stands')).toHaveTextContent(triclosan.stands.say)
    await user.click(within(row('chem:DTXSID5032498')).getByRole('button', { name: 'Open' }))
    const card = await screen.findByTestId('where-it-stands')
    expect(card).toHaveTextContent(triclosan.stands.say)
    expect(screen.getAllByTestId('phase')[0]).toHaveTextContent(triclosan.stands.say)
  })

  it('AC4, AC5: a report over two studies shows no phase and no "No files yet"; its rat and mouse studies as children', async () => {
    const { user } = await openList()
    const top = row('chem:DTXSID1020431')
    expect(top).toHaveTextContent('Report over 2 studies')
    expect(top).toHaveTextContent('NIEHS-13 · 2026 Apr')
    expect(top).not.toHaveTextContent('No files yet')
    expect(within(top).getByTestId('phase')).toHaveAttribute('data-phase', 'none')
    expect(top).toHaveTextContent('+ 2 studies of the report')
    expect(top).not.toHaveTextContent('published content')
    expect(queryRow('DTXSID1020431_rat')).toBeNull()
    await expand('chem:DTXSID1020431', user)
    expect(row('DTXSID1020431_rat')).toHaveTextContent('Rat study, part of a report')
    expect(row('DTXSID1020431_rat')).toHaveTextContent('Animals accounted for')
    expect(row('DTXSID1020431_rat')).toHaveTextContent("Next: Review the report's sections")
    expect(row('DTXSID1020431_mouse')).toHaveTextContent('Mouse study, part of a report')
    expect(queryRow('DTXSID1020431_published')).toBeNull()
  })

  it('2026-12-01: published content and orphaned studies are not among the studies; each has a section, closed until opened', async () => {
    const { user } = await openList()
    const published = every.filter((s) => s.kind === 'companion')
    const orphaned = every.filter((s) => s.kind === 'other')
    expect(screen.getByTestId('section-published')).toHaveTextContent(`Published studies (${published.length})`)
    expect(screen.getByTestId('section-orphaned')).toHaveTextContent(`Orphaned studies (${orphaned.length})`)
    // closed: none of their rows is on the page
    expect(screen.queryByRole('table', { name: 'Published studies' })).not.toBeInTheDocument()
    expect(screen.queryByRole('table', { name: 'Orphaned studies' })).not.toBeInTheDocument()
    expect(document.body).not.toHaveTextContent('DTXSID1020431_published')

    const books = await openSection(user, 'published')
    for (const s of published) expect(within(books).getByText(s.id)).toBeInTheDocument()
    expect(within(books).getAllByTestId('kind')[0]).toHaveTextContent('Published content')
    expect(screen.getByTestId('set-apart')).toHaveTextContent('They are read on the Bookshelf')

    const orphans = await openSection(user, 'orphaned')
    for (const s of orphaned) expect(within(orphans).getByRole('link', { name: `Open ${s.id}` })).toHaveAttribute('href', `/studies/${s.id}`)
    expect(screen.getByTestId('set-apart')).toHaveTextContent('left behind when the report over them was deleted')
  })

  it('AC5: every published-content and report row shows no phase', async () => {
    const { user } = await openList()
    await openSection(user, 'published')
    for (const id of ['DTXSID50469320_published', 'DTXSID1020431_published']) {
      expect(within(row(`published:${id}`)).getByTestId('phase')).toHaveAttribute('data-phase', 'none')
      expect(row(`published:${id}`)).not.toHaveTextContent(/No files yet|Next:/)
    }
    expect(within(row('chem:DTXSID1020431')).getByTestId('phase')).toHaveAttribute('data-phase', 'none')
  })

  it('AC6: PFHxSAm\'s notebook build is among the orphaned studies, with a warning', async () => {
    const { user } = await openList()
    await openSection(user, 'orphaned')
    const nb = row('orphaned:DTXSID50469320_nb')
    expect(nb).toHaveTextContent('Orphaned study')
    expect(within(nb).getByLabelText(/Note: Made by a tool/)).toBeInTheDocument()
  })

  it('AC7: the Bookshelf cell is a draft link opening in a new tab; a member study says it is part of the parent\'s book', async () => {
    const { user } = await openList()
    const link = within(row('chem:DTXSID50469320')).getByRole('link', { name: /On the Bookshelf \(draft\)/ })
    expect(link).toHaveAttribute('href', '/Bookshelf/DTXSID50469320')
    expect(link).toHaveAttribute('target', '_blank')
    await expand('chem:DTXSID1020431', user)
    expect(row('DTXSID1020431_rat')).toHaveTextContent("Part of DTXSID1020431's book")
  })

  it('AC8: searching by CASRN keeps one group; by a member\'s id keeps its group, expanded; clearing brings every row back', async () => {
    const { user } = await openList()
    const search = screen.getByRole('searchbox', { name: 'Find a study' })
    await user.type(search, '41997-13-1')
    expect([...document.querySelectorAll('tr.m1-chemical-row')].map((r) => r.getAttribute('data-row-key'))).toEqual(['chem:DTXSID50469320'])
    await user.clear(search)
    await user.type(search, 'DTXSID1020431_rat')
    expect([...document.querySelectorAll('tr.m1-chemical-row')].map((r) => r.getAttribute('data-row-key'))).toEqual(['chem:DTXSID1020431'])
    expect(row('DTXSID1020431_rat')).toBeVisible()
    await user.clear(search)
    expect(document.querySelectorAll('tr.m1-chemical-row')).toHaveLength(LISTED.length + 1)
  })

  it('2026-12-01: the search reaches into the two sections: one with a match opens and shows its matches alone', async () => {
    const { user } = await openList()
    const search = screen.getByRole('searchbox', { name: 'Find a study' })
    await user.type(search, 'DTXSID1020431')
    // the report in the list, and the book's content in its section, opened by the search
    expect([...document.querySelectorAll('tr.m1-chemical-row')].map((r) => r.getAttribute('data-row-key'))).toEqual(['chem:DTXSID1020431'])
    expect(screen.getByTestId('section-published')).toHaveTextContent(/Published studies \(1 of \d+\)/)
    const books = await screen.findByRole('table', { name: 'Published studies' })
    expect(within(books).getByText('DTXSID1020431_published')).toBeInTheDocument()
    expect(within(books).queryByText('DTXSID50469320_published')).not.toBeInTheDocument()
    // a section with no match is not shown
    expect(screen.queryByTestId('section-orphaned')).not.toBeInTheDocument()

    // a match in a section alone: the list of studies gives way to it
    await user.clear(search)
    await user.type(search, 'DTXSID8031865_scratch')
    expect(await screen.findByRole('table', { name: 'Orphaned studies' })).toHaveTextContent('DTXSID8031865_scratch')
    expect(document.querySelectorAll('tr.m1-chemical-row')).toHaveLength(0)

    // cleared: both sections are back, and closed
    await user.clear(search)
    expect(screen.getByTestId('section-orphaned')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('table', { name: 'Published studies' })).not.toBeInTheDocument())
  })

  it('AC9: no row has a delete control', async () => {
    const { user } = await openList()
    for (const c of LISTED) if (c.sessions.filter((s) => s.kind !== 'companion' && s.kind !== 'other').length > 1) await expand(`chem:${c.dtxsid}`, user)
    await openSection(user, 'published')
    expect(screen.queryByRole('button', { name: /delete/i })).not.toBeInTheDocument()
    // the only mention is the published section's note that nothing there is deleted
    expect(screen.getByRole('table', { name: 'Published studies' })).not.toHaveTextContent(/delete/i)
  })

  it('AC10: with an empty store, says "No studies yet" and offers New study', async () => {
    emptyM1Db()
    const { user, router } = renderApp('/studies')
    expect(await screen.findByText('No studies yet')).toBeInTheDocument()
    const buttons = screen.getAllByRole('button', { name: /New study/ })
    await user.click(buttons[buttons.length - 1]!)
    await waitFor(() => expect(router.state.location.pathname).toBe('/studies/new'))
  })

  it('AC11: each "Next:" link opens the module it names, for that study', async () => {
    await openList()
    const cases: [string, string][] = [
      ['chem:DTXSID5032498', '/studies/DTXSID5032498/dataset'],
      ['chem:DTXSID1021952', '/studies/DTXSID1021952/files'],
      ['chem:DTXSID4028880', '/studies/DTXSID4028880/review'],
      ['chem:DTXSID9000001', '/studies/DTXSID9000001/files'],
    ]
    for (const [key, href] of cases) {
      const s = within(row(key)).getByTestId('stands')
      expect(within(s).getByRole('link')).toHaveAttribute('href', href)
    }
  })

  it('a chemical with nothing but an orphaned study is not among the studies', async () => {
    const { user } = await openList()
    expect(queryRow('chem:DTXSID8031865')).toBeNull()
    await openSection(user, 'orphaned')
    expect(row('orphaned:DTXSID8031865_scratch')).toBeInTheDocument()
  })

  it('a missing name or CASRN is a pending mark, never blank', async () => {
    await openList()
    const r = row('chem:DTXSID9000001')
    expect(within(r).getByRole('button', { name: 'name is missing; show why' })).toHaveTextContent('[name pending]')
    expect(within(r).getByRole('button', { name: 'CASRN is missing; show why' })).toBeInTheDocument()
  })

  it('shows the format\'s reason on hover, and the published book\'s tag', async () => {
    const { user } = await openList()
    const f = within(row('chem:DTXSID50469320')).getByTestId('format')
    expect(f).toHaveTextContent('NIEHS Report, March 2023')
    expect(f).toHaveTextContent('NIEHS-10 · 2023 Mar')
    await user.hover(f)
    expect(await screen.findByText(/This chemical has a published report, NIEHS-10/)).toBeInTheDocument()
  })

  it('review 1 (spec S1): a session whose format the backend could not read still lists: "[format pending]" with the note, and the warning icon', async () => {
    const list = structuredClone<StudiesList>(M1_STUDIES)
    const triclosan = list.chemicals.find((c) => c.dtxsid === 'DTXSID5032498')!.sessions[0]!
    triclosan.format = null
    triclosan.notes = [DAMAGED_NOTE('DTXSID5032498')]
    server.use(http.get('/api/v2/studies', () => HttpResponse.json(list)))
    const { user } = await openList()
    const r = row('chem:DTXSID5032498')
    const pending = within(within(r).getByTestId('format')).getByRole('button', { name: 'format is missing; show why' })
    expect(pending).toHaveTextContent('[format pending]')
    expect(within(r).getByLabelText(/^Note: One of this study's saved files is damaged/)).toBeInTheDocument()
    await user.click(pending)
    expect(await screen.findByText(DAMAGED_NOTE('DTXSID5032498').say)).toBeInTheDocument()
    // the other rows are unaffected
    expect(within(row('chem:DTXSID50469320')).getByTestId('format')).toHaveTextContent('NIEHS Report, March 2023')
  })

  it('explains a list that cannot be read, in plain words', async () => {
    server.use(http.get('/api/v2/studies', () => HttpResponse.error()))
    renderApp('/studies')
    expect(await screen.findByText('The list of studies could not be read')).toBeInTheDocument()
    expect(screen.getByText(/could not be reached/)).toBeInTheDocument()
  })
})
