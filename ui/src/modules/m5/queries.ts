import { useQuery } from '@tanstack/react-query'
import type { ApiError } from '../../api/errors'
import { getPins, type PinsView } from '../../api/pins'
import { studyKey } from '../../kit/useStudyState'

/**
 * The Method and report definition page's read. Its key is under the study's
 * key, so a choice made here re-reads it with the study's state.
 */

export function pinsKey(id: string) {
  return [...studyKey(id), 'pins'] as const
}

export function usePins(id: string | undefined) {
  return useQuery<PinsView, ApiError>({
    queryKey: pinsKey(id ?? ''),
    queryFn: ({ signal }) => getPins(id as string, signal),
    enabled: Boolean(id),
  })
}
