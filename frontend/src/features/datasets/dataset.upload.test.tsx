import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import {
  AxiosError,
  type AxiosProgressEvent,
  type InternalAxiosRequestConfig,
} from 'axios'
import { describe, expect, it } from 'vitest'

import { uploadConfig } from '@/config/env'
import { installAuthenticatedMockApi } from '@/test/authenticatedApi'
import {
  createTestDataset,
  createTestProfileReport,
  TEST_DATASET_ID,
  TEST_TOKEN,
} from '@/test/fixtures'
import { MockNetworkError, type MockApiResult } from '@/test/mockApi'
import { renderApp } from '@/test/renderApp'

const EMPTY_LIST = { count: 0, next: null, previous: null, results: [] }

function createCsvFile(
  name = 'customer_survey_2026.csv',
  content = 'id,name\n1,Alice\n',
) {
  return new File([content], name, { type: 'text/csv' })
}

async function openUploadDialog(
  user: ReturnType<typeof renderApp>['user'],
) {
  const buttons = await screen.findAllByRole('button', {
    name: 'Upload dataset',
  })
  await user.click(buttons[0]!)
  return screen.findByRole('dialog', { name: 'Upload dataset' })
}

function installListApi(
  handler: Parameters<typeof installAuthenticatedMockApi>[0],
) {
  return installAuthenticatedMockApi((config) => {
    if (config.method === 'get' && config.url === '/datasets/') {
      return { data: EMPTY_LIST }
    }
    return handler(config)
  })
}

describe('Dataset upload', () => {
  it('requires a CSV file and validates extension, emptiness and size locally before upload', async () => {
    const api = installListApi(() => {
      throw new Error('Upload should not be called for locally invalid files')
    })
    const { user } = renderApp({ route: '/datasets', token: TEST_TOKEN })
    const dialog = await openUploadDialog(user)

    await user.click(
      within(dialog).getByRole('button', { name: 'Upload dataset' }),
    )
    expect(
      await within(dialog).findByText('Select a CSV file to upload.'),
    ).toBeInTheDocument()
    const input = within(dialog).getByLabelText('CSV file')
    expect(input).toHaveAttribute('aria-invalid', 'true')

    fireEvent.change(input, {
      target: {
        files: [new File(['a,b'], 'notes.txt', { type: 'text/plain' })],
      },
    })
    expect(
      await within(dialog).findByText('Only .csv files are supported.'),
    ).toBeInTheDocument()

    fireEvent.change(input, {
      target: { files: [new File([], 'empty.csv', { type: 'text/csv' })] },
    })
    expect(
      await within(dialog).findByText('The selected file is empty.'),
    ).toBeInTheDocument()

    const oversized = createCsvFile('huge.csv')
    Object.defineProperty(oversized, 'size', {
      value: uploadConfig.maxFileSizeBytes + 1,
    })
    fireEvent.change(input, { target: { files: [oversized] } })
    expect(
      await within(dialog).findByText('File exceeds the 25 MB upload limit.'),
    ).toBeInTheDocument()

    expect(api.calls.some((call) => call.method === 'post')).toBe(false)
  })

  it('uploads multipart FormData with metadata, shows progress and loading state, then navigates to the dataset', async () => {
    const uploadedDataset = createTestDataset({
      id: TEST_DATASET_ID,
      name: 'Cleaned survey',
      description: 'Uploaded from the test workspace.',
      original_filename: 'customer_survey_2026.csv',
    })
    let uploadConfigSnapshot: InternalAxiosRequestConfig | undefined
    let resolveUpload: ((value: MockApiResult) => void) | undefined
    const uploadResponse = new Promise<MockApiResult>((resolve) => {
      resolveUpload = resolve
    })

    const api = installListApi((config) => {
      if (config.method === 'post' && config.url === '/datasets/') {
        uploadConfigSnapshot = config
        config.onUploadProgress?.({
          loaded: 50,
          total: 200,
          bytes: 50,
          lengthComputable: true,
        } as AxiosProgressEvent)
        return uploadResponse
      }
      if (
        config.method === 'get' &&
        config.url === `/datasets/${TEST_DATASET_ID}/profile/`
      ) {
        return { data: createTestProfileReport() }
      }
      if (
        config.method === 'get' &&
        config.url === `/datasets/${TEST_DATASET_ID}/`
      ) {
        return { data: uploadedDataset }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user, router } = renderApp({
      route: '/datasets',
      token: TEST_TOKEN,
    })
    const dialog = await openUploadDialog(user)

    await user.upload(
      within(dialog).getByLabelText('CSV file'),
      createCsvFile(),
    )
    expect(
      within(dialog).getByText('customer_survey_2026.csv'),
    ).toBeInTheDocument()
    await user.type(
      within(dialog).getByLabelText('Dataset name'),
      '  Cleaned survey  ',
    )
    await user.type(
      within(dialog).getByLabelText('Description'),
      '  Uploaded from the test workspace.  ',
    )

    await user.click(
      within(dialog).getByRole('button', { name: 'Upload dataset' }),
    )

    const uploadingButton = await within(dialog).findByRole('button', {
      name: 'Uploading...',
    })
    expect(uploadingButton).toBeDisabled()
    expect(dialog).toHaveAttribute('aria-busy', 'true')
    expect(within(dialog).getByLabelText('CSV file')).toBeDisabled()
    expect(within(dialog).getByLabelText('Dataset name')).toBeDisabled()
    expect(within(dialog).getByLabelText('Description')).toBeDisabled()
    expect(
      within(dialog).getByRole('button', { name: 'Cancel upload' }),
    ).toBeEnabled()

    const progressbar = await within(dialog).findByRole('progressbar', {
      name: 'Upload progress',
    })
    expect(progressbar).toHaveAttribute('aria-valuenow', '25')
    expect(
      within(dialog).getByText('Uploading dataset: 25%'),
    ).toBeInTheDocument()

    expect(uploadConfigSnapshot).toBeDefined()
    const uploadCall = uploadConfigSnapshot!
    expect(uploadConfigSnapshot).toBe(api.calls.at(-1))
    expect(uploadCall.headers.get('Authorization')).toBe(
      `Token ${TEST_TOKEN}`,
    )
    expect(uploadCall.headers.get('Content-Type') ?? '').not.toContain(
      'application/json',
    )
    expect(uploadCall.data).toBeInstanceOf(FormData)
    const formData = uploadCall.data as FormData
    const filePart = formData.get('file')
    expect(filePart).toBeInstanceOf(File)
    expect((filePart as File).name).toBe('customer_survey_2026.csv')
    expect(formData.get('name')).toBe('Cleaned survey')
    expect(formData.get('description')).toBe(
      'Uploaded from the test workspace.',
    )

    await act(async () => {
      resolveUpload?.({ status: 201, data: uploadedDataset })
      await uploadResponse
    })

    await waitFor(() => {
      expect(router.state.location.pathname).toBe(
        `/datasets/${TEST_DATASET_ID}`,
      )
    })
    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Cleaned survey',
      }),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('dialog', { name: 'Upload dataset' }),
    ).not.toBeInTheDocument()
    expect(await screen.findByText('Profiling summary')).toBeInTheDocument()
  })

  it('shows field-level server errors and structured CSV validation issues while keeping the form editable', async () => {
    let postAttempts = 0
    installListApi((config) => {
      if (config.method === 'post' && config.url === '/datasets/') {
        postAttempts += 1
        if (postAttempts === 1) {
          return {
            status: 400,
            data: { file: ['The server could not read the uploaded file.'] },
          }
        }
        return {
          status: 400,
          data: {
            code: 'dataset_invalid',
            message: 'Dataset validation failed.',
            errors: [
              {
                code: 'empty_file',
                message: 'The uploaded file contains no header row.',
              },
              {
                code: 'malformed_row',
                message: 'Row has fewer fields than the header.',
                row_number: 3,
                column: 'age',
              },
            ],
          },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user } = renderApp({ route: '/datasets', token: TEST_TOKEN })
    const dialog = await openUploadDialog(user)
    await user.upload(
      within(dialog).getByLabelText('CSV file'),
      createCsvFile(),
    )

    await user.click(
      within(dialog).getByRole('button', { name: 'Upload dataset' }),
    )

    expect(
      await within(dialog).findByText(
        'The server could not read the uploaded file.',
      ),
    ).toBeInTheDocument()
    expect(within(dialog).getByLabelText('CSV file')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
    expect(within(dialog).queryByRole('alert')).not.toBeInTheDocument()
    expect(
      within(dialog).getByRole('button', { name: 'Upload dataset' }),
    ).toBeEnabled()

    await user.click(
      within(dialog).getByRole('button', { name: 'Upload dataset' }),
    )

    expect(
      await within(dialog).findByText('Dataset validation failed.'),
    ).toBeInTheDocument()
    expect(
      within(dialog).getByText('The uploaded file contains no header row.'),
    ).toBeInTheDocument()
    expect(
      within(dialog).getByText('Row has fewer fields than the header.'),
    ).toBeInTheDocument()
    expect(
      within(dialog).getByText('(Row 3 · Column "age")'),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('CSV validation issues')).toBeInTheDocument()
    expect(
      within(dialog).getByRole('button', { name: 'Upload dataset' }),
    ).toBeEnabled()
    expect(
      screen.getByRole('dialog', { name: 'Upload dataset' }),
    ).toBeInTheDocument()
    expect(postAttempts).toBe(2)
  })

  it('shows a normalised network error and allows closing the dialog', async () => {
    installListApi((config) => {
      if (config.method === 'post' && config.url === '/datasets/') {
        throw new MockNetworkError('ERR_NETWORK')
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user } = renderApp({ route: '/datasets', token: TEST_TOKEN })
    const dialog = await openUploadDialog(user)
    await user.upload(
      within(dialog).getByLabelText('CSV file'),
      createCsvFile(),
    )
    await user.click(
      within(dialog).getByRole('button', { name: 'Upload dataset' }),
    )

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'Unable to reach the ASDE server. Check your connection and try again.',
    )
    expect(
      within(dialog).getByRole('button', { name: 'Upload dataset' }),
    ).toBeEnabled()
    expect(
      within(dialog).queryByRole('progressbar'),
    ).not.toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    await waitFor(() => {
      expect(
        screen.queryByRole('dialog', { name: 'Upload dataset' }),
      ).not.toBeInTheDocument()
    })
  })

  it('aborts an in-flight upload without showing a server error', async () => {
    const api = installListApi((config) => {
      if (config.method === 'post' && config.url === '/datasets/') {
        return new Promise<MockApiResult>((_resolve, reject) => {
          config.signal?.addEventListener?.('abort', () => {
            reject(new AxiosError('canceled', 'ERR_CANCELED', config))
          })
        })
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user } = renderApp({ route: '/datasets', token: TEST_TOKEN })
    const dialog = await openUploadDialog(user)
    await user.upload(
      within(dialog).getByLabelText('CSV file'),
      createCsvFile(),
    )
    await user.click(
      within(dialog).getByRole('button', { name: 'Upload dataset' }),
    )
    await within(dialog).findByRole('button', { name: 'Uploading...' })

    await user.click(
      within(dialog).getByRole('button', { name: 'Cancel upload' }),
    )

    expect(
      await within(dialog).findByRole('button', { name: 'Upload dataset' }),
    ).toBeEnabled()
    expect(within(dialog).queryByRole('alert')).not.toBeInTheDocument()
    expect(
      within(dialog).getByRole('button', { name: 'Cancel' }),
    ).toBeEnabled()
    expect(api.calls.filter((call) => call.method === 'post')).toHaveLength(1)
  })
})
