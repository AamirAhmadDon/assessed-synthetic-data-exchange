import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router'

import { ErrorState } from '@/components/common/ErrorState'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ApiError } from '@/lib/api/errors'

interface DatasetLoadErrorProps {
  error: unknown
  contextLabel?: string
  onRetry: () => void
  backTo: string
  backLabel: string
}

export function DatasetLoadError({
  error,
  contextLabel = 'dataset',
  onRetry,
  backTo,
  backLabel,
}: DatasetLoadErrorProps) {
  const status = error instanceof ApiError ? error.status : null
  const message =
    error instanceof ApiError
      ? error.message
      : error instanceof Error && error.message.trim()
        ? error.message
        : 'The request could not be completed.'

  const title =
    status === 404
      ? `${contextLabel.charAt(0).toUpperCase()}${contextLabel.slice(1)} not found`
      : status === 403
        ? 'Access denied'
        : `Could not load ${contextLabel}`

  const description =
    status === 404
      ? `This ${contextLabel} does not exist or is not available to your account.`
      : status === 403
        ? `You do not have permission to access this ${contextLabel}.`
        : message

  return (
    <Card>
      <div className="space-y-4 p-5 sm:p-6">
        <ErrorState
          title={title}
          description={description}
          onRetry={onRetry}
          retryLabel="Try again"
        />
        <Button variant="secondary" asChild>
          <Link to={backTo}>
            <ArrowLeft aria-hidden="true" className="h-4 w-4" />
            {backLabel}
          </Link>
        </Button>
      </div>
    </Card>
  )
}
