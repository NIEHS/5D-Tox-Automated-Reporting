import { Checkbox, Space, Tag, Typography } from 'antd'
import type { DefinitionChoices } from '../api/types'
import { sectionsAfter } from './sectionsChosen'

/**
 * Which sections a report has (the maintainer, 2026-12-02: a report's
 * definition is created by a person, from the basic layout and nothing else).
 * What can be ticked, where each prints, and what the basic layout has are the
 * backend's (document_model.session_definition, served as `definition` by the
 * creation check and as `definition.sections` by the Report definition page).
 * A part within a section goes with it: unticking the section unticks its
 * parts, ticking a part ticks its section.
 */
export function SectionsChoice({
  choices,
  value,
  onChange,
  disabled,
}: {
  choices: DefinitionChoices
  value: string[]
  onChange: (next: string[]) => void
  disabled?: boolean
}) {
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }} data-testid="sections-choice">
      <Typography.Text>{choices.layout_say}</Typography.Text>
      <Typography.Text type="secondary">{choices.choose_say}</Typography.Text>
      {choices.groups.map((group) => (
        <div key={group.key} data-testid={`sections-${group.key}`}>
          <Typography.Text strong>{group.title}</Typography.Text>
          {group.sections.length === 0 && (
            <div>
              <Typography.Text type="secondary">None on offer.</Typography.Text>
            </div>
          )}
          {group.sections.map((s) => (
            <div key={s.id} style={{ paddingInlineStart: s.parent ? 24 : 0 }}>
              <Checkbox
                disabled={disabled}
                checked={value.includes(s.id)}
                onChange={(e) => onChange(sectionsAfter(choices, value, s.id, e.target.checked))}
                data-testid={`section-${s.id}`}
              >
                {s.title}
              </Checkbox>
              {s.basic && <Tag>Basic layout</Tag>}
              {s.note && <Typography.Text type="secondary">{s.note}</Typography.Text>}
            </div>
          ))}
        </div>
      ))}
    </Space>
  )
}
