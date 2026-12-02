import { DownloadOutlined, ExportOutlined, EyeOutlined, LoadingOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Skeleton, Space, Tag, Typography } from 'antd'
import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError } from '../../api/errors'
import { fetchDeliverable, type Deliverable, type DeliverablesLabel, type DeliverablesView } from '../../api/preview'
import { formatElapsed, useElapsed } from '../../kit/elapsed'
import { moduleById, moduleRoute, studyRoute } from '../../kit/modules'
import { PublishReadiness } from '../../kit/PublishReadiness'
import { Refusal } from '../../kit/Refusal'
import { useInvalidateStudy } from '../../kit/useStudyState'
import { useDeliverables } from './queries'
import {
  DELIVERABLES_TITLE,
  DOWNLOAD,
  HIDE,
  KEPT_WORDS,
  LABEL_ALERT,
  LABEL_COLOR,
  LEDE,
  NOT_BUILT_TITLE,
  OPEN_PAGE,
  PAGE_RENDERS,
  RENDERING,
  RENDERING_WHY,
  RENDER_AND_DOWNLOAD,
  RENDER_AND_SHOW,
  RENDER_FAILED,
  REVIEW_LINK,
  SHOW_HERE,
  TITLE,
  WAITS_TITLE,
  WHY_DRAFT_TITLE,
  sizeWords,
} from './words'

/**
 * D3 "Preview and downloads": is this what goes out.
 *
 * Each form the report is delivered in (the Word document, its PDF, the
 * Bookshelf page, the content view, the Bookshelf files), what it is, whether
 * a rendered copy is kept and still matches the report, and a label on all of
 * them: a draft while anything stops publishing or the check is partial.
 * Which sessions have deliverables, the label and every sentence are the
 * backend's (GET /api/v2/studies/{id}/deliverables). The read renders
 * nothing; a file is rendered when it is asked for here, and the page waits
 * for it in the open, since that takes a minute or more.
 */

/** Hand a fetched file to the browser as a download under `filename`. */
function save(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

function Waiting({ since }: { since: number }) {
  const elapsed = useElapsed(since)
  return (
    <Alert
      type="info"
      role="status"
      data-testid="rendering"
      icon={<LoadingOutlined />}
      showIcon
      title={`${RENDERING}: ${formatElapsed(elapsed ?? 0)} so far`}
      description={RENDERING_WHY}
    />
  )
}

function DeliverableCard({ d, label, studyId, onRendered }: { d: Deliverable; label: DeliverablesLabel; studyId: string; onRendered: () => void }) {
  const [since, setSince] = useState<number | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  // What the page shows in itself: the file's own address, or a fetched copy.
  const [shown, setShown] = useState<string | null>(null)
  const fetched = useRef<string | null>(null)
  useEffect(
    () => () => {
      if (fetched.current) URL.revokeObjectURL(fetched.current)
    },
    [],
  )

  const current = d.kept.state === 'current'
  const busy = since !== null
  const kept = KEPT_WORDS[d.kept.state]

  async function render(then: (blob: Blob) => void) {
    setSince(Date.now())
    setError(null)
    try {
      then(await fetchDeliverable(d.embed && d.view_url ? d.view_url : d.url))
      onRendered()
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setError(err)
    } finally {
      setSince(null)
    }
  }

  function show() {
    if (!d.view_url) return
    if (current) {
      setShown(d.view_url)
      return
    }
    void render((blob) => {
      if (fetched.current) URL.revokeObjectURL(fetched.current)
      fetched.current = URL.createObjectURL(blob)
      setShown(fetched.current)
    })
  }

  return (
    <Card
      size="small"
      data-testid={`deliverable-${d.key}`}
      data-kept={d.kept.state}
      title={
        <Space wrap>
          <span>{d.title}</span>
          <Tag color={LABEL_COLOR[label.status]} data-testid={`label-${d.key}`}>
            {label.word}
          </Tag>
        </Space>
      }
    >
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text>{d.what}</Typography.Text>
        <div>
          <Tag color={kept.color}>{kept.label}</Tag>
          <Typography.Text type="secondary">
            {d.kept.say}
            {current && d.kept.size !== null ? ` ${sizeWords(d.kept.size)}.` : ''}
          </Typography.Text>
        </div>

        <Space wrap>
          {d.opens === 'page' ? (
            <a href={d.url} target="_blank" rel="noreferrer">
              <ExportOutlined /> {OPEN_PAGE}
            </a>
          ) : current ? (
            <Button icon={<DownloadOutlined />} href={d.url} download={d.filename ?? undefined} disabled={busy}>
              {DOWNLOAD}
            </Button>
          ) : (
            <Button icon={<DownloadOutlined />} loading={busy} onClick={() => void render((blob) => save(blob, d.filename ?? d.key))}>
              {RENDER_AND_DOWNLOAD}
            </Button>
          )}
          {d.embed && d.view_url && !shown && (
            <Button icon={<EyeOutlined />} disabled={busy} onClick={show}>
              {current ? SHOW_HERE : RENDER_AND_SHOW}
            </Button>
          )}
          {d.embed && shown && <Button onClick={() => setShown(null)}>{HIDE}</Button>}
          {!d.embed && d.view_url && (
            <a href={d.view_url} target="_blank" rel="noreferrer">
              <ExportOutlined /> {OPEN_PAGE}
            </a>
          )}
          {d.filename && (
            <Typography.Text type="secondary" data-testid={`filename-${d.key}`}>
              Saved as {d.filename}
            </Typography.Text>
          )}
        </Space>
        {!current && (d.opens === 'page' || (!d.embed && d.view_url)) && <Typography.Text type="secondary">{PAGE_RENDERS}</Typography.Text>}

        {busy && <Waiting since={since} />}
        {error && <Refusal error={error} studyId={studyId} title={RENDER_FAILED} />}
        {d.embed && shown && (
          <iframe
            title={`${d.title} (${label.word})`}
            data-testid={`embedded-${d.key}`}
            src={shown}
            style={{ width: '100%', height: '80vh', border: '1px solid #d9d9d9', borderRadius: 6 }}
          />
        )}
      </Space>
    </Card>
  )
}

function Whose({ view }: { view: DeliverablesView }) {
  if (!view.say && view.related.length === 0 && view.waits.length === 0) return null
  const links = (
    <Space orientation="vertical" size={4}>
      {view.role === 'member' && view.parent && (
        <Link to={moduleRoute('D3', view.parent) ?? studyRoute(view.parent)}>Open Preview and downloads of the report {view.parent}</Link>
      )}
      {view.waits.length > 0 && (
        <div data-testid="waits">
          <Typography.Text strong>{WAITS_TITLE}</Typography.Text>
          <ul style={{ margin: '4px 0 0', paddingInlineStart: 20 }}>
            {view.waits.map((w) => {
              const m = moduleById(w.fix)
              const to = m ? moduleRoute(m.id, w.id) : undefined
              return (
                <li key={w.id}>
                  {w.say} {m && to && <Link to={to}>Go to {m.title}</Link>}
                </li>
              )
            })}
          </ul>
        </div>
      )}
      {view.related.map((r) => (
        <span key={r.id}>
          {r.say}: <Link to={moduleRoute('D3', r.id) ?? studyRoute(r.id)}>Open Preview and downloads of {r.id}</Link>
        </span>
      ))}
    </Space>
  )
  return <Alert type={view.role === 'none' ? 'warning' : 'info'} showIcon data-testid="whose" title={view.say ?? 'Belongs with this report'} description={links} />
}

function Label({ label, report }: { label: DeliverablesLabel; report: string }) {
  const review = moduleRoute('D1', report)
  return (
    <Alert
      type={LABEL_ALERT[label.status]}
      showIcon
      data-testid="label"
      data-status={label.status}
      title={
        <Space wrap>
          <Tag color={LABEL_COLOR[label.status]}>{label.word}</Tag>
          <span>{label.say}</span>
        </Space>
      }
      description={
        label.readiness && label.status !== 'final' ? (
          <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="why-draft">
            <Typography.Text strong>{WHY_DRAFT_TITLE}</Typography.Text>
            <PublishReadiness readiness={label.readiness} studyId={report} />
            {review && <Link to={review}>{REVIEW_LINK}</Link>}
          </Space>
        ) : undefined
      }
    />
  )
}

export function PreviewPage() {
  const { id = '' } = useParams()
  const read = useDeliverables(id)
  const invalidate = useInvalidateStudy()
  if (read.isPending) return <Skeleton active paragraph={{ rows: 8 }} />
  if (read.error) return <Refusal error={read.error} studyId={id} title="The report's deliverables could not be read" />
  const view = read.data

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
      <div>
        <Typography.Title level={3}>{TITLE}</Typography.Title>
        <Typography.Paragraph type="secondary">{LEDE}</Typography.Paragraph>
      </div>

      <Whose view={view} />

      {view.label && view.report && <Label label={view.label} report={view.report} />}

      {view.label && view.deliverables.length > 0 && (
        <Space orientation="vertical" size="small" style={{ width: '100%' }} role="region" aria-label={DELIVERABLES_TITLE}>
          <Typography.Title level={5} style={{ margin: 0 }}>
            {DELIVERABLES_TITLE}
          </Typography.Title>
          {view.deliverables.map((d) => (
            <DeliverableCard key={d.key} d={d} label={view.label as DeliverablesLabel} studyId={view.report ?? id} onRendered={() => void invalidate(id)} />
          ))}
        </Space>
      )}

      <Alert type="info" showIcon title={NOT_BUILT_TITLE} description={view.not_built} data-testid="preview-not-built" />
    </Space>
  )
}
