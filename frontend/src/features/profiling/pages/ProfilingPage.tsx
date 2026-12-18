import { BarChart3, Database, RefreshCw } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'

import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { LoadingIndicator } from '@/components/common/LoadingIndicator'
import { PageHeader } from '@/components/common/PageHeader'
import { PaginationControls } from '@/components/common/PaginationControls'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { DATASET_PAGE_SIZE } from '@/config/env'
import { useDatasetsQuery } from '@/features/datasets/hooks/useDatasetsQuery'
import {
  ProfileStatusBadge,
  ValidationStatusBadge,
} from '@/features/datasets/components/DatasetStatusBadges'
import { getDatasetErrorMessage, getDatasetErrorStatus } from '@/features/datasets/lib/datasetErrors'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { formatDate, formatNumber } from '@/lib/format'
import { parsePageParam } from '@/lib/pagination'

function getProfileActionLabel(profileStatus: string): string {
  switch (profileStatus) {
    case 'completed':
      return 'View report'
    case 'failed':
      return 'Open & retry'
    case 'not_profiled':
      return 'Run profiling'
    default:
      return 'Open report'
  }
}

export function ProfilingPage() {
  useDocumentTitle('Profiling')
  const [searchParams, setSearchParams] = useSearchParams()
  const page = parsePageParam(searchParams.get('page'))
  const datasetsQuery = useDatasetsQuery(page)

  const setPage = (nextPage: number) => {
    if (nextPage <= 1) {
      setSearchParams({})
    } else {
      setSearchParams({ page: String(nextPage) })
    }
  }

  const data = datasetsQuery.data
  const results = data?.results ?? []
  const isOutOfRangePage =
    datasetsQuery.isError &&
    getDatasetErrorStatus(datasetsQuery.error) === 404 &&
    page > 1
  const errorTitle = isOutOfRangePage
    ? 'This dataset page is not available'
    : 'Could not load datasets'
  const errorDescription = isOutOfRangePage
    ? 'The requested dataset page does not exist. Return to the first page to review available datasets.'
    : getDatasetErrorMessage(
        datasetsQuery.error,
        'Datasets could not be loaded. Check your connection and try again.',
      )

  const rangeStart =
    data && data.count > 0 ? (page - 1) * DATASET_PAGE_SIZE + 1 : 0
  const rangeEnd =
    data && results.length > 0 ? rangeStart + results.length - 1 : 0

  return (
    <div className="space-y-6">
      <PageHeader
        title="Profiling"
        description="Open the latest persisted profiling report for a dataset or run synchronous profiling on the backend. Reports include summary statistics, quality findings, column statistics and sensitive-data candidates."
        breadcrumbs={[
          { label: 'Overview', to: '/overview' },
          { label: 'Profiling' },
        ]}
        actions={
          <>
            <Button
              variant="secondary"
              onClick={() => {
                void datasetsQuery.refetch()
              }}
              isLoading={datasetsQuery.isFetching && !datasetsQuery.isPending}
              loadingText="Refreshing..."
            >
              <RefreshCw aria-hidden="true" className="h-3.5 w-3.5" />
              Refresh
            </Button>
            <Button variant="secondary" asChild>
              <Link to="/datasets">
                <Database aria-hidden="true" className="h-4 w-4" />
                Manage datasets
              </Link>
            </Button>
          </>
        }
      />

      {datasetsQuery.isPending ? (
        <Card>
          <CardContent className="flex min-h-[220px] items-center justify-center p-6">
            <LoadingIndicator label="Loading datasets for profiling..." showLabel />
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {datasetsQuery.isError ? (
            <div className="space-y-3">
              <ErrorState
                title={errorTitle}
                description={errorDescription}
                onRetry={() => {
                  void datasetsQuery.refetch()
                }}
              />
              {isOutOfRangePage ? (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setPage(1)}
                >
                  Go to first page
                </Button>
              ) : null}
            </div>
          ) : null}

          {datasetsQuery.isFetching && !datasetsQuery.isPending ? (
            <div className="rounded-md border border-asde-border bg-asde-surface px-3.5 py-2.5">
              <LoadingIndicator
                label="Refreshing datasets..."
                showLabel
                size="sm"
              />
            </div>
          ) : null}

          {data ? (
            <Card className="overflow-hidden">
              <CardHeader>
                <CardTitle>Datasets and profiling status</CardTitle>
                <CardDescription>
                  Each profile shows the latest persisted report; re-profiling
                  stores a new immutable report. Uploads are profiled
                  automatically after successful validation.
                  {data.count > 0
                    ? ` Showing ${formatNumber(rangeStart)}–${formatNumber(rangeEnd)} of ${formatNumber(data.count)} ${
                        data.count === 1 ? 'dataset' : 'datasets'
                      }.`
                    : ''}
                </CardDescription>
              </CardHeader>

              {results.length === 0 ? (
                <CardContent className="px-0 pb-0 sm:px-0 sm:pb-0">
                  <div className="border-t border-asde-border">
                    <EmptyState
                      icon={BarChart3}
                      title="No datasets available to profile"
                      description="Upload a CSV dataset in the datasets workspace. Valid uploads are validated and profiled synchronously by the backend."
                      action={
                        <Button asChild>
                          <Link to="/datasets">
                            <Database aria-hidden="true" className="h-4 w-4" />
                            Go to datasets
                          </Link>
                        </Button>
                      }
                    />
                  </div>
                </CardContent>
              ) : (
                <>
                  <CardContent className="px-0 pb-0 sm:px-0 sm:pb-0">
                    <div className="border-t border-asde-border">
                      <Table>
                        <TableCaption className="sr-only">
                          Datasets and profiling status
                        </TableCaption>
                        <TableHeader>
                          <TableRow className="hover:bg-transparent">
                            <TableHead className="pl-5 sm:pl-6">
                              Dataset
                            </TableHead>
                            <TableHead>Validation</TableHead>
                            <TableHead>Profiling</TableHead>
                            <TableHead>Records</TableHead>
                            <TableHead>Added</TableHead>
                            <TableHead className="pr-5 text-right sm:pr-6">
                              Report
                            </TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {results.map((dataset) => {
                            const actionLabel = getProfileActionLabel(
                              dataset.profile_status,
                            )
                            const reportPath = `/profiling/${encodeURIComponent(dataset.id)}`
                            return (
                              <TableRow key={dataset.id}>
                                <TableCell className="min-w-[210px] pl-5 sm:pl-6">
                                  <Link
                                    to={reportPath}
                                    className="font-semibold text-asde-ink underline-offset-4 hover:text-asde-copper-strong hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-asde-copper"
                                  >
                                    {dataset.name}
                                  </Link>
                                  <p className="mt-0.5 max-w-[260px] truncate text-xs text-asde-muted-strong">
                                    {dataset.original_filename}
                                  </p>
                                </TableCell>
                                <TableCell>
                                  <ValidationStatusBadge
                                    status={dataset.status}
                                    label={dataset.status_display}
                                  />
                                </TableCell>
                                <TableCell className="max-w-[260px]">
                                  <ProfileStatusBadge
                                    status={dataset.profile_status}
                                    label={dataset.profile_status_display}
                                  />
                                  {dataset.profile_status === 'failed' &&
                                  dataset.profile_error ? (
                                    <p className="mt-1 break-words text-xs leading-5 text-asde-muted-strong">
                                      {dataset.profile_error}
                                    </p>
                                  ) : null}
                                </TableCell>
                                <TableCell className="whitespace-nowrap text-xs text-asde-muted-strong">
                                  {dataset.record_count !== null
                                    ? `${formatNumber(dataset.record_count)} rows`
                                    : '— rows'}
                                  <br />
                                  {dataset.column_count !== null
                                    ? `${formatNumber(dataset.column_count)} columns`
                                    : '— columns'}
                                </TableCell>
                                <TableCell className="whitespace-nowrap text-xs text-asde-muted-strong">
                                  {formatDate(dataset.created_at)}
                                </TableCell>
                                <TableCell className="pr-5 text-right sm:pr-6">
                                  <Button
                                    variant="secondary"
                                    size="sm"
                                    asChild
                                  >
                                    <Link
                                      to={reportPath}
                                      aria-label={`${actionLabel} for ${dataset.name}`}
                                    >
                                      {actionLabel}
                                    </Link>
                                  </Button>
                                </TableCell>
                              </TableRow>
                            )
                          })}
                        </TableBody>
                      </Table>
                    </div>
                  </CardContent>

                  {data.previous || data.next ? (
                    <PaginationControls
                      page={page}
                      hasPrevious={Boolean(data.previous)}
                      hasNext={Boolean(data.next)}
                      onPageChange={setPage}
                      isLoading={
                        datasetsQuery.isFetching && !datasetsQuery.isPending
                      }
                      ariaLabel="Profiling dataset pages"
                    />
                  ) : null}
                </>
              )}
            </Card>
          ) : null}
        </div>
      )}
    </div>
  )
}
