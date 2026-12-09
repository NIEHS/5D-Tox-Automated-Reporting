import type { AnchorHTMLAttributes } from 'react'

/**
 * A link that opens in a new tab: a page outside the application (PubChem, a
 * DOI, the Bookshelf, the API page) or a file to look at, so that the page a
 * person is working on stays where it is. The one spelling of
 * `target="_blank"` with the `rel` that keeps the opened page from reaching
 * back into this one.
 */
export function NewTab({ children, ...rest }: Omit<AnchorHTMLAttributes<HTMLAnchorElement>, 'target' | 'rel'>) {
  return (
    <a {...rest} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  )
}
