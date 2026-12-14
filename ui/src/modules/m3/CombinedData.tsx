import { Alert, Button, Card, Collapse, Descriptions, Skeleton, Space, Typography } from 'antd'
import { useState } from 'react'
import { useParams } from 'react-router'
import { runIntegrate, type IntegrateSummary } from '../../api/demoData'
import { formatClock } from '../../kit/elapsed'
import { Refusal } from '../../kit/Refusal'
import { useStudyState } from '../../kit/useStudyState'
import { Wait } from '../../kit/Wait'
import { ApiPageLink, FinishedNotice, StudyChoice } from './common'
import { isFinishedSide } from './demoPair'
import { FollowTable } from './FollowTable'
import { useDataset } from './queries'
import { AssayChains } from './AssayChains'
import { CombineAct, RunOutcome } from './CombineAct'
import { AccountingSummary, ExperimentsTable, FilesTable, LeftOut, TeamBenchmarkDoses } from './DatasetTables'

/**
 * Combined data (the demo path, S1): a study's files become one dataset, and
 * every table of the report can be followed back to the files it was built
 * from. Before the files are combined: the files, and the one act. After:
 * the dataset's experiments, each assay's chain from workbook to dataset, the
 * animal accounting, and "Follow a table back".
 *
 * Everything shown is the backend's: the files and chains from
 * GET …/dataset, and whether the act may be done from the study's state
 * (legal_actions). Nothing is worked out here.
 */

/** The page; its transient state (the wait, the last run) belongs to one study. */
export function CombinedData() {
  const { id = '' } = useParams()
  return <CombinedDataOf key={id} id={id} />
}

function CombinedDataOf({ id }: { id: string }) {
  const { data: state } = useStudyState(id)
  const [waiting, setWaiting] = useState(false)
  const [lastRun, setLastRun] = useState<IntegrateSummary | null>(null)
  const isStudy = Boolean(state?.exists && state.kind !== 'report')
  const dataset = useDataset(isStudy ? id : undefined)

  if (!state?.exists) return null
  if (state.kind === 'report') return <StudyChoice state={state} slug="dataset" />

  const finished = isFinishedSide(state)
  const d = dataset.data

  return (
    <>
      {/* Beside the page, never among its parts: a part that appears while the
          act runs would move the wait, and a moved wait starts the act again. */}
      {waiting && (
        <Wait
          studyId={id}
          title="Combining the files into one dataset"
          note="This takes about half a minute."
          start={() => runIntegrate(id)}
          onFinish={(outcome) => {
            if (outcome.ok) setLastRun(outcome.summary)
          }}
          onClose={() => setWaiting(false)}
        />
      )}
      <Space orientation="vertical" size="large" style={{ width: '100%' }}>
        <Space orientation="vertical" size={4}>
          <Typography.Title level={3} style={{ margin: 0 }}>
            Combined data
          </Typography.Title>
          <Typography.Text>
            The study&apos;s files are combined into one dataset. Every table, figure and sentence of the report is built from that dataset and
            nothing else, so each table can be followed back to the files it came from.
          </Typography.Text>
          <ApiPageLink group="Combined data" />
        </Space>

        <FinishedNotice state={state} slug="dataset" act="Combining the files" />

        {dataset.isPending ? (
          <Skeleton active />
        ) : !d ? (
          <Refusal
            error={dataset.error}
            studyId={id}
            title="The combined data could not be read"
            action={
              <Button onClick={() => void dataset.refetch()} loading={dataset.isFetching}>
                Try again
              </Button>
            }
          />
        ) : !d.integrated ? (
          <>
            <Alert
              type="info"
              showIcon
              data-testid="not-combined"
              title="The files are not combined yet."
              description={
                d.files_checked
                  ? 'The file check recognized the files below. Combining them makes the one dataset the report is built from.'
                  : 'The files below have not passed the file check, which comes first.'
              }
            />
            {!finished && <CombineAct state={state} onStart={() => setWaiting(true)} />}
            <Card size="small" title={`The study's files (${d.files.length})`}>
              <FilesTable files={d.files} />
            </Card>
            <LeftOut values={d.left_out} />
            <Card size="small" title="From workbook to dataset, by assay" extra={<Typography.Text type="secondary">as the file check recorded it</Typography.Text>}>
              <AssayChains assays={d.assays} combined={false} />
            </Card>
          </>
        ) : (
          <>
            {lastRun && <RunOutcome summary={lastRun} state={state} />}
            {/* An integration made from an earlier file check: the backend says the next step is here. */}
            {!finished && state.stands.next?.fix === 'M3' && (
              <>
                <Alert type="warning" showIcon title="The dataset below was combined before the files were last checked." description={`${state.stands.say}.`} />
                <CombineAct state={state} onStart={() => setWaiting(true)} />
              </>
            )}
            <Card
              size="small"
              title="The dataset"
              extra={d.integrated_at ? <Typography.Text type="secondary">combined {d.integrated_at.slice(0, 10)} at {formatClock(d.integrated_at)}</Typography.Text> : null}
            >
              <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
                <Descriptions size="small" column={{ xs: 1, md: 3 }}>
                  <Descriptions.Item label="Experiments">{d.experiments?.length ?? 0}</Descriptions.Item>
                  <Descriptions.Item label="Experiments with the study's own benchmark dose analysis">{d.own_bmd_analysis?.experiments.length ?? 0}</Descriptions.Item>
                  <Descriptions.Item label="Files">{d.files.length}</Descriptions.Item>
                </Descriptions>
                <ExperimentsTable experiments={d.experiments ?? []} />
                <Typography.Text type="secondary">
                  Where the study&apos;s own benchmark dose analysis of an experiment is not among the files, its benchmark doses are fit by this
                  application when the analysis is run; each results table says which, under “Follow a table back”.
                </Typography.Text>
              </Space>
            </Card>
            <Card size="small" title="From workbook to dataset, by assay" extra={<Typography.Text type="secondary">as the file check and the dataset recorded it</Typography.Text>}>
              <AssayChains assays={d.assays} combined />
            </Card>
            <TeamBenchmarkDoses records={d.team_analyses ?? []} />
            <LeftOut values={d.left_out} />
            <Card size="small" title="Follow a table back" data-tour="follow-table">
              <FollowTable studyId={id} />
            </Card>
            <Card size="small" title="Animal accounting">
              <AccountingSummary dataset={d} />
            </Card>
            <Collapse
              items={[{ key: 'files', label: `The study's files (${d.files.length})`, children: <FilesTable files={d.files} /> }]}
            />
          </>
        )}

      </Space>
    </>
  )
}
