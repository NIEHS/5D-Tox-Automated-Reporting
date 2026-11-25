import { Alert, Card, Radio, Space, Typography } from 'antd'
import type { Coverage, CoverageChoice } from '../../api/types'

/**
 * "What the report covers" (the maintainer, 2026-11-25: chosen at creation).
 * A report is one study, or a report over several studies with one member
 * study per species; for the second the create makes the report and its
 * member studies together. The choices, their words and the one the
 * chemical's own report definition is written for are the backend's
 * (creation-check `coverage`); nothing is chosen for the person unless that
 * definition says which.
 */

/** The choice in force: the person's, else the one the definition is written for, else none. */
export function coverageChoice(coverage: Coverage | undefined, picked: string | null): CoverageChoice | null {
  if (!coverage) return null
  const key = picked ?? coverage.expects
  return coverage.choices.find((one) => one.key === key) ?? null
}

export function CoverageCard({
  coverage,
  picked,
  onPick,
  disabled,
}: {
  coverage: Coverage
  picked: string | null
  onPick: (key: string) => void
  disabled?: boolean
}) {
  const chosen = coverageChoice(coverage, picked)
  return (
    <Card title="What the report covers" size="small" data-testid="coverage">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        {coverage.expects_say && <Alert type="info" showIcon title={coverage.expects_say} data-testid="coverage-expects" />}
        <Radio.Group
          value={chosen?.key ?? null}
          onChange={(e) => onPick(String(e.target.value))}
          disabled={disabled}
          aria-label="What the report covers"
        >
          <Space orientation="vertical" size="small">
            {coverage.choices.map((one) => (
              <Radio key={one.key} value={one.key} data-testid={`coverage-${one.key}`}>
                <Space orientation="vertical" size={0}>
                  <Typography.Text strong>{one.label}</Typography.Text>
                  <Typography.Text type="secondary">{one.say}</Typography.Text>
                </Space>
              </Radio>
            ))}
          </Space>
        </Radio.Group>
        {!chosen && (
          <Typography.Text type="warning" data-testid="coverage-needed">
            Choose one before the study is created. It is not changed afterwards.
          </Typography.Text>
        )}
      </Space>
    </Card>
  )
}
