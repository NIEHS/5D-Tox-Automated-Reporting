import type { ApiError } from '../../api/errors'

/** The id of the study that exists already, when a refusal names one (`details.existing_id`). */
export function existingIdOf(err: ApiError): string | null {
  const v = err.details.existing_id
  return typeof v === 'string' ? v : null
}
