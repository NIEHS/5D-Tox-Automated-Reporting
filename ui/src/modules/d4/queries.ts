import { useQuery } from '@tanstack/react-query'
import type { ApiError } from '../../api/errors'
import { getHandoff, type HandoffView } from '../../api/handoff'
import { studyKey } from '../../kit/useStudyState'

/** The Word and Overleaf page's read; under the study's key, so a hand-out re-reads it with the study's state. */
export function handoffKey(id: string) {
  return [...studyKey(id), 'handoff'] as const
}

export function useHandoff(id: string | undefined) {
  return useQuery<HandoffView, ApiError>({
    queryKey: handoffKey(id ?? ''),
    queryFn: ({ signal }) => getHandoff(id as string, signal),
    enabled: Boolean(id),
  })
}
