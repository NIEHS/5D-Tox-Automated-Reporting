import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { renderApp } from '../../test/render'

/**
 * The tour through the app itself: it asks which study, goes to each stop's
 * page in workflow order, points at the control or says it is absent, and
 * links each stop to the longer explanation.
 */

async function begin(path: string) {
  const app = renderApp(path)
  await app.user.click(await screen.findByTestId('tour-button'))
  const ask = await screen.findByRole('dialog')
  expect(within(ask).getByText('A tour of the workflow')).toBeInTheDocument()
  await waitFor(() => expect(within(ask).getByRole('button', { name: 'Start the tour' })).toBeEnabled())
  return { ...app, ask }
}

describe('the tour', () => {
  it('walks the study that is open, page by page, and links each stop to how the software does it', async () => {
    const { user, router, ask } = await begin('/studies/DTXSID6020430_rat')
    await user.click(within(ask).getByRole('button', { name: 'Start the tour' }))

    // the first stops are the app's own
    expect(await screen.findByTestId('tour-stop-welcome')).toBeInTheDocument()
    expect(screen.getByTestId('tour-count')).toHaveTextContent(/^Stop 1 of \d+$/)
    expect(router.state.location.pathname).toBe('/')
    // an explanation opens in a window over the stop: the page and the tour stay where they are
    await user.click(within(screen.getByTestId('tour-stop-welcome')).getByRole('button', { name: 'How the application knows where a study stands' }))
    const explained = await screen.findByTestId('how-window')
    expect(explained).toHaveTextContent('The stage is read, never set')
    expect(router.state.location.pathname).toBe('/')
    await user.click(screen.getByRole('button', { name: 'Back to the tour' }))
    await waitFor(() => expect(screen.queryByTestId('how-window')).toBeNull())

    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByTestId('tour-stop-who')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByTestId('tour-stop-steps')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByTestId('tour-stop-new-study')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/studies/new')

    // then the study that was open, in the order of its menu
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByTestId('tour-stop-overview', undefined, { timeout: 8000 })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/studies/DTXSID6020430_rat')
    // the run of the steps is on the same page
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByTestId('tour-stop-run-through', undefined, { timeout: 8000 })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/studies/DTXSID6020430_rat')
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByTestId('tour-stop-who-does-what', undefined, { timeout: 8000 })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/studies/DTXSID6020430_rat/people')

    // going back returns to the page before
    await user.click(screen.getByRole('button', { name: 'Back' }))
    expect(await screen.findByTestId('tour-stop-run-through', undefined, { timeout: 8000 })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/studies/DTXSID6020430_rat')
  }, 40000)

  it('covers the first pages only when no study is chosen', async () => {
    const { user, ask } = await begin('/')
    await user.click(within(ask).getByRole('combobox', { name: 'The study to walk through' }))
    await user.click(within(ask).getByLabelText('close-circle'))
    expect(within(ask).getByText(/Without a study the tour covers the first pages only/)).toBeInTheDocument()
    await user.click(within(ask).getByRole('button', { name: 'Start the tour' }))
    expect(await screen.findByTestId('tour-stop-welcome')).toBeInTheDocument()
    expect(screen.getByTestId('tour-count')).toHaveTextContent('Stop 1 of 5')
  }, 20000)
})

describe('a short tour', () => {
  it('walks only its own stops: the statistics', async () => {
    const { user, router, ask } = await begin('/studies/DTXSID6020430_rat')
    await user.click(within(ask).getByTestId('tour-choice-statistics'))
    await user.click(within(ask).getByRole('button', { name: 'Start the tour' }))
    expect(await screen.findByTestId('tour-stop-method')).toBeInTheDocument()
    expect(screen.getByTestId('tour-count')).toHaveTextContent('Stop 1 of 4')
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByTestId('tour-stop-follow-table', undefined, { timeout: 8000 })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/studies/DTXSID6020430_rat/dataset')
    expect(screen.queryByTestId('tour-digression')).toBeNull()
  }, 30000)
})

describe('how it works', () => {
  it('lists the explanations in workflow order and shows one whole', async () => {
    const { user } = renderApp('/how')
    const index = within(await screen.findByTestId('how-index'))
    await user.click(index.getByRole('link', { name: /How the file check works/ }))
    const page = within(await screen.findByTestId('how-page'))
    expect(page.getByRole('heading', { name: 'How the file check works' })).toBeInTheDocument()
    expect(page.getByText('Holding the files against each other')).toBeInTheDocument()
    expect(page.getByTestId('how-api')).toHaveTextContent('in the group “Study files”')
    expect(page.getByRole('link', { name: 'How files are brought into a study' })).toHaveAttribute('href', '/how/bringing-files-in')
  })

  it('says so for an explanation there is none of', async () => {
    renderApp('/how/no-such-topic')
    expect(await screen.findByText('There is no such explanation.')).toBeInTheDocument()
  })
})
