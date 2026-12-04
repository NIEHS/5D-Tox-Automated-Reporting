import type { ReferenceEntry } from '../../api/demoWriting'

/** A part's sources by the name text cites each by. */
export function sourcesBySlug(entries: ReferenceEntry[] | undefined): Map<string, ReferenceEntry> {
  return new Map((entries ?? []).filter((e) => e.slug).map((e) => [e.slug as string, e]))
}
