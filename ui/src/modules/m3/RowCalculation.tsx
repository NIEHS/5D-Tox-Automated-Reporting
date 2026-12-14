import { Alert, Button, Modal, Skeleton, Space, Table, Tag, Typography } from 'antd'
import type { CalculationCell, CalculationStep, RowCalculation as Calculation } from '../../api/demoData'
import { Refusal } from '../../kit/Refusal'
import { useRowCalculation } from './queries'
import {
  CALC_AGREES,
  CALC_BACK,
  CALC_DIFFERS,
  CALC_LEDE,
  CALC_NOT_FOLLOWED,
  CALC_NOT_TESTED,
  CALC_TITLE,
  differsWords,
  pWords,
} from './words'

/**
 * A row's statistic written out: the values of each dose group, the trend
 * test, the choice of the pairwise test and that test, step by step, each
 * step with its formula and the experiment's own values; and each printed
 * cell beside what is computed now. The backend computes it with the
 * functions the analysis uses, so what is shown is the calculation that runs.
 */

const MONO = { fontFamily: 'monospace', fontSize: 13, whiteSpace: 'pre-wrap' as const, overflowWrap: 'anywhere' as const }

function Step({ step, n }: { step: CalculationStep; n: number }) {
  return (
    <section data-testid={`calc-step-${n}`}>
      <Typography.Title level={5} style={{ margin: '0 0 4px' }}>
        {`${n}. ${step.heading}`}
      </Typography.Title>
      <Typography.Paragraph style={{ margin: '0 0 8px' }}>{step.words}</Typography.Paragraph>
      {step.lines.map((line, i) => (
        <div key={`${line.label}-${i}`} style={{ borderInlineStart: '3px solid #d9d9d9', paddingInlineStart: 12, marginBottom: 10 }}>
          <Typography.Text>{line.label}</Typography.Text>
          {line.formula && <div style={{ ...MONO, color: '#531dab' }}>{line.formula}</div>}
          {line.values && <div style={MONO}>{line.formula ? `= ${line.values}` : line.values}</div>}
          {line.result && (
            <div style={{ ...MONO, fontWeight: 600 }}>
              {line.formula || line.values ? `= ${line.result}` : line.result}
            </div>
          )}
        </div>
      ))}
    </section>
  )
}

function Cells({ calc }: { calc: Calculation }) {
  return (
    <Table<CalculationCell>
      aria-label="Each cell as printed, beside what is computed now"
      size="small"
      rowKey="dose"
      pagination={false}
      dataSource={calc.cells ?? []}
      data-testid="calc-cells"
      columns={[
        { title: 'Dose', dataIndex: 'dose', key: 'dose' },
        { title: 'Printed in the table', dataIndex: 'printed', key: 'printed' },
        { title: 'Test', key: 'test', render: (_, c) => c.test ?? <Typography.Text type="secondary">not tested</Typography.Text> },
        { title: 'p-value computed now', key: 'p', align: 'right', render: (_, c) => pWords(c.p) },
        { title: 'Mark computed now', key: 'mark', render: (_, c) => c.computed_mark || <Typography.Text type="secondary">none</Typography.Text> },
        { title: 'Computed now', key: 'computed', render: (_, c) => c.computed_text ?? (c.computed_mean === null ? '' : `mean ${Number(c.computed_mean.toPrecision(6))}`) },
        {
          title: 'Agrees',
          key: 'agrees',
          render: (_, c) => (c.differs.length === 0 ? <Tag color="green">yes</Tag> : <Tag color="red">{differsWords(c.differs)}</Tag>),
        },
      ]}
    />
  )
}

function Body({ calc }: { calc: Calculation }) {
  if (!calc.followed) {
    return <Alert type="info" showIcon data-testid="calc-not-followed" title={CALC_NOT_FOLLOWED} description={calc.why_words} />
  }
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }} data-testid="calc-body">
      <Typography.Paragraph style={{ margin: 0 }}>{CALC_LEDE}</Typography.Paragraph>
      <Typography.Text>
        Endpoint <Typography.Text code>{calc.endpoint}</Typography.Text> of the experiment <Typography.Text code>{calc.experiment}</Typography.Text>
        {calc.tested ? `; trend ${calc.direction ?? 'none'}, p = ${pWords(calc.trend_p ?? null)}; pairwise test: ${calc.test ?? 'none'}.` : '.'}
      </Typography.Text>
      {!calc.tested && <Alert type="info" showIcon title={CALC_NOT_TESTED} />}
      <Alert
        type={calc.agrees ? 'success' : 'error'}
        showIcon
        data-testid="calc-agrees"
        title={calc.agrees ? CALC_AGREES : CALC_DIFFERS}
      />
      <Cells calc={calc} />
      {(calc.steps ?? []).map((step, i) => (
        <Step key={step.heading} step={step} n={i + 1} />
      ))}
    </Space>
  )
}

export function RowCalculation({
  studyId,
  tableKey,
  sex,
  row,
  index,
  onClose,
}: {
  studyId: string
  tableKey: string
  sex: string
  /** the row's label; null while the window is closed */
  row: string | null
  /** the row's place in the table, for a table with several rows of one label */
  index?: number
  onClose: () => void
}) {
  const q = useRowCalculation(studyId, tableKey, sex, row, index)
  return (
    <Modal
      open={Boolean(row)}
      title={row ? `${CALC_TITLE}: ${row}, ${sex}` : CALC_TITLE}
      onCancel={onClose}
      footer={<Button onClick={onClose}>{CALC_BACK}</Button>}
      width={920}
      styles={{ body: { maxHeight: 'calc(100vh - 260px)', overflowY: 'auto' } }}
      destroyOnHidden
    >
      {q.isPending ? (
        <Skeleton active />
      ) : q.data ? (
        <Body calc={q.data} />
      ) : (
        <Refusal error={q.error} studyId={studyId} title="The calculation could not be shown" />
      )}
    </Modal>
  )
}
