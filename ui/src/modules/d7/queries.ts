import { useQuery } from '@tanstack/react-query'
import type { ApiError } from '../../api/errors'
import { getValidation, type ValidationView } from '../../api/references'
import { studyKey } from '../../kit/useStudyState'

/** The page's read; under the study's key, so a verdict re-reads it with the study's state (the publish checks). */
export function validationKey(id: string) {
  return [...studyKey(id), 'reference-validation'] as const
}

export function useValidation(id: string | undefined) {
  return useQuery<ValidationView, ApiError>({
    queryKey: validationKey(id ?? ''),
    queryFn: ({ signal }) => getValidation(id as string, signal),
    enabled: Boolean(id),
  })
}
