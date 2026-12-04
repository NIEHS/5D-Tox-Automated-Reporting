import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { KB_DEFAULT, KB_OTHER, KB_STOPPED, QUERY_BASELINE, QUERY_BROKEN } from '../../api/mocks/crawl'
import { renderApp } from '../../test/render'
import { COPY, COPY_NAME, MAKE_DEFAULT, RESUME, TITLE } from './words'

/** The crawl queries and the knowledge bases made from them. */

async function open() {
  const r = renderApp('/crawl-queries')
  await screen.findByRole('heading', { level: 3, name: TITLE })
  return r
}

const kb = (name: string) => screen.getByTestId(`kb-${name}`)

describe('the list', () => {
  it('is reached from the header', async () => {
    const { user } = renderApp('/')
    await user.click(await screen.findByRole('link', { name: 'Knowledge bases' }))
    expect(await screen.findByRole('heading', { level: 3, name: TITLE })).toBeInTheDocument()
  })

  it('says of each query whether a crawl can read it and what came of it', async () => {
    await open()
    expect(screen.getByTestId('sent')).toHaveTextContent('Semantic Scholar, a public service')
    const good = screen.getByTestId(`query-${QUERY_BASELINE}`)
    expect(within(good).getByRole('link', { name: QUERY_BASELINE })).toHaveAttribute('href', '/crawl-queries/baseline')
    expect(good).toHaveTextContent('Toxicogenomics of the liver and the kidney.')
    expect(good).toHaveTextContent(`Knowledge bases made from it: ${KB_DEFAULT}, ${KB_OTHER}, ${KB_STOPPED}.`)
    const bad = screen.getByTestId(`query-${QUERY_BROKEN}`)
    expect(bad).toHaveTextContent("Can't be run")
    expect(bad).toHaveTextContent('a query needs at least one crawl')
    expect(bad).toHaveTextContent('No crawl of it has been run.')
    expect(screen.getByTestId('crawl-not-built')).toHaveTextContent('A running crawl cannot be stopped from here')
  })

  it('says where each knowledge base stands, and which is the default', async () => {
    await open()
    expect(screen.getByTestId('default-say')).toHaveTextContent(`reads ${KB_DEFAULT}`)
    expect(kb(KB_DEFAULT)).toHaveTextContent('Finished')
    expect(kb(KB_DEFAULT)).toHaveTextContent('Default')
    expect(within(kb(KB_DEFAULT)).queryByRole('button', { name: MAKE_DEFAULT })).not.toBeInTheDocument()
    expect(kb(KB_DEFAULT)).toHaveTextContent('16 crawls, 4961 papers')
    expect(kb(KB_STOPPED)).toHaveTextContent('Unfinished, so no report reads it.')
    expect(kb(KB_STOPPED)).toHaveTextContent('Semantic Scholar unreachable: ConnectTimeout')
    expect(within(kb(KB_STOPPED)).queryByRole('button', { name: MAKE_DEFAULT })).not.toBeInTheDocument()
    expect(within(kb(KB_STOPPED)).getByRole('button', { name: RESUME })).toBeEnabled()
  })
})

describe('a new query', () => {
  it('is not offered under a name that is in use or is not a name', async () => {
    const { user } = await open()
    const name = screen.getByRole('textbox', { name: COPY_NAME })
    const copy = screen.getByRole('button', { name: COPY })
    expect(copy).toBeDisabled()
    await user.type(name, QUERY_BROKEN)
    expect(screen.getByTestId('copy-problem')).toHaveTextContent('A crawl query named broken exists already.')
    expect(copy).toBeDisabled()
    await user.clear(name)
    await user.type(name, 'two words')
    expect(screen.getByTestId('copy-problem')).toHaveTextContent('“two words” does not fit')
    expect(copy).toBeDisabled()
  })

  it('starts as a copy, saved under its own name, and opens for editing', async () => {
    const { user } = await open()
    await user.type(screen.getByRole('textbox', { name: COPY_NAME }), 'kidney')
    await user.click(screen.getByRole('button', { name: COPY }))
    expect(await screen.findByRole('heading', { level: 3, name: 'Crawl query: kidney' })).toBeInTheDocument()
    expect(screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'The text of the query' }).value).toContain('name: toxicogenomics')
    expect(screen.getByTestId('knowledge-bases')).toHaveTextContent('No crawl of this query has been run.')
  })
})

describe('the acts on a knowledge base', () => {
  it('the default is changed only after the page says which studies it changes', async () => {
    const { user } = await open()
    await user.click(within(kb(KB_OTHER)).getByRole('button', { name: MAKE_DEFAULT }))
    const dialog = await screen.findByRole('dialog')
    const preview = await within(dialog).findByTestId('default-preview')
    expect(preview).toHaveTextContent(`2 studies on this machine name no knowledge base in their report definition, so read the default (now ${KB_DEFAULT})`)
    expect(preview).toHaveTextContent('DTXSID6020430, DTXSID9000001')
    expect(screen.getByTestId('default-say')).toHaveTextContent(`reads ${KB_DEFAULT}`) // nothing yet
    await user.click(within(dialog).getByRole('button', { name: MAKE_DEFAULT }))
    await waitFor(() => expect(screen.getByTestId('default-say')).toHaveTextContent(`reads ${KB_OTHER}`))
    expect(kb(KB_OTHER)).toHaveTextContent(`${KB_OTHER} is now the default (it was ${KB_DEFAULT}).`)
    expect(kb(KB_OTHER)).toHaveTextContent('Default')
    expect(within(kb(KB_DEFAULT)).getByRole('button', { name: MAKE_DEFAULT })).toBeEnabled()
  })

  it('a crawl that stopped is resumed after a confirmation, and shows as running', async () => {
    const { user } = await open()
    await user.click(within(kb(KB_STOPPED)).getByRole('button', { name: RESUME }))
    const dialog = await screen.findByRole('dialog')
    expect(dialog).toHaveTextContent('continues from what was already fetched and read')
    await user.click(within(dialog).getByRole('button', { name: RESUME }))
    await waitFor(() => expect(kb(KB_STOPPED)).toHaveTextContent('Crawl running'))
    expect(kb(KB_STOPPED)).toHaveTextContent(`The crawl into ${KB_STOPPED} was resumed.`)
    expect(within(kb(KB_STOPPED)).queryByRole('button', { name: RESUME })).not.toBeInTheDocument()
  })
})
