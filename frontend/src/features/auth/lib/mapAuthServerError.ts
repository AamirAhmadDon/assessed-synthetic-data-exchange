import { ApiError } from '@/lib/api/errors'

export interface MappedServerError<Field extends string> {
  fieldErrors: Partial<Record<Field, string>>
  formError: string | null
}

/**
 * Maps normalised API errors onto form fields. DRF field errors are attached
 * to the matching controls; DRF `detail` errors, structured ASDE messages and
 * unmapped field errors are surfaced as a form-level alert instead.
 */
export function mapAuthServerError<Field extends string>(
  error: unknown,
  fields: readonly Field[],
): MappedServerError<Field> {
  if (!(error instanceof ApiError)) {
    return {
      fieldErrors: {},
      formError: 'Something went wrong. Please try again.',
    }
  }

  const fieldErrors: Partial<Record<Field, string>> = {}
  const unmappedMessages: string[] = []

  for (const [key, messages] of Object.entries(error.fieldErrors)) {
    const message = messages[0]
    if (!message) continue
    if ((fields as readonly string[]).includes(key)) {
      fieldErrors[key as Field] = message
    } else {
      unmappedMessages.push(message)
    }
  }

  const hasFieldErrors = Object.keys(fieldErrors).length > 0

  let formError: string | null
  if (unmappedMessages.length > 0) {
    formError = unmappedMessages.join(' ')
  } else if (hasFieldErrors) {
    formError = null
  } else {
    formError = error.message
  }

  return { fieldErrors, formError }
}
