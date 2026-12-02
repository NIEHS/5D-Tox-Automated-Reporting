import { useQuery } from '@tanstack/react-query'
import type { ApiError } from '../../api/errors'
import { getDeliverables, type DeliverablesView } from '../../api/preview'
import { studyKey } from '../../kit/useStudyState'

/** The Preview and downloads page's read; under the study's key, so it is read again when the study changes. */
export function deliverablesKey(id: string) {
  return [...studyKey(id), 'deliverables'] as const
}

export function useDeliverables(id: string | undefined) {
  return useQuery<DeliverablesView, ApiError>({
    queryKey: deliverablesKey(id ?? ''),
    queryFn: ({ signal }) => getDeliverables(id as string, signal),
    enabled: Boolean(id),
  })
}
