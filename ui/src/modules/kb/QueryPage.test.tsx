import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { crawlPaths } from '../../api/crawl'
import { BASELINE_TEXT, KB_DEFAULT, KB_STOPPED, QUERY_BASELINE, QUERY_BROKEN, hashOf } from '../../api/mocks/crawl'
import { renderApp } from '../../test/render'
import {
  ASK,
  BACK,
  CHECK,
  DISCARD,
  EDITOR_TITLE,
  KEEP_MINE,
  LEAVE,
  LEAVE_TITLE,
  NAME_TAKEN,
  RUN,
  RUN_DIRTY,
  RUN_NAME,
  RUN_NAME_NEEDED,
  SAVE,
  SHOW,
  STAY,
  TAKE,
  TAKEN,
  TAKE_ARCHIVED,
  TAKE_SAVED,
  UNSAVED,
} from './words'

/** One crawl query: its text, the agent, a crawl of it, its earlier texts. */

async function open(name = QUERY_BASELINE) {
  const r = renderApp(`/crawl-queries/${name}`)
  await screen.findByRole('heading', { level: 3, name: `Crawl query: ${name}` })
  return r
}

const editor = () => screen.getByRole<HTMLTextAreaElement>('textbox', { name: EDITOR_TITLE })
const type = (text: string) => fireEvent.change(editor(), { target: { value: text } })
const button = (name: string) => screen.getByRole('button', { name })
/** The refusal under a title (the page has other notices of the alert role). */
const refusalTitled = async (title: string) => (await screen.findByText(title)).closest('[role="alert"]') as HTMLElement
const EDITED = BASELINE_TEXT.replace('limit: 50', 'limit: 80')

/** A save made elsewhere: another window, another person. */
async function savedElsewhere(text: string) {
  const res = await fetch(crawlPaths.query(QUERY_BASELINE), {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, read_hash: hashOf(BASELINE_TEXT) }),
  })
  expect(res.ok).toBe(true)
}

describe('the text', () => {
  it('opens as it is saved, with what a crawl of it does', async () => {
    await open()
    expect(editor().value).toBe(BASELINE_TEXT)
    expect(button(SAVE)).toBeDisabled()
    expect(button(DISCARD)).toBeDisabled()
    const plan = within(screen.getByTestId('editor')).getByTestId('plan')
    expect(plan).toHaveTextContent('Find the papers. 1 crawl, from 2 seed papers and 1 search.')
    expect(plan).toHaveTextContent('Fetch the annotations. Skipped: the query has no section for it.')
    expect(screen.queryByTestId('check-ok')).not.toBeInTheDocument() // nothing was checked by hand yet
  })

  it('a query a crawl cannot read says why, and offers no crawl', async () => {
    await open(QUERY_BROKEN)
    expect(screen.getByTestId('check-bad')).toHaveTextContent('a query needs at least one crawl')
    expect(button(RUN)).toBeDisabled()
    expect(screen.getByTestId('run-why-not')).toHaveTextContent("The saved text can't be run until what is wrong with it is corrected.")
  })

  it('is checked on request, and an edit takes the check back', async () => {
    const { user } = await open()
    type(BASELINE_TEXT.replace('crawls:', 'crawl:'))
    expect(screen.getByTestId('unsaved')).toHaveTextContent(UNSAVED)
    expect(within(screen.getByTestId('editor')).queryByTestId('plan')).not.toBeInTheDocument() // the saved text's plan is not this text's
    await user.click(button(CHECK))
    expect(await screen.findByTestId('check-bad')).toHaveTextContent("The crawl query can't be used")
    type(EDITED)
    expect(screen.queryByTestId('check-bad')).not.toBeInTheDocument()
    await user.click(button(CHECK))
    expect(await screen.findByTestId('check-ok')).toHaveTextContent('A crawl can read this text.')
    await user.click(button(DISCARD))
    expect(editor().value).toBe(BASELINE_TEXT)
    expect(screen.queryByTestId('unsaved')).not.toBeInTheDocument()
  })

  it('a save keeps the text it replaced, which can be read and put back', async () => {
    const { user } = await open()
    expect(screen.getByTestId('archived')).toHaveTextContent('The text has not been replaced since it was first saved.')
    type(EDITED)
    await user.click(button(SAVE))
    expect(await screen.findByTestId('saved')).toHaveTextContent('Saved. The text it replaced is kept under Earlier texts.')
    expect(editor().value).toBe(EDITED)
    expect(button(SAVE)).toBeDisabled()

    await user.click(within(screen.getByTestId('archived')).getByRole('button', { name: SHOW }))
    const dialog = await screen.findByRole('dialog')
    const old = await within(dialog).findByTestId('archived-text')
    expect(within(old).getByTestId('diff')).toHaveTextContent('+ searches: [{query: toxicogenomics dose response, limit: 80}]')
    await user.click(within(dialog).getByRole('button', { name: TAKE_ARCHIVED }))
    expect(editor().value).toBe(BASELINE_TEXT)
    expect(screen.getByTestId('unsaved')).toBeInTheDocument() // in the editor, not saved
    expect(screen.getByTestId('taken')).toHaveTextContent('The earlier text is in the editor. It is not saved yet.')
  })

  it('a text that names a test article beside genes is not saved, and stays in the editor', async () => {
    const { user } = await open()
    const tied = BASELINE_TEXT.replace('toxicogenomics dose response', 'BPAF NFE2L2 liver')
    type(tied)
    await user.click(button(SAVE))
    const refusal = await refusalTitled('Nothing was saved')
    expect(refusal).toHaveTextContent('names a test article (bpaf) and also genes (NFE2L2)')
    expect(refusal).not.toHaveTextContent('It is fixed in') // this page is where it is put right
    expect(editor().value).toBe(tied)
    expect(screen.getByTestId('unsaved')).toBeInTheDocument()
  })
})

describe('a text saved elsewhere meanwhile', () => {
  it('is never replaced silently: the save is refused, the editor keeps its text, and the person chooses', async () => {
    const { user } = await open()
    const mine = BASELINE_TEXT + '# mine\n'
    type(mine)
    await savedElsewhere(EDITED)
    await user.click(button(SAVE))
    expect(await screen.findByText(/changed after this page read it/)).toBeInTheDocument()
    expect(await screen.findByTestId('moved')).toHaveTextContent('The saved text changed while this text was being edited')
    expect(editor().value).toBe(mine)

    await user.click(button(TAKE_SAVED))
    expect(editor().value).toBe(EDITED)
    expect(screen.queryByTestId('moved')).not.toBeInTheDocument()
    expect(screen.queryByTestId('unsaved')).not.toBeInTheDocument()
  })

  it('keeping the text makes the next save replace the other one, which is archived', async () => {
    const { user } = await open()
    const mine = BASELINE_TEXT + '# mine\n'
    type(mine)
    await savedElsewhere(EDITED)
    await user.click(button(SAVE))
    await user.click(await screen.findByRole('button', { name: KEEP_MINE }))
    expect(editor().value).toBe(mine)
    await user.click(button(SAVE))
    expect(await screen.findByTestId('saved')).toBeInTheDocument()
    expect(within(screen.getByTestId('archived')).getAllByRole('button', { name: SHOW })).toHaveLength(2)
  })
})

describe('leaving', () => {
  it('with unsaved changes is asked about, and staying keeps them', async () => {
    const { user } = await open()
    type(EDITED)
    await user.click(screen.getByRole('link', { name: new RegExp(BACK) }))
    const dialog = await screen.findByRole('dialog')
    expect(dialog).toHaveTextContent(LEAVE_TITLE)
    await user.click(within(dialog).getByRole('button', { name: STAY }))
    expect(editor().value).toBe(EDITED)

    await user.click(screen.getByRole('link', { name: new RegExp(BACK) }))
    await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: LEAVE }))
    expect(await screen.findByRole('heading', { level: 3, name: 'Crawl queries and knowledge bases' })).toBeInTheDocument()
  })
})

describe('the query agent', () => {
  const ask = async (user: Awaited<ReturnType<typeof open>>['user'], request: string) => {
    await user.type(screen.getByRole('textbox', { name: /Ask for an edit/ }), request)
    await user.click(button(ASK))
  }

  it('proposes, shows the difference, and changes only the editor when its proposal is taken', async () => {
    const { user } = await open()
    expect(button(ASK)).toBeDisabled()
    await ask(user, 'kidney transporters')
    const proposal = await screen.findByTestId('proposal')
    expect(proposal).toHaveTextContent('Added a search for “kidney transporters”')
    expect(within(proposal).getByTestId('diff')).toHaveTextContent('{query: kidney transporters, limit: 25}')
    expect(editor().value).toBe(BASELINE_TEXT) // proposed, not taken

    await user.click(within(proposal).getByRole('button', { name: TAKE }))
    expect(editor().value).toContain('{query: kidney transporters, limit: 25}')
    expect(screen.getByTestId('unsaved')).toBeInTheDocument()
    expect(screen.getByTestId('taken')).toHaveTextContent(TAKEN)
    expect(screen.getByTestId('check-ok')).toBeInTheDocument() // the proposal came checked
    expect(screen.getByTestId('turns')).toHaveTextContent('kidney transporters')

    // the next request is made of the editor's text, with the earlier turn
    await ask(user, 'bile acids')
    expect(await screen.findByTestId('proposal')).toHaveTextContent('Earlier turns seen: 1.')
  })

  it('a proposal made for a text that was edited since is not taken', async () => {
    const { user } = await open()
    await ask(user, 'kidney transporters')
    const proposal = await screen.findByTestId('proposal')
    type(EDITED)
    expect(proposal).toHaveTextContent('The text was edited after this proposal was made')
    expect(within(proposal).getByRole('button', { name: TAKE })).toBeDisabled()
  })

  it('an answer that is not a query leaves nothing to take, and a model that does not answer is said so', async () => {
    const { user } = await open()
    await ask(user, 'nonsense')
    const proposal = await screen.findByTestId('proposal')
    expect(within(proposal).getByTestId('proposal-bad')).toHaveTextContent('there is no proposal to take')
    expect(within(proposal).queryByRole('button', { name: TAKE })).not.toBeInTheDocument()

    await ask(user, 'no answer')
    const refusal = await refusalTitled('No edit was proposed')
    expect(refusal).toHaveTextContent('The text can still be edited by hand')
    expect(editor().value).toBe(BASELINE_TEXT)
  })
})

describe('a crawl', () => {
  it('is offered for the saved text only, under a name that is free', async () => {
    const { user } = await open()
    expect(button(RUN)).toBeDisabled()
    expect(screen.getByTestId('run-why-not')).toHaveTextContent(RUN_NAME_NEEDED)
    const name = screen.getByRole('textbox', { name: RUN_NAME })
    await user.type(name, KB_DEFAULT)
    expect(screen.getByTestId('run-name-problem')).toHaveTextContent(NAME_TAKEN)
    expect(button(RUN)).toBeDisabled()
    await user.clear(name)
    await user.type(name, 'kidney-2026-12')
    expect(button(RUN)).toBeEnabled()
    type(EDITED)
    expect(button(RUN)).toBeDisabled()
    expect(screen.getByTestId('run-why-not')).toHaveTextContent(RUN_DIRTY)
  })

  it('starts after a confirmation that says what is sent and where, and shows as running', async () => {
    const { user } = await open()
    await user.type(screen.getByRole('textbox', { name: RUN_NAME }), 'kidney-2026-12')
    await user.click(button(RUN))
    const confirm = await screen.findByTestId('run-confirm')
    expect(confirm).toHaveTextContent('The saved text of baseline is run into a new knowledge base named kidney-2026-12, in 4 stages:')
    expect(confirm).toHaveTextContent('Semantic Scholar, a public service')
    expect(confirm).toHaveTextContent('its name is never used again')
    expect(screen.queryByTestId('kb-kidney-2026-12')).not.toBeInTheDocument() // nothing started yet
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: RUN }))
    expect(await screen.findByTestId('run-started')).toHaveTextContent('The crawl into kidney-2026-12 was started.')
    const card = screen.getByTestId('kb-kidney-2026-12')
    expect(card).toHaveTextContent('Crawl running')
    expect(card).toHaveTextContent('This stage can take hours.')
    expect(screen.getByRole('textbox', { name: RUN_NAME })).toHaveValue('')
  })

  it('a knowledge base whose query was edited since is resumed only from its own text', async () => {
    const { user } = await open()
    type(EDITED)
    await user.click(button(SAVE))
    await screen.findByTestId('saved')
    await waitFor(() => expect(screen.getByTestId(`kb-${KB_STOPPED}`)).toHaveTextContent('It was started from an earlier text of baseline'))
    expect(within(screen.getByTestId(`kb-${KB_STOPPED}`)).getByRole('button', { name: 'Resume its crawl' })).toBeDisabled()
  })
})

describe('a query that does not exist', () => {
  it('says so, with the way back', async () => {
    renderApp('/crawl-queries/nothing')
    expect(await screen.findByRole('alert')).toHaveTextContent('There is no crawl query named nothing.')
    expect(screen.getByRole('link', { name: new RegExp(BACK) })).toHaveAttribute('href', '/crawl-queries')
  })
})
