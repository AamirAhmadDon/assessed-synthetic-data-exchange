import { z } from 'zod'

import { uploadConfig } from '@/config/env'
import { formatFileSize } from '@/lib/format'

export const DATASET_NAME_MAX_LENGTH = 200
export const DATASET_DESCRIPTION_MAX_LENGTH = 5000

export interface UploadDatasetFormValues {
  file: File | null
  name: string
  description: string
}

export const uploadDatasetSchema = z.object({
  file: z
    .instanceof(File, { error: 'Select a CSV file to upload.' })
    .nullable()
    .superRefine((file, ctx) => {
      if (!file) {
        ctx.addIssue({
          code: 'custom',
          message: 'Select a CSV file to upload.',
        })
        return
      }

      const filename = file.name.trim()
      if (!filename.toLowerCase().endsWith('.csv')) {
        ctx.addIssue({
          code: 'custom',
          message: 'Only .csv files are supported.',
        })
      }
      if (file.size <= 0) {
        ctx.addIssue({
          code: 'custom',
          message: 'The selected file is empty.',
        })
      }
      if (file.size > uploadConfig.maxFileSizeBytes) {
        ctx.addIssue({
          code: 'custom',
          message: `File exceeds the ${formatFileSize(uploadConfig.maxFileSizeBytes)} upload limit.`,
        })
      }
    }),
  name: z
    .string()
    .trim()
    .max(DATASET_NAME_MAX_LENGTH, {
      error: `Name must be ${DATASET_NAME_MAX_LENGTH} characters or fewer.`,
    }),
  description: z
    .string()
    .trim()
    .max(DATASET_DESCRIPTION_MAX_LENGTH, {
      error: `Description must be ${DATASET_DESCRIPTION_MAX_LENGTH} characters or fewer.`,
    }),
})
