import { HttpResponse, http } from 'msw'
import type { ChatAnswer, ChatThread } from '../chat'

/**
 * The "Ask" panel's routes. A study has no conversation until one is made;
 * a question is answered with CHAT_ANSWER (or what a test sets), after the
 * model "looks something up".
 */

export const CHAT_ANSWER: ChatAnswer = {
  answer: 'Relative liver weight increased at 400 and 800 ppm [S1].',
  references: [{ token: 'S1', title: 'Table 3. Summary of Select Organ Weights', year: null, venue: 'this report', doi: '' }],
  unresolved_citations: [],
  model_used: 'claude-sonnet-4-6',
}

let next: ChatAnswer | { error: string } = CHAT_ANSWER
const threads = new Map<string, ChatThread[]>()
let made = 0

export function resetChatDb() {
  next = CHAT_ANSWER
  threads.clear()
  made = 0
}

/** What the next question is answered with. */
export function setChatAnswer(answer: ChatAnswer | { error: string }) {
  next = answer
}

function sse(event: string, data: unknown): string {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
}

export function createChatHandlers() {
  const of = (id: string) => threads.get(id) ?? []
  return [
    http.get('/api/chat/:id/threads', ({ params }) =>
      HttpResponse.json({
        threads: of(String(params.id)).map((t) => ({ id: t.id, title: t.title, created_at: t.created_at, updated_at: t.updated_at, message_count: t.messages.length })),
      }),
    ),

    http.post('/api/chat/:id/threads', ({ params }) => {
      made += 1
      const thread: ChatThread = { id: `t${made}`, title: '', created_at: '2026-12-14T10:00:00Z', updated_at: `2026-12-14T10:00:0${made}Z`, messages: [] }
      threads.set(String(params.id), [thread, ...of(String(params.id))])
      return HttpResponse.json(thread)
    }),

    http.get('/api/chat/:id/threads/:thread', ({ params }) => {
      const thread = of(String(params.id)).find((t) => t.id === params.thread)
      return thread ? HttpResponse.json(thread) : HttpResponse.json({ error: 'no such thread' }, { status: 404 })
    }),

    http.delete('/api/chat/:id/threads/:thread', ({ params }) => {
      threads.set(
        String(params.id),
        of(String(params.id)).filter((t) => t.id !== params.thread),
      )
      return HttpResponse.json({ ok: true })
    }),

    http.post('/api/chat/:id/threads/:thread/messages', async ({ params, request }) => {
      const thread = of(String(params.id)).find((t) => t.id === params.thread)
      if (!thread) return HttpResponse.json({ error: 'no such thread' }, { status: 404 })
      const { message } = (await request.json()) as { message: string }
      const head = sse('thinking', { round: 1 }) + sse('tool_call', { tool: 'run_sql', input: {} }) + sse('tool_result', { tool: 'run_sql', preview: '', chars: 10 })
      if ('error' in next) return new HttpResponse(head + sse('error', next), { headers: { 'Content-Type': 'text/event-stream' } })
      thread.messages.push({ role: 'user', content: message, at: '2026-12-14T10:01:00Z' })
      thread.messages.push({ role: 'assistant', content: next.answer, at: '2026-12-14T10:01:05Z', references: next.references, unresolved_citations: next.unresolved_citations })
      if (!thread.title) thread.title = message.slice(0, 80)
      return new HttpResponse(head + sse('complete', { ...next, thread_id: thread.id }), { headers: { 'Content-Type': 'text/event-stream' } })
    }),
  ]
}
