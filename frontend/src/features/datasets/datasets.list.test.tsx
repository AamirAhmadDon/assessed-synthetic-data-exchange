import { act, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Dataset } from '@/features/datasets/types/dataset'
import { installAuthenticatedMockApi } from '@/test/authenticatedApi'
import {
  createTestDataset,
  TEST_DATASET_ID,
  TEST_TOKEN,
} from '@/test/fixtures'
import type { MockApiResult } from '@/test/mockApi'
import { renderApp } from '@/test/renderApp'

function createDatasetPage(page: number): Dataset[] {
  const start = (page - 1) * 20
  return Array.from({ length: page === 1 ? 20 : 1 }, (_, index) => {
    const ordinal = start + index + 1
    return createTestDataset({
      id: `00000000-0000-4000-8000-${String(ordinal).padStart(12, '0')}`,
      name: `Dataset ${ordinal}`,
      original_filename: `dataset_${ordinal}.csv`,
    })
  })
}

describe('DatasetsPage', () => {
  it('loads datasets with auth and pagination parameters, then navigates pages', async () => {
    let resolveFirstPage: ((value: MockApiResult) => void) | undefined
    const firstPageResponse = new Promise<MockApiResult>((resolve) => {
      resolveFirstPage = resolve
    })

    const api = installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === '/datasets/') {
        const page = Number(config.params?.page ?? 1)
        if (page === 1) return firstPageResponse
        if (page === 2) {
          return {
            data: {
              count: 21,
              next: null,
              previous: 'http://example.test/api/v1/datasets/?page=1',
              results: createDatasetPage(2),
            },
          }
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user, router } = renderApp({
      route: '/datasets',
      token: TEST_TOKEN,
    })

    expect(
      await screen.findByText('Loading datasets...'),
    ).toBeInTheDocument()

    await act(async () => {
      resolveFirstPage?.({
        data: {
          count: 21,
          next: 'http://example.test/api/v1/datasets/?page=2',
          previous: null,
          results: createDatasetPage(1),
        },
      })
      await firstPageResponse
    })

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Datasets' }),
    ).toBeInTheDocument()
    expect(await screen.findByText('Dataset 1')).toBeInTheDocument()
    expect(
      screen.getByText(/Showing 1–20 of 21 datasets\./),
    ).toBeInTheDocument()
    expect(screen.getAllByText('2 KB').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Validated').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Completed').length).toBeGreaterThan(0)

    const listCall = api.calls.find((call) => call.url === '/datasets/')
    expect(listCall?.params).toEqual({ page: 1, page_size: 20 })
    expect(listCall?.headers.get('Authorization')).toBe(
      `Token ${TEST_TOKEN}`,
    )

    const previous = screen.getByRole('button', { name: 'Previous' })
    expect(previous).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Next' }))

    expect(await screen.findByText('Dataset 21')).toBeInTheDocument()
    expect(
      screen.getByText(/Showing 21–21 of 21 datasets\./),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Previous' })).toBeEnabled()
    expect(router.state.location.search).toBe('?page=2')
    expect(
      api.calls.filter((call) => call.url === '/datasets/').at(-1)?.params,
    ).toEqual({ page: 2, page_size: 20 })

    await user.click(screen.getByRole('button', { name: 'Previous' }))
    await waitFor(() => {
      expect(router.state.location.search).toBe('')
    })
  })

  it('shows an honest empty state when there are no datasets', async () => {
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === '/datasets/') {
        return {
          data: { count: 0, next: null, previous: null, results: [] },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    renderApp({ route: '/datasets', token: TEST_TOKEN })

    expect(await screen.findByText('No datasets yet')).toBeInTheDocument()
    expect(
      screen.getByText(
        /Upload a CSV dataset to validate its structure/,
      ),
    ).toBeInTheDocument()
    expect(screen.queryByRole('row')).not.toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Upload dataset' }).length).toBeGreaterThan(0)
  })

  it('shows a list error and recovers when the user retries', async () => {
    let attempts = 0
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === '/datasets/') {
        attempts += 1
        if (attempts === 1) {
          return {
            status: 500,
            data: { detail: 'Dataset storage is temporarily unavailable.' },
          }
        }
        return {
          data: {
            count: 1,
            next: null,
            previous: null,
            results: [createTestDataset()],
          },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user } = renderApp({ route: '/datasets', token: TEST_TOKEN })

    expect(
      await screen.findByText('Dataset storage is temporarily unavailable.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Could not load datasets')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('Customer survey 2026')).toBeInTheDocument()
    expect(attempts).toBe(2)
    expect(
      screen.queryByText('Could not load datasets'),
    ).not.toBeInTheDocument()
  })

  it('explains an out-of-range page and returns to the first page', async () => {
    const requestedPages: number[] = []
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === '/datasets/') {
        const page = Number(config.params?.page ?? 1)
        requestedPages.push(page)
        if (page > 1) {
          return { status: 404, data: { detail: 'Invalid page.' } }
        }
        return {
          data: {
            count: 1,
            next: null,
            previous: null,
            results: [createTestDataset()],
          },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user, router } = renderApp({
      route: '/datasets?page=4',
      token: TEST_TOKEN,
    })

    expect(
      await screen.findByText('This dataset page is not available'),
    ).toBeInTheDocument()
    expect(requestedPages).toEqual([4])

    await user.click(screen.getByRole('button', { name: 'Go to first page' }))

    expect(await screen.findByText('Customer survey 2026')).toBeInTheDocument()
    expect(router.state.location.search).toBe('')
    expect(requestedPages).toEqual([4, 1])
  })

  it('confirms deletion, shows pending state and refreshes the list cache', async () => {
    let datasets = [
      createTestDataset(),
      createTestDataset({
        id: '9b8d3d1e-4a6e-4b0e-8d43-3c1f8a6e2b77',
        name: 'Support tickets 2026',
        original_filename: 'support_tickets.csv',
      }),
    ]
    let resolveDelete: ((value: MockApiResult) => void) | undefined
    const deleteResponse = new Promise<MockApiResult>((resolve) => {
      resolveDelete = resolve
    })

    const api = installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === '/datasets/') {
        return {
          data: {
            count: datasets.length,
            next: null,
            previous: null,
            results: datasets,
          },
        }
      }
      if (
        config.method === 'delete' &&
        config.url === `/datasets/${TEST_DATASET_ID}/`
      ) {
        return deleteResponse
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user } = renderApp({ route: '/datasets', token: TEST_TOKEN })

    expect(
      await screen.findByText('Customer survey 2026'),
    ).toBeInTheDocument()

    await user.click(
      screen.getByRole('button', { name: 'Delete Customer survey 2026' }),
    )
    const dialog = await screen.findByRole('dialog', {
      name: 'Delete dataset',
    })
    expect(
      within(dialog).getByText(/permanently deletes the dataset/),
    ).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    await waitFor(() => {
      expect(
        screen.queryByRole('dialog', { name: 'Delete dataset' }),
      ).not.toBeInTheDocument()
    })
    expect(api.calls.some((call) => call.method === 'delete')).toBe(false)

    await user.click(
      screen.getByRole('button', { name: 'Delete Customer survey 2026' }),
    )
    const confirmDialog = await screen.findByRole('dialog', {
      name: 'Delete dataset',
    })
    await user.click(
      within(confirmDialog).getByRole('button', { name: 'Delete dataset' }),
    )

    const deleteCall = api.calls.find((call) => call.method === 'delete')
    expect(deleteCall?.url).toBe(`/datasets/${TEST_DATASET_ID}/`)
    expect(deleteCall?.headers.get('Authorization')).toBe(
      `Token ${TEST_TOKEN}`,
    )

    const pendingButton = await within(confirmDialog).findByRole('button', {
      name: 'Deleting...',
    })
    expect(pendingButton).toBeDisabled()
    expect(confirmDialog).toHaveAttribute('aria-busy', 'true')

    datasets = datasets.filter((dataset) => dataset.id !== TEST_DATASET_ID)
    await act(async () => {
      resolveDelete?.({ status: 204, data: null })
      await deleteResponse
    })

    await waitFor(() => {
      expect(
        screen.queryByRole('dialog', { name: 'Delete dataset' }),
      ).not.toBeInTheDocument()
    })
    expect(
      screen.queryByText('Customer survey 2026'),
    ).not.toBeInTheDocument()
    expect(screen.getByText('Support tickets 2026')).toBeInTheDocument()
    expect(
      api.calls.filter(
        (call) => call.method === 'get' && call.url === '/datasets/',
      ).length,
    ).toBe(2)
  })

  it('keeps the delete dialog open and shows the backend error on failure', async () => {
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === '/datasets/') {
        return {
          data: {
            count: 1,
            next: null,
            previous: null,
            results: [createTestDataset()],
          },
        }
      }
      if (
        config.method === 'delete' &&
        config.url === `/datasets/${TEST_DATASET_ID}/`
      ) {
        return {
          status: 409,
          data: { detail: 'Dataset is currently locked by another operation.' },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user } = renderApp({ route: '/datasets', token: TEST_TOKEN })

    await screen.findByText('Customer survey 2026')
    await user.click(
      screen.getByRole('button', { name: 'Delete Customer survey 2026' }),
    )
    const dialog = await screen.findByRole('dialog', {
      name: 'Delete dataset',
    })
    await user.click(
      within(dialog).getByRole('button', { name: 'Delete dataset' }),
    )

    expect(
      await within(dialog).findByText(
        'Dataset is currently locked by another operation.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('dialog', { name: 'Delete dataset' }),
    ).toBeInTheDocument()
    expect(
      within(dialog).getByRole('button', { name: 'Delete dataset' }),
    ).toBeEnabled()
    expect(
      screen.getByRole('link', {
        name: 'Customer survey 2026',
        hidden: true,
      }),
    ).toBeInTheDocument()
  })
})
