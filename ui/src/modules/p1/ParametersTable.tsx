import { Alert, Space, Table, Typography } from 'antd'
import { type StudyParameters } from '../../api/demoData'
import { ItemList } from '../../kit/ItemList'
import { Pending } from '../../kit/Pending'
import { Provenance } from '../../kit/Provenance'
import { PARAMETER_ORDER, parameterWords } from './words'

interface ParameterRow {
  key: string
  value: string | number | null
  source: string | undefined
  missing: boolean
  conflicting: unknown
  notApplicable: boolean
}

function parameterRows(p: StudyParameters): ParameterRow[] {
  const keys = [...PARAMETER_ORDER.filter((k) => k in p.values), ...Object.keys(p.values).filter((k) => !PARAMETER_ORDER.includes(k))]
  return keys.map((key) => ({
    key,
    value: p.values[key] ?? null,
    source: p.sources[key],
    missing: p.missing.includes(key),
    conflicting: p.conflicting[key],
    notApplicable: p.not_applicable.includes(key),
  }))
}

export function ParametersTable({ parameters, studyId }: { parameters: StudyParameters; studyId: string }) {
  return (
    <Space orientation="vertical" size="small" style={{ width: '100%' }}>
      {!parameters.complete && (
        <Alert
          type="error"
          showIcon
          data-testid="parameters-incomplete"
          title="The analysis will be refused until every study parameter is recorded in the data or stated."
          description={
            parameters.problems.length > 0 ? <ItemList dense items={parameters.problems} rowKey={(p) => p} render={(p) => <Typography.Text>{p}</Typography.Text>} /> : undefined
          }
        />
      )}
      <Table<ParameterRow>
        aria-label="The study's parameters"
        data-testid="parameters"
        size="small"
        rowKey="key"
        pagination={false}
        dataSource={parameterRows(parameters)}
        columns={[
          { title: 'Parameter', key: 'name', render: (_, r) => parameterWords(r.key) },
          {
            title: 'Value',
            key: 'value',
            render: (_, r) =>
              r.notApplicable ? (
                <Typography.Text type="secondary">Does not apply to this study</Typography.Text>
              ) : r.missing ? (
                <Pending
                  label={parameterWords(r.key).toLowerCase()}
                  cause="The data do not record it and nobody has stated it. The analysis is refused until it is stated."
                  fix="M4"
                  studyId={studyId}
                />
              ) : r.conflicting !== undefined ? (
                <Typography.Text type="danger">{Array.isArray(r.conflicting) ? r.conflicting.map(String).join(' / ') : JSON.stringify(r.conflicting)}</Typography.Text>
              ) : (
                <Typography.Text strong>{String(r.value ?? '')}</Typography.Text>
              ),
          },
          {
            title: 'Where it comes from',
            key: 'source',
            render: (_, r) =>
              r.notApplicable || r.missing ? null : r.conflicting !== undefined ? (
                <Provenance kind="conflict" fix="M4" studyId={studyId} />
              ) : (
                <Provenance kind={r.source ?? 'unknown'} fix="M4" studyId={studyId} />
              ),
          },
        ]}
      />
    </Space>
  )
}
