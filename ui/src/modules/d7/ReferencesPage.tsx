import { useMutation } from '@tanstack/react-query'
import { Alert, Button, Card, Collapse, Input, Progress, Segmented, Skeleton, Space, Tag, Typography } from 'antd'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import type { ApiError } from '../../api/errors'
import {
  askReading,
  giveVerdict,
  takeBackVerdict,
  type Given,
  type Question,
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
  CHEMICAL_FLAG,
  CHEMICAL_RECORD,
  CHEMICAL_TITLE,
  CHEMICAL_WHY,
  NONE_TO_SHOW,
  NO_LINK,
  OPEN_SOURCE,
  OUT_OF_DATE,
  READING_ABOUT,
  READING_ASK,
  READING_ASK_AGAIN,
  READING_LABEL,
  READING_WHAT,
  REFERENCE_TITLE,
  REJECT,
  REJECT_CHEMICAL,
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
  VALIDATE_CHEMICAL,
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
 * A rejection says why. A source that does not name the test article carries a
 * third question, whether it is rightly cited for this chemical, and either
 * answer to it says why. A model can be asked to read a source's citing
 * sentences against its text; what it says is shown as its reading, and is
 * no verdict. The work, where each verdict stands, the counts and
 * whether a verdict can be given are the backend's
 * (GET /api/v2/studies/{id}/references/validation and the acts beside it).
 */

interface Target {
  slug: string
  /** the sentence's id; absent: the reference itself */
  sentence?: string
  /** 'chemical': the reference's use for this chemical */
  question?: Question
}

function VerdictControl({
  studyId,
  target,
  given,
  validateLabel,
  rejectLabel = REJECT,
  reasonAlways = false,
  allowed,
  testid,
}: {
  studyId: string
  target: Target
  given: Given
  validateLabel: string
  rejectLabel?: string
  /** true: validating says why too (the question of a source that does not name the test article) */
  reasonAlways?: boolean
  allowed: boolean
  testid: string
}) {
  const invalidate = useInvalidateStudy()
  // the verdict a reason is being typed for
  const [reasoning, setReasoning] = useState<Verdict | null>(null)
  const rejecting = reasoning !== null
  const [why, setWhy] = useState('')
  const give = useMutation<unknown, ApiError, { verdict: Verdict; note?: string }>({
    mutationFn: ({ verdict, note }) => giveVerdict(studyId, { ...target, verdict, note }),
    onSuccess: () => {
      setReasoning(null)
      setWhy('')
    },
    onSettled: () => invalidate(studyId),
  })
  const takeBack = useMutation<unknown, ApiError>({
    mutationFn: () => takeBackVerdict(studyId, target.slug, target.sentence, target.question),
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
            <Button size="small" type="primary" loading={give.isPending} onClick={() => (reasonAlways ? setReasoning('validated') : give.mutate({ verdict: 'validated' }))} data-testid={`${testid}-validate`}>
              {validateLabel}
            </Button>
            <Button size="small" danger onClick={() => setReasoning('rejected')} data-testid={`${testid}-reject`}>
              {rejectLabel}
            </Button>
          </>
        )}
        {allowed && decided && (
          <Button size="small" type="link" style={{ padding: 0 }} loading={takeBack.isPending} onClick={() => takeBack.mutate()} data-testid={`${testid}-take-back`}>
            {TAKE_BACK}
          </Button>
        )}
      </Space>
      {(given.state === 'rejected' || (reasonAlways && given.state === 'validated')) && given.note && (
        <Typography.Text type={given.state === 'rejected' ? 'danger' : 'secondary'} data-testid={`${testid}-note`}>
          {given.note}
        </Typography.Text>
      )}
      {rejecting && (
        <Space orientation="vertical" size={4} style={{ width: '100%', maxWidth: 640 }}>
          <Input.TextArea
            aria-label={reasonAlways ? CHEMICAL_WHY : REJECT_WHY}
            placeholder={reasonAlways ? CHEMICAL_WHY : REJECT_WHY}
            autoSize={{ minRows: 2 }}
            value={why}
            onChange={(e) => setWhy(e.target.value)}
            data-testid={`${testid}-why`}
          />
          <Space size="small">
            <Button
              size="small"
              danger={reasoning === 'rejected'}
              type="primary"
              disabled={!why.trim()}
              loading={give.isPending}
              onClick={() => reasoning && give.mutate({ verdict: reasoning, note: why })}
              data-testid={`${testid}-reject-go`}
            >
              {reasonAlways ? CHEMICAL_RECORD : REJECT_RECORD}
            </Button>
            <Button size="small" onClick={() => setReasoning(null)}>
              {CANCEL}
            </Button>
          </Space>
        </Space>
      )}
      {error && <Refusal error={error} />}
    </Space>
  )
}

/** Ask a model to read the citing sentences against the source: offered where the source's text is on record. */
function AskReading({ studyId, r, allowed }: { studyId: string; r: ReferenceToValidate; allowed: boolean }) {
  const invalidate = useInvalidateStudy()
  const ask = useMutation<{ say: string }, ApiError>({
    mutationFn: () => askReading(studyId, r.slug),
    onSettled: () => invalidate(studyId),
  })
  if (!r.reading) return null
  const read = r.sentences.some((s) => s.reading)
  return (
    <Space orientation="vertical" size={4} style={{ width: '100%', marginBottom: 12 }} data-testid={`reading-${r.slug}`}>
      <Typography.Text type="secondary">{READING_WHAT}</Typography.Text>
      <div>
        <Button size="small" disabled={!allowed || !r.reading.allowed} loading={ask.isPending} onClick={() => ask.mutate()} data-testid={`reading-ask-${r.slug}`}>
          {read ? READING_ASK_AGAIN : READING_ASK}
        </Button>
      </div>
      {!r.reading.allowed && r.reading.say && <Typography.Text type="secondary">{r.reading.say}</Typography.Text>}
      {ask.data && !ask.isPending && <Typography.Text type="success">{ask.data.say}</Typography.Text>}
      {ask.error && <Refusal error={ask.error} />}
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

      {r.names_test_article && (
        <section aria-label={CHEMICAL_TITLE} data-testid={`chemical-${r.slug}`}>
          <Typography.Title level={5} style={{ marginTop: 0 }}>
            {CHEMICAL_TITLE}
          </Typography.Title>
          {r.chemical ? (
            <>
              <Alert type="warning" showIcon title={CHEMICAL_FLAG} description={r.names_test_article.say} style={{ marginBottom: 8 }} />
              <Typography.Paragraph type="secondary" style={{ marginBottom: 8 }}>
                {view.chemical_say}
              </Typography.Paragraph>
              <VerdictControl
                studyId={studyId}
                target={{ slug: r.slug, question: 'chemical' }}
                given={r.chemical}
                validateLabel={VALIDATE_CHEMICAL}
                rejectLabel={REJECT_CHEMICAL}
                reasonAlways
                allowed={allowed}
                testid={`verdict-${r.slug}-chemical`}
              />
            </>
          ) : (
            <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
              {r.names_test_article.say}
            </Typography.Paragraph>
          )}
        </section>
      )}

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
        <AskReading studyId={studyId} r={r} allowed={allowed} />
        <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
          {r.sentences.map((s, i) => (
            <div key={s.id} data-testid={`sentence-${s.id}`}>
              <Typography.Paragraph style={{ marginBottom: 4 }}>
                <Typography.Text type="secondary">{i + 1}. </Typography.Text>
                {s.text}
              </Typography.Paragraph>
              {s.reading && (
                <div style={{ marginBottom: 6, paddingInlineStart: 12, borderInlineStart: '3px solid #d3adf7' }} data-testid={`reading-${s.id}`}>
                  <Typography.Text type="secondary">{READING_LABEL}: </Typography.Text>
                  <Tag color={READING_ABOUT[s.reading.about]?.color} style={{ margin: 0 }}>
                    {READING_ABOUT[s.reading.about]?.label ?? s.reading.about}
                  </Tag>
                  {s.reading.why && <div>{s.reading.why}</div>}
                </div>
              )}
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
