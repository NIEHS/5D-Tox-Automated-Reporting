import { Card, Space, Table, Tag, Tooltip, Typography } from 'antd'
import type { CoverageRow } from '../../api/files'
import { COVERAGE_EXPLAIN, COVERAGE_TITLE, coverageTone } from './words'

export function Coverage({ rows }: { rows: CoverageRow[] }) {
  if (!rows.length) return null
  return (
    <Card size="small" title={COVERAGE_TITLE} data-testid="coverage">
      <Typography.Paragraph type="secondary">{COVERAGE_EXPLAIN}</Typography.Paragraph>
      <Table<CoverageRow>
        aria-label={COVERAGE_TITLE}
        size="small"
        rowKey="key"
        dataSource={rows}
        pagination={false}
        scroll={{ x: true }}
        columns={[
          { title: 'Assay', dataIndex: 'assay' },
          { title: 'Kind of data', dataIndex: 'data_type_say' },
          {
            title: 'Workbook',
            dataIndex: 'workbook',
            render: (name: string | null) =>
              name ? <Typography.Text code>{name}</Typography.Text> : <Typography.Text type="secondary">None</Typography.Text>,
          },
          {
            title: 'Tables',
            dataIndex: 'tables',
            render: (names: string[]) =>
              names.length ? (
                <Space orientation="vertical" size={0}>
                  {names.map((name) => (
                    <Typography.Text code key={name}>
                      {name}
                    </Typography.Text>
                  ))}
                </Space>
              ) : (
                <Typography.Text type="secondary">None</Typography.Text>
              ),
          },
          {
            title: 'BMDExpress project',
            dataIndex: 'bm2',
            render: (name: string | null) =>
              name ? <Typography.Text code>{name}</Typography.Text> : <Typography.Text type="secondary">None</Typography.Text>,
          },
          {
            title: 'Status',
            key: 'level',
            render: (_: unknown, row) => (
              <Tooltip title={row.say}>
                <Tag color={coverageTone(row.level)}>{row.level === 'ok' ? 'Would be combined' : 'Nothing would be combined'}</Tag>
              </Tooltip>
            ),
          },
        ]}
      />
    </Card>
  )
}

// ---------------------------------------------------------------------------
// What this step does not settle
// ---------------------------------------------------------------------------
