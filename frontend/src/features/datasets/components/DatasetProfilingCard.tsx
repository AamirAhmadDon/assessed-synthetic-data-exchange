import { ArrowRight, RefreshCw } from 'lucide-react'
import { Link } from 'react-router'

import { ErrorState } from '@/components/common/ErrorState'
import { LoadingIndicator } from '@/components/common/LoadingIndicator'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { useLatestProfileQuery } from '@/features/profiling/hooks/useLatestProfileQuery'
import { isNotFoundError } from '@/features/profiling/lib/profilingErrors'
import {
  formatDateTime,
  formatNumber,
  formatPercentage,
} from '@/lib/format'

import { getDatasetErrorMessage } from '../lib/datasetErrors'
import type { Dataset } from '../types/dataset'
import { ProfileStatusBadge } from './DatasetStatusBadges'

interface DatasetProfilingCardProps {
  dataset: Dataset
}

function SummaryItem({
  label,
  value,
  hint,
}: {
  label: string
  value: string
  hint?: string
}) {
  return (
    <div className="rounded-md border border-asde-border bg-asde-surface px-3.5 py-3">
      <dt className="text-xs font-medium uppercase tracking-[0.08em] text-asde-muted-strong">
        {label}
      </dt>
      <dd className="mt-1.5 text-base font-semibold text-asde-ink">{value}</dd>
      {hint ? (
        <p className="mt-0.5 text-xs leading-5 text-asde-muted-strong">
          {hint}
        </p>
      ) : null}
    </div>
  )
}

export function DatasetProfilingCard({ dataset }: DatasetProfilingCardProps) {
  const reportQuery = useLatestProfileQuery(dataset.id)
  const isNoReport = reportQuery.isError && isNotFoundError(reportQuery.error)
  const report = reportQuery.data
  const profilingPath = `/profiling/${encodeURIComponent(dataset.id)}`

  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
        <div className="space-y-1.5">
          <CardTitle>Profiling summary</CardTitle>
          <CardDescription>
            Latest persisted profiling report for this dataset. Uploads are
            profiled automatically after validation; manual re-profiling is
            available in the profiling workspace.
          </CardDescription>
        </div>
        <ProfileStatusBadge
          status={dataset.profile_status}
          label={dataset.profile_status_display}
        />
      </CardHeader>
      <CardContent className="space-y-4">
        {dataset.profile_status === 'failed' && dataset.profile_error ? (
          <div
            role="alert"
            className="rounded-md border border-asde-warning/25 bg-asde-warning-soft/60 px-3.5 py-3 text-sm leading-5 text-asde-charcoal"
          >
            <p className="font-semibold text-asde-ink">
              The latest profiling attempt failed
            </p>
            <p className="mt-1">{dataset.profile_error}</p>
          </div>
        ) : null}

        {reportQuery.isPending ? (
          <div className="flex min-h-[96px] items-center justify-center rounded-md border border-asde-border bg-asde-surface px-4 py-4">
            <LoadingIndicator label="Loading profiling report..." showLabel />
          </div>
        ) : reportQuery.isError && !isNoReport ? (
          <ErrorState
            title="Could not load profiling report"
            description={getDatasetErrorMessage(
              reportQuery.error,
              'The profiling report could not be loaded. Please try again.',
            )}
            onRetry={() => {
              void reportQuery.refetch()
            }}
          />
        ) : report ? (
          <>
            <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <SummaryItem
                label="Completeness"
                value={formatPercentage(
                  report.quality_report.completeness_percentage,
                )}
                hint={`${formatNumber(report.summary.total_missing_values)} missing cells (${formatPercentage(report.summary.missing_value_percentage)})`}
              />
              <SummaryItem
                label="Duplicate rows"
                value={formatNumber(report.summary.duplicate_record_count)}
                hint={`${formatPercentage(report.summary.duplicate_percentage)} of records`}
              />
              <SummaryItem
                label="Columns profiled"
                value={formatNumber(report.summary.total_columns)}
                hint={`${formatNumber(report.summary.total_records)} records`}
              />
              <SummaryItem
                label="Report generated"
                value={formatDateTime(report.created_at)}
                hint={`Engine ${report.engine_version}`}
              />
            </dl>
            <div className="flex flex-wrap items-center gap-2">
              <Button asChild variant="secondary" size="sm">
                <Link to={profilingPath}>
                  View full profiling report
                  <ArrowRight aria-hidden="true" className="h-3.5 w-3.5" />
                </Link>
              </Button>
            </div>
          </>
        ) : (
          <div className="space-y-3 rounded-md border border-asde-border bg-asde-surface px-4 py-4">
            <div className="flex items-start gap-3">
              <RefreshCw
                aria-hidden="true"
                className="mt-0.5 h-4 w-4 shrink-0 text-asde-copper-strong"
              />
              <div className="space-y-1">
                <p className="text-sm font-semibold text-asde-ink">
                  No profiling report is available yet
                </p>
                <p className="text-sm leading-5 text-asde-muted-strong">
                  The backend profiling endpoint validates the dataset first if
                  needed, then creates and stores a report synchronously. Open
                  the profiling workspace to run profiling.
                </p>
              </div>
            </div>
            <Button asChild variant="secondary" size="sm">
              <Link to={profilingPath}>
                Open profiling workspace
                <ArrowRight aria-hidden="true" className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
