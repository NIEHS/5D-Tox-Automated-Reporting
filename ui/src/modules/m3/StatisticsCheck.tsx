import { Alert, Button, Space, Table, Typography } from 'antd'
import { useState } from 'react'
import type { DifferingCell } from '../../api/demoData'
import { Refusal } from '../../kit/Refusal'
import { useStatisticsCheck } from './queries'
import { CHECK_LEDE, CHECK_NOT_FOLLOWED, CHECK_RUN, CHECK_RUN_AGAIN, differsWords } from './words'

/**
 * The check of the statistics: every row of every results table is computed
 * again, with the software as it is now, and held against the table as
 * printed. Run by a person, after an update of the software or at any time;
 * it changes nothing.
 */
export function StatisticsCheck({ studyId }: { studyId: string }) {
  const [asked, setAsked] = useState(false)
  const q = useStatisticsCheck(studyId, asked)
  const check = q.data
  return (
    <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="statistics-check">
      <Typography.Text>{CHECK_LEDE}</Typography.Text>
      <div>
        <Button
          onClick={() => (asked ? void q.refetch() : setAsked(true))}
          loading={asked && q.isFetching}
          data-testid="statistics-check-run"
        >
          {check ? CHECK_RUN_AGAIN : CHECK_RUN}
        </Button>
      </div>
      {asked && q.error && !q.isFetching && <Refusal error={q.error} studyId={studyId} title="The statistics could not be checked" />}
      {check && !q.isFetching && (
        <>
          <Alert type={check.tables === 0 ? 'info' : check.agrees ? 'success' : 'error'} showIcon data-testid="statistics-check-say" title={check.say} />
          {check.differing.length > 0 && (
            <Table<DifferingCell & { index: number }>
              aria-label="The cells that differ"
              size="small"
              rowKey="index"
              pagination={false}
              dataSource={check.differing.map((d, index) => ({ ...d, index }))}
              data-testid="statistics-check-differing"
              columns={[
                { title: 'Table', key: 'table', render: (_, d) => d.title ?? d.key },
                { title: 'Sex', dataIndex: 'sex', key: 'sex' },
                { title: 'Row', dataIndex: 'label', key: 'label' },
                { title: 'Dose', dataIndex: 'dose', key: 'dose' },
                { title: 'Printed', dataIndex: 'printed', key: 'printed' },
                { title: 'Mark computed now', key: 'mark', render: (_, d) => d.computed_mark || 'none' },
                { title: 'Mean computed now', key: 'mean', align: 'right', render: (_, d) => (d.computed_mean === null ? '' : String(Number(d.computed_mean.toPrecision(6)))) },
                { title: 'What differs', key: 'differs', render: (_, d) => differsWords(d.differs) },
              ]}
            />
          )}
          {check.not_followed.length > 0 && (
            <Typography.Text type="secondary" data-testid="statistics-check-not-followed">
              {CHECK_NOT_FOLLOWED(check.not_followed.length)}{' '}
              {[...new Set(check.not_followed.map((n) => n.title ?? n.key))].join(', ')}.
            </Typography.Text>
          )}
        </>
      )}
    </Space>
  )
}
