import { DownloadOutlined, UploadOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Skeleton, Space, Tag, Typography, Upload } from 'antd'
import type { UploadFile } from 'antd'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError } from '../../api/errors'
import {
  compareReturned,
  handOut,
  type ChangedPart,
  type Comparison,
  type Handout,
  type HandoffView,
  type HandoutKind,
  type LinePart,
} from '../../api/handoff'
import { ItemList } from '../../kit/ItemList'
import { moduleRoute, studyRoute } from '../../kit/modules'
import { PublishReadiness } from '../../kit/PublishReadiness'
import { Refusal } from '../../kit/Refusal'
import { useInvalidateStudy } from '../../kit/useStudyState'
import { useHandoff } from './queries'
import {
  CHANGES_TITLE,
  CHOOSE,
  COMPARE,
  COMPARING,
  DOWNLOAD,
  DRAFT_TAG,
  HAND_OUT_ACT,
  HAND_OUT_TITLE,
  HAND_OUT_WHY,
  IN_PLACE,
  LEDE,
  MAKING,
  NOTHING_CHOSEN,
  NOT_BUILT_TITLE,
  NOT_IN_PLACE,
  OP_WORDS,
  OVERLEAF_BY_FILE,
  OVERLEAF_NEEDS,
  OVERLEAF_TITLE,
  READINESS_TITLE,
  RECORD_NONE,
  RECORD_TITLE,
  RETURN_LATEX_TITLE,
  RETURN_TITLE,
  RETURN_WORD_TITLE,
  STRUCTURE_TITLE,
  TITLE,
  sizeWords,
  whenWords,
} from './words'

/**
 * D4 "Word and Overleaf", first version.
 *
 * The report is handed out as a file (a Word document, or the LaTeX source
 * Overleaf takes), each hand-out is recorded, and a report body that comes
 * back from Overleaf is compared with the one handed out, part by part. The
 * comparison is shown and nothing else. What may be done, why not, what is a
 * draft and what is not built are the backend's
 * (GET /api/v2/studies/{id}/handoff and the acts under it).
 */

function Download({ handout }: { handout: Handout }) {
  if (!handout.file) return null
  return (
    <a href={handout.file.href} download={handout.file.name} data-testid={`download-${handout.n}`}>
      <DownloadOutlined aria-hidden /> {DOWNLOAD} ({handout.file.name})
    </a>
  )
}

function NotBuilt({ view }: { view: HandoffView }) {
  return (
    <Alert
      type="info"
      showIcon
      title={NOT_BUILT_TITLE}
      data-testid="handoff-not-built"
      description={
        <ul style={{ margin: 0, paddingInlineStart: 20 }}>
          {view.not_built.map((say) => (
            <li key={say}>{say}</li>
          ))}
        </ul>
      }
    />
  )
}

/** A session that hands nothing out: why, and where the report is handed out instead. */
function HandsNothingOut({ view }: { view: HandoffView }) {
  const process = (study: string) => moduleRoute('P1', study) ?? studyRoute(study)
  return (
    <Alert
      type="info"
      showIcon
      data-testid="hands-nothing-out"
      title={view.whose_say ?? view.say}
      description={
        view.role === 'member' && view.report ? (
          <Link to={moduleRoute('D4', view.report) ?? studyRoute(view.report)}>Open Word and Overleaf of the report {view.report}</Link>
        ) : view.waits_on.length > 0 ? (
          <Space wrap>
            {view.waits_on.map((study) => (
              <Link key={study} to={process(study)}>
                Go to Process of {study}
              </Link>
            ))}
          </Space>
        ) : undefined
      }
    />
  )
}

function HandOut({ id, view }: { id: string; view: HandoffView }) {
  const invalidate = useInvalidateStudy()
  const [busy, setBusy] = useState<HandoutKind | null>(null)
  const [made, setMade] = useState<{ handout: Handout; say: string } | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const act = view.acts.hand_out

  async function make(kind: HandoutKind) {
    setBusy(kind)
    setError(null)
    setMade(null)
    try {
      const out = await handOut(id, kind)
      setMade({ handout: out.handout, say: out.say })
      await invalidate(id)
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setError(err)
    } finally {
      setBusy(null)
    }
  }

  return (
    <Card size="small" title={HAND_OUT_TITLE} data-testid="hand-out">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text type="secondary">{HAND_OUT_WHY}</Typography.Text>
        {!act.allowed && act.say && <Alert type="info" showIcon title={act.say} data-testid="hand-out-why-not" />}
        {view.kinds.map((k) => (
          <div key={k.kind} data-testid={`kind-${k.kind}`}>
            <Typography.Text strong>{k.title}</Typography.Text>
            <Typography.Paragraph type="secondary" style={{ margin: '0 0 4px' }}>
              {k.describes}
            </Typography.Paragraph>
            <Button type="primary" loading={busy === k.kind} disabled={!act.allowed || (busy !== null && busy !== k.kind)} onClick={() => void make(k.kind)}>
              {HAND_OUT_ACT[k.kind]}
            </Button>
          </div>
        ))}
        {busy ? (
          <Typography.Text role="status" data-testid="hand-out-making">
            {MAKING} {view.takes}
          </Typography.Text>
        ) : (
          <Typography.Text type="secondary">{view.takes}</Typography.Text>
        )}
        {made && (
          <Alert
            type="success"
            showIcon
            role="status"
            data-testid="hand-out-made"
            title={made.say}
            description={<Download handout={made.handout} />}
          />
        )}
        {error && <Refusal error={error} studyId={id} title="The report was not handed out" />}
      </Space>
    </Card>
  )
}

function Record({ view }: { view: HandoffView }) {
  return (
    <Card size="small" title={RECORD_TITLE} data-testid="handouts">
      {view.handouts.length === 0 ? (
        <Typography.Text type="secondary">{RECORD_NONE}</Typography.Text>
      ) : (
        <ItemList
          aria-label={RECORD_TITLE}
          items={view.handouts}
          rowKey={(h) => String(h.n)}
          rowProps={(h) => ({ 'data-testid': `handout-${h.n}` })}
          render={(h) => (
            <Space orientation="vertical" size={2}>
              <Space wrap>
                <Typography.Text strong>
                  Hand-out {h.n}: {h.title}
                </Typography.Text>
                {h.draft && <Tag color="gold">{DRAFT_TAG}</Tag>}
                <Typography.Text type="secondary">{whenWords(h.at)}</Typography.Text>
                {sizeWords(h.bytes) && <Typography.Text type="secondary">{sizeWords(h.bytes)}</Typography.Text>}
              </Space>
              <Typography.Text type={h.current ? undefined : 'warning'}>{h.say}</Typography.Text>
              <Download handout={h} />
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                Mark of the report it was made from: <Typography.Text code>{h.report_mark}</Typography.Text>
              </Typography.Text>
            </Space>
          )}
        />
      )}
    </Card>
  )
}

const PART_STYLE: Record<LinePart['op'], React.CSSProperties> = {
  same: {},
  removed: { background: '#ffeceb', textDecoration: 'line-through' },
  added: { background: '#e6f7e6' },
}

function ChangedLines({ part }: { part: ChangedPart }) {
  return (
    <Space orientation="vertical" size={4} style={{ width: '100%' }}>
      {part.lines.map((line, i) => (
        <div key={i} data-testid="changed-line" style={{ display: 'flex', gap: 8, alignItems: 'baseline' }}>
          <Tag color={line.op === 'added' ? 'green' : line.op === 'removed' ? 'red' : 'blue'}>{OP_WORDS[line.op]}</Tag>
          <Typography.Text style={{ fontFamily: 'monospace', fontSize: 12, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
            {line.parts.map((p, j) =>
              p.op === 'removed' ? (
                <del key={j} style={PART_STYLE.removed}>
                  {p.text}
                </del>
              ) : p.op === 'added' ? (
                <ins key={j} style={{ ...PART_STYLE.added, textDecoration: 'none' }}>
                  {p.text}
                </ins>
              ) : (
                <span key={j}>{p.text}</span>
              ),
            )}
          </Typography.Text>
        </div>
      ))}
      {part.more_lines > 0 && (
        <Typography.Text type="secondary">
          {part.more_lines} more differing {part.more_lines === 1 ? 'line is' : 'lines are'} not shown.
        </Typography.Text>
      )}
    </Space>
  )
}

function ComparisonView({ result }: { result: Comparison }) {
  const clean = result.changes.length === 0 && result.structure.length === 0
  return (
    <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="comparison">
      <Alert
        type={clean ? 'success' : 'info'}
        showIcon
        role="status"
        data-testid="comparison-summary"
        title={result.say}
        description={
          <Space orientation="vertical" size={0}>
            <Typography.Text>
              {result.name}, compared with hand-out {result.against.n} ({whenWords(result.against.at)}).
            </Typography.Text>
            <Typography.Text>{result.kept_say}</Typography.Text>
          </Space>
        }
      />
      {result.structure.length > 0 && (
        <Alert
          type="warning"
          showIcon
          data-testid="comparison-structure"
          title={STRUCTURE_TITLE}
          description={
            <ul style={{ margin: 0, paddingInlineStart: 20 }}>
              {result.structure.map((s, i) => (
                <li key={`${s.kind}-${s.id ?? i}`}>{s.say}</li>
              ))}
            </ul>
          }
        />
      )}
      {result.changes.length > 0 && (
        <div>
          <Typography.Text strong>{CHANGES_TITLE}</Typography.Text>
          <Typography.Paragraph type="secondary" style={{ margin: 0 }}>
            {result.source_say}
          </Typography.Paragraph>
          <ItemList
            aria-label={CHANGES_TITLE}
            items={result.changes}
            rowKey={(c) => c.id}
            rowProps={(c) => ({ 'data-testid': `change-${c.id}` })}
            render={(c) => (
              <Space orientation="vertical" size={4} style={{ width: '100%' }}>
                <Space wrap>
                  <Typography.Text strong>{c.title}</Typography.Text>
                  {c.within.length > 0 && <Typography.Text type="secondary">in {c.within.join(' / ')}</Typography.Text>}
                  <Typography.Text type="secondary">{c.say}</Typography.Text>
                </Space>
                <ChangedLines part={c} />
              </Space>
            )}
          />
        </div>
      )}
    </Space>
  )
}

function BringBack({ id, view }: { id: string; view: HandoffView }) {
  const latex = view.returned.latex
  const [chosen, setChosen] = useState<UploadFile[]>([])
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<Comparison | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  // antd hands back its own RcFile, which is a File with an id added.
  const file = chosen[0]?.originFileObj as File | undefined

  async function compare() {
    if (!file) return
    setBusy(true)
    setError(null)
    setResult(null)
    try {
      setResult(await compareReturned(id, file, latex.against))
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card size="small" title={RETURN_TITLE} data-testid="bring-back">
      <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
        <Alert type="warning" showIcon title={RETURN_WORD_TITLE} description={view.returned.word.say} data-testid="return-word" />
        <div data-testid="return-latex">
          <Typography.Text strong>{RETURN_LATEX_TITLE}</Typography.Text>
          <Typography.Paragraph type={latex.allowed ? undefined : 'secondary'} style={{ margin: '0 0 8px' }} data-testid="return-latex-say">
            {latex.say}
          </Typography.Paragraph>
          {latex.allowed && (
            <Space orientation="vertical" size="small" style={{ width: '100%' }}>
              <Upload
                accept={latex.accepts.join(',')}
                maxCount={1}
                fileList={chosen}
                beforeUpload={() => false}
                onChange={({ fileList }) => {
                  setChosen(fileList.slice(-1))
                  setResult(null)
                  setError(null)
                }}
              >
                <Button icon={<UploadOutlined aria-hidden />}>{CHOOSE}</Button>
              </Upload>
              <Space wrap>
                <Button type="primary" loading={busy} disabled={!file} onClick={() => void compare()} data-testid="compare">
                  {COMPARE}
                </Button>
                {!file && <Typography.Text type="secondary">{NOTHING_CHOSEN}</Typography.Text>}
                {busy && <Typography.Text role="status">{COMPARING}</Typography.Text>}
              </Space>
              {error && <Refusal error={error} studyId={id} title="The returned file was not compared" />}
              {result && <ComparisonView result={result} />}
            </Space>
          )}
        </div>
      </Space>
    </Card>
  )
}

function Overleaf({ view }: { view: HandoffView }) {
  const overleaf = view.overleaf
  if (!overleaf) return null
  return (
    <Card size="small" title={OVERLEAF_TITLE} data-testid="overleaf">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Alert type={overleaf.available ? 'success' : 'warning'} showIcon title={overleaf.say} data-testid="overleaf-say" />
        <div>
          <Typography.Text strong>{OVERLEAF_BY_FILE}</Typography.Text>
          <ol style={{ margin: '4px 0 0', paddingInlineStart: 20 }} data-testid="overleaf-by-file">
            {overleaf.by_file.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </div>
        <div>
          <Typography.Text strong>{OVERLEAF_NEEDS}</Typography.Text>
          <ItemList
            dense
            aria-label={OVERLEAF_NEEDS}
            items={overleaf.needs}
            rowKey={(n) => n.id}
            rowProps={(n) => ({ 'data-testid': `need-${n.id}` })}
            render={(n) => (
              <Space align="start">
                <Tag color={n.met ? 'green' : 'red'}>{n.met ? IN_PLACE : NOT_IN_PLACE}</Tag>
                <Typography.Text>{n.say}</Typography.Text>
              </Space>
            )}
          />
        </div>
        {overleaf.earlier_edits && <Alert type="info" showIcon title={overleaf.earlier_edits.say} data-testid="overleaf-earlier" />}
      </Space>
    </Card>
  )
}

export function HandoffPage() {
  const { id = '' } = useParams()
  const read = useHandoff(id)
  if (read.isPending) return <Skeleton active paragraph={{ rows: 8 }} />
  if (read.error) return <Refusal error={read.error} studyId={id} title="The hand-outs of the report could not be read" />
  const view = read.data

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
      <div>
        <Typography.Title level={3}>{TITLE}</Typography.Title>
        <Typography.Paragraph type="secondary">{LEDE}</Typography.Paragraph>
      </div>

      {!view.hands_out ? (
        <HandsNothingOut view={view} />
      ) : (
        <>
          {view.say && <Alert type="info" showIcon title={view.say} data-testid="handoff-summary" />}
          {view.draft && (
            <Alert
              type={view.draft.is_draft ? 'warning' : 'success'}
              showIcon
              data-testid="handoff-draft"
              title={view.draft.say}
              description={
                view.publish ? (
                  <Space orientation="vertical" size={4} style={{ width: '100%' }}>
                    <Typography.Text strong>{READINESS_TITLE}</Typography.Text>
                    <PublishReadiness readiness={view.publish} studyId={id} />
                  </Space>
                ) : undefined
              }
            />
          )}
          {/* A fresh act for each study: what was made for one is not shown on another. */}
          <HandOut key={`out:${id}`} id={id} view={view} />
          <Record view={view} />
          <BringBack key={`back:${id}`} id={id} view={view} />
          <Overleaf view={view} />
        </>
      )}

      <NotBuilt view={view} />
    </Space>
  )
}
