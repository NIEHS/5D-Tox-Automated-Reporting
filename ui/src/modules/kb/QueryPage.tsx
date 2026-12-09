import { ArrowLeftOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Collapse, Input, Modal, Skeleton, Space, Typography } from 'antd'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link, useBlocker, useParams } from 'react-router'
import { checkQueryText, proposeEdit, saveQueryText, startCrawl, type QueryView, type TextCheck } from '../../api/crawl'
import { ApiError } from '../../api/errors'
import { Refusal } from '../../kit/Refusal'
import { KnowledgeBaseCard, Plan } from './common'
import { here } from './helpers'
import { crawlKey, crawlQueryKey, useCrawlQuery } from './queries'
import {
  ARCHIVED_TAKEN,
  BACK,
  CHECK,
  CHECK_BAD,
  CHECK_OK,
  DISCARD,
  EDITOR_TITLE,
  EDITOR_WHY,
  FORMAT_TITLE,
  KBS_TITLE,
  KEEP_MINE,
  LEAVE,
  LEAVE_TITLE,
  LEAVE_WHY,
  MOVED_TITLE,
  MOVED_WHY,
  NO_KBS_OF_QUERY,
  PLAN_TITLE,
  SAVE,
  STAY,
  TAKEN,
  TAKE_SAVED,
  UNSAVED,
} from './words'
import { Archived } from './ArchivedTexts'
import { Agent } from './QueryAgent'
import { RunCrawl } from './RunCrawl'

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
