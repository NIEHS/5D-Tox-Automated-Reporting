import { Alert, Card, Collapse, Descriptions, Space, Table, Tag, Typography } from 'antd'
import { type GivenItem, type PaperOffered, type PartCitationCheck, type PartDetail } from '../../api/demoWriting'
import { ItemList } from '../../kit/ItemList'
import { AddSource } from './AddSource'
import { PlaceCitation } from './PlaceCitation'
import { ReferenceList } from './ReferenceList'
import { Outside, RecordTag, RecordedText, WrittenByTags } from './marks'
import { MODEL_NOT_RECORDED, NO_MODEL, SHOW_TEXT } from './words'
import { plural } from '../../kit/format'
import { SummaryRuns } from './SummaryRuns'

function Given({ item }: { item: GivenItem }) {
  return (
    <div data-testid={`given-${item.id}`} data-record={item.record}>
      <Space wrap align="baseline">
        <Typography.Text strong>{item.title}</Typography.Text>
        <RecordTag record={item.record} />
        {item.text !== null && (
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {plural(item.chars, 'character', 'characters')}
          </Typography.Text>
        )}
      </Space>
      <Typography.Paragraph type="secondary" style={{ margin: '4px 0 8px' }}>
        {item.say}
      </Typography.Paragraph>
      {item.text !== null && (
        <Collapse
          size="small"
          items={[{ key: 'text', label: SHOW_TEXT, children: <RecordedText text={item.text} label={item.title} /> }]}
        />
      )}
    </div>
  )
}

export function CitationCheckBox({ check, checkSays }: { check: PartCitationCheck; checkSays: string }) {
  return (
    <Card size="small" title="The citation check" data-testid="citation-check">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Alert type={check.untraced > 0 ? 'warning' : 'success'} showIcon title={check.say} />
        {check.sources_supplied !== null && (
          <Typography.Text>
            {plural(check.sources_supplied, 'source was supplied', 'sources were supplied')}; the text cites {check.sources_cited}.
          </Typography.Text>
        )}
        {check.items.length > 0 && (
          <ItemList
            dense
            aria-label="Citations that could not be traced"
            items={check.items}
            rowKey={(it, i) => `${it.token ?? ''}-${i}`}
            render={(it) => (
              <Space orientation="vertical" size={0}>
                <Space wrap>
                  <Tag color="gold">{it.token}</Tag>
                  <Typography.Text type="secondary">{it.what}</Typography.Text>
                </Space>
                <Typography.Text>{it.sentence}</Typography.Text>
              </Space>
            )}
          />
        )}
        <Typography.Text type="secondary" data-testid="check-says">
          {checkSays}
        </Typography.Text>
      </Space>
    </Card>
  )
}

function Papers({ papers }: { papers: PaperOffered[] }) {
  return (
    <Table<PaperOffered>
      aria-label="The papers offered to the model"
      data-testid="papers-offered"
      size="small"
      rowKey="token"
      pagination={false}
      scroll={{ y: 320 }}
      dataSource={papers}
      columns={[
        { title: 'Token', dataIndex: 'token', width: 64 },
        {
          title: 'Paper',
          key: 'paper',
          render: (_, p) => (
            <Space orientation="vertical" size={0}>
              {p.doi ? <Outside href={`https://doi.org/${p.doi}`}>{p.title}</Outside> : <Typography.Text>{p.title}</Typography.Text>}
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {[p.venue, p.year].filter(Boolean).join(', ')}
                {p.genes.length > 0 ? ` · offered for ${p.genes.slice(0, 6).join(', ')}${p.genes.length > 6 ? ', …' : ''}` : ''}
              </Typography.Text>
            </Space>
          ),
        },
        {
          title: 'Cited',
          key: 'cited',
          width: 84,
          render: (_, p) => (p.cited ? <Tag color="blue">Cited</Tag> : <Typography.Text type="secondary">Not cited</Typography.Text>),
        },
      ]}
    />
  )
}

export function HowItWasWritten({ part, checkSays, canTake }: { part: PartDetail; checkSays: string; canTake: boolean }) {
  const noModel = part.written_by === 'data'
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }} data-testid="how-written">
      <Descriptions
        size="small"
        column={1}
        items={[
          {
            key: 'by',
            label: 'Written by',
            children: (
              <Space orientation="vertical" size={2}>
                <WrittenByTags writtenBy={part.written_by} />
                <Typography.Text type="secondary">{part.written_by_say}</Typography.Text>
              </Space>
            ),
          },
          { key: 'model', label: 'Model', children: part.model ?? (noModel ? NO_MODEL : MODEL_NOT_RECORDED) },
          ...(part.knowledge_base !== undefined
            ? [
                {
                  key: 'kb',
                  label: 'Knowledge base',
                  children: part.knowledge_base?.name ? (
                    <Space orientation="vertical" size={0}>
                      <Typography.Text>{part.knowledge_base.name}</Typography.Text>
                      {part.knowledge_base.sha256 && (
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          fingerprint {part.knowledge_base.sha256.slice(0, 12)}
                        </Typography.Text>
                      )}
                    </Space>
                  ) : (
                    MODEL_NOT_RECORDED
                  ),
                },
              ]
            : []),
          ...(part.template
            ? [
                {
                  key: 'template',
                  label: 'Prompt template',
                  children:
                    part.template.in_use_version !== null
                      ? `Version ${part.template.in_use_version} worded the text in the report; version ${part.template.version} is the current one.`
                      : `Version ${part.template.version} is the current one.`,
                },
              ]
            : []),
          { key: 'approved', label: 'Approved', children: part.approved ? 'Yes' : 'No' },
        ]}
      />

      {part.given.length > 0 && (
        <Card size="small" title="What the model was given">
          <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
            {part.given.map((g) => (
              <Given key={g.id} item={g} />
            ))}
          </Space>
        </Card>
      )}

      {part.unmatched_say !== undefined && (
        <Card size="small" title="Numbers in the text that were not among the facts given" data-testid="unmatched">
          <Space orientation="vertical" size="small">
            {part.unmatched_numbers && part.unmatched_numbers.length > 0 && (
              <Space wrap size={4}>
                {part.unmatched_numbers.map((n) => (
                  <Tag key={n} color="gold">
                    {n}
                  </Tag>
                ))}
              </Space>
            )}
            <Typography.Text>{part.unmatched_say}</Typography.Text>
          </Space>
        </Card>
      )}

      {part.runs !== undefined && <SummaryRuns part={part} canTake={canTake} />}

      {part.papers_offered !== undefined && (
        <Card size="small" title={`The papers offered to the model (${part.papers_offered.length})`}>
          {part.papers_offered.length === 0 ? (
            <Typography.Text>No paper was recorded as offered.</Typography.Text>
          ) : (
            <Papers papers={part.papers_offered} />
          )}
        </Card>
      )}

      {part.citation_check && <CitationCheckBox check={part.citation_check} checkSays={checkSays} />}

      {part.sources && (
        <Card size="small" title={`${part.sources.title} (${part.sources.entries.length})`} data-testid="part-sources">
          {part.sources.say && (
            <Typography.Paragraph data-testid="part-sources-say" style={{ marginBottom: 8 }}>
              {part.sources.say}
            </Typography.Paragraph>
          )}
          {(part.sources.unknown ?? 0) > 0 && (
            <Alert
              type="warning"
              showIcon
              style={{ marginBottom: 8 }}
              title="A citation in this text names no recorded source. It is listed below; add the source, or correct the citation."
            />
          )}
          <Collapse
            size="small"
            items={[
              {
                key: 'sources',
                label: `${plural(part.sources.entries.length, 'source', 'sources')}, ${part.sources.cited} cited in this text. Show them`,
                children: (
                  <Space orientation="vertical" size="small" style={{ width: '100%' }}>
                    <Typography.Text type="secondary">
                      Choose a source to see the statements taken from it and where this text cites it.
                    </Typography.Text>
                    <ReferenceList entries={part.sources.entries} label={part.sources.title} testid="part-sources-list" recorded />
                  </Space>
                ),
              },
            ]}
          />
          <div style={{ marginTop: 8 }}>
            <AddSource studyId={part.study} />
          </div>
          {part.sources.placing && (
            <div style={{ marginTop: 16 }}>
              <PlaceCitation studyId={part.study} part={part.key} placing={part.sources.placing} />
            </div>
          )}
        </Card>
      )}
    </Space>
  )
}
