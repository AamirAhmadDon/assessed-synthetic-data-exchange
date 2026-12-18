import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import {
  createTestUser,
  HEALTHY_RESPONSE,
  TEST_TOKEN,
} from '@/test/fixtures'
import { installMockApi } from '@/test/mockApi'
import { renderApp } from '@/test/renderApp'

describe('OverviewPage', () => {
  it('shows real account details, module availability and live health data', async () => {
    const user = createTestUser({
      username: 'ada',
      email: 'ada@example.com',
      first_name: 'Ada',
      last_name: 'Lovelace',
      role: 'researcher',
      organization: '',
    })
    const api = installMockApi((config) => {
      if (config.method === 'get' && config.url === '/accounts/me/') {
        return { data: user }
      }
      if (config.method === 'get' && config.url === '/health/') {
        return { data: HEALTHY_RESPONSE }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    renderApp({ route: '/overview', token: TEST_TOKEN })

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Overview' }),
    ).toBeInTheDocument()

    expect(await screen.findByText('Operational')).toBeInTheDocument()
    expect(screen.getByText('4 of 7')).toBeInTheDocument()
    expect(
      screen.getByText('3 modules planned for upcoming sprints'),
    ).toBeInTheDocument()
    expect(screen.getByText('Organization not provided')).toBeInTheDocument()
    expect(screen.getByText('@ada')).toBeInTheDocument()
    expect(screen.getByText('ada@example.com')).toBeInTheDocument()
    expect(screen.getAllByText('Ada Lovelace').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Researcher').length).toBeGreaterThan(0)

    // Raw health values are displayed as returned by the backend.
    expect(screen.getAllByText('ok')).toHaveLength(2)
    expect(
      within(screen.getByRole('main')).getByRole('link', { name: 'Datasets' }),
    ).toHaveAttribute('href', '/datasets')

    const healthCall = api.calls.find((call) => call.url === '/health/')
    expect(healthCall).toBeDefined()
    expect(healthCall!.headers.get('Authorization')).toBe(
      `Token ${TEST_TOKEN}`,
    )
  })

  it('shows a health failure and recovers when refreshed', async () => {
    let healthAttempts = 0
    installMockApi((config) => {
      if (config.method === 'get' && config.url === '/accounts/me/') {
        return {
          data: createTestUser(),
        }
      }
      if (config.method === 'get' && config.url === '/health/') {
        healthAttempts += 1
        if (healthAttempts === 1) {
          return {
            status: 503,
            data: { status: 'unavailable', database: 'unavailable' },
          }
        }
        return { data: HEALTHY_RESPONSE }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    const { user } = renderApp({ route: '/overview', token: TEST_TOKEN })

    await screen.findByRole('heading', { level: 1, name: 'Overview' })

    expect(
      await screen.findByText('Service status unavailable'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'The ASDE service is temporarily unavailable. Please try again shortly.',
      ),
    ).toBeInTheDocument()
    expect(healthAttempts).toBe(1)

    await user.click(screen.getByRole('button', { name: 'Refresh' }))

    expect(await screen.findByText('Operational')).toBeInTheDocument()
    expect(healthAttempts).toBe(2)
    expect(
      screen.queryByText('Service status unavailable'),
    ).not.toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Refresh' }),
    ).toBeEnabled()
  })
})
