import { useQuery } from '@tanstack/react-query'
import { getDataReview, type DataReview } from '../../api/dataReview'
import type { ApiError } from '../../api/errors'
import { studyKey } from '../../kit/useStudyState'

/** The Data review page's read; under the study's key, so it is read again when the study changes. */
export function useDataReview(id: string | undefined) {
  return useQuery<DataReview, ApiError>({
    queryKey: [...studyKey(id ?? ''), 'data-review'],
    queryFn: ({ signal }) => getDataReview(id as string, signal),
    enabled: Boolean(id),
  })
}
