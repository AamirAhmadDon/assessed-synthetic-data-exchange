import { act, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { installAuthenticatedMockApi } from '@/test/authenticatedApi'
import {
  createTestDataset,
  TEST_DATASET_ID,
  TEST_TOKEN,
} from '@/test/fixtures'
import type { MockApiResult } from '@/test/mockApi'
import { renderApp } from '@/test/renderApp'

const EMPTY_LIST = { count: 0, next: null, previous: null, results: [] }

describe('ProfilingPage', () => {
  it('loads the dataset profiling index and links each row to its report workspace', async () => {
    let resolveList: ((value: MockApiResult) => void) | undefined
    const listResponse = new Promise<MockApiResult>((resolve) => {
      resolveList = resolve
    })
    const datasets = [
      createTestDataset({
        id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
        name: 'Completed dataset',
        profile_status: 'completed',
        profile_status_display: 'Completed',
      }),
      createTestDataset({
        id: 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
        name: 'Failed profile dataset',
        profile_status: 'failed',
        profile_status_display: 'Failed',
        profile_error: 'Engine could not parse numeric values.',
      }),
      createTestDataset({
        id: 'cccccccc-cccc-4ccc-8ccc-cccccccccccc',
        name: 'Not profiled dataset',
        profile_status: 'not_profiled',
        profile_status_display: 'Not profiled',
        profile_error: '',
      }),
      createTestDataset({
        id: 'dddddddd-dddd-4ddd-8ddd-dddddddddddd',
        name: 'In progress dataset',
        profile_status: 'profiling',
        profile_status_display: 'Profiling',
        profile_error: '',
      }),
    ]
    const api = installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === '/datasets/') {
        return listResponse
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    renderApp({ route: '/profiling', token: TEST_TOKEN })

    expect(
      await screen.findByText('Loading datasets for profiling...'),
    ).toBeInTheDocument()

    await act(async () => {
      resolveList?.({
        data: { count: 4, next: null, previous: null, results: datasets },
      })
      await listResponse
    })

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Profiling' }),
    ).toBeInTheDocument()
    expect(
      await screen.findByRole('heading', {
        level: 2,
        name: 'Datasets and profiling status',
      }),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Showing 1–4 of 4 datasets\./),
    ).toBeInTheDocument()

    const completedRow = screen
      .getByText('Completed dataset')
      .closest('tr') as HTMLElement
    expect(
      within(completedRow).getByRole('link', {
        name: /View report for Completed dataset/,
      }),
    ).toHaveAttribute(
      'href',
      '/profiling/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
    )
    expect(within(completedRow).getByText('Validated')).toBeInTheDocument()
    expect(within(completedRow).getByText('Completed')).toBeInTheDocument()
    expect(within(completedRow).getByText(/120 rows/)).toBeInTheDocument()

    const failedRow = screen
      .getByText('Failed profile dataset')
      .closest('tr') as HTMLElement
    expect(
      within(failedRow).getByRole('link', {
        name: /Open & retry for Failed profile dataset/,
      }),
    ).toHaveAttribute(
      'href',
      '/profiling/bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
    )
    expect(
      within(failedRow).getByText('Engine could not parse numeric values.'),
    ).toBeInTheDocument()

    const notProfiledRow = screen
      .getByText('Not profiled dataset')
      .closest('tr') as HTMLElement
    expect(
      within(notProfiledRow).getByRole('link', {
        name: /Run profiling for Not profiled dataset/,
      }),
    ).toHaveAttribute(
      'href',
      '/profiling/cccccccc-cccc-4ccc-8ccc-cccccccccccc',
    )

    const inProgressRow = screen
      .getByText('In progress dataset')
      .closest('tr') as HTMLElement
    expect(
      within(inProgressRow).getByRole('link', {
        name: /Open report for In progress dataset/,
      }),
    ).toBeInTheDocument()

    const listCall = api.calls.find((call) => call.url === '/datasets/')
    expect(listCall?.params).toEqual({ page: 1, page_size: 20 })
    expect(listCall?.headers.get('Authorization')).toBe(
      `Token ${TEST_TOKEN}`,
    )
  })

  it('pages through datasets using backend pagination parameters', async () => {
    const pageOne = Array.from({ length: 20 }, (_, index) =>
      createTestDataset({
        id: `00000000-0000-4000-8000-${String(index + 1).padStart(12, '0')}`,
        name: `Profile dataset ${index + 1}`,
      }),
    )
    const pageTwo = [
      createTestDataset({
        id: '00000000-0000-4000-8000-000000000021',
        name: 'Profile dataset 21',
      }),
    ]
    const requestedPages: number[] = []
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === '/datasets/') {
        const page = Number(config.params?.page ?? 1)
        requestedPages.push(page)
        if (page === 1) {
          return {
            data: {
              count: 21,
              next: 'http://example.test/api/v1/datasets/?page=2',
              previous: null,
              results: pageOne,
            },
          }
        }
        return {
          data: {
            count: 21,
            next: null,
            previous: 'http://example.test/api/v1/datasets/?page=1',
            results: pageTwo,
          },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user, router } = renderApp({
      route: '/profiling',
      token: TEST_TOKEN,
    })

    expect(await screen.findByText('Profile dataset 1')).toBeInTheDocument()
    expect(
      screen.getByText(/Showing 1–20 of 21 datasets\./),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Next' }))

    expect(await screen.findByText('Profile dataset 21')).toBeInTheDocument()
    expect(
      screen.getByText(/Showing 21–21 of 21 datasets\./),
    ).toBeInTheDocument()
    expect(router.state.location.search).toBe('?page=2')
    expect(requestedPages).toEqual([1, 2])
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Previous' }))
    await waitFor(() => {
      expect(router.state.location.search).toBe('')
    })
    expect(await screen.findByText('Profile dataset 1')).toBeInTheDocument()
  })

  it('shows an empty state linking to dataset upload when no datasets exist', async () => {
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === '/datasets/') {
        return { data: EMPTY_LIST }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    renderApp({ route: '/profiling', token: TEST_TOKEN })

    expect(
      await screen.findByText('No datasets available to profile'),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /Go to datasets/ }),
    ).toHaveAttribute('href', '/datasets')
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('shows a retrieval error and recovers when retried', async () => {
    let attempts = 0
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === '/datasets/') {
        attempts += 1
        if (attempts === 1) {
          return {
            status: 503,
            data: { detail: 'Profiling index is temporarily unavailable.' },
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

    const { user } = renderApp({ route: '/profiling', token: TEST_TOKEN })

    expect(
      await screen.findByText('Profiling index is temporarily unavailable.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Could not load datasets')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('Customer survey 2026')).toBeInTheDocument()
    expect(attempts).toBe(2)
    expect(
      screen.queryByText('Profiling index is temporarily unavailable.'),
    ).not.toBeInTheDocument()
  })

  it('explains an out-of-range page and returns to the first page', async () => {
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === '/datasets/') {
        const page = Number(config.params?.page ?? 1)
        if (page > 1) {
          return { status: 404, data: { detail: 'Invalid page.' } }
        }
        return {
          data: {
            count: 1,
            next: null,
            previous: null,
            results: [createTestDataset({ id: TEST_DATASET_ID })],
          },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user, router } = renderApp({
      route: '/profiling?page=7',
      token: TEST_TOKEN,
    })

    expect(
      await screen.findByText('This dataset page is not available'),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Go to first page' }))

    expect(await screen.findByText('Customer survey 2026')).toBeInTheDocument()
    expect(router.state.location.search).toBe('')
  })
})
