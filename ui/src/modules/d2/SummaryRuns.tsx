import { App, Button, Card, Collapse, Descriptions, Space, Tag, Typography } from 'antd'
import { useState } from 'react'
import { takeSummaryRun, type PartDetail, type SummaryRun } from '../../api/demoWriting'
import { noopOf } from '../../api/client'
import type { Noop } from '../../api/types'
import { Refusal } from '../../kit/Refusal'
import { useStudyMutation } from '../../kit/useStudyState'
import { RecordTag, RecordedText } from './marks'
import { MODEL_NOT_RECORDED, TAKE_RUN, TAKE_RUN_ELSEWHERE } from './words'

function Run({ run, canTake, onTake, taking }: { run: SummaryRun; canTake: boolean; onTake: (runId: string) => void; taking: boolean }) {
  return (
    <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid={`run-${run.run_id}`}>
      <Descriptions
        size="small"
        column={1}
        items={[
          { key: 'template', label: 'Template version', children: run.template_version ?? 'An edit that was not saved as a version' },
          { key: 'model', label: 'Model', children: run.model ?? MODEL_NOT_RECORDED },
          {
            key: 'numbers',
            label: 'Numbers not among the facts given',
            children:
              run.unmatched_numbers.length === 0 ? (
                'None'
              ) : (
                <Space wrap size={4}>
                  {run.unmatched_numbers.map((n) => (
                    <Tag key={n} color="gold">
                      {n}
                    </Tag>
                  ))}
                </Space>
              ),
          },
        ]}
      />
      {run.paragraphs.map((p, i) => (
        <Typography.Paragraph key={i} style={{ marginBottom: 6 }}>
          {p}
        </Typography.Paragraph>
      ))}
      {run.prompt !== null ? (
        <Collapse
          size="small"
          items={[
            {
              key: 'prompt',
              label: (
                <Space wrap>
                  The prompt <RecordTag record="as_sent" />
                </Space>
              ),
              children: <RecordedText text={run.prompt} label="The prompt of this run" />,
            },
          ]}
        />
      ) : (
        <Space wrap>
          <Typography.Text strong>The prompt</Typography.Text>
          <RecordTag record="not_recorded" />
        </Space>
      )}
      {run.in_use ? (
        <Typography.Text type="secondary">This run's text is the Summary now in the report.</Typography.Text>
      ) : canTake ? (
        <Button onClick={() => onTake(run.run_id)} loading={taking}>
          {TAKE_RUN}
        </Button>
      ) : (
        <Typography.Text type="secondary">{TAKE_RUN_ELSEWHERE}</Typography.Text>
      )}
    </Space>
  )
}

export function SummaryRuns({ part, canTake }: { part: PartDetail; canTake: boolean }) {
  const { message } = App.useApp()
  const [noop, setNoop] = useState<Noop | null>(null)
  const take = useStudyMutation(part.study, (runId: string) => takeSummaryRun(part.study, runId), {
    onMutate: () => setNoop(null),
    onSuccess: (res) => {
      const nothing = noopOf(res)
      if (nothing) setNoop(nothing)
      else void message.success("The run's text is now the Summary in the report, as a draft that is not approved.")
    },
  })
  const runs = part.runs ?? []
  return (
    <Card size="small" title={`Runs of the model (${runs.length})`} data-testid="summary-runs">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        {take.error && <Refusal error={take.error} studyId={part.study} title="The text was not taken into the report" />}
        {noop && <Refusal noop={noop} />}
        {runs.length === 0 ? (
          <Typography.Text>No run is recorded: the model has not been asked to word this Summary.</Typography.Text>
        ) : (
          <Collapse
            size="small"
            defaultActiveKey={runs[0] ? [runs[0].run_id] : []}
            items={runs.map((r) => ({
              key: r.run_id,
              label: (
                <Space wrap>
                  <span>Run of {r.at ? new Date(r.at).toLocaleString('en-US') : 'a time not recorded'}</span>
                  {r.in_use && <Tag color="blue">In the report</Tag>}
                </Space>
              ),
              children: <Run run={r} canTake={canTake} onTake={(id) => take.mutate(id)} taking={take.isPending} />,
            }))}
          />
        )}
      </Space>
    </Card>
  )
}
