import { zodResolver } from '@hookform/resolvers/zod'
import { Upload } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Controller, useForm } from 'react-hook-form'

import { FormAlert } from '@/components/common/FormAlert'
import { FormField } from '@/components/common/FormField'
import { LoadingIndicator } from '@/components/common/LoadingIndicator'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { uploadConfig } from '@/config/env'
import { cn } from '@/lib/utils'
import { formatFileSize } from '@/lib/format'

import { useUploadDatasetMutation } from '../hooks/useUploadDatasetMutation'
import { isCanceledApiError, mapUploadServerError } from '../lib/datasetErrors'
import {
  uploadDatasetSchema,
  type UploadDatasetFormValues,
} from '../schemas/datasetSchemas'
import type { Dataset, DatasetValidationIssue } from '../types/dataset'
import { ValidationIssueList } from './ValidationIssueList'

interface UploadDatasetDialogProps {
  onClose: () => void
  onUploaded: (dataset: Dataset) => void
}

export function UploadDatasetDialog({
  onClose,
  onUploaded,
}: UploadDatasetDialogProps) {
  const upload = useUploadDatasetMutation()
  const abortRef = useRef<AbortController | null>(null)
  const dragDepthRef = useRef(0)
  const [isDragging, setIsDragging] = useState(false)
  const [progress, setProgress] = useState<number | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [validationIssues, setValidationIssues] = useState<
    DatasetValidationIssue[]
  >([])

  const {
    control,
    register,
    handleSubmit,
    setValue,
    clearErrors,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<UploadDatasetFormValues>({
    resolver: zodResolver(uploadDatasetSchema),
    defaultValues: { file: null, name: '', description: '' },
  })

  const isBusy = isSubmitting || upload.isPending

  useEffect(() => {
    return () => {
      abortRef.current?.abort()
    }
  }, [])

  const resetServerFeedback = () => {
    setFormError(null)
    setValidationIssues([])
  }

  const selectFile = (file: File | null) => {
    if (isBusy) return
    resetServerFeedback()
    clearErrors()
    setValue('file', file, {
      shouldValidate: true,
      shouldDirty: true,
      shouldTouch: true,
    })
  }

  const cancelUpload = () => {
    abortRef.current?.abort()
  }

  const onSubmit = async (values: UploadDatasetFormValues) => {
    if (isBusy) return
    if (!values.file) return

    resetServerFeedback()
    setProgress(null)
    const controller = new AbortController()
    abortRef.current = controller

    try {
      const dataset = await upload.mutateAsync({
        file: values.file,
        name: values.name,
        description: values.description,
        signal: controller.signal,
        onUploadProgress: ({ loaded, total }) => {
          if (total && total > 0) {
            setProgress(
              Math.min(100, Math.max(0, Math.round((loaded / total) * 100))),
            )
          }
        },
      })
      onUploaded(dataset)
    } catch (error) {
      if (isCanceledApiError(error)) {
        setProgress(null)
        return
      }
      const mapped = mapUploadServerError(error)
      for (const field of ['file', 'name', 'description'] as const) {
        const message = mapped.fieldErrors[field]
        if (message) {
          setError(field, { type: 'server', message })
        }
      }
      setFormError(mapped.formError)
      setValidationIssues(mapped.validationIssues)
      setProgress(null)
    } finally {
      abortRef.current = null
    }
  }

  const handleOpenChange = (open: boolean) => {
    if (!open && !isBusy) onClose()
  }

  return (
    <Dialog open onOpenChange={handleOpenChange}>
      <DialogContent
        className="max-h-[90vh] overflow-y-auto"
        showCloseButton={!isBusy}
        aria-busy={isBusy || undefined}
        onEscapeKeyDown={(event) => {
          if (isBusy) event.preventDefault()
        }}
        onPointerDownOutside={(event) => {
          if (isBusy) event.preventDefault()
        }}
      >
        <DialogHeader>
          <DialogTitle>Upload dataset</DialogTitle>
          <DialogDescription>
            Upload a CSV file to validate, store and profile it. Profiling runs
            automatically when validation succeeds.
          </DialogDescription>
        </DialogHeader>

        <form
          noValidate
          onSubmit={(event) => {
            void handleSubmit(onSubmit)(event)
          }}
          className="space-y-5"
          aria-busy={isBusy || undefined}
        >
          <FormAlert message={formError} />
          <ValidationIssueList
            issues={validationIssues}
            title="CSV validation issues"
          />

          <Controller
            name="file"
            control={control}
            render={({ field, fieldState }) => {
              const selectedFile = field.value
              return (
                <FormField
                id="dataset-upload-file"
                label="CSV file"
                error={fieldState.error?.message}
                hint={`UTF-8 CSV, maximum ${formatFileSize(uploadConfig.maxFileSizeBytes)}.`}
              >
                {({ describedBy, invalid }) => (
                  <div className="space-y-2.5">
                    <div
                      onDragEnter={(event) => {
                        event.preventDefault()
                        if (isBusy) return
                        dragDepthRef.current += 1
                        setIsDragging(true)
                      }}
                      onDragOver={(event) => {
                        event.preventDefault()
                      }}
                      onDragLeave={(event) => {
                        event.preventDefault()
                        dragDepthRef.current = Math.max(
                          0,
                          dragDepthRef.current - 1,
                        )
                        if (dragDepthRef.current === 0) setIsDragging(false)
                      }}
                      onDrop={(event) => {
                        event.preventDefault()
                        dragDepthRef.current = 0
                        setIsDragging(false)
                        if (isBusy) return
                        const file = event.dataTransfer.files?.[0] ?? null
                        if (file) selectFile(file)
                      }}
                      className={cn(
                        'relative rounded-lg border border-dashed px-4 py-6 text-center transition-colors focus-within:ring-2 focus-within:ring-asde-copper focus-within:ring-offset-2 focus-within:ring-offset-asde-card',
                        isDragging
                          ? 'border-asde-copper bg-asde-copper-soft/60'
                          : 'border-asde-border-strong bg-asde-surface',
                        invalid && 'border-asde-danger',
                      )}
                    >
                      <input
                        id="dataset-upload-file"
                        type="file"
                        accept=".csv,text/csv"
                        className="absolute inset-0 h-full w-full cursor-pointer rounded-lg opacity-0 disabled:cursor-not-allowed"
                        aria-invalid={invalid || undefined}
                        aria-describedby={describedBy}
                        disabled={isBusy}
                        onChange={(event) => {
                          const file = event.target.files?.[0] ?? null
                          event.target.value = ''
                          selectFile(file)
                        }}
                      />
                      <div className="pointer-events-none flex flex-col items-center gap-2">
                        <span className="flex h-10 w-10 items-center justify-center rounded-md border border-asde-border bg-asde-card text-asde-copper-strong">
                          <Upload aria-hidden="true" className="h-5 w-5" />
                        </span>
                        <p className="text-sm font-medium text-asde-ink">
                          {isDragging
                            ? 'Drop the CSV file to select it'
                            : 'Drag and drop a CSV file here'}
                        </p>
                        <p className="text-xs text-asde-muted-strong">
                          or click to browse · .csv only
                        </p>
                      </div>
                    </div>

                    {selectedFile ? (
                      <div className="flex items-center justify-between gap-3 rounded-md border border-asde-border bg-asde-card px-3.5 py-2.5">
                        <div className="min-w-0">
                          <p
                            className="truncate text-sm font-medium text-asde-ink"
                            title={selectedFile.name}
                          >
                            {selectedFile.name}
                          </p>
                          <p className="mt-0.5 text-xs text-asde-muted-strong">
                            {formatFileSize(selectedFile.size)}
                          </p>
                        </div>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          disabled={isBusy}
                          onClick={() => selectFile(null)}
                        >
                          Remove
                        </Button>
                      </div>
                    ) : null}
                  </div>
                )}
              </FormField>
              )
            }}
          />

          <FormField
            id="dataset-upload-name"
            label="Dataset name"
            optional
            error={errors.name?.message}
            hint="Optional. Defaults to the filename stem when left blank."
          >
            {({ describedBy, invalid }) => (
              <Input
                id="dataset-upload-name"
                type="text"
                autoComplete="off"
                placeholder="e.g. Customer survey 2026"
                aria-invalid={invalid || undefined}
                aria-describedby={describedBy}
                disabled={isBusy}
                {...register('name')}
              />
            )}
          </FormField>

          <FormField
            id="dataset-upload-description"
            label="Description"
            optional
            error={errors.description?.message}
          >
            {({ describedBy, invalid }) => (
              <Textarea
                id="dataset-upload-description"
                placeholder="Optional context about the dataset contents or source."
                aria-invalid={invalid || undefined}
                aria-describedby={describedBy}
                disabled={isBusy}
                {...register('description')}
              />
            )}
          </FormField>

          {isBusy ? (
            <div
              className="space-y-2 rounded-md border border-asde-border bg-asde-surface px-3.5 py-3"
              aria-live="polite"
            >
              <LoadingIndicator
                label={
                  progress !== null
                    ? `Uploading dataset: ${progress}%`
                    : 'Uploading dataset...'
                }
                showLabel
              />
              {progress !== null ? (
                <div
                  role="progressbar"
                  aria-label="Upload progress"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={progress}
                  className="h-1.5 w-full overflow-hidden rounded-full bg-asde-border"
                >
                  <div
                    className="h-full rounded-full bg-asde-copper-strong transition-[width] duration-150"
                    style={{ width: `${progress}%` }}
                  />
                </div>
              ) : null}
              <p className="text-xs leading-5 text-asde-muted-strong">
                The dataset is validated and profiled by the backend after the
                file transfer completes. Keep this dialog open until the server
                confirms the upload.
              </p>
            </div>
          ) : null}

          <DialogFooter className="pt-1">
            {isBusy ? (
              <Button
                type="button"
                variant="secondary"
                onClick={cancelUpload}
              >
                Cancel upload
              </Button>
            ) : (
              <Button type="button" variant="secondary" onClick={onClose}>
                Cancel
              </Button>
            )}
            <Button
              type="submit"
              isLoading={isBusy}
              loadingText="Uploading..."
            >
              Upload dataset
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
