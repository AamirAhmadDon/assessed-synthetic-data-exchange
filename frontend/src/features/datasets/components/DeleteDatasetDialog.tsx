import { Trash2 } from 'lucide-react'

import { FormAlert } from '@/components/common/FormAlert'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

import { useDeleteDatasetMutation } from '../hooks/useDeleteDatasetMutation'
import { getDatasetErrorMessage } from '../lib/datasetErrors'
import type { Dataset } from '../types/dataset'

interface DeleteDatasetDialogProps {
  dataset: Pick<Dataset, 'id' | 'name' | 'original_filename'>
  onClose: () => void
  onDeleted?: () => void
}

export function DeleteDatasetDialog({
  dataset,
  onClose,
  onDeleted,
}: DeleteDatasetDialogProps) {
  const deletion = useDeleteDatasetMutation()
  const isDeleting = deletion.isPending

  const handleDelete = async () => {
    try {
      await deletion.mutateAsync(dataset.id)
      onDeleted?.()
      onClose()
    } catch {
      // The error is surfaced below from mutation state.
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !isDeleting) onClose()
      }}
    >
      <DialogContent
        showCloseButton={!isDeleting}
        aria-busy={isDeleting || undefined}
        onEscapeKeyDown={(event) => {
          if (isDeleting) event.preventDefault()
        }}
        onPointerDownOutside={(event) => {
          if (isDeleting) event.preventDefault()
        }}
      >
        <DialogHeader>
          <DialogTitle>Delete dataset</DialogTitle>
          <DialogDescription>
            This permanently deletes the dataset, its stored CSV file and all
            profiling reports. This action cannot be undone.
          </DialogDescription>
        </DialogHeader>

        <div className="rounded-md border border-asde-border bg-asde-surface px-3.5 py-3">
          <p className="break-words text-sm font-semibold text-asde-ink">
            {dataset.name}
          </p>
          <p className="mt-0.5 break-words text-xs text-asde-muted-strong">
            Original file: {dataset.original_filename}
          </p>
        </div>

        {deletion.isError ? (
          <FormAlert
            message={getDatasetErrorMessage(
              deletion.error,
              'The dataset could not be deleted. Please try again.',
            )}
          />
        ) : null}

        <DialogFooter>
          <Button
            type="button"
            variant="secondary"
            onClick={onClose}
            disabled={isDeleting}
          >
            Cancel
          </Button>
          <Button
            type="button"
            variant="destructive"
            onClick={() => {
              void handleDelete()
            }}
            isLoading={isDeleting}
            loadingText="Deleting..."
          >
            <Trash2 aria-hidden="true" className="h-4 w-4" />
            Delete dataset
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
