import { useQuery } from '@tanstack/react-query'
import { getCrawlPage, getQuery, type CrawlPageView, type QueryView } from '../../api/crawl'
import type { ApiError } from '../../api/errors'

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
