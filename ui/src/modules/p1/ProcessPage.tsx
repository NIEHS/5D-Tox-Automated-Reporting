import { Alert, Button, Card, Skeleton, Space, Typography } from 'antd'
import { useState } from 'react'
import { useParams } from 'react-router'
import { runAnalysis, type ProcessSummary } from '../../api/demoData'
import { Refusal } from '../../kit/Refusal'
import { useStudyState } from '../../kit/useStudyState'
import { Wait } from '../../kit/Wait'
import { ApiPageLink, FinishedNotice, StudyChoice, isFinishedSide } from '../m3'
import { useComparisons, useKnowledgeBase, useStudyParameters } from './queries'
import { ParametersTable } from './ParametersTable'
import { ComparisonsCard, KnowledgeBaseCard, PinsCard } from './ProcessCards'
import { NextStep, Outcome, RunAct } from './RunProcess'

/**
 * Process (the demo path, S2): what the analysis is about to be computed
 * from, the one act that runs it, and what it did.
 *
 * The pre-flight is read-only: the study's parameters each with its source,
 * the analysis method and the report definition fixed for the study, and the
 * knowledge base. Whether the analysis may run is the backend's (the state's
 * legal actions, the parameters' `complete`, the method's `suggestion`, which
 * is served only while no person has chosen one). Nothing is worked out here.
 */

/** The page; its transient state (the wait, the last run) belongs to one study. */
export function ProcessPage() {
  const { id = '' } = useParams()
  return <ProcessOf key={id} id={id} />
}

function ProcessOf({ id }: { id: string }) {
  const { data: state } = useStudyState(id)
  const [waiting, setWaiting] = useState(false)
  const [lastRun, setLastRun] = useState<ProcessSummary | null>(null)
  const isStudy = Boolean(state?.exists && state.kind !== 'report')
  const parameters = useStudyParameters(isStudy ? id : undefined)
  const kb = useKnowledgeBase(isStudy ? id : undefined)
  const comparisons = useComparisons(isStudy ? id : undefined)

  if (!state?.exists) return null
  if (state.kind === 'report') return <StudyChoice state={state} slug="process" />

  const finished = isFinishedSide(state)

  return (
    <>
      {/* Beside the page, never among its parts: a part that appears while the
          act runs would move the wait, and a moved wait starts the act again. */}
      {waiting && (
        <Wait
          studyId={id}
          title="Running the analysis"
          note="This takes about three minutes."
          start={() => runAnalysis(id)}
          onFinish={(outcome) => {
            if (outcome.ok) setLastRun(outcome.summary)
          }}
          onClose={() => setWaiting(false)}
        />
      )}
      <Space orientation="vertical" size="large" style={{ width: '100%' }}>
        <Space orientation="vertical" size={4}>
          <Typography.Title level={3} style={{ margin: 0 }}>
            Process
          </Typography.Title>
          <Typography.Text>
            The analysis computes the report&apos;s results from the combined dataset: the statistical tests, the benchmark doses, the table of each
            assay, the gene expression results, the figures and the drafted text.
          </Typography.Text>
          <ApiPageLink group="Process" />
        </Space>

        <FinishedNotice state={state} slug="process" act="Running the analysis" />

        {lastRun ? (
          <Outcome summary={lastRun} state={state} />
        ) : state.processed ? (
          <Alert
            type="success"
            showIcon
            data-testid="already-processed"
            title="The analysis has been run on this study."
            description={<NextStep state={state} />}
          />
        ) : null}

        {comparisons.data ? (
          <ComparisonsCard comparisons={comparisons.data.comparisons} studyId={id} />
        ) : comparisons.isError ? (
          <Refusal error={comparisons.error} studyId={id} title="The comparisons with the laboratory's summaries could not be read" />
        ) : null}

        <Card size="small" title="What the analysis is computed from" extra={<Typography.Text type="secondary">shown here, changed elsewhere</Typography.Text>}>
          <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
            <Typography.Text type="secondary">
              The analysis takes no setting from this page. The study&apos;s own parameters, its analysis method and its knowledge base decide.
            </Typography.Text>
            {parameters.isPending ? (
              <Skeleton active />
            ) : parameters.data ? (
              <ParametersTable parameters={parameters.data} studyId={id} />
            ) : (
              <Refusal
                error={parameters.error}
                studyId={id}
                title="The study's parameters could not be read"
                action={
                  <Button onClick={() => void parameters.refetch()} loading={parameters.isFetching}>
                    Try again
                  </Button>
                }
              />
            )}
          </Space>
        </Card>

        <PinsCard state={state} />

        {kb.isPending ? (
          <Skeleton active paragraph={{ rows: 1 }} />
        ) : kb.data ? (
          <KnowledgeBaseCard kb={kb.data} />
        ) : (
          <Refusal error={kb.error} studyId={id} title="The knowledge base could not be read" />
        )}

        {!finished && (
          <RunAct state={state} parameters={parameters.data} parametersFailed={!parameters.isPending && !parameters.data} onStart={() => setWaiting(true)} />
        )}

      </Space>
    </>
  )
}
