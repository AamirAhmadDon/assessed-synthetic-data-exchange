import { act, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { ColumnStatistic, ProfilingReport } from '@/features/profiling/types/profiling'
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
const PROFILE_PAGE_ROUTE = `/profiling/${TEST_DATASET_ID}`

function cardByHeading(name: string): HTMLElement {
  const heading = screen.getByRole('heading', { level: 2, name })
  return heading.closest('[data-slot="card"]') as HTMLElement
}

function profileNotFound(): MockApiResult {
  return {
    status: 404,
    data: { detail: 'No profiling report is available for this dataset.' },
  }
}

function createReportWithoutMissingValues(): ProfilingReport {
  const base = createTestProfileReport()
  return createTestProfileReport({
    column_statistics: base.column_statistics.map((column) => ({
      ...column,
      missing_count: 0,
      missing_percentage: 0,
    })),
    summary: {
      ...base.summary,
      total_missing_values: 0,
      missing_value_percentage: 0,
      rows_with_missing: 0,
    },
    quality_report: {
      ...base.quality_report,
      missing_cells: 0,
      missing_percentage: 0,
      completeness_percentage: 100,
      rows_with_missing: 0,
      columns_with_missing: [],
      findings: [
        {
          code: 'duplicate_records',
          severity: 'warning',
          message: '2 duplicate record(s) were detected.',
        },
      ],
    },
  })
}

describe('ProfilingDetailPage', () => {
  it('renders the persisted report summary, quality findings, charts, tables, column details and sensitive-data analysis', async () => {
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

    renderApp({ route: PROFILE_PAGE_ROUTE, token: TEST_TOKEN })

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Customer survey 2026',
      }),
    ).toBeInTheDocument()

    expect(
      screen.getByText(
        /Report generated .*Engine 1\.0\.0.*Completed in 1\.45 s.*File size 2 KB.*In-memory usage 15\.0 KB/,
      ),
    ).toBeInTheDocument()
    expect(screen.getByText('Numeric: 2')).toBeInTheDocument()
    expect(screen.getByText('Categorical: 1')).toBeInTheDocument()
    expect(screen.getByText('String: 1')).toBeInTheDocument()
    expect(screen.getByText('Boolean: 1')).toBeInTheDocument()
    expect(screen.getByText('Datetime: 1')).toBeInTheDocument()

    const breadcrumb = screen.getByRole('navigation', { name: 'Breadcrumb' })
    expect(
      within(breadcrumb).getByRole('link', { name: 'Profiling' }),
    ).toHaveAttribute('href', '/profiling')
    expect(within(breadcrumb).getByText('Customer survey 2026')).toHaveAttribute(
      'aria-current',
      'page',
    )
    const sidebar = screen.getByRole('complementary', {
      name: 'Workspace sidebar',
    })
    expect(
      within(sidebar).getByRole('link', { name: /^Profiling/ }),
    ).toHaveAttribute('aria-current', 'page')
    expect(within(screen.getByRole('banner')).getByText('Profiling')).toBeInTheDocument()

    expect(
      screen.getByRole('link', { name: 'Dataset details' }),
    ).toHaveAttribute('href', `/datasets/${TEST_DATASET_ID}`)
    expect(
      screen.getByRole('button', { name: 'Re-profile' }),
    ).toBeEnabled()

    const reportNav = screen.getByRole('navigation', {
      name: 'Report sections',
    })
    for (const [label, id] of [
      ['Quality', 'quality'],
      ['Missing values', 'missing-values'],
      ['Distributions', 'distributions'],
      ['Column statistics', 'column-statistics'],
      ['Sensitive data', 'sensitive-data'],
    ] as const) {
      expect(within(reportNav).getByRole('link', { name: label })).toHaveAttribute(
        'href',
        `#${id}`,
      )
    }

    const qualityCard = cardByHeading('Quality report')
    expect(within(qualityCard).getByText('720')).toBeInTheDocument()
    expect(within(qualityCard).getByText('97.5%')).toBeInTheDocument()
    expect(within(qualityCard).getByText('14')).toBeInTheDocument()
    expect(
      within(qualityCard).getByText('18 of 720 cells are missing.'),
    ).toBeInTheDocument()
    expect(
      within(qualityCard).getByText('2 duplicate record(s) were detected.'),
    ).toBeInTheDocument()
    expect(
      within(qualityCard).getByText(
        /Potential identifiers or sensitive columns were flagged/,
      ),
    ).toBeInTheDocument()
    expect(within(qualityCard).getByText('Info')).toBeInTheDocument()
    expect(within(qualityCard).getAllByText('Warning')).toHaveLength(2)

    const missingCard = cardByHeading('Missing values by column')
    const missingFigure = within(missingCard).getByRole('figure', {
      name: 'Missing values by column chart',
    })
    expect(within(missingFigure).getByText('Missing cells per column.')).toBeInTheDocument()
    expect(missingFigure.querySelector('svg')).not.toBeNull()
    const missingTable = within(missingCard).getByRole('table')
    const missingRows = within(missingTable).getAllByRole('row')
    expect(missingRows).toHaveLength(3)
    expect(within(missingRows[1]!).getByText('email')).toBeInTheDocument()
    expect(within(missingRows[1]!).getByText('12')).toBeInTheDocument()
    expect(within(missingRows[1]!).getByText('10%')).toBeInTheDocument()
    expect(within(missingRows[2]!).getByText('age')).toBeInTheDocument()
    expect(within(missingRows[2]!).getByText('6')).toBeInTheDocument()
    expect(within(missingRows[2]!).getByText('5%')).toBeInTheDocument()

    const distributionsCard = cardByHeading('Distribution visualisations')
    expect(
      within(distributionsCard).getByText(
        /backend does not return numeric histogram bins/i,
      ),
    ).toBeInTheDocument()
    const categorySelect = within(distributionsCard).getByLabelText(
      'Categorical or string column',
    )
    expect(categorySelect).toHaveValue('country')
    expect(
      within(categorySelect)
        .getAllByRole('option')
        .map((option) => option.textContent),
    ).toEqual(['country (Categorical)'])
    const categoryFigure = within(distributionsCard).getByRole('figure', {
      name: 'Top values for country',
    })
    expect(categoryFigure.querySelector('svg')).not.toBeNull()
    const categoryTable = within(distributionsCard).getByRole('table')
    const countryRow = within(categoryTable)
      .getByText('US')
      .closest('tr') as HTMLElement
    expect(within(countryRow).getByText('60')).toBeInTheDocument()
    expect(within(countryRow).getByText('50%')).toBeInTheDocument()
    expect(
      within(distributionsCard).getByText(
        /Values were redacted for potential identifiers and are not charted:\s*email\./,
      ),
    ).toBeInTheDocument()

    const columnsCard = cardByHeading('Column statistics')
    expect(columnsCard.querySelectorAll('details')).toHaveLength(6)

    const ageDetails = within(columnsCard)
      .getByText('age', { selector: 'span' })
      .closest('details') as HTMLElement
    expect(within(ageDetails).getByText('Numeric statistics')).toBeInTheDocument()
    expect(within(ageDetails).getByText('41.2345')).toBeInTheDocument()
    expect(within(ageDetails).getByText('12.8')).toBeInTheDocument()
    expect(within(ageDetails).getByText('q1'.toUpperCase())).toBeInTheDocument()
    expect(
      within(ageDetails).getByText(
        /Numeric summaries only; the backend does not return histogram bins/,
      ),
    ).toBeInTheDocument()

    const countryDetails = within(columnsCard)
      .getByText('country', { selector: 'span' })
      .closest('details') as HTMLElement
    expect(
      within(countryDetails).getByText('Categorical statistics'),
    ).toBeInTheDocument()
    expect(within(countryDetails).getByText('0.0333')).toBeInTheDocument()
    expect(within(countryDetails).getByText(/US.*60.*50%/)).toBeInTheDocument()
    expect(
      within(countryDetails).getAllByRole('row').length,
    ).toBeGreaterThanOrEqual(5)

    const booleanDetails = within(columnsCard)
      .getByText('is_member', { selector: 'span' })
      .closest('details') as HTMLElement
    expect(
      within(booleanDetails).getByText('Boolean distribution'),
    ).toBeInTheDocument()
    expect(
      within(booleanDetails).getByRole('img', {
        name: 'Boolean counts: true 84 (70%), false 36 (30%)',
      }),
    ).toBeInTheDocument()
    expect(within(booleanDetails).getByText('70%')).toBeInTheDocument()
    expect(within(booleanDetails).getByText('30%')).toBeInTheDocument()

    const datetimeDetails = within(columnsCard)
      .getByText('signup_date', { selector: 'span' })
      .closest('details') as HTMLElement
    expect(
      within(datetimeDetails).getByText('Datetime statistics'),
    ).toBeInTheDocument()
    expect(
      within(datetimeDetails).getByText(/Jan 2, 2025/),
    ).toBeInTheDocument()
    expect(
      within(datetimeDetails).getByText(/Nov 20, 2026/),
    ).toBeInTheDocument()
    expect(within(datetimeDetails).getByText('687')).toBeInTheDocument()
    expect(within(datetimeDetails).getByText('UTC')).toBeInTheDocument()

    const customerDetails = within(columnsCard)
      .getByText('customer_id', { selector: 'span' })
      .closest('details') as HTMLElement
    expect(
      within(customerDetails).getByText(
        /Numeric summary statistics were redacted for this potential identifier/,
      ),
    ).toBeInTheDocument()
    expect(
      within(customerDetails).getByText(
        'Values and frequency statistics are redacted in this report.',
      ),
    ).toBeInTheDocument()

    const emailDetails = within(columnsCard)
      .getByText('email', { selector: 'span' })
      .closest('details') as HTMLElement
    expect(
      within(emailDetails).getByText(
        /Top-frequency values were redacted for this potential identifier/,
      ),
    ).toBeInTheDocument()
    expect(within(emailDetails).getAllByText('[redacted]').length).toBeGreaterThan(0)

    const sensitiveCard = cardByHeading('Sensitive-data candidates')
    expect(
      within(sensitiveCard).getByText(
        /These are heuristic candidates for manual review/,
      ),
    ).toBeInTheDocument()
    expect(
      within(sensitiveCard).getByText('Detected entity types (value-level, sampled)'),
    ).toBeInTheDocument()
    expect(within(sensitiveCard).getAllByText('EMAIL_ADDRESS').length).toBeGreaterThan(0)
    expect(
      within(sensitiveCard).getByText('Columns flagged for manual review'),
    ).toBeInTheDocument()
    expect(within(sensitiveCard).getAllByText('customer_id').length).toBeGreaterThanOrEqual(2)
    expect(within(sensitiveCard).getAllByText('email').length).toBeGreaterThanOrEqual(2)

    const emailCandidate = within(sensitiveCard)
      .getByRole('heading', { level: 4, name: 'email' })
      .closest('li') as HTMLElement
    expect(within(emailCandidate).getByText('contact information')).toBeInTheDocument()
    expect(within(emailCandidate).getByText('contact: email')).toBeInTheDocument()
    expect(
      within(emailCandidate).getByText(/48 of 50 sampled/),
    ).toBeInTheDocument()
    expect(
      within(emailCandidate).getByText(/96% sample match rate/),
    ).toBeInTheDocument()
    expect(within(emailCandidate).getByText('Manual review')).toBeInTheDocument()
    expect(within(emailCandidate).getByText('Values redacted')).toBeInTheDocument()

    const customerCandidate = within(sensitiveCard)
      .getByRole('heading', { level: 4, name: 'customer_id' })
      .closest('li') as HTMLElement
    expect(
      within(customerCandidate).getByText('direct identifier'),
    ).toBeInTheDocument()
    expect(
      within(customerCandidate).getByText('identifier: customer_id'),
    ).toBeInTheDocument()
    expect(
      within(customerCandidate).getByText('None detected in sampled values'),
    ).toBeInTheDocument()

    expect(
      within(sensitiveCard).getByText(
        /Column-name rules are configurable heuristics/,
      ),
    ).toBeInTheDocument()

    const methodSummary = within(sensitiveCard).getByText(
      'Detection method and sampling details',
    )
    const methodDetails = methodSummary.closest('details') as HTMLElement
    expect(within(methodDetails).getByText('Presidio enabled')).toBeInTheDocument()
    expect(within(methodDetails).getByText('PII worker status')).toBeInTheDocument()
    expect(within(methodDetails).getByText('completed')).toBeInTheDocument()
    expect(
      within(methodDetails).getByText('Sampling · method'),
    ).toBeInTheDocument()
    expect(within(methodDetails).getByText('deterministic')).toBeInTheDocument()
    expect(
      within(methodDetails).getByText('Worker engine · engine'),
    ).toBeInTheDocument()
    expect(within(methodDetails).getByText('email, phone, ssn')).toBeInTheDocument()

    for (const url of ['/accounts/me/', DETAIL_URL, PROFILE_URL]) {
      const call = api.calls.find((request) => request.url === url)
      expect(call?.headers.get('Authorization')).toBe(`Token ${TEST_TOKEN}`)
    }
  })

  it('shows dataset and profile loading states before the report is ready', async () => {
    let resolveDataset: ((value: MockApiResult) => void) | undefined
    let resolveProfile: ((value: MockApiResult) => void) | undefined
    const datasetResponse = new Promise<MockApiResult>((resolve) => {
      resolveDataset = resolve
    })
    const profileResponse = new Promise<MockApiResult>((resolve) => {
      resolveProfile = resolve
    })
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        return datasetResponse
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return profileResponse
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    renderApp({ route: PROFILE_PAGE_ROUTE, token: TEST_TOKEN })

    expect(
      await screen.findByText('Loading dataset and profiling report...'),
    ).toBeInTheDocument()

    await act(async () => {
      resolveDataset?.({ data: createTestDataset() })
      await datasetResponse
    })

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Customer survey 2026',
      }),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Loading profiling report...'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Re-profile' })).toBeDisabled()

    await act(async () => {
      resolveProfile?.({ data: createTestProfileReport() })
      await profileResponse
    })

    expect(
      await screen.findByText(/Report generated .*Engine 1\.0\.0/),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Re-profile' })).toBeEnabled()
    expect(screen.queryByText('Loading profiling report...')).not.toBeInTheDocument()
  })

  it('shows an honest no-report state and runs profiling synchronously with a pending state', async () => {
    let dataset = createTestDataset({
      profile_status: 'not_profiled',
      profile_status_display: 'Not profiled',
      profile_error: '',
    })
    let detailCalls = 0
    let resolveProfileRun: ((value: MockApiResult) => void) | undefined
    const profileRunResponse = new Promise<MockApiResult>((resolve) => {
      resolveProfileRun = resolve
    })
    const generatedReport = createTestProfileReport({
      id: '99999999-9999-4999-8999-999999999999',
      dataset: TEST_DATASET_ID,
      duration_ms: 2300,
    })

    const api = installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        detailCalls += 1
        return { data: dataset }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return profileNotFound()
      }
      if (config.method === 'post' && config.url === PROFILE_URL) {
        return profileRunResponse
      }
      if (config.method === 'get' && config.url === `/datasets/${TEST_DATASET_ID}/profile/`) {
        return { data: generatedReport }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user, queryClient } = renderApp({
      route: PROFILE_PAGE_ROUTE,
      token: TEST_TOKEN,
    })

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Customer survey 2026',
      }),
    ).toBeInTheDocument()
    expect(
      await screen.findByText('No profiling report is available for this dataset'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Run profiling' })).toBeEnabled()
    expect(screen.queryByRole('button', { name: 'Re-profile' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Run profiling' }))

    const pendingButton = await screen.findByRole('button', {
      name: 'Profiling...',
    })
    expect(pendingButton).toBeDisabled()
    expect(pendingButton).toHaveAttribute('aria-busy', 'true')

    const runCall = api.calls.find(
      (call) => call.method === 'post' && call.url === PROFILE_URL,
    )
    expect(runCall?.headers.get('Authorization')).toBe(`Token ${TEST_TOKEN}`)
    expect(runCall?.data).toBeUndefined()

    dataset = createTestDataset({
      profile_status: 'completed',
      profile_status_display: 'Completed',
    })
    await act(async () => {
      resolveProfileRun?.({
        status: 201,
        data: generatedReport,
      })
      await profileRunResponse
    })

    expect(
      await screen.findByRole('status'),
    ).toHaveTextContent(
      'Profiling completed and the latest report is displayed. Duration: 2.3 s.',
    )
    expect(
      await screen.findByText(/Report generated .*Engine 1\.0\.0/),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Re-profile' })).toBeEnabled()
    await waitFor(() => {
      expect(detailCalls).toBeGreaterThanOrEqual(2)
    })
    expect(
      queryClient.getQueryData<ProfilingReport>([
        'profiling',
        'detail',
        TEST_DATASET_ID,
      ])?.id,
    ).toBe('99999999-9999-4999-8999-999999999999')
  })

  it('shows profiling failures from POST /profile/ while keeping the latest stored report visible', async () => {
    let dataset = createTestDataset({
      profile_status: 'failed',
      profile_status_display: 'Failed',
      profile_error: 'Previous profiling attempt failed.',
    })
    let detailCalls = 0
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        detailCalls += 1
        return { data: dataset }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return { data: createTestProfileReport() }
      }
      if (config.method === 'post' && config.url === PROFILE_URL) {
        dataset = createTestDataset({
          profile_status: 'failed',
          profile_status_display: 'Failed',
          profile_error: 'Dataset has no records to profile.',
        })
        return {
          status: 500,
          data: {
            code: 'profiling_failed',
            message: 'Dataset has no records to profile.',
          },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user } = renderApp({
      route: PROFILE_PAGE_ROUTE,
      token: TEST_TOKEN,
    })

    await screen.findByRole('heading', {
      level: 1,
      name: 'Customer survey 2026',
    })
    expect(await screen.findByText(/Report generated .*Engine 1\.0\.0/)).toBeInTheDocument()
    expect(
      screen.getByText('The most recent profiling attempt failed'),
    ).toBeInTheDocument()
    expect(screen.getByText('Previous profiling attempt failed.')).toBeInTheDocument()
    expect(
      screen.getByText('The report below is the latest successful persisted report.'),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Re-profile' }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Dataset has no records to profile.')
    expect(screen.getByText(/Report generated .*Engine 1\.0\.0/)).toBeInTheDocument()
    await waitFor(() => {
      expect(detailCalls).toBeGreaterThanOrEqual(2)
    })
    expect(screen.getByRole('button', { name: 'Re-profile' })).toBeEnabled()
    expect(screen.queryByText('Validation issues')).not.toBeInTheDocument()
  })

  it('shows validation issues when POST /profile/ has to validate an invalid dataset', async () => {
    let dataset = createTestDataset({
      status: 'failed',
      status_display: 'Failed',
      profile_status: 'not_profiled',
      profile_status_display: 'Not profiled',
      profile_error: '',
    })
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        return { data: dataset }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return profileNotFound()
      }
      if (config.method === 'post' && config.url === PROFILE_URL) {
        dataset = createTestDataset({
          status: 'failed',
          status_display: 'Failed',
          record_count: null,
          column_count: null,
          schema: [],
          profile_status: 'not_profiled',
          profile_status_display: 'Not profiled',
          validation_errors: [
            {
              code: 'empty_file',
              message: 'The uploaded file contains no header row.',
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
      route: PROFILE_PAGE_ROUTE,
      token: TEST_TOKEN,
    })

    await screen.findByRole('heading', {
      level: 1,
      name: 'Customer survey 2026',
    })
    await screen.findByText('No profiling report is available for this dataset')
    expect(
      screen.getByText(/This dataset has not been validated successfully yet/),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Run profiling' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Dataset validation failed.',
    )
    expect(
      screen.getByText('The uploaded file contains no header row.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Validation issues')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Run profiling' })).toBeEnabled()
  })

  it('shows a report retrieval error and recovers when retried', async () => {
    let profileAttempts = 0
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        return { data: createTestDataset() }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        profileAttempts += 1
        if (profileAttempts === 1) {
          return {
            status: 500,
            data: { detail: 'Profiling report storage is unavailable.' },
          }
        }
        return { data: createTestProfileReport() }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user } = renderApp({
      route: PROFILE_PAGE_ROUTE,
      token: TEST_TOKEN,
    })

    await screen.findByRole('heading', {
      level: 1,
      name: 'Customer survey 2026',
    })
    expect(
      await screen.findByText('Could not load profiling report'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Profiling report storage is unavailable.'),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(
      await screen.findByText(/Report generated .*Engine 1\.0\.0/),
    ).toBeInTheDocument()
    expect(profileAttempts).toBe(2)
    expect(
      screen.queryByText('Could not load profiling report'),
    ).not.toBeInTheDocument()
  })

  it('shows a dataset not-found state for an unavailable profiling workspace', async () => {
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        return {
          status: 404,
          data: { detail: 'No Dataset matches the given query.' },
        }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return profileNotFound()
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    renderApp({ route: PROFILE_PAGE_ROUTE, token: TEST_TOKEN })

    expect(await screen.findByText('Dataset not found')).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /Back to profiling/ }),
    ).toHaveAttribute('href', '/profiling')
  })

  it('switches categorical chart columns in the client view selector', async () => {
    const base = createTestProfileReport()
    const planColumn: ColumnStatistic = {
      column: 'plan',
      position: 6,
      data_type: 'categorical',
      pandas_dtype: 'object',
      non_null_count: 120,
      missing_count: 0,
      missing_percentage: 0,
      unique_count: 3,
      unique_percentage: 2.5,
      top_values: [
        { value: 'Free', count: 90, percentage: 75, truncated: false },
        { value: 'Plus', count: 30, percentage: 25, truncated: false },
      ],
      most_frequent: { value: 'Free', count: 90, percentage: 75 },
      values_redacted: false,
      cardinality_ratio: 0.025,
    }
    const report = createTestProfileReport({
      column_statistics: [...base.column_statistics, planColumn],
    })
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        return { data: createTestDataset() }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return { data: report }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    const { user } = renderApp({
      route: PROFILE_PAGE_ROUTE,
      token: TEST_TOKEN,
    })

    const select = await screen.findByLabelText(
      'Categorical or string column',
    )
    expect(select).toHaveValue('country')

    await user.selectOptions(select, 'plan')

    expect(
      screen.getByRole('figure', { name: 'Top values for plan' }),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Top values for “plan” by record count.'),
    ).toBeInTheDocument()
    const table = within(
      cardByHeading('Distribution visualisations'),
    ).getByRole('table', {
      name: 'Top values for plan',
    })
    expect(within(table).getByText('Free')).toBeInTheDocument()
    expect(within(table).getByText('90')).toBeInTheDocument()
    expect(within(table).getByText('75%')).toBeInTheDocument()
    expect(
      screen.queryByRole('figure', { name: 'Top values for country' }),
    ).not.toBeInTheDocument()
  })

  it('shows an honest empty state when the report has zero missing values', async () => {
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        return { data: createTestDataset() }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return { data: createReportWithoutMissingValues() }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    renderApp({ route: PROFILE_PAGE_ROUTE, token: TEST_TOKEN })

    await screen.findByRole('heading', {
      level: 1,
      name: 'Customer survey 2026',
    })
    const missingCard = await screen.findByText('Missing values by column')
    const card = missingCard.closest('[data-slot="card"]') as HTMLElement
    expect(
      within(card).getByText('No missing values were detected in this dataset.'),
    ).toBeInTheDocument()
    expect(
      within(card).queryByRole('figure', {
        name: 'Missing values by column chart',
      }),
    ).not.toBeInTheDocument()
    expect(within(card).queryByRole('table')).not.toBeInTheDocument()
    expect(screen.getAllByText('100%').length).toBeGreaterThan(0)
    const qualityCard = cardByHeading('Quality report')
    expect(
      within(qualityCard).getByText('2 duplicate record(s) were detected.'),
    ).toBeInTheDocument()
  })

  it('tolerates partial and null sensitive-data analysis fields', async () => {
    const base = createTestProfileReport()
    const report = createTestProfileReport({
      sensitive_data: {
        method: null,
        columns: null,
        manual_review_columns: null,
        detected_entity_types: null,
        disclaimer: 'Heuristic candidates require manual review.',
        limitations: null,
        analysis_error: 'Sensitive-data analysis was unavailable.',
      },
    })
    installAuthenticatedMockApi((config) => {
      if (config.method === 'get' && config.url === DETAIL_URL) {
        return { data: createTestDataset() }
      }
      if (config.method === 'get' && config.url === PROFILE_URL) {
        return { data: report }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })

    renderApp({ route: PROFILE_PAGE_ROUTE, token: TEST_TOKEN })

    await screen.findByRole('heading', {
      level: 1,
      name: 'Customer survey 2026',
    })
    expect(
      await screen.findByText('Sensitive-data analysis was unavailable.'),
    ).toBeInTheDocument()
    const sensitiveCard = cardByHeading('Sensitive-data candidates')
    expect(
      within(sensitiveCard).getByText(
        'Heuristic candidates require manual review.',
      ),
    ).toBeInTheDocument()
    expect(
      within(sensitiveCard).getByText(
        /No value-level entity types were detected/,
      ),
    ).toBeInTheDocument()
    expect(
      within(sensitiveCard).getByText(
        'No columns were flagged for manual review by the configured heuristics.',
      ),
    ).toBeInTheDocument()
    expect(
      within(sensitiveCard).getByText('No sensitive columns were flagged in this run.'),
    ).toBeInTheDocument()
    expect(
      within(sensitiveCard).getByText(
        'No method metadata was returned for this run.',
      ),
    ).toBeInTheDocument()
    expect(base.sensitive_data.columns?.length).toBe(2)
  })
})
