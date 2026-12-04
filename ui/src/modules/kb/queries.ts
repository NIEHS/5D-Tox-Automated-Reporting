import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { getCrawlPage, getQuery, type CrawlPageView, type QueryView } from '../../api/crawl'
import type { ApiError } from '../../api/errors'
import {
  getKbComparison,
  getKbOverview,
  getKbPaper,
  getKbPapers,
  type KbComparison,
  type KbOverview,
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
