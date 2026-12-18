import { act, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { installAuthenticatedMockApi } from '@/test/authenticatedApi'
import {
  createTestDataset,
  createTestProfileReport,
  TEST_DATASET_ID,
  TEST_TOKEN,
} from '@/test/fixtures'
import type { MockApiResult } from '@/test/mockApi'
import { renderApp } from '@/test/renderApp'

const DETAIL_URL = `/datasets/${TEST_DATASET_ID}/`
const PROFILE_URL = `/datasets/${TEST_DATASET_ID}/profile/`
const EMPTY_LIST = { count: 0, next: null, previous: null, results: [] }

function profileNotFound(): MockApiResult {
  return {
    status: 404,
    data: { detail: 'No profiling report is available for this dataset.' },
  }
}

describe('DatasetDetailPage', () => {
  it('directly loads metadata, schema and the latest profiling summary with active navigation', async () => {
    const dataset = createTestDataset()
    const report = createTestProfileReport()
    const api = installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        return { data: dataset }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return { data: report }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    renderApp({
      route: `/datasets/${TEST_DATASET_ID}`,
      token: TEST_TOKEN,
    })

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Customer survey 2026',
      }),
    ).toBeInTheDocument()

    const breadcrumb = screen.getByRole('navigation', { name: 'Breadcrumb' })
    expect(
      within(breadcrumb).getByRole('link', { name: 'Datasets' }),
    ).toHaveAttribute('href', '/datasets')
    expect(within(breadcrumb).getByText('Customer survey 2026')).toHaveAttribute(
      'aria-current',
      'page',
    )

    const sidebar = screen.getByRole('complementary', {
      name: 'Workspace sidebar',
    })
    expect(
      within(sidebar).getByRole('link', { name: /^Datasets/ }),
    ).toHaveAttribute('aria-current', 'page')

    const metadataCard = screen
      .getByText('Dataset metadata')
      .closest('[data-slot="card"]') as HTMLElement
    expect(
      within(metadataCard).getByText(
        'Q4 customer survey responses used for profiling review.',
      ),
    ).toBeInTheDocument()
    expect(within(metadataCard).getByText('@alice')).toBeInTheDocument()
    expect(
      within(metadataCard).getByText('customer_survey_2026.csv'),
    ).toBeInTheDocument()
    expect(within(metadataCard).getAllByText('CSV').length).toBeGreaterThan(0)
    expect(within(metadataCard).getByText('2 KB')).toBeInTheDocument()
    expect(within(metadataCard).getByText(TEST_DATASET_ID)).toBeInTheDocument()

    const schemaCard = screen
      .getByText('Schema', { selector: 'h2' })
      .closest('[data-slot="card"]') as HTMLElement
    const customerRow = within(schemaCard)
      .getByText('customer_id')
      .closest('tr') as HTMLElement
    expect(within(customerRow).getByText('0')).toBeInTheDocument()
    expect(within(customerRow).getByText('Integer')).toBeInTheDocument()
    expect(within(customerRow).getByText('No')).toBeInTheDocument()
    const emailRow = within(schemaCard)
      .getByText('email')
      .closest('tr') as HTMLElement
    expect(within(emailRow).getByText('5')).toBeInTheDocument()
    expect(within(emailRow).getByText('String')).toBeInTheDocument()
    expect(within(emailRow).getByText('Yes')).toBeInTheDocument()

    const profileCard = screen
      .getByText('Profiling summary')
      .closest('[data-slot="card"]') as HTMLElement
    expect(
      await within(profileCard).findByText('97.5%'),
    ).toBeInTheDocument()
    expect(
      within(profileCard).getByText('18 missing cells (2.5%)'),
    ).toBeInTheDocument()
    expect(within(profileCard).getByText('Engine 1.0.0')).toBeInTheDocument()
    expect(
      within(profileCard).getByRole('link', {
        name: /View full profiling report/,
      }),
    ).toHaveAttribute('href', `/profiling/${TEST_DATASET_ID}`)

    for (const url of ['/accounts/me/', DETAIL_URL, PROFILE_URL]) {
      const call = api.calls.find((request) => request.url === url)
      expect(call?.headers.get('Authorization')).toBe(`Token ${TEST_TOKEN}`)
    }
  })

  it('shows a profiling failure warning and an honest no-report state', async () => {
    const dataset = createTestDataset({
      profile_status: 'failed',
      profile_status_display: 'Failed',
      profile_error: 'Unable to parse numeric column "age".',
    })
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        return { data: dataset }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return profileNotFound()
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    renderApp({
      route: `/datasets/${TEST_DATASET_ID}`,
      token: TEST_TOKEN,
    })

    await screen.findByRole('heading', {
      level: 1,
      name: 'Customer survey 2026',
    })
    expect(
      await screen.findByText('The latest profiling attempt failed'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Unable to parse numeric column "age".'),
    ).toBeInTheDocument()
    expect(
      await screen.findByText('No profiling report is available yet'),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /Open profiling workspace/ }),
    ).toHaveAttribute('href', `/profiling/${TEST_DATASET_ID}`)
    expect(screen.getAllByText('Failed').length).toBeGreaterThanOrEqual(2)
    expect(
      screen.queryByText('Could not load profiling report'),
    ).not.toBeInTheDocument()
  })

  it('re-validates the dataset with a pending state and refreshes dataset and profiling queries', async () => {
    let dataset = createTestDataset()
    let detailCalls = 0
    let profileCalls = 0
    let resolveValidate: ((value: MockApiResult) => void) | undefined
    const validateResponse = new Promise<MockApiResult>((resolve) => {
      resolveValidate = resolve
    })

    const api = installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        detailCalls += 1
        return { data: dataset }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        profileCalls += 1
        return { data: createTestProfileReport() }
      }
      if (
        config.method === 'post' &&
        config.url === `/datasets/${TEST_DATASET_ID}/validate/`
      ) {
        return validateResponse
      }
      if (config.method === 'get' && config.url === '/datasets/') {
        return { data: EMPTY_LIST }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user } = renderApp({
      route: `/datasets/${TEST_DATASET_ID}`,
      token: TEST_TOKEN,
    })

    await screen.findByRole('heading', {
      level: 1,
      name: 'Customer survey 2026',
    })
    expect(await screen.findByText('Engine 1.0.0')).toBeInTheDocument()
    expect(detailCalls).toBe(1)
    expect(profileCalls).toBeGreaterThanOrEqual(1)

    await user.click(screen.getByRole('button', { name: 'Re-validate' }))

    const validating = await screen.findByRole('button', {
      name: 'Validating...',
    })
    expect(validating).toBeDisabled()
    expect(validating).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('button', { name: 'Delete' })).toBeDisabled()

    const validateCall = api.calls.find(
      (call) => call.method === 'post' && call.url?.endsWith('/validate/'),
    )
    expect(validateCall?.headers.get('Authorization')).toBe(
      `Token ${TEST_TOKEN}`,
    )

    dataset = createTestDataset({
      record_count: 121,
      updated_at: '2026-12-17T08:00:00Z',
    })
    await act(async () => {
      resolveValidate?.({ status: 200, data: dataset })
      await validateResponse
    })

    expect(
      await screen.findByText(
        'Validation completed. Dataset metadata has been refreshed.',
      ),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(detailCalls).toBe(2)
    })
    expect(profileCalls).toBeGreaterThanOrEqual(2)
    expect(
      screen.getByRole('button', { name: 'Re-validate' }),
    ).toBeEnabled()
    const metadataCard = screen
      .getByText('Dataset metadata')
      .closest('[data-slot="card"]') as HTMLElement
    expect(within(metadataCard).getByText('121')).toBeInTheDocument()
  })

  it('shows structured validation issues when re-validation fails and refreshes the persisted status', async () => {
    let dataset = createTestDataset()
    let profileAvailable = true
    let detailCalls = 0
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        detailCalls += 1
        return { data: dataset }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return profileAvailable
          ? { data: createTestProfileReport() }
          : profileNotFound()
      }
      if (
        config.method === 'post' &&
        config.url === `/datasets/${TEST_DATASET_ID}/validate/`
      ) {
        profileAvailable = false
        dataset = createTestDataset({
          record_count: null,
          column_count: null,
          schema: [],
          status: 'failed',
          status_display: 'Failed',
          validation_errors: [
            {
              code: 'malformed_row',
              message: 'Row 2 has an unclosed quote.',
              row_number: 2,
              column: 'age',
            },
          ],
        })
        return {
          status: 400,
          data: {
            code: 'dataset_invalid',
            message: 'Dataset validation failed.',
            errors: dataset.validation_errors,
          },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user } = renderApp({
      route: `/datasets/${TEST_DATASET_ID}`,
      token: TEST_TOKEN,
    })

    await screen.findByRole('heading', {
      level: 1,
      name: 'Customer survey 2026',
    })
    await screen.findByText('Engine 1.0.0')

    await user.click(screen.getByRole('button', { name: 'Re-validate' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Dataset validation failed.',
    )
    expect(
      screen.getByText('Row 2 has an unclosed quote.'),
    ).toBeInTheDocument()
    expect(screen.getByText('(Row 2 · Column "age")')).toBeInTheDocument()
    await waitFor(() => {
      expect(detailCalls).toBe(2)
    })
    expect(screen.getByText('Failed')).toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: 'Validation errors' }),
    ).not.toBeInTheDocument()
    expect(
      await screen.findByText('No profiling report is available yet'),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Re-validate' }),
    ).toBeEnabled()
  })

  it('deletes the dataset from its detail page and returns to the refreshed list', async () => {
    const dataset = createTestDataset()
    const api = installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        return { data: dataset }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return { data: createTestProfileReport() }
      }
      if (
        config.method === 'delete' &&
        config.url === DETAIL_URL
      ) {
        return { status: 204, data: null }
      }
      if (config.method === 'get' && config.url === '/datasets/') {
        return { data: EMPTY_LIST }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user, router } = renderApp({
      route: `/datasets/${TEST_DATASET_ID}`,
      token: TEST_TOKEN,
    })

    await screen.findByRole('heading', {
      level: 1,
      name: 'Customer survey 2026',
    })

    await user.click(screen.getByRole('button', { name: 'Delete' }))
    const dialog = await screen.findByRole('dialog', {
      name: 'Delete dataset',
    })
    await user.click(
      within(dialog).getByRole('button', { name: 'Delete dataset' }),
    )

    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/datasets')
    })
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Datasets' }),
    ).toBeInTheDocument()
    expect(await screen.findByText('No datasets yet')).toBeInTheDocument()
    const deleteCall = api.calls.find((call) => call.method === 'delete')
    expect(deleteCall?.url).toBe(DETAIL_URL)
    expect(deleteCall?.headers.get('Authorization')).toBe(
      `Token ${TEST_TOKEN}`,
    )
  })

  it('shows a not-found error and recovers when retried', async () => {
    let attempts = 0
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        attempts += 1
        if (attempts === 1) {
          return {
            status: 404,
            data: { detail: 'No Dataset matches the given query.' },
          }
        }
        return { data: createTestDataset() }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return { data: createTestProfileReport() }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user } = renderApp({
      route: `/datasets/${TEST_DATASET_ID}`,
      token: TEST_TOKEN,
    })

    expect(await screen.findByText('Dataset not found')).toBeInTheDocument()
    expect(
      screen.getByText(
        'This dataset does not exist or is not available to your account.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /Back to datasets/ }),
    ).toHaveAttribute('href', '/datasets')

    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Customer survey 2026',
      }),
    ).toBeInTheDocument()
    expect(attempts).toBe(2)
  })

  it('shows an access-denied state for forbidden datasets', async () => {
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        return {
          status: 403,
          data: { detail: 'You do not have permission to access this dataset.' },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    renderApp({
      route: `/datasets/${TEST_DATASET_ID}`,
      token: TEST_TOKEN,
    })

    expect(await screen.findByText('Access denied')).toBeInTheDocument()
    expect(
      screen.getByText('You do not have permission to access this dataset.'),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /Back to datasets/ }),
    ).toHaveAttribute('href', '/datasets')
  })
})
