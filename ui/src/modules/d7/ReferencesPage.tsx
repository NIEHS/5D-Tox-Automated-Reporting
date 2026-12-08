import { useMutation } from '@tanstack/react-query'
import { Alert, Button, Card, Collapse, Input, Progress, Segmented, Skeleton, Space, Tag, Typography } from 'antd'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import type { ApiError } from '../../api/errors'
import {
  giveVerdict,
  takeBackVerdict,
  type Given,
  type ReferenceToValidate,
  type ValidationView,
  type Verdict,
} from '../../api/references'
import { knowledgeBaseRoute, moduleRoute, studyRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { useInvalidateStudy } from '../../kit/useStudyState'
import { useValidation } from './queries'
import {
  CANCEL,
  NONE_TO_SHOW,
  NO_LINK,
  OPEN_SOURCE,
  OUT_OF_DATE,
  REFERENCE_TITLE,
  REJECT,
  REJECT_RECORD,
  REJECT_WHY,
  SENTENCES_TITLE,
  SHOW_ALL,
  SHOW_REJECTED,
  SHOW_TODO,
  STATEMENTS_NONE,
  STATEMENTS_NOTE,
  STATEMENTS_TITLE,
  STATE_TAG,
  TAKE_BACK,
  TITLE,
  TO_CHECK,
  TO_REPORT,
  VALIDATE_REFERENCE,
  VALIDATE_SENTENCE,
  fromWords,
  progressOf,
  whenWords,
} from './words'

/**
 * D7 "Validate the references" (ADR-0043).
 *
 * The citation check lists the report's references and the sentences that
 * cite each. Here a person says, of each reference, that it is the work its
 * entry describes, and of each citing sentence, that the source supports it.
 * A rejection says why. The work, where each verdict stands, the counts and
 * whether a verdict can be given are the backend's
 * (GET /api/v2/studies/{id}/references/validation and the acts beside it).
 */

interface Target {
  slug: string
  /** the sentence's id; absent: the reference itself */
  sentence?: string
}

function VerdictControl({
  studyId,
  target,
  given,
  validateLabel,
  allowed,
  testid,
}: {
  studyId: string
  target: Target
  given: Given
  validateLabel: string
  allowed: boolean
  testid: string
}) {
  const invalidate = useInvalidateStudy()
  const [rejecting, setRejecting] = useState(false)
  const [why, setWhy] = useState('')
  const give = useMutation<unknown, ApiError, { verdict: Verdict; note?: string }>({
    mutationFn: ({ verdict, note }) => giveVerdict(studyId, { ...target, verdict, note }),
    onSuccess: () => {
      setRejecting(false)
      setWhy('')
    },
    onSettled: () => invalidate(studyId),
  })
  const takeBack = useMutation<unknown, ApiError>({
    mutationFn: () => takeBackVerdict(studyId, target.slug, target.sentence),
    onSettled: () => invalidate(studyId),
  })
  const tag = STATE_TAG[given.state] ?? STATE_TAG.not_given!
  const decided = given.state === 'validated' || given.state === 'rejected'
  const error = give.error ?? takeBack.error

  return (
    <Space orientation="vertical" size={4} style={{ width: '100%' }} data-testid={testid}>
      <Space wrap size="small">
        <Tag color={tag.color} style={{ margin: 0 }} data-testid={`${testid}-state`}>
          {tag.label}
        </Tag>
        {decided && given.at && (
          <Typography.Text type="secondary" data-testid={`${testid}-by`}>
            {given.by && given.by !== 'person' ? `${given.by}, ` : ''}
            {whenWords(given.at)}
          </Typography.Text>
        )}
        {given.state === 'out_of_date' && <Typography.Text type="warning">{OUT_OF_DATE}</Typography.Text>}
        {allowed && !decided && !rejecting && (
          <>
            <Button size="small" type="primary" loading={give.isPending} onClick={() => give.mutate({ verdict: 'validated' })} data-testid={`${testid}-validate`}>
              {validateLabel}
            </Button>
            <Button size="small" danger onClick={() => setRejecting(true)} data-testid={`${testid}-reject`}>
              {REJECT}
            </Button>
          </>
        )}
        {allowed && decided && (
          <Button size="small" type="link" style={{ padding: 0 }} loading={takeBack.isPending} onClick={() => takeBack.mutate()} data-testid={`${testid}-take-back`}>
            {TAKE_BACK}
          </Button>
        )}
      </Space>
      {given.state === 'rejected' && given.note && (
        <Typography.Text type="danger" data-testid={`${testid}-note`}>
          {given.note}
        </Typography.Text>
      )}
      {rejecting && (
        <Space orientation="vertical" size={4} style={{ width: '100%', maxWidth: 640 }}>
          <Input.TextArea
            aria-label={REJECT_WHY}
            placeholder={REJECT_WHY}
            autoSize={{ minRows: 2 }}
            value={why}
            onChange={(e) => setWhy(e.target.value)}
            data-testid={`${testid}-why`}
          />
          <Space size="small">
            <Button size="small" danger type="primary" disabled={!why.trim()} loading={give.isPending} onClick={() => give.mutate({ verdict: 'rejected', note: why })} data-testid={`${testid}-reject-go`}>
              {REJECT_RECORD}
            </Button>
            <Button size="small" onClick={() => setRejecting(false)}>
              {CANCEL}
            </Button>
          </Space>
        </Space>
      )}
      {error && <Refusal error={error} />}
    </Space>
  )
}

function Reference({ studyId, r, view }: { studyId: string; r: ReferenceToValidate; view: ValidationView }) {
  const allowed = view.act.allowed
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }} data-testid={`reference-${r.slug}`}>
      <section aria-label={REFERENCE_TITLE}>
        <Typography.Title level={5} style={{ marginTop: 0 }}>
          {REFERENCE_TITLE}
        </Typography.Title>
        <Typography.Paragraph type="secondary" style={{ marginBottom: 4 }}>
          {view.identity_say}
        </Typography.Paragraph>
        <Typography.Paragraph style={{ marginBottom: 4 }}>{r.entry ?? r.title}</Typography.Paragraph>
        <Space wrap size="middle" style={{ marginBottom: 8 }}>
          {r.url ? (
            <a href={r.url} target="_blank" rel="noopener noreferrer" data-testid={`open-${r.slug}`}>
              {OPEN_SOURCE}: {r.doi ? `https://doi.org/${r.doi}` : r.url}
            </a>
          ) : (
            <Typography.Text type="warning">{NO_LINK}</Typography.Text>
          )}
          {r.kind === 'paper' && r.knowledge_base && (
            <Link to={knowledgeBaseRoute(r.knowledge_base, { tab: 'papers', paper: r.slug })}>Open this paper in the knowledge base {r.knowledge_base}</Link>
          )}
        </Space>
        <Typography.Paragraph type="secondary" style={{ marginBottom: 8 }} data-testid={`from-${r.slug}`}>
          {fromWords(r)}
        </Typography.Paragraph>
        <VerdictControl studyId={studyId} target={{ slug: r.slug }} given={r.identity} validateLabel={VALIDATE_REFERENCE} allowed={allowed} testid={`verdict-${r.slug}`} />
      </section>

      <section aria-label={SENTENCES_TITLE}>
        <Typography.Title level={5} style={{ marginTop: 0 }}>
          {SENTENCES_TITLE} ({r.sentences.length})
        </Typography.Title>
        <Typography.Paragraph type="secondary" style={{ marginBottom: 4 }}>
          {view.support_say}
        </Typography.Paragraph>
        {r.statements && r.statements.length > 0 ? (
          <Card size="small" type="inner" title={STATEMENTS_TITLE} style={{ marginBottom: 12 }} data-testid={`statements-${r.slug}`}>
            <ul style={{ margin: 0, paddingInlineStart: 18 }}>
              {r.statements.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
            <Typography.Text type="secondary">{STATEMENTS_NOTE}</Typography.Text>
          </Card>
        ) : (
          <Typography.Paragraph type="secondary" style={{ marginBottom: 12 }} data-testid={`statements-${r.slug}`}>
            {STATEMENTS_NONE}
          </Typography.Paragraph>
        )}
        <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
          {r.sentences.map((s, i) => (
            <div key={s.id} data-testid={`sentence-${s.id}`}>
              <Typography.Paragraph style={{ marginBottom: 4 }}>
                <Typography.Text type="secondary">{i + 1}. </Typography.Text>
                {s.text}
              </Typography.Paragraph>
              <VerdictControl
                studyId={studyId}
                target={{ slug: r.slug, sentence: s.id }}
                given={s}
                validateLabel={VALIDATE_SENTENCE}
                allowed={allowed}
                testid={`verdict-${r.slug}-${s.id}`}
              />
            </div>
          ))}
        </Space>
      </section>
    </Space>
  )
}

type Show = 'todo' | 'rejected' | 'all'

function Work({ studyId, view }: { studyId: string; view: ValidationView }) {
  const counts = view.counts
  const [chosen, setChosen] = useState<Show | null>(null)
  // what is still to do comes first, until there is none
  const show: Show = chosen ?? (counts && counts.to_give + counts.rejected > 0 ? 'todo' : 'all')
  if (!counts) return null
  const listed = view.references.filter((r) => (show === 'all' ? true : show === 'rejected' ? r.rejected : !r.settled))
  const percent = counts.verdicts ? Math.round((counts.validated / counts.verdicts) * 100) : 100
  return (
    <>
      <Card size="small" data-testid="progress">
        <Space orientation="vertical" size="small" style={{ width: '100%' }}>
          <Alert
            type={view.state === 'complete' || view.state === 'nothing' ? 'success' : view.state === 'rejected' ? 'error' : 'info'}
            showIcon
            title={view.say}
            data-testid="validation-say"
          />
          {view.check_failed_say && <Alert type="warning" showIcon title={view.check_failed_say} />}
          {counts.verdicts > 0 && <Progress percent={percent} status={counts.rejected ? 'exception' : undefined} aria-label="Verdicts given" />}
          {!view.act.allowed && view.act.say && <Typography.Text type="secondary">{view.act.say}</Typography.Text>}
          <Typography.Text type="secondary">{view.holds_say}</Typography.Text>
        </Space>
      </Card>
      {counts.references > 0 && (
        <Card
          size="small"
          title={`The references (${counts.references})`}
          extra={
            <Segmented<Show>
              size="small"
              value={show}
              onChange={setChosen}
              options={[
                { value: 'todo', label: `${SHOW_TODO} (${view.references.filter((r) => !r.settled).length})` },
                { value: 'rejected', label: `${SHOW_REJECTED} (${view.references.filter((r) => r.rejected).length})` },
                { value: 'all', label: `${SHOW_ALL} (${counts.references})` },
              ]}
              data-testid="show"
            />
          }
          data-testid="references"
        >
          {listed.length === 0 ? (
            <Typography.Text type="secondary">{NONE_TO_SHOW}</Typography.Text>
          ) : (
            <Collapse
              accordion
              size="small"
              destroyOnHidden
              items={listed.map((r) => {
                const progress = progressOf(r)
                return {
                  key: r.slug,
                  label: (
                    <Space wrap size="small" data-testid={`row-${r.slug}`}>
                      <Typography.Text strong>{r.n !== null ? `[${r.n}]` : ''}</Typography.Text>
                      <Typography.Text>{r.title ?? r.entry}</Typography.Text>
                      <Tag color={progress.color} style={{ margin: 0 }}>
                        {progress.label}
                      </Tag>
                    </Space>
                  ),
                  children: <Reference studyId={studyId} r={r} view={view} />,
                }
              })}
            />
          )}
        </Card>
      )}
    </>
  )
}

export function ReferencesPage() {
  const { id } = useParams()
  const read = useValidation(id)
  const view = read.data

  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }} data-testid="reference-validation">
      <Typography.Title level={3} style={{ margin: 0 }}>
        {TITLE}
      </Typography.Title>
      {read.isPending && <Skeleton active />}
      {read.error && <Refusal error={read.error} title="The references could not be read" />}
      {view && id && (
        <>
          <Typography.Paragraph style={{ margin: 0 }} data-testid="what">
            {view.what_say}
          </Typography.Paragraph>
          {view.state === 'waits' && (
            <Alert
              type="info"
              showIcon
              title={view.say}
              action={<Link to={`${moduleRoute('D2', id)}?tab=citations`}>{TO_CHECK}</Link>}
              data-testid="validation-waits"
            />
          )}
          {view.state === 'of_report' && view.report && (
            <Alert
              type="info"
              showIcon
              title={view.say}
              action={<Link to={`${studyRoute(view.report.id)}/references`}>{TO_REPORT}</Link>}
              data-testid="validation-of-report"
            />
          )}
          {view.state === 'not_asked' && <Alert type="info" showIcon title={view.say} data-testid="validation-not-asked" />}
          <Work studyId={id} view={view} />
        </>
      )}
    </Space>
  )
}
