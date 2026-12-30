import { useQuery } from '@tanstack/react-query'
import type { ApiError } from '../../api/errors'
import { getManagedPeople, getPeople, getResponsibilities, type ManagedPeople, type PeopleState, type Responsibilities } from '../../api/people'
import { studyKey } from '../../kit/useStudyState'

export const PEOPLE_KEY = ['people'] as const

/** Who is on the list of people, and who the server takes this browser to be. Asked once per page load and after a change. */
export function usePeople() {
  return useQuery<PeopleState, ApiError>({
    queryKey: PEOPLE_KEY,
    queryFn: ({ signal }) => getPeople(signal),
    staleTime: 60_000,
    // a person who sees nothing is waiting for a role: looked for again every half minute
    refetchInterval: (query) => (query.state.data?.reading?.allowed === false ? 30_000 : false),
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

/** under the people's key, so a change to the list re-reads it */
export const MANAGED_KEY = [...PEOPLE_KEY, 'managed'] as const

/** Everyone on the list with what the studies record of each: the page that manages them. */
export function useManagedPeople() {
  return useQuery<ManagedPeople, ApiError>({ queryKey: MANAGED_KEY, queryFn: ({ signal }) => getManagedPeople(signal) })
}
