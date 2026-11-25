import { useQuery } from '@tanstack/react-query'
import type { ApiError } from '../../api/errors'
import { getFacts, type FactsView } from '../../api/facts'
import { studyKey } from '../../kit/useStudyState'

/**
 * The Study facts page's read. Its key is under the study's key, so bringing
 * a file in or checking the files re-reads it too.
 */

export function factsKey(id: string) {
  return [...studyKey(id), 'facts'] as const
}

export function useFacts(id: string | undefined) {
  return useQuery<FactsView, ApiError>({
    queryKey: factsKey(id ?? ''),
    queryFn: ({ signal }) => getFacts(id as string, signal),
    enabled: Boolean(id),
  })
}
