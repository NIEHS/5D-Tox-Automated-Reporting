import { Descriptions, Space, Typography } from 'antd'
import type { Companion, FileRow, Finding, FilesView } from '../../api/files'
import { ItemList } from '../../kit/ItemList'
import { Bm2AnalysesPanel } from './Bm2Analyses'
import { READING_PREFIX, NOT_RECORDED } from './words'

export function FileDetail({ row, view }: { row: FileRow; view: FilesView }) {
  const items = [
    {
      key: 'detected',
      label: 'What the check read',
      children: (
        <Space orientation="vertical" size={0}>
          <Typography.Text>{row.classification.detected.say_full}</Typography.Text>
          <Typography.Text type="secondary">{row.classification.detected.say}</Typography.Text>
        </Space>
      ),
    },
  ]
  if (row.classification.stated) {
    items.push({
      key: 'stated',
      label: 'What a person said',
      children: (
        <Typography.Text>
          {row.classification.say} — stated {row.classification.stated.at}
        </Typography.Text>
      ),
    })
  }
  if (row.companions.length) {
    items.push({
      key: 'companions',
      label: 'What rides on it',
      children: (
        <ItemList
          items={row.companions}
          rowKey={(companion: Companion) => companion.name}
          render={(companion: Companion) => (
            <Typography.Text>
              <Typography.Text code>{companion.name}</Typography.Text> — {companion.say}
            </Typography.Text>
          )}
        />
      ),
    })
  }
  if (row.bm2_analyses) {
    // The study team's own benchmark dose analyses: what the project holds,
    // analysis by analysis, and which of it is this study's.
    items.push({
      key: 'analyses',
      label: 'What it holds',
      children: <Bm2AnalysesPanel name={row.name} held={row.bm2_analyses} view={view} />,
    })
  } else if (row.bm2) {
    items.push({
      key: 'experiments',
      label: 'Its experiments',
      children: <Typography.Text>{row.bm2.experiments.join(', ') || NOT_RECORDED}</Typography.Text>,
    })
    // A project of more than one test article carries another study's data.
    // The reading is shown with where it came from, so a language model's
    // reading never passes for something the file stated.
    items.push({
      key: 'test_article',
      label: 'What it is of',
      children: (
        <Space orientation="vertical" size={2}>
          <Typography.Text>{row.bm2.test_article_say}</Typography.Text>
          <Typography.Text type="secondary" data-testid={`of-${row.name}`}>
            {row.bm2.test_article_is_a_reading ? READING_PREFIX : ''}
            {row.bm2.test_article_from}.
          </Typography.Text>
        </Space>
      ),
    })
  }
  const table = row.tables[0]
  if (table && table.measurements) {
    items.push({
      key: 'measurements',
      label: 'Its measurements',
      children: (
        <Typography.Text>
          {table.measurement_sample.join(', ')}
          {table.measurements > table.measurement_sample.length
            ? `, and ${table.measurements - table.measurement_sample.length} more`
            : ''}
        </Typography.Text>
      ),
    })
  }
  const found = view.issues.filter((one) => row.issues.includes(one.id))
  if (found.length) {
    items.push({
      key: 'found',
      label: 'What the check found',
      children: (
        <ItemList
          items={found}
          rowKey={(one: Finding) => one.id}
          render={(one: Finding) => <Typography.Text>{one.say}</Typography.Text>}
          dense
        />
      ),
    })
  }
  return <Descriptions size="small" column={1} bordered items={items} />
}

// ---------------------------------------------------------------------------
// The file check
// ---------------------------------------------------------------------------
