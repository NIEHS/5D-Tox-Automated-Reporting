import { useState } from 'react'
import { ApiError } from '../api/errors'
import { useInvalidateStudy } from './useStudyState'

/**
 * The acts of a page, one at a time: which one is running, the refusal the
 * last one ended in, and the study re-read after each, whether it went
 * through or was refused (a refusal can follow a change made elsewhere).
 *
 * `run(key, perform)` resolves to whether the act went through. `key` names
 * the act while it runs, so a page with several buttons can show which one
 * is busy. An error that is not the backend's refusal is not this hook's to
 * show: it is thrown on.
 */
export function useAct(studyId: string) {
  const invalidate = useInvalidateStudy()
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<ApiError | null>(null)

  async function run(key: string, perform: () => Promise<unknown>): Promise<boolean> {
    setBusy(key)
    setError(null)
    try {
      await perform()
      return true
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setError(err)
      return false
    } finally {
      setBusy(null)
      void invalidate(studyId)
    }
  }

  return { busy, error, run, clear: () => setError(null) }
}
