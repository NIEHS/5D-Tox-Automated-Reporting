import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { getCrawlPage, getQuery, type CrawlPageView, type QueryView } from '../../api/crawl'
import type { ApiError } from '../../api/errors'
import {
  getKbClaims,
  getKbComparison,
  getKbFacets,
  getKbGoMap,
  getKbGoTerm,
  getKbGrid,
  getKbOverview,
  getKbPaper,
  getKbPapers,
  getKbValue,
  type ClaimFilters,
  type ClaimPage,
  type GridAsk,
  type KbComparison,
  type KbFacets,
  type KbGoMap,
  type KbGoTerm,
  type KbGrid,
  type KbOverview,
  type KbValue,
  type PaperDetail,
  type PaperFilters,
  type PaperPage,
} from '../../api/kbBrowse'

/** Everything the Crawl queries pages read is under this key: an act re-reads all of it. */
export const crawlKey = ['crawl'] as const

export function crawlQueryKey(name: string) {
  return [...crawlKey, 'query', name] as const
}

/** How often a page asks again while a crawl is running. */
export const POLL_MS = 5000

/** Every query and every knowledge base; asked again every few seconds while a crawl runs. */
export function useCrawlPage() {
  return useQuery<CrawlPageView, ApiError>({
    queryKey: [...crawlKey, 'page'],
    queryFn: ({ signal }) => getCrawlPage(signal),
    refetchInterval: (q) => (q.state.data?.running ? POLL_MS : false),
  })
}

/** One query; asked again every few seconds while a crawl of it runs. */
export function useCrawlQuery(name: string) {
  return useQuery<QueryView, ApiError>({
    queryKey: crawlQueryKey(name),
    queryFn: ({ signal }) => getQuery(name, signal),
    enabled: Boolean(name),
    refetchInterval: (q) => (q.state.data?.running ? POLL_MS : false),
  })
}

// ---------------------------------------------------------------------------
// Looking at a knowledge base
// ---------------------------------------------------------------------------

/** A finished knowledge base never changes, so what is read of it is kept for the visit. */
const KEPT = { staleTime: 10 * 60 * 1000 }

export function useKbOverview(kb: string) {
  return useQuery<KbOverview, ApiError>({
    queryKey: [...crawlKey, 'kb', kb, 'overview'],
    queryFn: ({ signal }) => getKbOverview(kb, signal),
    enabled: Boolean(kb),
    ...KEPT,
  })
}

export function useKbPapers(kb: string, filters: PaperFilters, enabled: boolean) {
  return useQuery<PaperPage, ApiError>({
    queryKey: [...crawlKey, 'kb', kb, 'papers', filters],
    queryFn: ({ signal }) => getKbPapers(kb, filters, signal),
    enabled,
    placeholderData: keepPreviousData,
    ...KEPT,
  })
}

export function useKbPaper(kb: string, id: string | null) {
  return useQuery<PaperDetail, ApiError>({
    queryKey: [...crawlKey, 'kb', kb, 'paper', id],
    queryFn: ({ signal }) => getKbPaper(kb, id as string, signal),
    enabled: Boolean(id),
    ...KEPT,
  })
}

export function useKbComparison(kb: string, other: string | null) {
  return useQuery<KbComparison, ApiError>({
    queryKey: [...crawlKey, 'kb', kb, 'compare', other],
    queryFn: ({ signal }) => getKbComparison(kb, other as string, signal),
    enabled: Boolean(other),
    ...KEPT,
  })
}

/** The counts beside the paper list's filters, under the filters in force. */
export function useKbFacets(kb: string, filters: PaperFilters, enabled: boolean) {
  return useQuery<KbFacets, ApiError>({
    queryKey: [...crawlKey, 'kb', kb, 'facets', filters],
    queryFn: ({ signal }) => getKbFacets(kb, filters, signal),
    enabled,
    placeholderData: keepPreviousData,
    ...KEPT,
  })
}

export function useKbClaims(kb: string, filters: ClaimFilters, enabled: boolean) {
  return useQuery<ClaimPage, ApiError>({
    queryKey: [...crawlKey, 'kb', kb, 'claims', filters],
    queryFn: ({ signal }) => getKbClaims(kb, filters, signal),
    enabled,
    placeholderData: keepPreviousData,
    ...KEPT,
  })
}

export function useKbValue(kb: string, field: string | null, value: string | null) {
  return useQuery<KbValue, ApiError>({
    queryKey: [...crawlKey, 'kb', kb, 'value', field, value],
    queryFn: ({ signal }) => getKbValue(kb, field as string, value as string, signal),
    enabled: Boolean(field && value),
    ...KEPT,
  })
}

export function useKbGrid(kb: string, ask: GridAsk, enabled: boolean) {
  return useQuery<KbGrid, ApiError>({
    queryKey: [...crawlKey, 'kb', kb, 'grid', ask],
    queryFn: ({ signal }) => getKbGrid(kb, ask, signal),
    enabled,
    placeholderData: keepPreviousData,
    ...KEPT,
  })
}

export function useKbGoMap(kb: string, enabled: boolean) {
  return useQuery<KbGoMap, ApiError>({
    queryKey: [...crawlKey, 'kb', kb, 'go-map'],
    queryFn: ({ signal }) => getKbGoMap(kb, signal),
    enabled,
    ...KEPT,
  })
}

export function useKbGoTerm(kb: string, goId: string | null) {
  return useQuery<KbGoTerm, ApiError>({
    queryKey: [...crawlKey, 'kb', kb, 'go-term', goId],
    queryFn: ({ signal }) => getKbGoTerm(kb, goId as string, signal),
    enabled: Boolean(goId),
    ...KEPT,
  })
}
