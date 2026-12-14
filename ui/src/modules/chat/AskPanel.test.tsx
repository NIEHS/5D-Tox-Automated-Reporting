import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CHAT_ANSWER, setChatAnswer } from '../../api/mocks/chat'
import { renderApp } from '../../test/render'
import { ASK_EMPTY, ASK_NO_STUDY, ASK_QUESTION, ASK_SEND, ASK_SOURCES, ASK_UNRESOLVED } from './words'

/** The "Ask" panel: questions about the open study. */

const STUDY = 'DTXSID50469320'

async function openPanel(path: string) {
  const r = renderApp(path)
  await r.user.click(await screen.findByTestId('ask-button'))
  return r
}

describe('ask about this study', () => {
  it('asks for a study to be opened when the page is of none', async () => {
    await openPanel('/studies')
    expect(await screen.findByText(ASK_NO_STUDY)).toBeInTheDocument()
  }, 20000)

  it('answers a question from the study, and shows what the answer cites', async () => {
    const { user } = await openPanel(`/studies/${STUDY}`)
    expect(await screen.findByText(ASK_EMPTY)).toBeInTheDocument()
    await user.type(screen.getByLabelText(ASK_QUESTION), 'Which organ weights changed?')
    await user.click(screen.getByRole('button', { name: ASK_SEND }))
    const answer = within(await screen.findByTestId('ask-assistant', {}, { timeout: 8000 }))
    expect(answer.getByText(CHAT_ANSWER.answer)).toBeInTheDocument()
    expect(answer.getByText(ASK_SOURCES)).toBeInTheDocument()
    expect(answer.getByText(/\[S1\] Table 3\. Summary of Select Organ Weights/)).toBeInTheDocument()
    expect(screen.getByTestId('ask-user')).toHaveTextContent('Which organ weights changed?')
    // the question is kept: the box is empty for the next one
    await waitFor(() => expect(screen.getByLabelText(ASK_QUESTION)).toHaveValue(''))
  }, 30000)

  it('says when the answer cites something no lookup returned', async () => {
    setChatAnswer({ ...CHAT_ANSWER, answer: 'It is a hepatotoxicant [S9].', references: [], unresolved_citations: [{ token: 'S9' }] })
    const { user } = await openPanel(`/studies/${STUDY}`)
    await user.type(await screen.findByLabelText(ASK_QUESTION), 'Is it toxic to the liver?')
    await user.click(screen.getByRole('button', { name: ASK_SEND }))
    expect(await screen.findByTestId('ask-unresolved', {}, { timeout: 8000 })).toHaveTextContent(ASK_UNRESOLVED)
  }, 30000)

  it('says why a question was not answered, and keeps the question', async () => {
    setChatAnswer({ error: 'DTXSID50469320 is unpublished; its data may only go to models matching the policy.' })
    const { user } = await openPanel(`/studies/${STUDY}`)
    await user.type(await screen.findByLabelText(ASK_QUESTION), 'What changed?')
    await user.click(screen.getByRole('button', { name: ASK_SEND }))
    expect(await screen.findByTestId('ask-error', {}, { timeout: 8000 })).toHaveTextContent('its data may only go to models matching the policy')
    expect(screen.getByLabelText(ASK_QUESTION)).toHaveValue('What changed?')
  }, 30000)
})
