import { DeleteOutlined, MessageOutlined, PlusOutlined } from '@ant-design/icons'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, Button, Drawer, Input, Select, Space, Spin, Typography } from 'antd'
import { useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import { useMatch } from 'react-router'
import remarkGfm from 'remark-gfm'
import { ask, deleteThread, getThread, listThreads, newThread, type ChatMessage, type ChatProgress, type ChatThread, type ChatThreadRow } from '../../api/chat'
import { formatWhen } from '../../kit/format'
import {
  ASK_BUTTON,
  ASK_CONVERSATIONS,
  ASK_DELETE,
  ASK_EMPTY,
  ASK_NEW,
  ASK_NO_STUDY,
  ASK_PLACEHOLDER,
  ASK_QUESTION,
  ASK_SEND,
  ASK_SOURCES,
  ASK_TITLE,
  ASK_UNRESOLVED,
  ASK_WHAT,
  TOOL_SAY,
} from './words'

/**
 * "Ask": questions about the open study, answered by a language model that
 * looks things up in the study's own data (narrative.chat_agent, ADR-0022).
 * A conversation is kept with the study; every answer shows what it cites,
 * and says when it cites something no lookup returned.
 */

/** An answer's Markdown, laid out like the rest of the page. */
const ANSWER_CSS = `
.ask-answer table { border-collapse: collapse; margin: 8px 0; }
.ask-answer th, .ask-answer td { border: 1px solid #f0f0f0; padding: 2px 8px; text-align: left; }
.ask-answer th { background: #fafafa; }
.ask-answer h1, .ask-answer h2, .ask-answer h3, .ask-answer h4 { font-size: 15px; margin: 10px 0 4px; }
.ask-answer p, .ask-answer ul, .ask-answer ol { margin: 4px 0; }
.ask-answer hr { border: 0; border-top: 1px solid #f0f0f0; }
.ask-answer { overflow-x: auto; }
`

function progressSay(p: ChatProgress | null): string {
  if (!p) return 'Asking'
  if (p.event === 'thinking') return p.round > 1 ? 'Reading what was found' : 'Reading the question'
  return TOOL_SAY[p.tool] ?? 'Looking something up'
}

function Message({ m }: { m: ChatMessage }) {
  const mine = m.role === 'user'
  return (
    <div
      data-testid={`ask-${m.role}`}
      style={{ background: mine ? '#f0f5ff' : '#fafafa', border: '1px solid #f0f0f0', borderRadius: 8, padding: '8px 12px', marginInlineStart: mine ? 48 : 0 }}
    >
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        {mine ? (m.by ?? 'Asked') : 'The model'}
        {m.at ? `, ${formatWhen(m.at)}` : ''}
      </Typography.Text>
      {mine ? (
        <Typography.Paragraph style={{ whiteSpace: 'pre-wrap', margin: 0 }}>{m.content}</Typography.Paragraph>
      ) : (
        // the model writes Markdown (headings, tables); raw HTML in it is not rendered
        <div className="ask-answer">
          <Markdown remarkPlugins={[remarkGfm]}>{m.content}</Markdown>
        </div>
      )}
      {!mine && (m.unresolved_citations?.length ?? 0) > 0 && <Alert type="warning" showIcon title={ASK_UNRESOLVED} style={{ marginTop: 8 }} data-testid="ask-unresolved" />}
      {!mine && (m.references?.length ?? 0) > 0 && (
        <div style={{ marginTop: 8 }} data-testid="ask-sources">
          <Typography.Text strong>{ASK_SOURCES}</Typography.Text>
          {m.references?.map((r) => (
            <Typography.Paragraph key={r.token} style={{ margin: 0 }}>
              [{r.token}] {r.title}
              {r.venue ? `. ${r.venue}` : ''}
              {r.year ? `, ${r.year}` : ''}
              {r.doi && (
                <>
                  {' '}
                  <a href={`https://doi.org/${r.doi}`} target="_blank" rel="noreferrer">
                    {r.doi}
                  </a>
                </>
              )}
            </Typography.Paragraph>
          ))}
        </div>
      )}
    </div>
  )
}

function Conversation({ studyId }: { studyId: string }) {
  const client = useQueryClient()
  const [threadId, setThreadId] = useState<string | null>(null)
  const [question, setQuestion] = useState('')
  const [progress, setProgress] = useState<ChatProgress | null>(null)
  const [pending, setPending] = useState<string | null>(null)
  const end = useRef<HTMLDivElement>(null)

  const threads = useQuery<ChatThreadRow[], Error>({ queryKey: ['chat', studyId, 'threads'], queryFn: ({ signal }) => listThreads(studyId, signal) })
  const current = threadId ?? threads.data?.[0]?.id ?? null
  const thread = useQuery<ChatThread, Error>({
    queryKey: ['chat', studyId, 'thread', current],
    queryFn: ({ signal }) => getThread(studyId, current ?? '', signal),
    enabled: current !== null,
  })
  const refresh = () => client.invalidateQueries({ queryKey: ['chat', studyId] })

  const send = useMutation<unknown, Error, string>({
    mutationFn: async (text) => {
      setPending(text)
      setProgress(null)
      const id = current ?? (await newThread(studyId)).id
      setThreadId(id)
      return ask(studyId, id, text, setProgress)
    },
    onSuccess: () => setQuestion(''),
    onSettled: async () => {
      await refresh()
      setPending(null)
    },
  })
  const remove = useMutation<void, Error>({
    mutationFn: () => deleteThread(studyId, current ?? ''),
    onSettled: async () => {
      setThreadId(null)
      await refresh()
    },
  })

  const messages = thread.data?.messages ?? []
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'end' })
  }, [messages.length, pending])

  const error = send.error ?? remove.error ?? threads.error ?? thread.error
  const text = question.trim()
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
      <style>{ANSWER_CSS}</style>
      <Typography.Text type="secondary">{ASK_WHAT}</Typography.Text>
      <Space wrap>
        <Select
          aria-label={ASK_CONVERSATIONS}
          style={{ minWidth: 260 }}
          placeholder={ASK_CONVERSATIONS}
          value={current ?? undefined}
          onChange={(v) => setThreadId(v)}
          options={(threads.data ?? []).map((t) => ({ value: t.id, label: t.title || `Conversation of ${formatWhen(t.created_at)}` }))}
          notFoundContent="No conversation yet"
        />
        <Button icon={<PlusOutlined />} onClick={() => void newThread(studyId).then((t) => (setThreadId(t.id), refresh()))} disabled={send.isPending}>
          {ASK_NEW}
        </Button>
        {current && (
          <Button icon={<DeleteOutlined />} danger onClick={() => remove.mutate()} loading={remove.isPending} disabled={send.isPending} aria-label={ASK_DELETE} title={ASK_DELETE} />
        )}
      </Space>
      {error && <Alert type="error" showIcon title="The question was not answered" description={error.message} data-testid="ask-error" />}
      <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="ask-messages">
        {messages.length === 0 && !pending && <Typography.Text type="secondary">{ASK_EMPTY}</Typography.Text>}
        {messages.map((m, i) => (
          <Message key={i} m={m} />
        ))}
        {pending && (
          <>
            <Message m={{ role: 'user', content: pending }} />
            <Space data-testid="ask-progress">
              <Spin size="small" />
              <Typography.Text type="secondary">{progressSay(progress)}</Typography.Text>
            </Space>
          </>
        )}
        <div ref={end} />
      </Space>
      <Input.TextArea
        aria-label={ASK_QUESTION}
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        placeholder={ASK_PLACEHOLDER}
        autoSize={{ minRows: 2, maxRows: 6 }}
        maxLength={4000}
        disabled={send.isPending}
        onPressEnter={(e) => {
          if (!e.shiftKey && text) {
            e.preventDefault()
            send.mutate(text)
          }
        }}
      />
      <Button type="primary" onClick={() => send.mutate(text)} disabled={!text} loading={send.isPending}>
        {ASK_SEND}
      </Button>
    </Space>
  )
}

/** The header's button and the panel it opens, for the study the page is of. */
export function AskButton() {
  const [open, setOpen] = useState(false)
  const studyId = useMatch('/studies/:id/*')?.params.id
  return (
    <>
      <Button type="text" icon={<MessageOutlined />} onClick={() => setOpen(true)} data-testid="ask-button">
        {ASK_BUTTON}
      </Button>
      <Drawer title={studyId ? `${ASK_TITLE}: ${studyId}` : ASK_TITLE} open={open} onClose={() => setOpen(false)} size="large" destroyOnHidden data-testid="ask-panel">
        {studyId ? <Conversation key={studyId} studyId={studyId} /> : <Typography.Text>{ASK_NO_STUDY}</Typography.Text>}
      </Drawer>
    </>
  )
}
