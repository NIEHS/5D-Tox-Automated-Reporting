import { Card, Checkbox, Input, InputNumber, Select, Space, Typography } from 'antd'
import type { CreationFacts, FactsAtCreation as Stated } from '../../api/types'

/**
 * The study facts asked when a study is created (the maintainer, 2026-12-02:
 * the facts come first). The species are what the report covers: one is one
 * study, two a report over a study per species, so nothing is chosen for the
 * person and nothing is taken from a published report. Each species has its
 * strain; the rest are the facts the studies share. Only the species are
 * needed now. What is asked, and the allowed values, are the backend's
 * (creation-check `facts`).
 */

export function FactsAtCreation({
  asked,
  value,
  onChange,
  disabled,
}: {
  asked: CreationFacts
  value: Stated
  onChange: (next: Stated) => void
  disabled?: boolean
}) {
  const chosen = asked.species.filter((s) => value.species.includes(s.key))
  return (
    <Card title="Study facts" size="small" data-testid="facts-at-creation">
      <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
        <div>
          <Typography.Text strong id="creation-species">
            Species
          </Typography.Text>
          <div>
            <Checkbox.Group
              aria-labelledby="creation-species"
              disabled={disabled}
              value={value.species}
              options={asked.species.map((s) => ({ value: s.key, label: s.label }))}
              onChange={(keys) =>
                // kept in the order the backend lists them, whatever order they were ticked in
                onChange({ ...value, species: asked.species.map((s) => s.key).filter((k) => keys.includes(k)) })
              }
            />
          </div>
          <Typography.Text type="secondary">{asked.species_say}</Typography.Text>
          {value.species.length === 0 && (
            <div>
              <Typography.Text type="warning" data-testid="species-needed">
                Choose at least one species.
              </Typography.Text>
            </div>
          )}
        </div>

        {chosen.map((s) => {
          const labelId = `creation-strain-${s.key}`
          return (
            <div key={s.key} data-testid={`strain-${s.key}`}>
              <Typography.Text strong id={labelId}>
                Strain of the {s.label.toLowerCase()} study
              </Typography.Text>
              <div>
                <Select
                  aria-labelledby={labelId}
                  style={{ minWidth: 280 }}
                  allowClear
                  disabled={disabled}
                  placeholder="Not stated"
                  value={
                    s.strains.find(
                      (c) => c.strain === value.strains[s.key] && (c.designation ?? null) === (value.designations?.[s.key] ?? null),
                    )?.label
                  }
                  options={s.strains.map((c) => ({ value: c.label, label: c.label }))}
                  onChange={(label: string | undefined) => {
                    // one choice states both: the strain, and its supplier designation when it has one
                    const picked = s.strains.find((c) => c.label === label)
                    onChange({
                      ...value,
                      strains: { ...value.strains, [s.key]: picked?.strain ?? null },
                      designations: { ...value.designations, [s.key]: picked?.designation ?? null },
                    })
                  }}
                />
              </div>
            </div>
          )
        })}

        <Typography.Text type="secondary">{asked.fields_say}</Typography.Text>
        {asked.fields.map((f) => {
          const labelId = `creation-fact-${f.key}`
          const held = value.fields[f.key]
          const set = (v: string | number | null) => onChange({ ...value, fields: { ...value.fields, [f.key]: v } })
          return (
            <div key={f.key} data-testid={`fill-${f.key}`}>
              <Typography.Text strong id={labelId}>
                {f.label}
              </Typography.Text>
              <div>
                {f.kind === 'choice' ? (
                  <Select
                    aria-labelledby={labelId}
                    style={{ minWidth: 280 }}
                    allowClear
                    disabled={disabled}
                    placeholder="Not stated"
                    value={held ?? undefined}
                    options={(f.allowed ?? []).map((v) => ({ value: v, label: String(v) }))}
                    onChange={(v: string | number | undefined) => set(v ?? null)}
                  />
                ) : f.kind === 'number' ? (
                  <InputNumber
                    aria-labelledby={labelId}
                    min={1}
                    max={365}
                    precision={0}
                    disabled={disabled}
                    placeholder="Not stated"
                    value={typeof held === 'number' ? held : null}
                    onChange={(v) => set(v)}
                  />
                ) : (
                  <Input
                    aria-labelledby={labelId}
                    style={{ maxWidth: 280 }}
                    disabled={disabled}
                    placeholder="Not stated"
                    value={held === null || held === undefined ? '' : String(held)}
                    onChange={(e) => set(e.target.value || null)}
                  />
                )}
              </div>
              <Typography.Text type="secondary">{f.help}</Typography.Text>
            </div>
          )
        })}
      </Space>
    </Card>
  )
}
