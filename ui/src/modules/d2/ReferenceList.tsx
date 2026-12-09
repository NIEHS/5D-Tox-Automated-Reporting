import { Space, Table, Typography } from 'antd'
import { Link } from 'react-router'
import { type ReferenceEntry } from '../../api/demoWriting'
import { knowledgeBaseRoute, studyRoute } from '../../kit/modules'
import { AddSource } from './AddSource'
import { Outside } from './marks'
import {
  NOT_CITED,
  STATEMENTS_NONE,
  STATEMENTS_NOT_A_PAPER,
  STATEMENTS_NOT_A_PAPER_BOILERPLATE,
  STATEMENTS_NOT_A_PAPER_PERSON,
  STATEMENTS_TITLE,
  STATEMENTS_UNREADABLE,
} from './words'
import { plural } from '../../kit/format'

function fromOf(e: ReferenceEntry): string {
  switch (e.kind) {
    case 'background_source':
      return "The Background's sources"
    case 'paper':
      return e.knowledge_base ? `Knowledge base ${e.knowledge_base}` : 'The knowledge base'
    case 'boilerplate':
      return "The report definitions' source library"
    case 'person_source':
      return 'Added by a person'
    case 'unknown':
      return 'No source recorded'
    default:
      return 'As given with the report'
  }
}

function notAPaper(e: ReferenceEntry): string {
  if (e.kind === 'boilerplate') return STATEMENTS_NOT_A_PAPER_BOILERPLATE
  if (e.kind === 'person_source') return STATEMENTS_NOT_A_PAPER_PERSON
  return STATEMENTS_NOT_A_PAPER
}

function keyOf(e: ReferenceEntry): string {
  return e.n !== null ? String(e.n) : (e.slug ?? e.entry ?? '')
}

function Entry({ e, recorded }: { e: ReferenceEntry; recorded?: boolean }) {
  const sentences = e.cited_in.reduce((n, c) => n + c.sentences.length, 0)
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }} data-testid={`entry-${keyOf(e)}`}>
      <section aria-label="The source">
        <Typography.Title level={5} style={{ marginTop: 0 }}>
          {e.listed ? 'The entry as the report prints it' : 'The source as recorded'}
        </Typography.Title>
        <Typography.Paragraph style={{ marginBottom: 4 }}>
          {e.entry ?? e.title ?? e.text}
        </Typography.Paragraph>
        {e.url && <Outside href={e.url}>{e.doi ? `https://doi.org/${e.doi}` : e.url}</Outside>}
        {e.kind === 'paper' && e.knowledge_base && e.slug && (
          <div>
            <Link to={knowledgeBaseRoute(e.knowledge_base, { tab: 'papers', paper: e.slug })} data-testid="paper-in-kb">
              Open this paper in the knowledge base {e.knowledge_base}
            </Link>
          </div>
        )}
        {e.prefill && (
          <div style={{ marginTop: 8 }}>
            <Typography.Paragraph type="secondary" style={{ marginBottom: 4 }}>
              {e.kind === 'unknown'
                ? 'Give this citation its source: it is then listed like any other.'
                : 'Add it to the sources kept with this study: it can then be cited at a sentence of any section.'}
            </Typography.Paragraph>
            <AddSource studyId={e.study_id} initial={e.prefill} label="Add this source" testid={`add-this-${keyOf(e)}`} />
          </div>
        )}
        {e.added_by_hand && (
          <Typography.Paragraph type="secondary" style={{ margin: '4px 0 0' }}>
            Kept with this study among the sources added by hand: it can be cited at a sentence of any section.
          </Typography.Paragraph>
        )}
        {(e.kind === 'boilerplate' || e.kind === 'person_source') && e.slug && (
          <Typography.Paragraph type="secondary" style={{ margin: '4px 0 0' }} data-testid={`kept-${keyOf(e)}`}>
            {e.kind === 'boilerplate'
              ? "Already kept as a record, in the report definitions' source library, for every report: nothing needs adding. It can be cited at a sentence of any section."
              : 'Already kept as a record with this study, among the sources added by hand. It can be cited at a sentence of any section.'}{' '}
            The name text cites it by is{' '}
            <Typography.Text code copyable>
              {`[[cite:${e.slug}]]`}
            </Typography.Text>
            ; the report prints its number.
          </Typography.Paragraph>
        )}
        {e.why_not_listed && (
          <Typography.Paragraph type="secondary" style={{ margin: '4px 0 0' }}>
            Not listed: {e.why_not_listed}
          </Typography.Paragraph>
        )}
        {e.genes.length > 0 && (
          <Typography.Paragraph type="secondary" style={{ margin: '4px 0 0' }}>
            Offered to the model for {plural(e.genes.length, 'gene', 'genes')} of the study: {e.genes.join(', ')}
          </Typography.Paragraph>
        )}
      </section>

      <section aria-label="Sentences that cite it">
        <Typography.Title level={5} style={{ marginTop: 0 }}>
          {recorded ? 'Where it is cited, as the writer wrote it' : 'Sentences of the printed report that cite it'} ({sentences})
        </Typography.Title>
        {e.cited_in.length === 0 ? (
          <Typography.Text type="secondary">{NOT_CITED}</Typography.Text>
        ) : (
          e.cited_in.map((c) => (
            <div key={`${c.study_id}-${c.part_title}`} style={{ marginBottom: 8 }}>
              <Space wrap>
                <Typography.Text strong>{c.part_title}</Typography.Text>
                {c.part && <Link to={`${studyRoute(c.study_id)}/writing?part=${encodeURIComponent(c.part)}`}>Open this part</Link>}
              </Space>
              <ul style={{ margin: '4px 0 0', paddingInlineStart: 18 }}>
                {c.sentences.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ul>
            </div>
          ))
        )}
      </section>

      <section aria-label={STATEMENTS_TITLE}>
        <Typography.Title level={5} style={{ marginTop: 0 }}>
          {STATEMENTS_TITLE}
        </Typography.Title>
        {e.kind !== 'paper' ? (
          <Typography.Text type="secondary">{notAPaper(e)}</Typography.Text>
        ) : e.statements === null ? (
          <Typography.Text type="warning">{STATEMENTS_UNREADABLE}</Typography.Text>
        ) : e.statements.length === 0 ? (
          <Typography.Text type="secondary">{STATEMENTS_NONE}</Typography.Text>
        ) : (
          <ul style={{ margin: 0, paddingInlineStart: 18 }}>
            {e.statements.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>
        )}
      </section>
    </Space>
  )
}

export function ReferenceList({
  entries,
  label,
  testid,
  recorded,
}: {
  entries: ReferenceEntry[]
  label: string
  testid: string
  /** the sources recorded with the written parts: unnumbered, with where the writers cite each */
  recorded?: boolean
}) {
  const listed = entries.some((e) => e.listed)
  return (
    <Table<ReferenceEntry>
      aria-label={label}
      data-testid={testid}
      size="small"
      rowKey={(e) => `${e.study_id}-${keyOf(e)}`}
      pagination={entries.length > 25 ? { pageSize: 25, showSizeChanger: false } : false}
      dataSource={entries}
      onRow={(e) => ({ 'data-entry': keyOf(e) }) as React.HTMLAttributes<HTMLTableRowElement>}
      expandable={{
        expandRowByClick: true,
        expandedRowRender: (e) => <Entry e={e} recorded={recorded} />,
      }}
      columns={[
        ...(listed ? [{ title: 'No.', key: 'n', width: 64, render: (_: unknown, e: ReferenceEntry) => (e.n !== null ? `[${e.n}]` : '') }] : []),
        {
          title: 'Source',
          key: 'source',
          render: (_, e) => (
            <Space orientation="vertical" size={0}>
              <Typography.Text>{e.title ?? e.text ?? e.entry}</Typography.Text>
              {(e.venue || e.year) && (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  {[e.venue, e.year].filter(Boolean).join(', ')}
                </Typography.Text>
              )}
            </Space>
          ),
        },
        { title: 'From', key: 'from', width: '20%', render: (_, e) => fromOf(e) },
        listed || recorded
          ? {
              title: 'Cited in',
              key: 'cited',
              width: 110,
              render: (_, e) => plural(e.cited, 'place', 'places'),
            }
          : { title: 'Why it is not listed', key: 'why', width: '28%', render: (_, e) => e.why_not_listed },
        {
          title: 'Link',
          key: 'link',
          width: 90,
          render: (_, e) =>
            e.url ? (
              <span onClick={(ev) => ev.stopPropagation()}>
                <Outside href={e.url}>{e.doi ? 'DOI' : 'Source'}</Outside>
              </span>
            ) : null,
        },
      ]}
    />
  )
}
