import { useQuery } from '@tanstack/react-query'
import type { ApiError } from '../../api/errors'
import { getReportDetails, type ReportDetailsView } from '../../api/setup'
import { studyKey } from '../../kit/useStudyState'

/** The Report setup page's read; under the study's key, so a save re-reads it with the study's state. */
export function reportDetailsKey(id: string) {
  return [...studyKey(id), 'report-details'] as const
}

export function useReportDetails(id: string | undefined) {
  return useQuery<ReportDetailsView, ApiError>({
    queryKey: reportDetailsKey(id ?? ''),
    queryFn: ({ signal }) => getReportDetails(id as string, signal),
    enabled: Boolean(id),
  })
}
