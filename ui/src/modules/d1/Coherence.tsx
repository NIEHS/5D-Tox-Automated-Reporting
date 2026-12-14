import { useMutation, useQuery } from '@tanstack/react-query'
import { Alert, Button, Card, Input, Space, Typography } from 'antd'
import { useState } from 'react'
import { Link } from 'react-router'
import { answerFinding, checkCoherence, getCoherence, takeBackAnswer, type CoherenceFinding, type CoherenceView } from '../../api/coherence'
import type { ApiError } from '../../api/errors'
import { formatWhen } from '../../kit/format'
import { studyRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { studyKey, useInvalidateStudy } from '../../kit/useStudyState'
import {
  COHERENCE_ANSWER,
  COHERENCE_ANSWER_RECORD,
  COHERENCE_ANSWER_WHY,
  COHERENCE_CHECK,
  COHERENCE_CHECK_AGAIN,
  COHERENCE_OR_CHANGE,
  COHERENCE_TAKE_BACK,
  COHERENCE_TAKES,
  COHERENCE_TITLE,
  COHERENCE_TO_REPORT,
} from './words'

/**
 * "Do the sections agree with each other?": a person has a model read the
 * report as printed; it lists the pairs of statements that cannot both be
 * true. Each finding is settled by a person: the text is changed and the
 * check run again, or the answer says why the two stand as written. Where
 * the check stands, what it found and whether it can be run are the
 * backend's (GET /api/v2/studies/{id}/coherence and the acts beside it).
 */

function Finding({ studyId, f, allowed }: { studyId: string; f: CoherenceFinding; allowed: boolean }) {
  const invalidate = useInvalidateStudy()
  const [answering, setAnswering] = useState(false)
  const [why, setWhy] = useState('')
  const give = useMutation<unknown, ApiError>({
    mutationFn: () => answerFinding(studyId, f.id, why),
    onSuccess: () => {
      setAnswering(false)
      setWhy('')
    },
    onSettled: () => invalidate(studyId),
  })
  const takeBack = useMutation<unknown, ApiError>({
    mutationFn: () => takeBackAnswer(studyId, f.id),
    onSettled: () => invalidate(studyId),
  })
  const error = give.error ?? takeBack.error
  return (
    <div style={{ borderInlineStart: `3px solid ${f.answer ? '#b7eb8f' : '#ffa39e'}`, paddingInlineStart: 12 }} data-testid={`finding-${f.id}`}>
      {[f.a, f.b].map((s) => (
        <Typography.Paragraph key={`${s.section}:${s.quote}`} style={{ marginBottom: 4 }}>
          <Typography.Text type="secondary">{s.section}: </Typography.Text>“{s.quote}”
        </Typography.Paragraph>
      ))}
      <Typography.Paragraph type="secondary" style={{ marginBottom: 6 }}>
        {f.why}
      </Typography.Paragraph>
      {f.answer ? (
        <Space orientation="vertical" size={2}>
          <Typography.Text data-testid={`finding-${f.id}-answer`}>
            <Typography.Text strong>They stand as written: </Typography.Text>
            {f.answer.note}
          </Typography.Text>
          <Space size="small">
            <Typography.Text type="secondary">
              {f.answer.by && f.answer.by !== 'person' ? `${f.answer.by}, ` : ''}
              {formatWhen(f.answer.at)}
            </Typography.Text>
            {allowed && (
              <Button size="small" type="link" style={{ padding: 0 }} loading={takeBack.isPending} onClick={() => takeBack.mutate()}>
                {COHERENCE_TAKE_BACK}
              </Button>
            )}
          </Space>
        </Space>
      ) : answering ? (
        <Space orientation="vertical" size={4} style={{ width: '100%' }}>
          <Input.TextArea aria-label={COHERENCE_ANSWER_WHY} placeholder={COHERENCE_ANSWER_WHY} autoSize={{ minRows: 2 }} value={why} onChange={(e) => setWhy(e.target.value)} />
          <Space size="small">
            <Button size="small" type="primary" disabled={!why.trim()} loading={give.isPending} onClick={() => give.mutate()}>
              {COHERENCE_ANSWER_RECORD}
            </Button>
            <Button size="small" onClick={() => setAnswering(false)}>
              Cancel
            </Button>
          </Space>
        </Space>
      ) : (
        <Space wrap size="small">
          <Typography.Text type="secondary">{COHERENCE_OR_CHANGE}</Typography.Text>
          {allowed && (
            <Button size="small" onClick={() => setAnswering(true)}>
              {COHERENCE_ANSWER}
            </Button>
          )}
        </Space>
      )}
      {error && <Refusal error={error} />}
    </div>
  )
}

const ALERT: Record<CoherenceView['state'], 'info' | 'success' | 'warning' | 'error'> = {
  not_checked: 'info',
  out_of_date: 'warning',
  agrees: 'success',
  disagrees: 'error',
  of_report: 'info',
  not_asked: 'info',
}

export function Coherence({ studyId }: { studyId: string }) {
  const invalidate = useInvalidateStudy()
  const read = useQuery<CoherenceView, ApiError>({
    queryKey: [...studyKey(studyId), 'coherence'],
    queryFn: ({ signal }) => getCoherence(studyId, signal),
  })
  const check = useMutation<{ say: string }, ApiError>({
    mutationFn: () => checkCoherence(studyId),
    onSettled: () => invalidate(studyId),
  })
  const view = read.data
  if (!view) return read.error ? <Refusal error={read.error} title="The check of the sections could not be read" /> : null
  const open = view.findings.filter((f) => !f.answer).length
  const checkable = view.state !== 'of_report' && view.state !== 'not_asked'
  return (
    <Card size="small" title={COHERENCE_TITLE} data-testid="coherence">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text type="secondary">{view.what_say}</Typography.Text>
        <Alert
          type={view.state === 'disagrees' && open === 0 ? 'success' : ALERT[view.state]}
          showIcon
          title={view.say}
          action={view.state === 'of_report' && view.report ? <Link to={`${studyRoute(view.report.id)}/review`}>{COHERENCE_TO_REPORT}</Link> : undefined}
          data-testid="coherence-say"
        />
        {checkable && (
          <Space wrap size="small">
            <Button onClick={() => check.mutate()} loading={check.isPending} disabled={!view.act.allowed} data-testid="coherence-check">
              {view.state === 'not_checked' ? COHERENCE_CHECK : COHERENCE_CHECK_AGAIN}
            </Button>
            <Typography.Text type="secondary">
              {check.isPending ? COHERENCE_TAKES : view.checked_at ? `Last checked ${formatWhen(view.checked_at)}${view.sections_read ? `, ${view.sections_read} sections read` : ''}.` : ''}
            </Typography.Text>
          </Space>
        )}
        {!view.act.allowed && view.act.say && checkable && <Typography.Text type="secondary">{view.act.say}</Typography.Text>}
        {check.error && <Refusal error={check.error} />}
        {view.findings.map((f) => (
          <Finding key={f.id} studyId={studyId} f={f} allowed={view.act.allowed} />
        ))}
      </Space>
    </Card>
  )
}
