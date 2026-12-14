/**
 * Questions about a study, asked of a language model that reads the study's
 * own data (the "Ask" panel). The backend is web_routes/chat_routes.py
 * (narrative.chat_agent, ADR-0022): the model answers by looking things up
 * in the study's tables, the report's sections and the knowledge base, and
 * every source it cites is one a lookup returned.
 *
 * These routes are older than the interface's own (`/api/v2`): they answer
 * `{error}` on a refusal, and a question is answered as server-sent events.
 */

import { PERSON_HEADER, whoIAm } from './whoIAm'

const enc = encodeURIComponent

/** Who this browser is working as, when a name was picked: a question is kept with who asked it. */
function who(): Record<string, string> {
  const id = whoIAm.get()
  return id ? { [PERSON_HEADER]: id } : {}
}

export const chatPaths = {
  threads: (id: string) => `/api/chat/${enc(id)}/threads`,
  thread: (id: string, thread: string) => `/api/chat/${enc(id)}/threads/${enc(thread)}`,
  messages: (id: string, thread: string) => `/api/chat/${enc(id)}/threads/${enc(thread)}/messages`,
}

export interface ChatThreadRow {
  id: string
  title: string
  created_at: string
  updated_at: string
  message_count: number
}

export interface ChatReference {
  /** the mark the answer cites it by, e.g. S3 */
  token: string
  title: string
  year: number | null
  venue: string
  doi: string
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  at?: string
  /** who asked, when a person was named */
  by?: string
  references?: ChatReference[]
  /** citations in the answer that no lookup returned */
  unresolved_citations?: { token?: string; sentence?: string }[]
  tool_trace?: { tool?: string; name?: string }[]
  model_used?: string
}

export interface ChatThread extends Omit<ChatThreadRow, 'message_count'> {
  messages: ChatMessage[]
}

/** What the model is doing while it answers. */
export type ChatProgress = { event: 'thinking'; round: number } | { event: 'tool_call'; tool: string } | { event: 'tool_result'; tool: string; chars: number }

export interface ChatAnswer {
  answer: string
  references: ChatReference[]
  unresolved_citations: { token?: string; sentence?: string }[]
  model_used: string
}

export class ChatError extends Error {}

async function json<T>(res: Response): Promise<T> {
  let body: unknown = null
  try {
    body = await res.json()
  } catch {
    // an answer that is not JSON is told below
  }
  if (!res.ok) {
    const said = (body as { error?: unknown } | null)?.error
    throw new ChatError(typeof said === 'string' ? said : `The request was not answered (${res.status}).`)
  }
  return body as T
}

export async function listThreads(id: string, signal?: AbortSignal): Promise<ChatThreadRow[]> {
  return (await json<{ threads: ChatThreadRow[] }>(await fetch(chatPaths.threads(id), { signal }))).threads
}

export async function newThread(id: string): Promise<ChatThread> {
  return json<ChatThread>(await fetch(chatPaths.threads(id), { method: 'POST', headers: { 'Content-Type': 'application/json', ...who() }, body: '{}' }))
}

export async function getThread(id: string, thread: string, signal?: AbortSignal): Promise<ChatThread> {
  return json<ChatThread>(await fetch(chatPaths.thread(id, thread), { signal }))
}

export async function deleteThread(id: string, thread: string): Promise<void> {
  await json<unknown>(await fetch(chatPaths.thread(id, thread), { method: 'DELETE', headers: who() }))
}

/**
 * Ask a question in a thread. `onProgress` is told what the model is doing;
 * the promise resolves with the answer once it is kept in the thread.
 */
export async function ask(id: string, thread: string, message: string, onProgress: (p: ChatProgress) => void): Promise<ChatAnswer> {
  const res = await fetch(chatPaths.messages(id, thread), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream', ...who() },
    body: JSON.stringify({ message }),
  })
  if (!res.ok || !res.body) return json<ChatAnswer>(res)
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let answer: ChatAnswer | null = null
  for (;;) {
    const { done, value } = await reader.read()
    buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done })
    let cut = buffer.indexOf('\n\n')
    while (cut >= 0) {
      const block = buffer.slice(0, cut)
      buffer = buffer.slice(cut + 2)
      const event = /^event: (.*)$/m.exec(block)?.[1]
      const data = /^data: (.*)$/m.exec(block)?.[1]
      if (event && data) {
        const parsed = JSON.parse(data) as Record<string, unknown>
        if (event === 'complete') answer = parsed as unknown as ChatAnswer
        else if (event === 'error') throw new ChatError(typeof parsed.error === 'string' ? parsed.error : 'The question was not answered.')
        else if (event === 'thinking' || event === 'tool_call' || event === 'tool_result') onProgress({ event, ...parsed } as ChatProgress)
      }
      cut = buffer.indexOf('\n\n')
    }
    if (done) break
  }
  if (!answer) throw new ChatError('The answer did not arrive whole. The question can be asked again.')
  return answer
}
