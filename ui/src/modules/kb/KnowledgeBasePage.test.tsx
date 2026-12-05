import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { KB_DEFAULT, KB_OTHER, KB_STOPPED } from '../../api/mocks/crawl'
import { knowledgeBaseRoute } from '../../kit/modules'
import { renderApp } from '../../test/render'
import { ALL_CLAIMS, CLAIM_SEARCH, CLEAR, LIST_CLAIMS, LIST_PAPERS, LOOK, SEARCH, SEE_PAPERS, SHOW_ALL, TAB_CLAIMS, TAB_COMPARE, TAB_PAPERS } from './browseWords'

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
    expect(await screen.findByTestId('kb-value')).toHaveTextContent('“liver” was read out of 1 paper')
    await user.click(screen.getByRole('button', { name: LIST_PAPERS }))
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
    expect(await screen.findByTestId('kb-value')).toHaveTextContent('organs: kidney')
    expect(screen.queryByTestId('paper')).not.toBeInTheDocument()
  })

  it('beside each choice of a filter is the number of papers it would leave', async () => {
    const { user } = await open(`/knowledge-bases/${KB_DEFAULT}?tab=papers`)
    await says('6 papers fit.')
    expect(await screen.findByRole('checkbox', { name: 'Seed papers only (1)' })).toBeInTheDocument()
    await user.click(screen.getByRole('combobox', { name: 'Claims' }))
    expect(await screen.findByText('With claims (4)')).toBeInTheDocument()
    expect(screen.getByText('Without claims (2)')).toBeInTheDocument()
  })

  it('the numbers follow the other filters, and a choice that leaves nothing says 0', async () => {
    const { user } = await open(`/knowledge-bases/${KB_DEFAULT}?tab=papers&source=heart`)
    await says('3 papers fit.')
    expect(await screen.findByRole('checkbox', { name: 'Seed papers only (0)' })).toBeInTheDocument()
    await user.click(screen.getByRole('combobox', { name: 'Claims' }))
    expect(await screen.findByText('With claims (2)')).toBeInTheDocument()
    expect(screen.getByText('Without claims (1)')).toBeInTheDocument()
  })

  it('a paper with nothing on record says so', async () => {
    await open(`/knowledge-bases/${KB_DEFAULT}?tab=papers&paper=p6`)
    const paper = await screen.findByTestId('paper')
    expect(paper).toHaveTextContent('No claim was read out of this paper.')
    expect(paper).toHaveTextContent('No DOI is on record.')
    expect(paper).toHaveTextContent('No abstract is on record.')
  })
})

describe('from a study', () => {
  it('the address a cited paper links to opens that paper in its knowledge base', async () => {
    const to = knowledgeBaseRoute(KB_DEFAULT, { tab: 'papers', paper: 'p2' })
    expect(to).toBe(`/knowledge-bases/${KB_DEFAULT}?tab=papers&paper=p2`)
    await open(to)
    expect(await screen.findByTestId('paper')).toHaveTextContent('Kidney transporters and toxicity')
  })

  it('a paper the knowledge base does not hold says so', async () => {
    await open(knowledgeBaseRoute(KB_DEFAULT, { tab: 'papers', paper: 'zzz' }))
    expect(await screen.findByText('The paper could not be read')).toBeInTheDocument()
    expect(screen.getByText(/holds no paper with this id/)).toBeInTheDocument()
  })
})

describe('its claims', () => {
  const claimsSay = (text: string) => waitFor(() => expect(screen.getByTestId('claims-say')).toHaveTextContent(text))

  it('are a list of their own, searched by their words, each leading to its paper', async () => {
    const { user } = await open()
    await user.click(screen.getByRole('tab', { name: TAB_CLAIMS }))
    await claimsSay('5 claims fit, read out of 4 papers.')
    const rows = () => within(screen.getByTestId('kb-claims')).getAllByRole('row').slice(1)
    expect(rows()[0]).toHaveTextContent('The solvent induces Cyp1a1 in liver.') // the most relevant paper first

    await user.type(screen.getByRole('searchbox', { name: CLAIM_SEARCH }), 'injury{Enter}')
    await claimsSay('2 claims fit, read out of 2 papers.')
    expect(screen.getByTestId('kb-claims')).toHaveTextContent('A paper may name a thing another way than the knowledge base does')

    await user.click(within(rows()[0]!).getByRole('button', { name: 'Kidney transporters and toxicity' }))
    expect(await screen.findByTestId('paper')).toHaveTextContent('Transporters mediate renal injury.')
  })

  it('can be narrowed to the papers a value was read out of', async () => {
    const { user } = await open(`/knowledge-bases/${KB_DEFAULT}?tab=claims&field=organs&value=heart`)
    await claimsSay('2 claims fit, read out of 2 papers.')
    expect(screen.getByTestId('claims-of')).toHaveTextContent('Only the claims of the papers that “heart” (organs) was read out of are listed.')
    await user.click(screen.getByRole('button', { name: ALL_CLAIMS }))
    await claimsSay('5 claims fit')
  })
})

describe('one value', () => {
  it('has a page: its papers per crawl and year, what is read out with it, and for a gene its annotations', async () => {
    await open(`/knowledge-bases/${KB_DEFAULT}?tab=value&field=genes&value=NPPA`)
    const page = await screen.findByTestId('kb-value')
    expect(page).toHaveTextContent('“NPPA” was read out of 2 papers of baseline-2026-05 as one of the “genes”. Those papers carry 2 claims.')
    expect(screen.getByRole('tab', { name: 'A value: NPPA' })).toHaveAttribute('aria-selected', 'true')
    expect(within(screen.getByTestId('value-sources')).getByRole('listitem', { name: 'heart: 2' })).toBeInTheDocument()
    expect(screen.getByTestId('value-consensus')).toHaveTextContent('Strong agreement: counted 4 times across the papers')
    expect(screen.getByTestId('value-go')).toHaveTextContent('negative regulation of systemic arterial blood pressure')
    expect(screen.getByTestId('value-pathways')).toHaveTextContent('It is in no pathway of this knowledge base.')
    expect(within(screen.getByTestId('together-genes')).getByRole('listitem', { name: 'NPPB: 1' })).toBeInTheDocument()
  })

  it('leads on: to a value read out with it, to its papers, to their claims', async () => {
    const { user } = await open(`/knowledge-bases/${KB_DEFAULT}?tab=value&field=genes&value=NPPA`)
    await user.click(within(await screen.findByTestId('together-organs')).getByRole('link', { name: 'heart' }))
    await waitFor(() => expect(screen.getByTestId('kb-value')).toHaveTextContent('“heart” was read out of 2 papers'))
    expect(screen.queryByTestId('value-go')).not.toBeInTheDocument() // an organ has no annotations

    await user.click(screen.getByRole('button', { name: LIST_CLAIMS }))
    await waitFor(() => expect(screen.getByTestId('claims-say')).toHaveTextContent('2 claims fit'))
  })

  it('a value no paper has says it may be spelled another way', async () => {
    await open(`/knowledge-bases/${KB_DEFAULT}?tab=value&field=genes&value=NRF2`)
    expect(await screen.findByText('This value cannot be shown')).toBeInTheDocument()
    expect(screen.getByText(/It may be spelled another way there/)).toBeInTheDocument()
  })

  it('without a value there is no such tab', async () => {
    await open(`/knowledge-bases/${KB_DEFAULT}?tab=value`)
    expect(screen.queryByRole('tab', { name: /A value/ })).not.toBeInTheDocument()
  })
})

describe('genes by organs', () => {
  const rowNames = () =>
    within(screen.getByTestId('kb-grid'))
      .getAllByRole('rowheader')
      .map((h) => within(h).getByRole('link').textContent)

  it('is a tab named after the two kinds of value, and a table with every number on the page', async () => {
    const { user } = await open()
    await user.click(screen.getByRole('tab', { name: 'Genes by organs' }))
    const grid = await screen.findByTestId('kb-grid')
    expect(grid).toHaveTextContent('Each cell is the number of papers a value of “genes” and a value of “organs” were both read out of.')
    expect(grid).toHaveTextContent('A number is a count of papers, not a finding')
    expect(rowNames()).toEqual(['NPPA', 'CYP1A1', 'NPPB', 'SLC22A6'])
    expect(within(grid).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['genes', 'In all', 'heart', 'kidney', 'liver'])
    const nppa = within(screen.getByTestId('grid-row-NPPA'))
    expect(nppa.getByRole('link', { name: 'NPPA and heart: 2 papers' })).toHaveTextContent('2')
    expect(nppa.getByRole('cell', { name: 'NPPA and liver: 0 papers' })).toBeEmptyDOMElement() // no paper: no shade, no link
    expect(screen.getByTestId('grid-row-NPPA')).toHaveTextContent('Strong agreement')
    expect(screen.getByTestId('grid-scale')).toHaveTextContent('Papers in a cell:12')
  })

  it('a column orders the rows, and the levels of agreement keep some of them', async () => {
    const { user } = await open(`/knowledge-bases/${KB_DEFAULT}?tab=grid`)
    await screen.findByTestId('kb-grid')
    expect(screen.getByTestId('grid-order')).toHaveTextContent('Rows in the order of the papers each was read out of, in all.')
    await user.click(screen.getByRole('button', { name: 'Order the rows by liver' }))
    await waitFor(() => expect(rowNames()[0]).toBe('CYP1A1'))
    expect(screen.getByTestId('grid-order')).toHaveTextContent('Rows in the order of the column “liver”.')
    await user.click(screen.getByRole('button', { name: 'Order by all papers' }))
    await waitFor(() => expect(rowNames()[0]).toBe('NPPA'))

    await user.click(screen.getByRole('checkbox', { name: 'Strong agreement' }))
    await waitFor(() => expect(rowNames()).toEqual(['NPPA']))
    await user.click(screen.getByRole('checkbox', { name: 'Moderate agreement' }))
    await waitFor(() => expect(rowNames()).toEqual(['NPPA', 'CYP1A1']))
  })

  it('two changes made before the page has drawn the first both take effect', async () => {
    await open(`/knowledge-bases/${KB_DEFAULT}?tab=grid`)
    await screen.findByTestId('kb-grid')
    fireEvent.click(screen.getByRole('checkbox', { name: 'Moderate agreement' }))
    fireEvent.click(screen.getByRole('button', { name: 'Order the rows by liver' }))
    await waitFor(() => expect(screen.getByTestId('grid-order')).toHaveTextContent('Rows in the order of the column “liver”.'))
    await waitFor(() => expect(rowNames()).toEqual(['CYP1A1'])) // the level was not lost to the order
    expect(screen.getByRole('checkbox', { name: 'Moderate agreement' })).toBeChecked()
  })

  it('a cell opens the papers both values were read out of, and a row opens its value', async () => {
    const { user } = await open(`/knowledge-bases/${KB_DEFAULT}?tab=grid`)
    await user.click(await screen.findByRole('link', { name: 'NPPA and heart: 2 papers' }))
    await says('2 papers fit.')
    expect(screen.getByTestId('also-has')).toHaveTextContent('Only the papers that “heart” (organs) was also read out of are listed.')
    expect(titles()).toEqual(['Cardiac gene expression after exposure', 'Heart failure markers'])
    await user.click(screen.getByRole('button', { name: 'Drop this second value' }))
    await says('2 papers fit.') // every paper with NPPA is a heart paper here
    expect(screen.queryByTestId('also-has')).not.toBeInTheDocument()

    await user.click(screen.getByRole('tab', { name: 'Genes by organs' }))
    await user.click(within(await screen.findByTestId('grid-row-NPPB')).getByRole('link', { name: 'NPPB' }))
    expect(await screen.findByTestId('kb-value')).toHaveTextContent('genes: NPPB')
  })
})

describe('the GO term map', () => {
  const dot = (id: string) => document.querySelector(`circle[data-go="${id}"]`) as SVGCircleElement
  const faint = (id: string) => dot(id).getAttribute('opacity') === '0.12'

  it('is a tab that draws one dot per term and says how to read it', async () => {
    const { user } = await open()
    await user.click(screen.getByRole('tab', { name: 'GO term map' }))
    const go = await screen.findByTestId('kb-go')
    expect(go).toHaveTextContent('5 GO terms in 2 clusters, and 1 term outside every cluster. The papers name a gene of 4 terms.')
    expect(go).toHaveTextContent('the two directions of the map mean nothing by themselves')
    expect(go).toHaveTextContent('a dark dot says the papers touch the term, not that the term matters more')
    expect(document.querySelectorAll('circle[data-go]')).toHaveLength(5)
    expect(screen.getByTestId('go-scale')).toHaveTextContent('Genes of a term that the papers name:012')
    expect(dot('GO:0008150').getAttribute('fill')).toBe('#d4d3cf') // none of its genes named: gray, not a shade
    expect(dot('GO:0009410').getAttribute('fill')).not.toBe(dot('GO:0007507').getAttribute('fill')) // 2 named against 1
    expect(screen.getByTestId('go-clusters')).toHaveTextContent('1: negative regulation of systemic arterial blood pressure; heart development')
    expect(screen.getByTestId('go-term')).toHaveTextContent('Choose a dot, or a term from a list')
    expect(screen.queryByTestId('go-marked')).not.toBeInTheDocument()
  })

  it('a cluster or a word marks its terms by fading the rest, and lists them', async () => {
    const { user } = await open(`/knowledge-bases/${KB_DEFAULT}?tab=go`)
    await screen.findByTestId('kb-go')
    await user.click(within(screen.getByTestId('go-clusters')).getByRole('button', { name: /^0: response to xenobiotic stimulus/ }))
    await waitFor(() => expect(screen.getByTestId('go-marked')).toHaveTextContent('2 terms are marked: the terms of cluster 0. The rest are faint.'))
    expect(faint('GO:0006805')).toBe(false)
    expect(faint('GO:0003085')).toBe(true)
    expect(within(screen.getByTestId('go-marked-list')).getAllByRole('button').map((b) => b.textContent)).toEqual([
      'response to xenobiotic stimulus',
      'xenobiotic metabolic process',
    ])

    await user.type(screen.getByRole('searchbox', { name: 'Words in a term' }), 'metabolic{Enter}')
    await waitFor(() => expect(screen.getByTestId('go-marked')).toHaveTextContent('1 term is marked: the terms of cluster 0, and the terms with “metabolic” in their name.'))
    await user.click(screen.getByRole('button', { name: 'Mark nothing' }))
    await waitFor(() => expect(screen.queryByTestId('go-marked')).not.toBeInTheDocument())
    expect(faint('GO:0003085')).toBe(false)
  })

  it('a term chosen from a list shows the genes of it the papers name, each leading to its page', async () => {
    const { user } = await open(`/knowledge-bases/${KB_DEFAULT}?tab=go&cluster=1`)
    await user.click(await within(await screen.findByTestId('go-marked-list')).findByRole('button', { name: 'negative regulation of systemic arterial blood pressure' }))
    const term = await screen.findByTestId('go-term')
    await waitFor(() => expect(term).toHaveTextContent('12 genes annotated to it; the papers name 2 of them.'))
    expect(screen.getByTestId('go-term')).toHaveTextContent('GO:0003085. In cluster 1.')
    expect(screen.getByTestId('go-chosen-ring')).toBeInTheDocument()
    expect(within(screen.getByTestId('go-term')).getByRole('button', { name: 'heart development' })).toBeInTheDocument() // the other term of its cluster
    await user.click(within(screen.getByTestId('go-term')).getByRole('link', { name: 'NPPA' }))
    expect(await screen.findByTestId('kb-value')).toHaveTextContent('genes: NPPA')
  })

  it('a gene’s page leads to its terms marked on the map', async () => {
    const { user } = await open(`/knowledge-bases/${KB_DEFAULT}?tab=value&field=genes&value=NPPA`)
    await user.click(await screen.findByTestId('go-on-map'))
    await waitFor(() => expect(screen.getByTestId('go-marked')).toHaveTextContent('2 terms are marked: the terms NPPA is annotated to.'))
    expect(faint('GO:0007507')).toBe(false)
    expect(faint('GO:0006805')).toBe(true)
  })

  it('a click on the map chooses the term nearest the pointer', async () => {
    await open(`/knowledge-bases/${KB_DEFAULT}?tab=go`)
    await screen.findByTestId('kb-go')
    const svg = screen.getByRole('img', { name: /^GO term map/ })
    svg.getBoundingClientRect = () => ({ left: 0, top: 0, width: 900, height: 600, right: 900, bottom: 600, x: 0, y: 0, toJSON: () => ({}) })
    const at = dot('GO:0006805')
    const point = { clientX: Number(at.getAttribute('cx')) + 5, clientY: Number(at.getAttribute('cy')) - 4 }
    fireEvent.mouseMove(svg, point)
    expect(screen.getByTestId('go-near')).toHaveTextContent('xenobiotic metabolic process GO:0006805, cluster 0')
    expect(screen.getByTestId('go-near')).toHaveTextContent('1 of its 30 genes named by the papers.')
    fireEvent.click(svg, point)
    await waitFor(() => expect(screen.getByTestId('go-term')).toHaveTextContent('30 genes annotated to it'))
    fireEvent.mouseMove(svg, { clientX: 450, clientY: 30 }) // nothing near
    expect(screen.getByTestId('go-near')).toHaveTextContent('Point at a dot to read its term.')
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
