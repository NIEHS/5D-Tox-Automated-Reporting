import { Alert, Button, Card, Modal, Skeleton, Space, Tag, Typography } from 'antd'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import {
  getDefaultPreview,
  makeDefault,
  startCrawl,
  type DefaultPreview,
  type KnowledgeBase,
  type PlannedStage,
} from '../../api/crawl'
import { ApiError } from '../../api/errors'
import { Refusal } from '../../kit/Refusal'
import { LOOK } from './browseWords'
import { here, kbRoute, queryRoute, when } from './helpers'
import { crawlKey } from './queries'
import {
  DEFAULT_TAG,
  HOLDS,
  MADE_FROM,
  MAKE_DEFAULT,
  MAKE_DEFAULT_TITLE,
  QUERY_GONE,
  READS_DEFAULT,
  RESUME,
  RESUME_TITLE,
  RESUME_WHY,
  STAGES,
  STATE_WORDS,
  TEXT_MOVED,
} from './words'

const DIFF_COLORS: Record<string, React.CSSProperties> = {
  '+': { background: '#f6ffed', color: '#135200' },
  '-': { background: '#fff1f0', color: '#820014' },
  '@': { color: '#8c8c8c' },
}

/** A unified diff, line by line: what is added, what is taken out. */
export function DiffView({ diff, label }: { diff: string; label: string }) {
  const lines = diff.replace(/\n$/, '').split('\n')
  return (
    <pre aria-label={label} data-testid="diff" style={{ margin: 0, fontSize: 12, maxHeight: 320, overflow: 'auto', border: '1px solid #f0f0f0', padding: 8 }}>
      {lines.map((line, i) => (
        <div key={i} style={/^(\+\+\+|---)/.test(line) ? DIFF_COLORS['@'] : DIFF_COLORS[line[0] ?? '']}>
          {line || ' '}
        </div>
      ))}
    </pre>
  )
}

/** What a crawl of a text does, stage by stage. */
export function Plan({ plan }: { plan: PlannedStage[] }) {
  return (
    <ol style={{ margin: 0, paddingInlineStart: 20 }} data-testid="plan">
      {plan.map((s) => (
        <li key={s.stage} data-stage={s.stage}>
          <Typography.Text strong type={s.runs ? undefined : 'secondary'}>
            {s.label}.
          </Typography.Text>{' '}
          <Typography.Text type={s.runs ? undefined : 'secondary'}>{s.say}</Typography.Text>
        </li>
      ))}
    </ol>
  )
}

const STATUS_COLOR: Record<string, string> = { ran: 'green', skipped: 'default', could_not_run: 'red', failed: 'red', not_run: 'default' }

type Dialog = { act: 'resume' } | { act: 'default'; preview: DefaultPreview | null } | null

/**
 * One knowledge base: where it stands, the query it was made from, the
 * stages of its crawl, what it can answer, and its two acts (resume an
 * unfinished crawl, make a finished one the default). Each act is confirmed
 * with what it does spelled out, and re-reads everything these pages show.
 */
export function KnowledgeBaseCard({ kb, showQuery = true }: { kb: KnowledgeBase; showQuery?: boolean }) {
  const queryClient = useQueryClient()
  const [dialog, setDialog] = useState<Dialog>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [said, setSaid] = useState<string | null>(null)
  const words = STATE_WORDS[kb.state]
  const { resume, make_default: toDefault } = kb.acts

  async function run(act: () => Promise<{ say: string }>) {
    setBusy(true)
    setError(null)
    setSaid(null)
    try {
      const out = await act()
      setSaid(out.say)
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setError(err)
    } finally {
      setBusy(false)
      setDialog(null)
      await queryClient.invalidateQueries({ queryKey: crawlKey })
    }
  }

  async function openDefault() {
    setError(null)
    setDialog({ act: 'default', preview: null })
    try {
      const preview = await getDefaultPreview(kb.name)
      setDialog((d) => (d?.act === 'default' ? { act: 'default', preview } : d))
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setDialog(null)
      setError(err)
    }
  }

  return (
    <Card
      size="small"
      data-testid={`kb-${kb.name}`}
      title={
        <Space wrap>
          <Typography.Text strong>{kb.name}</Typography.Text>
          <Tag color={words.color}>{words.tag}</Tag>
          {kb.default && <Tag color="blue">{DEFAULT_TAG}</Tag>}
        </Space>
      }
    >
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text data-testid={`kb-say-${kb.name}`}>{kb.say}</Typography.Text>

        {showQuery && kb.query.name && (
          <Typography.Text type="secondary">
            {MADE_FROM} <Link to={queryRoute(kb.query.name)}>{kb.query.name}</Link>.{' '}
            {kb.query.saved_text_is_its === false && TEXT_MOVED}
            {kb.query.saved_text_is_its === null && QUERY_GONE}
          </Typography.Text>
        )}
        {!showQuery && kb.query.saved_text_is_its === false && <Typography.Text type="secondary">{TEXT_MOVED}</Typography.Text>}

        {(kb.started || kb.finished) && (
          <Typography.Text type="secondary">
            {kb.started && <>Started {when(kb.started)}. </>}
            {kb.finished && <>Finished {when(kb.finished)}.</>}
          </Typography.Text>
        )}

        {kb.stages.length > 0 && (
          <div>
            <Typography.Text strong>{STAGES}</Typography.Text>
            <ol style={{ margin: '4px 0 0', paddingInlineStart: 20 }} data-testid={`kb-stages-${kb.name}`}>
              {kb.stages.map((s) => (
                <li key={s.stage}>
                  {s.label} <Tag color={STATUS_COLOR[s.status] ?? 'default'}>{s.status_say}</Tag>
                  {s.counts.length > 0 && <Typography.Text type="secondary">{s.counts.join(', ')}. </Typography.Text>}
                  {s.detail && s.status !== 'ran' && <Typography.Text type="secondary">{s.detail}</Typography.Text>}
                </li>
              ))}
            </ol>
          </div>
        )}

        {kb.holds.length > 0 && (
          <Typography.Text type="secondary">
            {HOLDS} {kb.holds.join(', ')}.
          </Typography.Text>
        )}
        {kb.note && <Typography.Text type="secondary">{kb.note}</Typography.Text>}

        {(kb.state === 'stopped' || kb.state === 'interrupted') && (
          <Space wrap>
            <Button disabled={!resume.allowed || busy} loading={busy && dialog?.act === 'resume'} onClick={() => setDialog({ act: 'resume' })}>
              {RESUME}
            </Button>
            {!resume.allowed && resume.say && <Typography.Text type="secondary">{resume.say}</Typography.Text>}
          </Space>
        )}
        {kb.state === 'finished' && (
          <Link to={kbRoute(kb.name)} data-testid={`look-${kb.name}`}>
            {LOOK}
          </Link>
        )}
        {kb.state === 'finished' && !kb.default && (
          <Space wrap>
            <Button disabled={!toDefault.allowed || busy} onClick={() => void openDefault()}>
              {MAKE_DEFAULT}
            </Button>
            {!toDefault.allowed && toDefault.say && <Typography.Text type="secondary">{toDefault.say}</Typography.Text>}
          </Space>
        )}

        {said && (
          <Typography.Text type="success" role="status">
            {said}
          </Typography.Text>
        )}
        {error && <Refusal error={here(error)} title="Nothing was changed" />}
      </Space>

      <Modal
        open={dialog?.act === 'resume'}
        title={RESUME_TITLE}
        okText={RESUME}
        confirmLoading={busy}
        onCancel={() => setDialog(null)}
        onOk={() => void run(() => startCrawl(kb.query.name ?? '', kb.name, { resume: true }))}
      >
        <Typography.Paragraph>
          {kb.name}: {RESUME_WHY}
        </Typography.Paragraph>
      </Modal>

      <Modal
        open={dialog?.act === 'default'}
        title={MAKE_DEFAULT_TITLE}
        okText={MAKE_DEFAULT}
        okButtonProps={{ disabled: dialog?.act !== 'default' || dialog.preview === null }}
        confirmLoading={busy}
        onCancel={() => setDialog(null)}
        onOk={() => void run(() => makeDefault(kb.name))}
      >
        {dialog?.act === 'default' && dialog.preview === null && <Skeleton active paragraph={{ rows: 3 }} />}
        {dialog?.act === 'default' && dialog.preview && (
          <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="default-preview">
            <Typography.Paragraph style={{ margin: 0 }}>{dialog.preview.say}</Typography.Paragraph>
            {dialog.preview.studies.length > 0 && (
              <Alert type="info" title={READS_DEFAULT} description={dialog.preview.studies.join(', ')} />
            )}
          </Space>
        )}
      </Modal>
    </Card>
  )
}
