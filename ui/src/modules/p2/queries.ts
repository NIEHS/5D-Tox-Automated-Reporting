import { useQuery } from '@tanstack/react-query'
import type { ApiError } from '../../api/errors'
import { getImpact, type ImpactView } from '../../api/impact'
import { studyKey } from '../../kit/useStudyState'

/** The page's read; under the study's key, so it is read again when the study changes. */
export function useImpact(id: string | undefined) {
  return useQuery<ImpactView, ApiError>({
    queryKey: [...studyKey(id ?? ''), 'impact'],
    queryFn: ({ signal }) => getImpact(id as string, signal),
    enabled: Boolean(id),
  })
}
