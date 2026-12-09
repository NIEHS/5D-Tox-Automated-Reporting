import { Space, Table, Typography } from 'antd'
import { type AssayChain } from '../../api/demoData'
import { dataTypeWords, fileKindWords, recordedInWords } from './words'
import { FileName } from './DatasetTables'
import { NotRecorded } from './common'

/** Per assay: workbook → converted table → (once combined) the file the dataset took. */
export function AssayChains({ assays, combined }: { assays: AssayChain[]; combined: boolean }) {
  return (
    <Table<AssayChain>
      aria-label="From workbook to dataset, by assay"
      data-testid="assay-chains"
      size="small"
      rowKey="key"
      pagination={false}
      scroll={{ x: true }}
      dataSource={assays}
      columns={[
        {
          title: 'Assay',
          key: 'assay',
          render: (_, a) => <Typography.Text strong>{a.assay ?? dataTypeWords(a.data_type)}</Typography.Text>,
        },
        {
          title: 'Workbook',
          key: 'workbook',
          render: (_, a) => (a.workbook ? <FileName name={a.workbook} /> : <Typography.Text type="secondary">none</Typography.Text>),
        },
        {
          title: 'Table converted from it',
          key: 'tables',
          render: (_, a) =>
            a.tables.length === 0 ? (
              <Typography.Text type="secondary">none</Typography.Text>
            ) : (
              <Space orientation="vertical" size={2}>
                {a.tables.map((t) => (
                  <span key={t.filename}>
                    <FileName name={t.filename} />
                    <br />
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      {t.converted_from ? (
                        <>
                          converted from {t.converted_from.filename} ({recordedInWords(t.converted_from)})
                        </>
                      ) : (
                        'which workbook it was converted from is not recorded'
                      )}
                    </Typography.Text>
                  </span>
                ))}
              </Space>
            ),
        },
        {
          title: 'BMDExpress project',
          key: 'bm2',
          render: (_, a) =>
            a.bm2 ? (
              <FileName name={a.bm2} />
            ) : a.team_bm2 ? (
              <Space orientation="vertical" size={0}>
                <FileName name={a.team_bm2} />
                <Typography.Text type="secondary">the study team&apos;s benchmark dose analyses</Typography.Text>
              </Space>
            ) : (
              <Typography.Text type="secondary">none</Typography.Text>
            ),
        },
        ...(combined
          ? [
              {
                title: 'Taken into the dataset from',
                key: 'taken',
                render: (_: unknown, a: AssayChain) =>
                  a.taken_from ? (
                    <span>
                      <FileName name={a.taken_from.filename} />
                      <br />
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        the {fileKindWords(a.taken_from.kind)}
                      </Typography.Text>
                    </span>
                  ) : (
                    <NotRecorded />
                  ),
              },
            ]
          : []),
      ]}
    />
  )
}
