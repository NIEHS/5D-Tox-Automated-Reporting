import { Alert, Button, Card, Input, Space, Typography } from 'antd'
import { useState } from 'react'
import { type Proposal, type Turn } from '../../api/crawl'
import type { ApiError } from '../../api/errors'
import { Refusal } from '../../kit/Refusal'
import { DiffView } from './common'
import { here } from './helpers'
import { AGENT_PLACEHOLDER, AGENT_TITLE, AGENT_WHY, ASK, EARLIER_TURNS, EDITED_SINCE, LEAVE_PROPOSAL, PROPOSAL_DIFF, TAKE, UNCHANGED } from './words'

/** The query agent: a request, its proposal shown as a difference, taken into the editor or left. */
export function Agent({
  name,
  text,
  busy,
  disabled,
  error,
  ask,
  onTake,
}: {
  name: string
  text: string
  busy: boolean
  disabled: boolean
  error: ApiError | null
  ask: (request: string, earlier: Turn[]) => Promise<Proposal | undefined>
  onTake: (p: Proposal) => void
}) {
  const [request, setRequest] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  // The proposal, with the text it was made for.
  const [proposal, setProposal] = useState<{ p: Proposal; from: string } | null>(null)

  async function submit() {
    const from = text
    setProposal(null)
    const p = await ask(request, turns)
    if (!p) return
    setProposal({ p, from })
    if (p.explanation) setTurns((t) => [...t, { request: p.request, explanation: p.explanation }])
    setRequest('')
  }

  const p = proposal?.p
  const stale = proposal !== null && proposal.from !== text
  return (
    <Card title={AGENT_TITLE} data-testid="agent">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text type="secondary">{AGENT_WHY}</Typography.Text>
        <Input.TextArea
          aria-label={`${AGENT_TITLE} of ${name}`}
          value={request}
          disabled={busy}
          placeholder={AGENT_PLACEHOLDER}
          autoSize={{ minRows: 2, maxRows: 6 }}
          onChange={(e) => setRequest(e.target.value)}
        />
        <div>
          <Button loading={busy} disabled={disabled || request.trim() === ''} onClick={() => void submit()}>
            {ASK}
          </Button>
        </div>
        {error && <Refusal error={here(error)} title="No edit was proposed" />}

        {p && (
          <Card size="small" type="inner" title={`Asked: ${p.request}`} data-testid="proposal">
            <Space orientation="vertical" size="small" style={{ width: '100%' }}>
              {p.explanation && <Typography.Paragraph style={{ margin: 0, whiteSpace: 'pre-wrap' }}>{p.explanation}</Typography.Paragraph>}
              {!p.check.valid && <Alert type="error" showIcon title="This proposal cannot be taken" description={p.check.problem} data-testid="proposal-bad" />}
              {p.check.valid && !p.changed && <Typography.Text type="secondary">{UNCHANGED}</Typography.Text>}
              {p.changed && <DiffView diff={p.diff} label={PROPOSAL_DIFF} />}
              {stale && p.changed && <Typography.Text type="warning">{EDITED_SINCE}</Typography.Text>}
              <Space wrap>
                {p.changed && (
                  <Button
                    type="primary"
                    disabled={!p.check.valid || stale}
                    onClick={() => {
                      onTake(p)
                      setProposal(null)
                    }}
                  >
                    {TAKE}
                  </Button>
                )}
                <Button onClick={() => setProposal(null)}>{LEAVE_PROPOSAL}</Button>
              </Space>
            </Space>
          </Card>
        )}

        {turns.length > 0 && (
          <div data-testid="turns">
            <Typography.Text strong>{EARLIER_TURNS}</Typography.Text>
            <ul style={{ margin: '4px 0 0', paddingInlineStart: 20 }}>
              {turns.map((t, i) => (
                <li key={i}>
                  <Typography.Text>{t.request}</Typography.Text>
                  <div>
                    <Typography.Text type="secondary">{t.explanation}</Typography.Text>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}
      </Space>
    </Card>
  )
}
