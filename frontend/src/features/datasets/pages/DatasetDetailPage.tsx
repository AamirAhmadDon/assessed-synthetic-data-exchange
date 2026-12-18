import { BarChart3, RefreshCw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { FormAlert } from '@/components/common/FormAlert'
import { LoadingIndicator } from '@/components/common/LoadingIndicator'
import { PageHeader } from '@/components/common/PageHeader'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { ApiError } from '@/lib/api/errors'

import { DatasetLoadError } from '../components/DatasetLoadError'
import { DatasetMetadataCard } from '../components/DatasetMetadataCard'
import { DatasetProfilingCard } from '../components/DatasetProfilingCard'
import { DatasetSchemaCard } from '../components/DatasetSchemaCard'
import { DeleteDatasetDialog } from '../components/DeleteDatasetDialog'
import { ValidationIssueList } from '../components/ValidationIssueList'
import { useDatasetQuery } from '../hooks/useDatasetQuery'
import { useValidateDatasetMutation } from '../hooks/useValidateDatasetMutation'
import { getDatasetErrorMessage } from '../lib/datasetErrors'
import { extractDatasetValidationIssues } from '../services/datasetService'

export function DatasetDetailPage() {
  const { datasetId: rawDatasetId } = useParams<{ datasetId: string }>()
  const datasetId = rawDatasetId ?? ''
  const navigate = useNavigate()
  const datasetQuery = useDatasetQuery(datasetId || undefined)
  const validateMutation = useValidateDatasetMutation()
  const [isDeleteOpen, setIsDeleteOpen] = useState(false)

  const dataset = datasetQuery.data
  useDocumentTitle(dataset?.name ?? 'Dataset details')

  const handleValidate = () => {
    if (!datasetId || validateMutation.isPending) return
    validateMutation.mutate(datasetId)
  }

  if (!datasetId) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Dataset details"
          breadcrumbs={[{ label: 'Datasets', to: '/datasets' }]}
        />
        <Card>
          <CardContent className="p-5 sm:p-6">
            <p className="text-sm text-asde-muted-strong">
              No dataset was specified.
            </p>
            <Button asChild variant="secondary" className="mt-4">
              <Link to="/datasets">Back to datasets</Link>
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
          title="Dataset details"
          description="Loading dataset metadata..."
          breadcrumbs={[
            { label: 'Datasets', to: '/datasets' },
            { label: 'Dataset details' },
          ]}
        />
        <Card>
          <CardContent className="flex min-h-[220px] items-center justify-center p-6">
            <LoadingIndicator label="Loading dataset..." showLabel />
          </CardContent>
        </Card>
      </div>
    )
  }

  if (datasetQuery.isError || !dataset) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Dataset details"
          breadcrumbs={[
            { label: 'Datasets', to: '/datasets' },
            { label: 'Dataset details' },
          ]}
        />
        <DatasetLoadError
          error={datasetQuery.error}
          onRetry={() => {
            void datasetQuery.refetch()
          }}
          backTo="/datasets"
          backLabel="Back to datasets"
        />
      </div>
    )
  }

  const validationDetails =
    validateMutation.error instanceof ApiError
      ? validateMutation.error.details
      : null
  const mutationIssues = extractDatasetValidationIssues(validationDetails)
  const persistedIssues = Array.isArray(dataset.validation_errors)
    ? dataset.validation_errors
    : []
  const showPersistedIssues =
    persistedIssues.length > 0 &&
    !(validateMutation.isError && mutationIssues.length > 0)

  return (
    <div className="space-y-6">
      <PageHeader
        title={dataset.name}
        description={`Uploaded as ${dataset.original_filename} by @${dataset.owner_username}. Review metadata, schema and profiling state from the backend.`}
        breadcrumbs={[
          { label: 'Datasets', to: '/datasets' },
          { label: dataset.name },
        ]}
        actions={
          <>
            <Button
              variant="secondary"
              onClick={handleValidate}
              isLoading={validateMutation.isPending}
              loadingText="Validating..."
            >
              <RefreshCw aria-hidden="true" className="h-3.5 w-3.5" />
              Re-validate
            </Button>
            <Button
              variant="destructive"
              onClick={() => setIsDeleteOpen(true)}
              disabled={validateMutation.isPending}
            >
              <Trash2 aria-hidden="true" className="h-4 w-4" />
              Delete
            </Button>
            <Button asChild>
              <Link to={`/profiling/${encodeURIComponent(dataset.id)}`}>
                <BarChart3 aria-hidden="true" className="h-4 w-4" />
                Profiling workspace
              </Link>
            </Button>
          </>
        }
      />

      {isDeleteOpen ? (
        <DeleteDatasetDialog
          dataset={dataset}
          onClose={() => setIsDeleteOpen(false)}
          onDeleted={() => navigate('/datasets')}
        />
      ) : null}

      {validateMutation.isError ? (
        <div className="space-y-3">
          <FormAlert
            message={getDatasetErrorMessage(
              validateMutation.error,
              'Dataset validation could not be completed. Please try again.',
            )}
          />
          <ValidationIssueList
            issues={mutationIssues}
            title="Validation issues"
          />
        </div>
      ) : validateMutation.isSuccess ? (
        <div
          role="status"
          className="rounded-md border border-asde-success/25 bg-asde-success-soft px-3.5 py-3 text-sm leading-5 text-asde-success"
        >
          Validation completed. Dataset metadata has been refreshed.
        </div>
      ) : null}

      {datasetQuery.isFetching && !datasetQuery.isPending ? (
        <div className="flex items-center gap-2">
          <LoadingIndicator
            label="Refreshing dataset metadata..."
            showLabel
            size="sm"
          />
        </div>
      ) : null}

      {showPersistedIssues ? (
        <Card>
          <CardHeader>
            <CardTitle>Validation errors</CardTitle>
            <CardDescription>
              Issues recorded on the persisted dataset from the latest
              validation attempt.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ValidationIssueList
              issues={persistedIssues}
              title="Recorded validation issues"
            />
          </CardContent>
        </Card>
      ) : null}

      <DatasetMetadataCard dataset={dataset} />
      <DatasetSchemaCard dataset={dataset} />
      <DatasetProfilingCard dataset={dataset} />
    </div>
  )
}
