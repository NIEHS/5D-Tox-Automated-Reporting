import type { Coverage, CoverageChoice } from '../../api/types'

/** The choice in force: the person's, else the one the definition is written for, else none. */
export function coverageChoice(coverage: Coverage | undefined, picked: string | null): CoverageChoice | null {
  if (!coverage) return null
  const key = picked ?? coverage.expects
  return coverage.choices.find((one) => one.key === key) ?? null
}
