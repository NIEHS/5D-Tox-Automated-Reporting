import { ArrowLeftOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Collapse, Input, Modal, Skeleton, Space, Tag, Typography } from 'antd'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link, useBlocker, useParams } from 'react-router'
import {
  NAME,
  checkQueryText,
  getArchivedText,
  proposeEdit,
  saveQueryText,
  startCrawl,
  type ArchivedText,
  type Proposal,
  type QueryView,
  type TextCheck,
  type Turn,
} from '../../api/crawl'
import { ApiError } from '../../api/errors'
import { Refusal } from '../../kit/Refusal'
import { DiffView, KnowledgeBaseCard, Plan } from './common'
import { here, when } from './helpers'
import { crawlKey, crawlQueryKey, useCrawlQuery } from './queries'
import {
  AGENT_PLACEHOLDER,
  AGENT_TITLE,
  AGENT_WHY,
  ARCHIVED_DIFF,
  ARCHIVED_TAKEN,
  ARCHIVED_TITLE,
  ASK,
  BACK,
  CHECK,
  CHECK_BAD,
  CHECK_OK,
  DISCARD,
  EARLIER_TURNS,
  EDITED_SINCE,
  EDITOR_TITLE,
  EDITOR_WHY,
  FORMAT_TITLE,
  KBS_TITLE,
  KEEP_MINE,
  LEAVE,
  LEAVE_PROPOSAL,
  LEAVE_TITLE,
  LEAVE_WHY,
  MOVED_TITLE,
  MOVED_WHY,
  NAME_TAKEN,
  NO_ARCHIVED,
  NO_KBS_OF_QUERY,
  PLAN_TITLE,
  PROPOSAL_DIFF,
  RUN,
  RUN_CONFIRM_TITLE,
  RUN_DIRTY,
  RUN_LONG,
  RUN_NAME,
  RUN_NAME_NEEDED,
  RUN_TITLE,
  SAVE,
  SHOW,
  STAY,
  TAKE,
  TAKEN,
  TAKE_ARCHIVED,
  TAKE_SAVED,
  UNCHANGED,
  UNSAVED,
  nameProblem,
} from './words'

/**
 * One crawl query: its text, edited by hand or with the query agent, checked
 * and saved; a crawl of the saved text started into a named knowledge base;
 * the knowledge bases made from it; its earlier texts.
 *
 * What keeps a person from a mistake here:
 * - the editor's text is never lost to a re-read: when the saved text changes
 *   under it, the page says so and the person chooses;
 * - leaving with unsaved changes is asked about;
 * - a crawl runs the saved text only, so it is not offered while the editor
 *   holds changes, and the backend refuses a crawl of a text the page did not
 *   show;
 * - a knowledge base's name is checked against the names in use before the
 *   crawl is offered, and the crawl is confirmed with what it sends and where;
 * - the agent's proposal is shown as a difference and taken into the editor
 *   by a person; nothing the agent writes is saved by itself.
 */
export function QueryPage() {
  const { name = '' } = useParams()
  const read = useCrawlQuery(name)
  if (read.isPending) return <Skeleton active paragraph={{ rows: 10 }} />
  if (read.error) {
    return (
      <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
        <BackLink />
        <Refusal error={here(read.error)} title="The crawl query could not be read" />
      </Space>
    )
  }
  return <QueryOf key={name} view={read.data} />
}

function BackLink() {
  return (
    <Link to="/crawl-queries">
      <ArrowLeftOutlined /> {BACK}
    </Link>
  )
}

/** The text the editor started from: the saved text as the page last took it. */
interface Base {
  hash: string
  text: string
}

function QueryOf({ view }: { view: QueryView }) {
  const name = view.name
  const queryClient = useQueryClient()
  const [base, setBase] = useState<Base>({ hash: view.hash, text: view.text })
  const [text, setText] = useState(view.text)
  /** the check of the editor's text as it stands; null once it is edited */
  const [check, setCheck] = useState<TextCheck | null>(null)
  const [busy, setBusy] = useState<'check' | 'save' | 'ask' | 'run' | null>(null)
  const [error, setError] = useState<{ at: 'editor' | 'agent' | 'run'; error: ApiError } | null>(null)
  const [said, setSaid] = useState<{ at: 'editor' | 'run'; say: string } | null>(null)

  const dirty = text !== base.text
  const moved = view.hash !== base.hash
  // The saved text was read again and differs: with nothing typed, take it.
  if (moved && !dirty) {
    setBase({ hash: view.hash, text: view.text })
    setText(view.text)
    setCheck(null)
  }

  const blocker = useBlocker(dirty)
  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  function edit(next: string) {
    setText(next)
    setCheck(null)
    setSaid(null)
    if (error?.at === 'editor') setError(null)
  }

  function take(v: QueryView) {
    queryClient.setQueryData(crawlQueryKey(name), v)
    setBase({ hash: v.hash, text: v.text })
    setText(v.text)
  }

  async function act<T>(what: 'check' | 'save' | 'ask' | 'run', at: 'editor' | 'agent' | 'run', fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(what)
    setError(null)
    try {
      return await fn()
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setError({ at, error: err })
      return undefined
    } finally {
      setBusy(null)
    }
  }

  async function doCheck() {
    const out = await act('check', 'editor', () => checkQueryText(name, text))
    if (out) setCheck({ valid: out.valid, problem: out.problem, plan: out.plan })
  }

  async function doSave() {
    setSaid(null)
    const out = await act('save', 'editor', () => saveQueryText(name, text, { readHash: base.hash }))
    if (!out) {
      // A refusal can follow a change made elsewhere: read the saved text again.
      await queryClient.invalidateQueries({ queryKey: crawlQueryKey(name) })
      return
    }
    take(out.view)
    setCheck(null)
    setSaid({ at: 'editor', say: out.say })
    await queryClient.invalidateQueries({ queryKey: crawlKey })
  }

  // What the page says of the text in the editor: its own check, else the saved text's.
  const shown = check ?? (dirty ? null : view.check)

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
      <div>
        <BackLink />
        <Typography.Title level={3} style={{ marginTop: 8 }}>
          Crawl query: {name}
        </Typography.Title>
      </div>
      <Alert type="info" showIcon title={view.sent_say} data-testid="sent" />

      <Card title={EDITOR_TITLE} data-testid="editor">
        <Space orientation="vertical" size="small" style={{ width: '100%' }}>
          <Typography.Text type="secondary">{EDITOR_WHY}</Typography.Text>

          {moved && dirty && (
            <Alert
              type="warning"
              showIcon
              data-testid="moved"
              title={MOVED_TITLE}
              description={MOVED_WHY}
              action={
                <Space orientation="vertical">
                  <Button size="small" onClick={() => take(view)}>
                    {TAKE_SAVED}
                  </Button>
                  <Button size="small" onClick={() => setBase({ hash: view.hash, text: view.text })}>
                    {KEEP_MINE}
                  </Button>
                </Space>
              }
            />
          )}

          <Input.TextArea
            aria-label={EDITOR_TITLE}
            value={text}
            disabled={busy === 'save'}
            autoSize={{ minRows: 16, maxRows: 40 }}
            spellCheck={false}
            style={{ fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace', fontSize: 13 }}
            onChange={(e) => edit(e.target.value)}
          />

          <Space wrap>
            <Button loading={busy === 'check'} disabled={busy !== null} onClick={() => void doCheck()}>
              {CHECK}
            </Button>
            <Button type="primary" loading={busy === 'save'} disabled={!dirty || busy !== null} onClick={() => void doSave()}>
              {SAVE}
            </Button>
            <Button
              disabled={!dirty || busy !== null}
              onClick={() => {
                setText(base.text)
                setCheck(null)
                setError(null)
                setSaid(null)
              }}
            >
              {DISCARD}
            </Button>
            {dirty && (
              <Typography.Text type="warning" data-testid="unsaved">
                {UNSAVED}
              </Typography.Text>
            )}
            {!dirty && said?.at === 'editor' && (
              <Typography.Text type="success" role="status" data-testid="saved">
                {said.say}
              </Typography.Text>
            )}
            {dirty && said?.at === 'editor' && (
              <Typography.Text type="secondary" role="status" data-testid="taken">
                {said.say}
              </Typography.Text>
            )}
          </Space>

          {error?.at === 'editor' && <Refusal error={here(error.error)} title="Nothing was saved" />}

          {shown && !shown.valid && <Alert type="error" showIcon title={CHECK_BAD} description={shown.problem} data-testid="check-bad" />}
          {shown?.valid && check && <Alert type="success" showIcon title={CHECK_OK} data-testid="check-ok" />}
          {shown && shown.plan.length > 0 && (
            <div>
              <Typography.Text strong>{PLAN_TITLE}</Typography.Text>
              <Plan plan={shown.plan} />
            </div>
          )}
        </Space>
      </Card>

      <Agent
        name={name}
        text={text}
        busy={busy === 'ask'}
        disabled={busy !== null}
        error={error?.at === 'agent' ? error.error : null}
        ask={(request, earlier) => act('ask', 'agent', () => proposeEdit(name, text, request, earlier))}
        onTake={(p) => {
          setText(p.text)
          setCheck(p.check)
          setSaid({ at: 'editor', say: TAKEN })
        }}
      />

      <RunCrawl
        view={view}
        dirty={dirty}
        busy={busy === 'run'}
        error={error?.at === 'run' ? error.error : null}
        said={said?.at === 'run' ? said.say : null}
        start={async (kb) => {
          setSaid(null)
          const out = await act('run', 'run', () => startCrawl(name, kb, { readHash: base.hash }))
          if (!out) return false
          queryClient.setQueryData(crawlQueryKey(name), out.view)
          setSaid({ at: 'run', say: out.say })
          await queryClient.invalidateQueries({ queryKey: crawlKey })
          return true
        }}
      />

      <Card title={`${KBS_TITLE} made from this query`} data-testid="knowledge-bases">
        <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
          {view.knowledge_bases.length === 0 && <Typography.Text type="secondary">{NO_KBS_OF_QUERY}</Typography.Text>}
          {view.knowledge_bases.map((kb) => (
            <KnowledgeBaseCard key={kb.name} kb={kb} showQuery={false} />
          ))}
        </Space>
      </Card>

      <Archived
        view={view}
        onTake={(old) => {
          setText(old)
          setCheck(null)
          setSaid({ at: 'editor', say: ARCHIVED_TAKEN })
        }}
      />

      <Collapse
        items={[
          {
            key: 'format',
            label: FORMAT_TITLE,
            children: <pre style={{ margin: 0, fontSize: 12, whiteSpace: 'pre-wrap' }}>{view.format}</pre>,
          },
        ]}
      />

      <Modal
        open={blocker.state === 'blocked'}
        title={LEAVE_TITLE}
        okText={LEAVE}
        okButtonProps={{ danger: true }}
        cancelText={STAY}
        onOk={() => blocker.proceed?.()}
        onCancel={() => blocker.reset?.()}
      >
        <Typography.Paragraph>{LEAVE_WHY}</Typography.Paragraph>
      </Modal>
    </Space>
  )
}

/** The query agent: a request, its proposal shown as a difference, taken into the editor or left. */
function Agent({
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

/** A crawl of the saved text into a knowledge base a person names, confirmed with what it does. */
function RunCrawl({
  view,
  dirty,
  busy,
  error,
  said,
  start,
}: {
  view: QueryView
  dirty: boolean
  busy: boolean
  error: ApiError | null
  said: string | null
  start: (kb: string) => Promise<boolean>
}) {
  const [kb, setKb] = useState('')
  const [confirm, setConfirm] = useState(false)
  const typed = kb.trim()
  const problem = typed === '' ? null : !NAME.test(typed) ? nameProblem(typed, view.name_rule) : view.names_taken.includes(typed) ? NAME_TAKEN : null
  const whyNot = !view.acts.run.allowed ? view.acts.run.say : dirty ? RUN_DIRTY : typed === '' ? RUN_NAME_NEEDED : null
  const runs = view.check.plan.filter((s) => s.runs)

  return (
    <Card title={RUN_TITLE} data-testid="run">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        {view.check.plan.length > 0 && <Plan plan={view.check.plan} />}
        <label style={{ display: 'block', maxWidth: 420 }}>
          <Typography.Text strong>{RUN_NAME}</Typography.Text>
          <Input aria-label={RUN_NAME} value={kb} disabled={busy} status={problem ? 'error' : undefined} onChange={(e) => setKb(e.target.value)} />
        </label>
        {problem && (
          <Typography.Text type="danger" data-testid="run-name-problem">
            {problem}
          </Typography.Text>
        )}
        <Space wrap>
          <Button type="primary" loading={busy} disabled={whyNot !== null || problem !== null} onClick={() => setConfirm(true)}>
            {RUN}
          </Button>
          {whyNot && (
            <Typography.Text type="secondary" data-testid="run-why-not">
              {whyNot}
            </Typography.Text>
          )}
        </Space>
        {said && (
          <Typography.Text type="success" role="status" data-testid="run-started">
            {said}
          </Typography.Text>
        )}
        {error && <Refusal error={here(error)} title="No crawl was started" />}
      </Space>

      <Modal
        open={confirm}
        title={RUN_CONFIRM_TITLE}
        okText={RUN}
        confirmLoading={busy}
        onCancel={() => setConfirm(false)}
        onOk={() =>
          void start(typed).then((ok) => {
            setConfirm(false)
            if (ok) setKb('')
          })
        }
      >
        <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="run-confirm">
          <Typography.Paragraph style={{ margin: 0 }}>
            The saved text of <Typography.Text strong>{view.name}</Typography.Text> is run into a new knowledge base named{' '}
            <Typography.Text strong>{typed}</Typography.Text>, in {runs.length} {runs.length === 1 ? 'stage' : 'stages'}:
          </Typography.Paragraph>
          <Space wrap size={4}>
            {runs.map((s) => (
              <Tag key={s.stage}>{s.label}</Tag>
            ))}
          </Space>
          <Typography.Paragraph style={{ margin: 0 }}>{view.sent_say}</Typography.Paragraph>
          <Typography.Paragraph style={{ margin: 0 }}>{RUN_LONG}</Typography.Paragraph>
        </Space>
      </Modal>
    </Card>
  )
}

/** The texts a save replaced: each can be read, compared with the saved text, and put back in the editor. */
function Archived({ view, onTake }: { view: QueryView; onTake: (text: string) => void }) {
  const [open, setOpen] = useState<{ entry: string; old: ArchivedText | null } | null>(null)
  const [error, setError] = useState<ApiError | null>(null)

  async function show(entry: string) {
    setError(null)
    setOpen({ entry, old: null })
    try {
      const old = await getArchivedText(view.name, entry)
      setOpen((o) => (o?.entry === entry ? { entry, old } : o))
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setOpen(null)
      setError(err)
    }
  }

  const old = open?.old
  return (
    <Card title={ARCHIVED_TITLE} data-testid="archived">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        {view.archived.length === 0 && <Typography.Text type="secondary">{NO_ARCHIVED}</Typography.Text>}
        {view.archived.map((a) => (
          <Space key={a.entry} wrap>
            <Typography.Text>The text saved until {when(a.replaced_at)}</Typography.Text>
            <Button size="small" onClick={() => void show(a.entry)}>
              {SHOW}
            </Button>
          </Space>
        ))}
        {error && <Refusal error={here(error)} title="The earlier text could not be read" />}
      </Space>
      <Modal
        open={open !== null}
        width={760}
        title={ARCHIVED_TITLE}
        okText={TAKE_ARCHIVED}
        okButtonProps={{ disabled: !old }}
        cancelText="Close"
        onCancel={() => setOpen(null)}
        onOk={() => {
          if (old) onTake(old.text)
          setOpen(null)
        }}
      >
        {!old && <Skeleton active paragraph={{ rows: 6 }} />}
        {old && (
          <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="archived-text">
            <Typography.Text strong>{ARCHIVED_DIFF}</Typography.Text>
            <DiffView diff={old.diff} label={ARCHIVED_DIFF} />
            <Typography.Text strong>The earlier text</Typography.Text>
            <pre style={{ margin: 0, fontSize: 12, maxHeight: 280, overflow: 'auto', border: '1px solid #f0f0f0', padding: 8 }}>{old.text}</pre>
          </Space>
        )}
      </Modal>
    </Card>
  )
}
