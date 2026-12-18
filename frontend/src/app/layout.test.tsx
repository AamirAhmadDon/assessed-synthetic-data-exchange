import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import {
  getPlaceholderModule,
  type PlaceholderModuleId,
} from '@/config/modules'
import { HEALTHY_RESPONSE, TEST_TOKEN, TEST_USER } from '@/test/fixtures'
import { installMockApi } from '@/test/mockApi'
import { renderApp } from '@/test/renderApp'

function installAuthenticatedApi() {
  return installMockApi((config) => {
    if (config.method === 'get' && config.url === '/accounts/me/') {
      return { data: TEST_USER }
    }
    if (config.method === 'get' && config.url === '/health/') {
      return { data: HEALTHY_RESPONSE }
    }
    throw new Error(`Unexpected request: ${config.method} ${config.url}`)
  })
}

const NAV_DESTINATIONS = [
  ['Overview', '/overview'],
  ['Datasets', '/datasets'],
  ['Profiling', '/profiling'],
  ['Synthesis', '/synthesis'],
  ['Evaluation', '/evaluation'],
  ['Exchange', '/exchange'],
  ['Settings', '/settings'],
] as const

const PLACEHOLDER_ROUTES: Array<{
  id: PlaceholderModuleId
  path: string
  label: string
}> = [
  { id: 'datasets', path: '/datasets', label: 'Datasets' },
  { id: 'profiling', path: '/profiling', label: 'Profiling' },
  { id: 'synthesis', path: '/synthesis', label: 'Synthesis' },
  { id: 'evaluation', path: '/evaluation', label: 'Evaluation' },
  { id: 'exchange', path: '/exchange', label: 'Exchange' },
]

describe('App shell and routing', () => {
  it('renders the black sidebar, all destinations, an active state and the workspace header', async () => {
    installAuthenticatedApi()
    const { user, router } = renderApp({
      route: '/overview',
      token: TEST_TOKEN,
    })

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Overview' }),
    ).toBeInTheDocument()

    const sidebar = screen.getByRole('complementary', {
      name: 'Workspace sidebar',
    })
    expect(sidebar).toHaveClass('hidden', 'lg:block', 'bg-asde-sidebar')

    for (const [label, href] of NAV_DESTINATIONS) {
      const link = within(sidebar).getByRole('link', {
        name: new RegExp(`^${label}`),
      })
      expect(link).toHaveAttribute('href', href)
    }

    const overviewLink = within(sidebar).getByRole('link', {
      name: /^Overview/,
    })
    const datasetsLink = within(sidebar).getByRole('link', {
      name: /^Datasets/,
    })
    expect(overviewLink).toHaveAttribute('aria-current', 'page')
    expect(datasetsLink).not.toHaveAttribute('aria-current')

    const header = screen.getByRole('banner')
    expect(within(header).getByText('Overview')).toBeInTheDocument()
    expect(header).toHaveClass('sticky', 'top-0')
    expect(
      screen.getByRole('button', { name: 'Open account menu' }),
    ).toBeInTheDocument()
    expect(screen.getAllByText('Alice Tester').length).toBeGreaterThan(0)

    const skipLink = screen.getByRole('link', {
      name: 'Skip to main content',
    })
    expect(skipLink).toHaveAttribute('href', '#main-content')
    expect(screen.getByRole('main')).toHaveAttribute('id', 'main-content')

    const mobileTrigger = screen.getByRole('button', {
      name: 'Open navigation menu',
    })
    expect(mobileTrigger).toHaveClass('lg:hidden')

    await user.click(datasetsLink)

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Datasets' }),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Datasets is planned for a later sprint'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        /Dataset upload, validation and metadata management screens are planned/,
      ),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/datasets')
    })
    expect(
      within(sidebar).getByRole('link', { name: /^Datasets/ }),
    ).toHaveAttribute('aria-current', 'page')
    expect(within(header).getByText('Datasets')).toBeInTheDocument()
    expect(
      screen.queryByRole('dialog', { name: 'Navigation menu' }),
    ).not.toBeInTheDocument()
  })

  it('redirects the workspace root to /overview', async () => {
    installAuthenticatedApi()
    const { router } = renderApp({ route: '/', token: TEST_TOKEN })

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Overview' }),
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/overview')
  })

  it('opens and closes the responsive navigation sheet and closes it after navigating', async () => {
    installAuthenticatedApi()
    const { user, router } = renderApp({
      route: '/overview',
      token: TEST_TOKEN,
    })

    await screen.findByRole('heading', { level: 1, name: 'Overview' })
    expect(
      screen.queryByRole('dialog', { name: 'Navigation menu' }),
    ).not.toBeInTheDocument()

    await user.click(
      screen.getByRole('button', { name: 'Open navigation menu' }),
    )
    const dialog = await screen.findByRole('dialog', {
      name: 'Navigation menu',
    })

    expect(
      within(dialog).getByRole('navigation', { name: 'Workspace modules' }),
    ).toBeInTheDocument()
    for (const [label] of NAV_DESTINATIONS) {
      expect(
        within(dialog).getByRole('link', { name: new RegExp(`^${label}`) }),
      ).toBeInTheDocument()
    }

    await user.click(
      within(dialog).getByRole('button', {
        name: 'Close navigation menu',
      }),
    )
    await waitFor(() => {
      expect(
        screen.queryByRole('dialog', { name: 'Navigation menu' }),
      ).not.toBeInTheDocument()
    })

    await user.click(
      screen.getByRole('button', { name: 'Open navigation menu' }),
    )
    const reopened = await screen.findByRole('dialog', {
      name: 'Navigation menu',
    })
    await user.click(
      within(reopened).getByRole('link', { name: /^Synthesis/ }),
    )

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Synthesis' }),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(
        screen.queryByRole('dialog', { name: 'Navigation menu' }),
      ).not.toBeInTheDocument()
    })
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/synthesis')
    })
  })

  it('renders an in-shell not-found page for unknown authenticated routes', async () => {
    installAuthenticatedApi()
    const { router } = renderApp({
      route: '/does-not-exist',
      token: TEST_TOKEN,
    })

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Page not found' }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'Go to Overview' }),
    ).toHaveAttribute('href', '/overview')
    expect(router.state.location.pathname).toBe('/does-not-exist')
  })
})

describe.each(PLACEHOLDER_ROUTES)(
  '$label placeholder route',
  ({ id, path, label }) => {
    it('renders an honest placeholder without fake data or controls', async () => {
      installAuthenticatedApi()
      renderApp({ route: path, token: TEST_TOKEN })

      expect(
        await screen.findByRole('heading', { level: 1, name: label }),
      ).toBeInTheDocument()

      const placeholderModule = getPlaceholderModule(id)
      const detail = placeholderModule.detail ?? ''
      expect(detail).not.toBe('')
      expect(
        screen.getByText(`${label} is planned for a later sprint`),
      ).toBeInTheDocument()
      expect(screen.getByText(detail)).toBeInTheDocument()
      expect(screen.getAllByText('Planned').length).toBeGreaterThan(0)
      expect(
        screen.getByRole('link', { name: 'Back to Overview' }),
      ).toHaveAttribute('href', '/overview')
      expect(screen.queryByRole('table')).not.toBeInTheDocument()
    })
  },
)
