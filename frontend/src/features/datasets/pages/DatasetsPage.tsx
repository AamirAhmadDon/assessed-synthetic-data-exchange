import {
  Database,
  Eye,
  Plus,
  RefreshCw,
  Trash2,
  Upload,
} from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'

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
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { formatDate, formatFileSize, formatNumber } from '@/lib/format'
import { parsePageParam } from '@/lib/pagination'

import {
  ProfileStatusBadge,
  ValidationStatusBadge,
} from '../components/DatasetStatusBadges'
import { DeleteDatasetDialog } from '../components/DeleteDatasetDialog'
import { UploadDatasetDialog } from '../components/UploadDatasetDialog'
import { useDatasetsQuery } from '../hooks/useDatasetsQuery'
import {
  getDatasetErrorMessage,
  getDatasetErrorStatus,
} from '../lib/datasetErrors'
import type { Dataset } from '../types/dataset'

export function DatasetsPage() {
  useDocumentTitle('Datasets')
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const page = parsePageParam(searchParams.get('page'))
  const datasetsQuery = useDatasetsQuery(page)
  const [isUploadOpen, setIsUploadOpen] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<Dataset | null>(null)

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
    ? 'The requested dataset page does not exist. Return to the first page to review your datasets.'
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
        title="Datasets"
        description="Upload CSV datasets, validate their structure and review stored metadata. Uploads are validated and profiled synchronously by the backend."
        breadcrumbs={[
          { label: 'Overview', to: '/overview' },
          { label: 'Datasets' },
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
            <Button onClick={() => setIsUploadOpen(true)}>
              <Plus aria-hidden="true" className="h-4 w-4" />
              Upload dataset
            </Button>
          </>
        }
      />

      {isUploadOpen ? (
        <UploadDatasetDialog
          onClose={() => setIsUploadOpen(false)}
          onUploaded={(dataset) => {
            setIsUploadOpen(false)
            navigate(`/datasets/${encodeURIComponent(dataset.id)}`)
          }}
        />
      ) : null}

      {deleteTarget ? (
        <DeleteDatasetDialog
          dataset={deleteTarget}
          onClose={() => setDeleteTarget(null)}
          onDeleted={() => {
            if (results.length === 1 && page > 1) {
              setPage(page - 1)
            }
          }}
        />
      ) : null}

      {datasetsQuery.isPending ? (
        <Card>
          <CardContent className="flex min-h-[220px] items-center justify-center p-6">
            <LoadingIndicator label="Loading datasets..." showLabel />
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
            <div className="flex items-center justify-between gap-3 rounded-md border border-asde-border bg-asde-surface px-3.5 py-2.5">
              <LoadingIndicator label="Refreshing datasets..." showLabel size="sm" />
            </div>
          ) : null}

          {data ? (
            <Card className="overflow-hidden">
              <CardHeader>
                <CardTitle>Your datasets</CardTitle>
                <CardDescription>
                  Newest datasets first. Pagination is backed by the API; the
                  backend does not currently support search, filtering or custom
                  sorting.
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
                      icon={Database}
                      title="No datasets yet"
                      description="Upload a CSV dataset to validate its structure, store its metadata and generate a profiling report."
                      action={
                        <Button onClick={() => setIsUploadOpen(true)}>
                          <Upload aria-hidden="true" className="h-4 w-4" />
                          Upload dataset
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
                          Your datasets
                        </TableCaption>
                        <TableHeader>
                          <TableRow className="hover:bg-transparent">
                            <TableHead className="pl-5 sm:pl-6">
                              Dataset
                            </TableHead>
                            <TableHead>Status</TableHead>
                            <TableHead>Records</TableHead>
                            <TableHead>Size</TableHead>
                            <TableHead>Created</TableHead>
                            <TableHead className="pr-5 text-right sm:pr-6">
                              Actions
                            </TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {results.map((dataset) => (
                            <TableRow key={dataset.id}>
                              <TableCell className="min-w-[210px] pl-5 sm:pl-6">
                                <Link
                                  to={`/datasets/${encodeURIComponent(dataset.id)}`}
                                  className="font-semibold text-asde-ink underline-offset-4 hover:text-asde-copper-strong hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-asde-copper"
                                >
                                  {dataset.name}
                                </Link>
                                <p className="mt-0.5 max-w-[260px] truncate text-xs text-asde-muted-strong">
                                  {dataset.original_filename}
                                </p>
                              </TableCell>
                              <TableCell>
                                <div className="flex flex-col items-start gap-1.5">
                                  <ValidationStatusBadge
                                    status={dataset.status}
                                    label={dataset.status_display}
                                  />
                                  <span
                                    title={
                                      dataset.profile_status === 'failed' &&
                                      dataset.profile_error
                                        ? dataset.profile_error
                                        : undefined
                                    }
                                  >
                                    <ProfileStatusBadge
                                      status={dataset.profile_status}
                                      label={dataset.profile_status_display}
                                    />
                                  </span>
                                </div>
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
                              <TableCell className="whitespace-nowrap">
                                {formatFileSize(dataset.file_size)}
                              </TableCell>
                              <TableCell className="whitespace-nowrap text-xs text-asde-muted-strong">
                                {formatDate(dataset.created_at)}
                              </TableCell>
                              <TableCell className="pr-5 sm:pr-6">
                                <div className="flex items-center justify-end gap-1.5">
                                  <Button
                                    variant="secondary"
                                    size="sm"
                                    asChild
                                  >
                                    <Link
                                      to={`/datasets/${encodeURIComponent(dataset.id)}`}
                                      aria-label={`View ${dataset.name}`}
                                    >
                                      <Eye aria-hidden="true" className="h-3.5 w-3.5" />
                                      View
                                    </Link>
                                  </Button>
                                  <Button
                                    variant="ghost"
                                    size="icon-sm"
                                    aria-label={`Delete ${dataset.name}`}
                                    className="text-asde-muted-strong hover:text-asde-danger"
                                    onClick={() => setDeleteTarget(dataset)}
                                  >
                                    <Trash2 aria-hidden="true" className="h-4 w-4" />
                                  </Button>
                                </div>
                              </TableCell>
                            </TableRow>
                          ))}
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
                      ariaLabel="Dataset pages"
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
