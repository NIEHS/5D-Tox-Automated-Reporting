import { Alert, Card, Space, Table, Tag, Tooltip, Typography } from 'antd'
import {
  type Dataset,
  type DatasetExperiment,
  type DatasetFile,
  type LeftOutValue,
  type TeamAnalyses,
  type TeamBenchmarkDose,
} from '../../api/demoData'
import { LEFT_OUT_SAY, LEFT_OUT_TITLE, capital, dataTypeWords, doseWords, fileTypeWords } from './words'
import { NotRecorded } from './common'

export function FileName({ name }: { name: string | null | undefined }) {
  return name ? <Typography.Text style={{ fontFamily: 'monospace', fontSize: 13 }}>{name}</Typography.Text> : null
}

export function FilesTable({ files }: { files: DatasetFile[] }) {
  return (
    <Table<DatasetFile>
      aria-label="The study's files"
      data-testid="files"
      size="small"
      rowKey="filename"
      pagination={false}
      scroll={{ x: true }}
      dataSource={files}
      columns={[
        { title: 'File', key: 'file', render: (_, f) => <FileName name={f.filename} /> },
        { title: 'Recognized as', key: 'type', render: (_, f) => f.recognized_say ?? fileTypeWords(f.file_type, f.data_type) },
        { title: 'Assay', key: 'assay', render: (_, f) => f.assay ?? <Typography.Text type="secondary">none</Typography.Text> },
        { title: 'Kind of data', key: 'data', render: (_, f) => dataTypeWords(f.data_type) },
        { title: 'Sexes', key: 'sexes', render: (_, f) => f.sexes.join(', ') },
        { title: 'Animals', key: 'animals', align: 'right', render: (_, f) => (f.animals == null ? <NotRecorded /> : f.animals === 0 ? <Typography.Text type="secondary">none</Typography.Text> : f.animals) },
        { title: 'Dose groups', key: 'doses', render: (_, f) => doseWords(f.dose_groups, f.dose_unit) },
      ]}
    />
  )
}

/** The study team's benchmark dose analyses, as they were combined with the study's data. */
export function TeamBenchmarkDoses({ records }: { records: TeamAnalyses[] }) {
  if (records.length === 0) return null
  const dose = (x: number | null) => (x == null ? 'None' : x.toLocaleString('en-US', { maximumSignificantDigits: 4 }))
  return (
    <>
      {records.map((record) => (
        <Card key={record.file} size="small" title="The study team's benchmark dose analyses" extra={<FileName name={record.file} />}>
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text data-testid="team-analyses-say">{record.say}</Typography.Text>
            <Table<TeamBenchmarkDose>
              aria-label="The study team's benchmark doses"
              data-testid="team-analyses"
              size="small"
              rowKey={(r) => `${r.assay}|${r.sex}|${r.endpoint}`}
              pagination={false}
              scroll={{ x: true }}
              dataSource={record.results}
              columns={[
                { title: 'Assay', key: 'assay', render: (_, r) => r.assay ?? <NotRecorded /> },
                { title: 'Sex', key: 'sex', render: (_, r) => capital(r.sex) },
                { title: "Endpoint in the study's data", key: 'endpoint', render: (_, r) => r.endpoint },
                { title: "Named in the team's project", key: 'team', render: (_, r) => r.team_endpoint },
                { title: 'BMD', key: 'bmd', align: 'right', render: (_, r) => dose(r.bmd) },
                { title: 'BMDL', key: 'bmdl', align: 'right', render: (_, r) => (r.bmd == null ? '' : dose(r.bmdl)) },
                {
                  title: 'How it prints',
                  key: 'prints',
                  render: (_, r) =>
                    r.prints_say ? <Tag color={r.prints === 'viable' ? 'green' : 'gold'}>{r.prints_say}</Tag> : <NotRecorded />,
                },
                {
                  title: 'Values filled in',
                  key: 'imputed',
                  align: 'right',
                  render: (_, r) =>
                    r.compared === false ? (
                      <Tooltip title={r.not_compared_say}>
                        <Tag color="orange">Not compared</Tag>
                      </Tooltip>
                    ) : r.imputed ? (
                      <Tag color="gold">{`${r.imputed} (dose ${r.imputed_doses.join(', ')})`}</Tag>
                    ) : (
                      'None'
                    ),
                },
                {
                  title: 'Values that differ',
                  key: 'differing',
                  align: 'right',
                  render: (_, r) => (r.compared === false ? <Tag color="orange">Not compared</Tag> : r.differing ? <Tag color="red">{r.differing}</Tag> : 'None'),
                },
              ]}
            />
            {record.results.some((r) => r.compared === false) && (
              <Alert
                type="warning"
                showIcon
                data-testid="team-analyses-not-compared"
                title="Not compared"
                description={`${record.results
                  .filter((r) => r.compared === false)
                  .map((r) => r.endpoint)
                  .join(', ')}: the application calculates ${record.results.filter((r) => r.compared === false).length === 1 ? 'this endpoint' : 'these endpoints'}, and the study's data does not hold what ${record.results.filter((r) => r.compared === false).length === 1 ? 'it is' : 'they are'} calculated from, so there was nothing to hold the team's values against.`}
              />
            )}
            {record.unmatched.length > 0 && (
              <Alert
                type="warning"
                showIcon
                data-testid="team-analyses-unmatched"
                title="Analyzed endpoints that could not be attached"
                description={record.unmatched.map((u) => `${u.endpoint}: ${u.why}`).join('; ')}
              />
            )}
          </Space>
        </Card>
      ))}
    </>
  )
}

/** The values the package says were left out, as the backend serves them. */
export function LeftOut({ values }: { values: LeftOutValue[] }) {
  if (values.length === 0) return null
  return (
    <Card size="small" title={`${LEFT_OUT_TITLE} (${values.length})`}>
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text type="secondary">{LEFT_OUT_SAY}</Typography.Text>
        <Table<LeftOutValue>
          aria-label={LEFT_OUT_TITLE}
          data-testid="left-out"
          size="small"
          rowKey={(v) => `${v.stated_in}|${v.animal_id}|${v.endpoint}|${v.day}`}
          pagination={false}
          scroll={{ x: true }}
          dataSource={values}
          columns={[
            { title: 'Animal', key: 'animal', render: (_, v) => v.animal_id },
            { title: 'Assay', key: 'assay', render: (_, v) => v.assay ?? <NotRecorded /> },
            { title: 'Endpoint', key: 'endpoint', render: (_, v) => v.endpoint ?? <NotRecorded /> },
            { title: 'Day', key: 'day', render: (_, v) => v.day ?? <NotRecorded /> },
            { title: 'Value recorded', key: 'value', align: 'right', render: (_, v) => v.value ?? <NotRecorded /> },
            { title: 'Why', key: 'why', render: (_, v) => (v.reason_say ? capital(v.reason_say) : (v.reason ?? <NotRecorded />)) },
            { title: 'Stated in', key: 'file', render: (_, v) => <FileName name={v.stated_in} /> },
          ]}
          expandable={{
            rowExpandable: (v) => Boolean(v.note),
            expandedRowRender: (v) => <Typography.Text type="secondary">{v.note}</Typography.Text>,
          }}
        />
      </Space>
    </Card>
  )
}

export function ExperimentsTable({ experiments }: { experiments: DatasetExperiment[] }) {
  return (
    <Table<DatasetExperiment>
      aria-label="The experiments in the dataset"
      data-testid="experiments"
      size="small"
      rowKey={(e) => e.name ?? ''}
      pagination={false}
      scroll={{ x: true }}
      dataSource={experiments}
      columns={[
        { title: 'Experiment', key: 'name', render: (_, e) => <FileName name={e.name} /> },
        { title: 'Assay', key: 'assay', render: (_, e) => e.assay },
        { title: 'Sex', key: 'sex', render: (_, e) => capital(e.sex) },
        { title: 'Organ or tissue', key: 'organ', render: (_, e) => e.organ ?? '' },
        { title: 'Endpoints', key: 'endpoints', align: 'right', render: (_, e) => e.endpoints.toLocaleString('en-US') },
        { title: 'Animals', key: 'animals', align: 'right', render: (_, e) => e.animals },
        {
          title: 'File the data came from',
          key: 'file',
          render: (_, e) => (e.taken_from ? <FileName name={e.taken_from.filename} /> : <NotRecorded />),
        },
        {
          title: "Study's own benchmark dose analysis",
          key: 'bmd',
          render: (_, e) => (e.own_benchmark_doses ? <Tag color="green">In the dataset</Tag> : <Tag>Not among the files</Tag>),
        },
      ]}
    />
  )
}

export function AccountingSummary({ dataset }: { dataset: Dataset }) {
  const a = dataset.accounting
  if (!a) {
    return (
      <Alert
        type="warning"
        showIcon
        title="The animals have not been accounted for yet."
        description="The accounting is made right after the files are combined. It is missing here, so the data cannot be analyzed yet."
      />
    )
  }
  const doses = Object.keys(a.dose_design)
  const sexes = [...new Set(doses.flatMap((d) => Object.keys(a.dose_design[d] ?? {})))]
  const assays = Object.entries(a.assay_coverage)
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }} data-testid="accounting">
      {a.problems.length === 0 ? (
        <Alert type="success" showIcon title="The accounting found no inconsistency between the files." />
      ) : (
        <Alert
          type="error"
          showIcon
          title={`The accounting found ${a.problems.length} ${a.problems.length === 1 ? 'inconsistency' : 'inconsistencies'} between the files.`}
          description={<pre style={{ whiteSpace: 'pre-wrap', fontSize: 12, margin: 0 }}>{JSON.stringify(a.problems, null, 2)}</pre>}
        />
      )}
      <Table
        aria-label="Animals by dose group"
        size="small"
        rowKey="dose"
        pagination={false}
        dataSource={doses.map((dose) => ({ dose, ...(a.dose_design[dose] ?? {}) }))}
        columns={[
          { title: 'Dose group', key: 'dose', render: (_, r) => String(Number(r.dose)) },
          ...sexes.map((sex) => ({ title: `${sex} animals`, key: sex, align: 'right' as const, render: (_: unknown, r: Record<string, string | number>) => r[sex] ?? 0 })),
        ]}
      />
      <Table
        aria-label="Animals found per assay, by kind of file"
        size="small"
        rowKey={(r) => r[0]}
        pagination={false}
        dataSource={assays}
        columns={[
          { title: 'Assay', key: 'assay', render: (_, [assay]) => assay },
          { title: 'In the workbook', key: 'xlsx', align: 'right', render: (_, [, c]) => c.xlsx ?? 0 },
          { title: 'In the converted table', key: 'txt', align: 'right', render: (_, [, c]) => c.txt_csv ?? 0 },
          { title: 'In the BMDExpress project (samples)', key: 'bm2', align: 'right', render: (_, [, c]) => c.bm2 ?? 0 },
        ]}
      />
    </Space>
  )
}
