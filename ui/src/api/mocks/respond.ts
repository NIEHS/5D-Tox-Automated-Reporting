import { HttpResponse } from 'msw'
import type { ErrorEnvelope } from '../types'

/**
 * How the mock backend answers: a refusal in the error envelope every v2
 * route uses, and a run's events as NDJSON. One spelling for all the mock
 * handlers, so a mock of one page refuses in the same shape as another's.
 */

/** The response of an error envelope: its own status, the body as it is. */
export function envelope(body: ErrorEnvelope): Response {
  return HttpResponse.json(body, { status: body.error.status })
}

interface RefusalRest {
  /** The technical message; the sentence for the person when not given. */
  message?: string
  /** The module that settles it, when one does. */
  fix?: string | null
  details?: Record<string, unknown>
}

/** A refusal: its code and status, and the sentence a person reads. */
export function refusal(code: string, status: number, say: string, { message = say, fix = null, details = {} }: RefusalRest = {}): Response {
  return envelope({ error: { code, status, message, say, fix, details } } as ErrorEnvelope)
}

/** `refusal` with something given once: a page whose refusals all lead to the same module. */
export function refusalWith(given: RefusalRest) {
  return (code: string, status: number, say: string, rest: RefusalRest = {}): Response => refusal(code, status, say, { ...given, ...rest })
}

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

/** An NDJSON response that sends `events` one by one, `stepDelayMs` apart. */
export function ndjsonResponse(events: readonly unknown[], stepDelayMs = 0, onEnd?: () => void): Response {
  const encoder = new TextEncoder()
  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      try {
        for (const event of events) {
          if (stepDelayMs > 0) await pause(stepDelayMs)
          controller.enqueue(encoder.encode(JSON.stringify(event) + '\n'))
        }
      } finally {
        onEnd?.()
        controller.close()
      }
    },
  })
  return new HttpResponse(stream, { headers: { 'Content-Type': 'application/x-ndjson' } })
}
