import { useQuery } from '@tanstack/react-query'
import type { ApiError } from '../../api/errors'
import { getPeople, getResponsibilities, type PeopleState, type Responsibilities } from '../../api/people'
import { studyKey } from '../../kit/useStudyState'

export const PEOPLE_KEY = ['people'] as const

/** Who is on the list of people, and who the server takes this browser to be. Asked once per page load and after a change. */
export function usePeople() {
  return useQuery<PeopleState, ApiError>({
    queryKey: PEOPLE_KEY,
    queryFn: ({ signal }) => getPeople(signal),
    staleTime: 60_000,
  })
}

/** under the study's key, so any act on the study re-reads who did what */
export function responsibilitiesKey(id: string) {
  return [...studyKey(id), 'responsibilities'] as const
}

export function useResponsibilities(id: string | undefined) {
  return useQuery<Responsibilities, ApiError>({
    queryKey: responsibilitiesKey(id ?? ''),
    queryFn: ({ signal }) => getResponsibilities(id as string, signal),
    enabled: Boolean(id),
  })
}
