import { useEffect } from 'react'

const BASE_TITLE = 'ASDE — Assessed Synthetic Data Exchange'

export function useDocumentTitle(title?: string): void {
  useEffect(() => {
    document.title = title ? `${title} · ASDE` : BASE_TITLE
  }, [title])
}
