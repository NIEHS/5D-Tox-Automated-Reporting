import { Card, Empty, Space, Table, Tag, Tooltip, Typography } from 'antd'
import { Link } from 'react-router'
import type { FileRow, FilesView } from '../../api/files'
import { Pending } from '../../kit/Pending'
import { ConfirmAllRead, GuessMark, SayWhatItIs } from './SayWhatItIs'
import { EMPTY_FILES, EMPTY_FILES_EXPLAIN, COMPARISON_MARK, GUESS_LABEL, NOT_RECORDED, contentsWords, markOf, sizeWords } from './words'
import { Remove, StartOver } from './FileActs'
import { FileDetail } from './FileDetail'

export function Files({ view }: { view: FilesView }) {
  if (!view.files.length) {
    return (
      <Card size="small" title="The study’s files" data-testid="files">
        <Empty description={EMPTY_FILES}>
          <Typography.Text type="secondary">{EMPTY_FILES_EXPLAIN}</Typography.Text>
        </Empty>
      </Card>
    )
  }
  return (
    <Card size="small" title={`The study’s files (${view.files.length})`} data-testid="files">
      <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
        <ConfirmAllRead view={view} />
        <StartOver view={view} />
      </Space>
      <Table<FileRow>
        aria-label="The study’s files"
        size="small"
        rowKey="name"
        dataSource={view.files}
        pagination={false}
        scroll={{ x: true }}
        expandable={{ expandedRowRender: (row) => <FileDetail row={row} view={view} /> }}
        columns={[
          {
            title: 'File',
            dataIndex: 'name',
            render: (name: string, row) => (
              <Space orientation="vertical" size={0}>
                <Typography.Text code>{name}</Typography.Text>
                <Typography.Text type="secondary">
                  {row.kind_say} · {sizeWords(row.size)}
                </Typography.Text>
              </Space>
            ),
          },
          {
            title: 'What it is',
            dataIndex: ['classification', 'say'],
            render: (say: string, row) => {
              const mark = markOf(row.classification)
              return (
                <Space orientation="vertical" size={2}>
                  <Typography.Text>{say}</Typography.Text>
                  <Tooltip title={mark.explain}>
                    <Tag color={mark.tone} data-testid={`mark-${row.name}`}>
                      {mark.label}
                    </Tag>
                  </Tooltip>
                  {row.read && (
                    <Space orientation="vertical" size={0} data-testid={`read-${row.name}`}>
                      <Typography.Text type="secondary">{row.read.say}</Typography.Text>
                      {row.read.molecular_weight && (
                        <Typography.Text data-testid={`molecular-weight-${row.name}`}>
                          {row.read.molecular_weight.say}
                        </Typography.Text>
                      )}
                    </Space>
                  )}
                  {row.comparison && (
                    <Space orientation="vertical" size={0} data-testid={`comparison-${row.name}`}>
                      <Space size={4} wrap>
                        <Tag color={COMPARISON_MARK[row.comparison.state].tone}>{COMPARISON_MARK[row.comparison.state].label}</Tag>
                        {row.comparison.blocks_publishing && <Tag color="red">Holds publishing</Tag>}
                      </Space>
                      <Typography.Text type={row.comparison.blocks_publishing ? 'danger' : 'secondary'}>{row.comparison.say}</Typography.Text>
                      {row.comparison.state !== 'agrees' && (
                        <Link to={`/studies/${encodeURIComponent(view.id)}/process`}>
                          {row.comparison.state === 'differs' ? 'See each difference on the Process page' : 'Go to Process'}
                        </Link>
                      )}
                    </Space>
                  )}
                  {row.classification.guess && (
                    <Space size={4} wrap data-testid={`guess-${row.name}`}>
                      <Typography.Text type="secondary">
                        {GUESS_LABEL}: {row.classification.guess.say}
                      </Typography.Text>
                      <GuessMark guess={row.classification.guess} name={row.name} />
                    </Space>
                  )}
                </Space>
              )
            },
          },
          {
            title: 'Contents',
            key: 'contents',
            render: (_: unknown, row) => <Typography.Text>{contentsWords(row)}</Typography.Text>,
          },
          {
            title: 'Units',
            key: 'units',
            render: (_: unknown, row) =>
              row.units.state === 'missing' ? (
                <Pending label="units" cause={row.units.say ?? ''} fix="M2" studyId={view.id} />
              ) : (
                <Typography.Text type="secondary">
                  {row.units.state === 'not_needed' ? '—' : (row.units.say ?? NOT_RECORDED)}
                </Typography.Text>
              ),
          },
          {
            title: 'Findings',
            key: 'issues',
            render: (_: unknown, row) =>
              row.issues.length ? (
                <Tag data-testid={`findings-${row.name}`}>{row.issues.length}</Tag>
              ) : (
                <Typography.Text type="secondary">None</Typography.Text>
              ),
          },
          {
            title: '',
            key: 'acts',
            render: (_: unknown, row) => (
              <Space>
                <SayWhatItIs row={row} view={view} />
                <Remove row={row} view={view} />
              </Space>
            ),
          },
        ]}
      />
    </Card>
  )
}
