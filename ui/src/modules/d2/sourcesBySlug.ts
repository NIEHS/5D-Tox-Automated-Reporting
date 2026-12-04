import type { ReferenceEntry } from '../../api/demoWriting'

/** A part's sources by the name text cites each by: its slug, and for a paper offered to a model its token ("P2"). */
export function sourcesBySlug(entries: ReferenceEntry[] | undefined): Map<string, ReferenceEntry> {
  const out = new Map<string, ReferenceEntry>()
  for (const e of entries ?? []) {
    if (e.slug) out.set(e.slug, e)
    if (e.token) out.set(e.token, e)
  }
  return out
}
