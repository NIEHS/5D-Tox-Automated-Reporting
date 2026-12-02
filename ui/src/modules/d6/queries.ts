import { useQuery } from '@tanstack/react-query'
import { getBookshelfPage, type BookshelfPageView } from '../../api/bookshelfPage'
import type { ApiError } from '../../api/errors'
import { studyKey } from '../../kit/useStudyState'

/** The Bookshelf page's read; under the study's key, so it is read again when the study changes. */
export function useBookshelfPage(id: string | undefined) {
  return useQuery<BookshelfPageView, ApiError>({
    queryKey: [...studyKey(id ?? ''), 'bookshelf-page'],
    queryFn: ({ signal }) => getBookshelfPage(id as string, signal),
    enabled: Boolean(id),
  })
}
