import { ArrowRight, BarChart3, RefreshCw } from 'lucide-react'
import { Link, useParams } from 'react-router'

import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { FormAlert } from '@/components/common/FormAlert'
import { LoadingIndicator } from '@/components/common/LoadingIndicator'
import { PageHeader } from '@/components/common/PageHeader'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
} from '@/components/ui/card'
import { DatasetLoadError } from '@/features/datasets/components/DatasetLoadError'
import { ValidationIssueList } from '@/features/datasets/components/ValidationIssueList'
import { useDatasetQuery } from '@/features/datasets/hooks/useDatasetQuery'
import { getDatasetErrorMessage } from '@/features/datasets/lib/datasetErrors'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { formatDurationMs } from '@/lib/format'

import { ProfileReportView } from '../components/ProfileReportView'
import { useGenerateProfileMutation } from '../hooks/useGenerateProfileMutation'
import { useLatestProfileQuery } from '../hooks/useLatestProfileQuery'
import {
  isNotFoundError,
  mapProfileRunError,
} from '../lib/profilingErrors'

export function ProfilingDetailPage() {
  const { datasetId: rawDatasetId } = useParams<{ datasetId: string }>()
  const datasetId = rawDatasetId ?? ''
  const datasetQuery = useDatasetQuery(datasetId || undefined)
  const reportQuery = useLatestProfileQuery(datasetId || undefined, {
    enabled: Boolean(datasetId),
  })
  const generateMutation = useGenerateProfileMutation()

  const dataset = datasetQuery.data
  const report = reportQuery.data
  useDocumentTitle(
    dataset ? `Profiling · ${dataset.name}` : 'Profiling report',
  )

  const retryAll = () => {
    void datasetQuery.refetch()
    void reportQuery.refetch()
  }

  const handleRunProfile = () => {
    if (!datasetId || generateMutation.isPending) return
    generateMutation.mutate(datasetId)
  }

  if (!datasetId) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Profiling report"
          breadcrumbs={[{ label: 'Profiling', to: '/profiling' }]}
        />
        <Card>
          <CardContent className="p-5 sm:p-6">
            <p className="text-sm text-asde-muted-strong">
              No dataset was specified.
            </p>
            <Button asChild variant="secondary" className="mt-4">
              <Link to="/profiling">Back to profiling</Link>
            </Button>
          </CardContent>
        </Card>
      </div>
    )
  }

  if (datasetQuery.isPending) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Profiling report"
          description="Loading dataset and profiling status..."
          breadcrumbs={[
            { label: 'Profiling', to: '/profiling' },
            { label: 'Profiling report' },
          ]}
        />
        <Card>
          <CardContent className="flex min-h-[220px] items-center justify-center p-6">
            <LoadingIndicator
              label="Loading dataset and profiling report..."
              showLabel
            />
          </CardContent>
        </Card>
      </div>
    )
  }

  if (datasetQuery.isError || !dataset) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Profiling report"
          breadcrumbs={[
            { label: 'Profiling', to: '/profiling' },
            { label: 'Profiling report' },
          ]}
        />
        <DatasetLoadError
          error={datasetQuery.error}
          onRetry={retryAll}
          backTo="/profiling"
          backLabel="Back to profiling"
        />
      </div>
    )
  }

  const isNoReport = reportQuery.isError && isNotFoundError(reportQuery.error)
  const mappedRunError = generateMutation.isError
    ? mapProfileRunError(generateMutation.error)
    : null
  const showPersistedProfileFailure =
    dataset.profile_status === 'failed' &&
    Boolean(dataset.profile_error) &&
    !generateMutation.isError
  const datasetPath = `/datasets/${encodeURIComponent(dataset.id)}`
  const runButtonLabel =
    report ||
    dataset.profile_status === 'completed' ||
    dataset.profile_status === 'failed'
      ? 'Re-profile'
      : 'Run profiling'
  const runDisabled =
    reportQuery.isPending ||
    dataset.status === 'validating' ||
    generateMutation.isPending

  return (
    <div className="space-y-6">
      <PageHeader
        title={dataset.name}
        description={`Profiling report workspace for ${dataset.original_filename}. Profiling runs synchronously on the backend; each run stores a new immutable report and this view shows the latest persisted report.`}
        breadcrumbs={[
          { label: 'Profiling', to: '/profiling' },
          { label: dataset.name },
        ]}
        actions={
          <>
            <Button
              variant="secondary"
              onClick={retryAll}
              isLoading={
                datasetQuery.isFetching ||
                (reportQuery.isFetching && !reportQuery.isPending)
              }
              loadingText="Refreshing..."
            >
              <RefreshCw aria-hidden="true" className="h-3.5 w-3.5" />
              Refresh
            </Button>
            <Button variant="secondary" asChild>
              <Link to={datasetPath}>
                <ArrowRight
                  aria-hidden="true"
                  className="h-3.5 w-3.5 rotate-180"
                />
                Dataset details
              </Link>
            </Button>
            <Button
              onClick={handleRunProfile}
              disabled={runDisabled}
              isLoading={generateMutation.isPending}
              loadingText="Profiling..."
            >
              <BarChart3 aria-hidden="true" className="h-4 w-4" />
              {runButtonLabel}
            </Button>
          </>
        }
      />

      {mappedRunError ? (
        <div className="space-y-3">
          <FormAlert message={mappedRunError.formError} />
          <ValidationIssueList
            issues={mappedRunError.validationIssues}
            title="Validation issues"
          />
        </div>
      ) : generateMutation.isSuccess ? (
        <div
          role="status"
          className="rounded-md border border-asde-success/25 bg-asde-success-soft px-3.5 py-3 text-sm leading-5 text-asde-success"
        >
          Profiling completed and the latest report is displayed.
          {generateMutation.data
            ? ` Duration: ${formatDurationMs(generateMutation.data.duration_ms)}.`
            : ''}
        </div>
      ) : null}

      {showPersistedProfileFailure ? (
        <div
          role="alert"
          className="rounded-md border border-asde-warning/25 bg-asde-warning-soft/60 px-3.5 py-3 text-sm leading-5 text-asde-charcoal"
        >
          <p className="font-semibold text-asde-ink">
            {report
              ? 'The most recent profiling attempt failed'
              : 'Profiling failed for this dataset'}
          </p>
          <p className="mt-1">{dataset.profile_error}</p>
          {report ? (
            <p className="mt-1 text-xs text-asde-muted-strong">
              The report below is the latest successful persisted report.
            </p>
          ) : null}
        </div>
      ) : null}

      {reportQuery.isFetching &&
      !reportQuery.isPending &&
      !generateMutation.isPending ? (
        <div className="flex items-center gap-2">
          <LoadingIndicator
            label="Refreshing profiling report..."
            showLabel
            size="sm"
          />
        </div>
      ) : null}

      {reportQuery.isPending ? (
        <Card>
          <CardContent className="flex min-h-[220px] items-center justify-center p-6">
            <LoadingIndicator label="Loading profiling report..." showLabel />
          </CardContent>
        </Card>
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
      ) : reportQuery.isError && isNoReport ? (
        <Card>
          <EmptyState
            icon={BarChart3}
            title="No profiling report is available for this dataset"
            description={
              dataset.status !== 'validated'
                ? 'This dataset has not been validated successfully yet. Use “Run profiling” to validate it if needed and generate the first report; validation issues will be shown if validation fails.'
                : 'Use “Run profiling” to compute and store the first profiling report. The backend engine runs synchronously and returns the report when complete.'
            }
            action={
              <Button asChild variant="secondary">
                <Link to={datasetPath}>View dataset details</Link>
              </Button>
            }
          />
        </Card>
      ) : report ? (
        <ProfileReportView report={report} />
      ) : null}
    </div>
  )
}
