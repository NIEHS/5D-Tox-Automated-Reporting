import { DownloadOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Descriptions, Space, Tag, Typography } from 'antd'
import { useState } from 'react'
import { Link } from 'react-router'
import { pinsPaths, type PinsView } from '../../api/pins'
import { SectionsChoice } from '../../kit/SectionsChoice'
import { sectionsChosen } from '../../kit/sectionsChosen'
import { moduleRoute } from '../../kit/modules'
import {
  DEFINITION_CURRENT,
  DEFINITION_FROM,
  DEFINITION_NAME,
  DEFINITION_SET,
  DEFINITION_TITLE,
  DEFINITION_WHY,
  SECTIONS_CREATE,
  SECTIONS_DOWNLOAD,
  SECTIONS_OPEN_REPORT,
  SECTIONS_SAVE,
  SECTIONS_TITLE,
  SECTIONS_UNDO,
  DRIFT_TITLE,
} from './words'

/** Which sections the report has: a person's statement, over the basic layout. */
export function Sections({
  view,
  busy,
  onSave,
}: {
  view: PinsView
  busy: boolean
  onSave: (sections: string[]) => void
}) {
  const sections = view.definition.sections!
  const saved = sectionsChosen(sections)
  const [ticked, setTicked] = useState(saved)
  const changed = ticked.join(' ') !== saved.join(' ')
  const allowed = sections.act.allowed
  return (
    <Card size="small" title={SECTIONS_TITLE} data-testid="definition-sections">
      <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
        <Typography.Text strong data-testid="sections-say">
          {sections.say}
        </Typography.Text>
        {!allowed && sections.act.say && (
          <Alert
            type="info"
            showIcon
            message={sections.act.say}
            action={
              sections.act.fix_study ? (
                <Link to={moduleRoute('M7', sections.act.fix_study) ?? '/studies'}>
                  <Button size="small">{SECTIONS_OPEN_REPORT}</Button>
                </Link>
              ) : undefined
            }
            data-testid="sections-not-allowed"
          />
        )}
        <SectionsChoice choices={sections} value={ticked} onChange={setTicked} disabled={!allowed || busy} />
        {sections.download && (
          <Space wrap>
            <Button icon={<DownloadOutlined aria-hidden />} href={pinsPaths.workbook(view.id)} download data-testid="definition-download">
              {SECTIONS_DOWNLOAD}
            </Button>
            <Typography.Text type="secondary">{sections.download.say}</Typography.Text>
          </Space>
        )}
        {allowed && (
          <Space wrap>
            <Button
              type="primary"
              disabled={!changed && sections.stated}
              loading={busy}
              onClick={() => onSave(ticked)}
              data-testid="save-sections"
            >
              {sections.stated ? SECTIONS_SAVE : SECTIONS_CREATE}
            </Button>
            {changed && (
              <Button disabled={busy} onClick={() => setTicked(saved)}>
                {SECTIONS_UNDO}
              </Button>
            )}
          </Space>
        )}
      </Space>
    </Card>
  )
}

export function Definition({
  view,
  busy,
  onSet,
}: {
  view: PinsView
  busy: string | null
  onSet: (mode: string) => void
}) {
  const definition = view.definition
  const act = view.acts.pin_definition
  return (
    <Card size="small" title={DEFINITION_TITLE} data-testid="definition">
      <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
        <Typography.Text type="secondary">{DEFINITION_WHY}</Typography.Text>
        <Descriptions
          size="small"
          column={1}
          items={[
            {
              key: 'name',
              label: DEFINITION_NAME,
              children: (
                <Space wrap>
                  <Typography.Text strong>{definition.title ?? definition.name}</Typography.Text>
                  {definition.title !== definition.name && (
                    <Typography.Text type="secondary" code>
                      {definition.name}
                    </Typography.Text>
                  )}
                </Space>
              ),
            },
            { key: 'from', label: DEFINITION_FROM, children: definition.source_say },
          ]}
        />
        <Typography.Text strong data-testid="definition-say">
          {definition.say}
        </Typography.Text>
        {definition.error && (
          <Alert
            type="error"
            showIcon
            message={definition.error.say ?? definition.error.message}
            data-testid="definition-error"
          />
        )}
        {definition.drift && (
          <Alert type="warning" showIcon message={DRIFT_TITLE} description={definition.drift} data-testid="definition-drift" />
        )}
        {!act.allowed && act.say && <Alert type="info" showIcon message={act.say} data-testid="definition-not-allowed" />}
        {definition.modes.map((one) => (
          <Card size="small" type="inner" key={one.mode} data-testid={`definition-${one.mode}`}>
            <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
              <Space wrap>
                <Typography.Text strong>{one.label}</Typography.Text>
                {one.current && <Tag color="success">{DEFINITION_CURRENT}</Tag>}
              </Space>
              <Typography.Text type="secondary">{one.say}</Typography.Text>
              <Button
                disabled={!act.allowed || one.current}
                loading={busy === `definition-${one.mode}`}
                onClick={() => onSet(one.mode)}
                data-testid={`set-definition-${one.mode}`}
              >
                {DEFINITION_SET}
              </Button>
            </Space>
          </Card>
        ))}
      </Space>
    </Card>
  )
}
