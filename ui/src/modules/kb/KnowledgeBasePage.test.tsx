import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { KB_DEFAULT, KB_OTHER, KB_STOPPED } from '../../api/mocks/crawl'
import { renderApp } from '../../test/render'
import { CLEAR, LOOK, SEARCH, SEE_PAPERS, SHOW_ALL, TAB_COMPARE, TAB_PAPERS } from './browseWords'

/** A finished knowledge base, looked at: what it holds, its papers, a comparison. */

async function open(path = `/knowledge-bases/${KB_DEFAULT}`) {
  const r = renderApp(path)
  await screen.findByRole('heading', { level: 3, name: /^Knowledge base: / })
  return r
}

const says = (text: string) => waitFor(() => expect(screen.getByTestId('papers-say')).toHaveTextContent(text))
const titles = () =>
  within(screen.getByTestId('kb-papers'))
    .getAllByRole('row')
    .slice(1)
    .map((row) => within(row).getAllByRole('button')[0]?.textContent)

describe('reaching it', () => {
  it('a finished knowledge base has the way in from the list; an unfinished one does not', async () => {
    const { user } = renderApp('/crawl-queries')
    await user.click(await screen.findByTestId(`look-${KB_DEFAULT}`))
    expect(await screen.findByRole('heading', { level: 3, name: `Knowledge base: ${KB_DEFAULT} Default` })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'baseline' })).toHaveAttribute('href', '/crawl-queries/baseline')
  })

  it('the list offers no way into one that is not finished, and its address says why', async () => {
    renderApp('/crawl-queries')
    expect(await screen.findByText(LOOK, { selector: `[data-testid="look-${KB_DEFAULT}"]` })).toBeInTheDocument()
    expect(screen.queryByTestId(`look-${KB_STOPPED}`)).not.toBeInTheDocument()
    renderApp(`/knowledge-bases/${KB_STOPPED}`)
    expect(await screen.findByText('This knowledge base cannot be looked at')).toBeInTheDocument()
    expect(screen.getByText(/is not finished: its crawl did not run every stage/)).toBeInTheDocument()
  })
})

describe('what it holds', () => {
  it('says the headline numbers and what to notice', async () => {
    await open()
    const overview = screen.getByTestId('kb-overview')
    expect(overview).toHaveTextContent(`${KB_DEFAULT} holds 6 papers from 2 crawls of the query baseline, and 5 claims read out of 4 papers.`)
    expect(screen.getByTestId('tile-papers')).toHaveTextContent('6')
    expect(screen.getByTestId('tile-with_claims')).toHaveTextContent('67% of the papers.')
    expect(screen.getByTestId('kb-notice')).toHaveTextContent('2 papers (33%) have no claim: nothing was read out of them.')
  })

  it('every number of a chart is on the page, not only in a hover', async () => {
    await open()
    const crawls = within(screen.getByTestId('by-source'))
    expect(crawls.getByRole('listitem', { name: 'toxicogenomics: 3' })).toBeInTheDocument()
    expect(crawls.getByRole('listitem', { name: 'heart: 3' })).toBeInTheDocument()
    const relevance = screen.getByTestId('relevance')
    expect(relevance).toHaveTextContent('threshold 0.3')
    expect(relevance).toHaveTextContent("A crawl keeps a paper whose relevance score is at least 0.3, the query's threshold.")
    const rows = within(relevance).getAllByRole('row', { hidden: true })
    expect(rows.map((r) => r.textContent)).toContain('0.3–0.43 papers')
    expect(within(screen.getByTestId('field-genes')).getByRole('listitem', { name: 'NPPA: 2' })).toBeInTheDocument()
    expect(within(screen.getByTestId('evidence')).getByRole('listitem', { name: 'Strong agreement: 1' })).toBeInTheDocument()
  })

  it('a crawl and a value lead to the papers behind them', async () => {
    const { user } = await open()
    await user.click(within(screen.getByTestId('by-source')).getByRole('link', { name: 'heart' }))
    await says('3 papers fit.')
    expect(screen.getByRole('tab', { name: TAB_PAPERS })).toHaveAttribute('aria-selected', 'true')

    await user.click(screen.getByRole('tab', { name: 'What it holds' }))
    await user.click(within(screen.getByTestId('field-organs')).getByRole('link', { name: 'liver' }))
    await says('1 paper fits.')
    expect(titles()).toEqual(['Liver transcriptomics of a solvent'])
  })
})

describe('its papers', () => {
  it('are listed by relevance, searched by a word of a claim, sorted from the heading, and the filters cleared', async () => {
    const { user } = await open(`/knowledge-bases/${KB_DEFAULT}?tab=papers`)
    await says('6 papers fit.')
    expect(titles()[0]).toBe('Liver transcriptomics of a solvent')

    await user.type(screen.getByRole('searchbox', { name: SEARCH }), 'renal{Enter}')
    await says('1 paper fits.')
    expect(titles()).toEqual(['Kidney transporters and toxicity'])

    await user.click(screen.getByRole('button', { name: CLEAR }))
    await says('6 papers fit.')
    await user.click(screen.getByRole('columnheader', { name: /Year/ }))
    await waitFor(() => expect(titles()[0]).toBe('A review of dose response modeling')) // 2023 first
    await user.click(screen.getByRole('columnheader', { name: /Year/ }))
    await waitFor(() => expect(titles()[0]).toBe('Heart failure markers')) // 2018 first
  })

  it('what is asked for is the address, so a link opens the same list', async () => {
    await open(`/knowledge-bases/${KB_DEFAULT}?tab=papers&source=heart&with_claims=false`)
    await says('1 paper fits.')
    expect(titles()).toEqual(['An old paper with nothing on record'])
    expect(screen.getByRole('button', { name: CLEAR })).toBeEnabled()
  })

  it('one paper opens beside the list, and its citations and values lead on', async () => {
    const { user } = await open(`/knowledge-bases/${KB_DEFAULT}?tab=papers`)
    await says('6 papers fit.')
    await user.click(screen.getByRole('button', { name: 'Liver transcriptomics of a solvent' }))
    const paper = await screen.findByTestId('paper')
    expect(paper).toHaveTextContent('2 claims read out of this paper.')
    expect(within(paper).getByTestId('paper-claims')).toHaveTextContent('The solvent induces Cyp1a1 in liver.')
    expect(within(paper).getByRole('link', { name: /Open the paper by its DOI/ })).toHaveAttribute('href', 'https://doi.org/10.1000/p1')
    expect(within(paper).getByTestId('paper-links')).toHaveTextContent('it cites 1 paper and is cited by 1 paper')

    await user.click(within(paper).getByRole('button', { name: 'Kidney transporters and toxicity' }))
    await waitFor(() => expect(screen.getByTestId('paper')).toHaveTextContent('Transporters mediate renal injury.'))

    await user.click(within(screen.getByTestId('paper-values')).getByRole('button', { name: 'kidney' }))
    await says('1 paper fits.')
    expect(screen.queryByTestId('paper')).not.toBeInTheDocument()
  })

  it('a paper with nothing on record says so', async () => {
    await open(`/knowledge-bases/${KB_DEFAULT}?tab=papers&paper=p6`)
    const paper = await screen.findByTestId('paper')
    expect(paper).toHaveTextContent('No claim was read out of this paper.')
    expect(paper).toHaveTextContent('No DOI is on record.')
    expect(paper).toHaveTextContent('No abstract is on record.')
  })
})

describe('a comparison', () => {
  it('waits for the other knowledge base to be chosen', async () => {
    const { user } = await open()
    await user.click(screen.getByRole('tab', { name: TAB_COMPARE }))
    expect(await screen.findByRole('combobox', { name: 'Compare with' })).toBeInTheDocument()
    expect(screen.queryByTestId('comparison')).not.toBeInTheDocument()
  })

  it('says what each holds that the other does not, per crawl and per value', async () => {
    await open(`/knowledge-bases/${KB_DEFAULT}?tab=compare&with=${KB_OTHER}`)
    const c = await screen.findByTestId('comparison')
    expect(c).toHaveTextContent(`${KB_OTHER} holds 2 papers that ${KB_DEFAULT} does not, and lacks 1 paper that ${KB_DEFAULT} holds. 5 papers are in both.`)
    expect(screen.getByTestId('only-a')).toHaveTextContent(`Only in ${KB_DEFAULT} Default1`)
    expect(screen.getByTestId('shared')).toHaveTextContent('5')
    const sources = within(screen.getByTestId('compare-sources'))
    expect(sources.getByTestId('legend')).toHaveTextContent(`${KB_DEFAULT}${KB_OTHER}`) // two series: named, not only colored
    expect(sources.getByRole('listitem', { name: `kidney, ${KB_DEFAULT}: none` })).toBeInTheDocument()
    expect(sources.getByRole('listitem', { name: `kidney, ${KB_OTHER}: 2` })).toBeInTheDocument()
    expect(screen.getByTestId('compare-field-genes')).toHaveTextContent('HAVCR1 (2)')
    expect(screen.getByTestId('compare-evidence')).toHaveTextContent(`Not counted in ${KB_DEFAULT} → Moderate agreement`)
    expect(screen.getByTestId('compare-query')).toHaveTextContent('They were made from different texts of the query baseline.')
  })

  it('the papers only one of them holds can be listed', async () => {
    const { user } = await open(`/knowledge-bases/${KB_DEFAULT}?tab=compare&with=${KB_OTHER}`)
    await user.click(within(await screen.findByTestId('only-b')).getByRole('link', { name: SEE_PAPERS }))
    expect(await screen.findByRole('heading', { level: 3, name: `Knowledge base: ${KB_OTHER}` })).toBeInTheDocument()
    await says(`2 papers fit; none of them is in ${KB_DEFAULT}.`)
    expect(screen.getByTestId('not-in')).toHaveTextContent(`Only the papers that ${KB_DEFAULT} does not hold are listed.`)
    await user.click(screen.getByRole('button', { name: SHOW_ALL }))
    await says('7 papers fit.')
  })
})
