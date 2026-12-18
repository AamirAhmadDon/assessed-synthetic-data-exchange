import { ChevronLeft, ChevronRight } from 'lucide-react'

import { Button } from '@/components/ui/button'

interface PaginationControlsProps {
  page: number
  hasPrevious: boolean
  hasNext: boolean
  onPageChange: (page: number) => void
  isLoading?: boolean
  ariaLabel?: string
}

export function PaginationControls({
  page,
  hasPrevious,
  hasNext,
  onPageChange,
  isLoading = false,
  ariaLabel = 'Pagination',
}: PaginationControlsProps) {
  const previousDisabled = !hasPrevious || isLoading || page <= 1
  const nextDisabled = !hasNext || isLoading

  return (
    <nav
      aria-label={ariaLabel}
      className="flex items-center justify-between gap-3 border-t border-asde-border px-4 py-3 sm:px-6"
    >
      <Button
        type="button"
        variant="secondary"
        size="sm"
        onClick={() => onPageChange(page - 1)}
        disabled={previousDisabled}
      >
        <ChevronLeft aria-hidden="true" className="h-4 w-4" />
        Previous
      </Button>
      <span className="text-xs font-medium text-asde-muted-strong">
        Page {page}
      </span>
      <Button
        type="button"
        variant="secondary"
        size="sm"
        onClick={() => onPageChange(page + 1)}
        disabled={nextDisabled}
      >
        Next
        <ChevronRight aria-hidden="true" className="h-4 w-4" />
      </Button>
    </nav>
  )
}
