import { screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { tokenStorage } from '@/lib/api/tokenStorage'
import {
  createTestUser,
  HEALTHY_RESPONSE,
  TEST_TOKEN,
} from '@/test/fixtures'
import { installMockApi, readJsonBody } from '@/test/mockApi'
import { renderApp } from '@/test/renderApp'
import type { RegistrationPayload } from './types/auth'

async function openRegisterPage() {
  const app = renderApp({ route: '/register' })
  expect(
    await screen.findByRole('heading', {
      level: 1,
      name: 'Create your ASDE account',
    }),
  ).toBeInTheDocument()
  return app
}

describe('RegisterPage', () => {
  it('validates required fields without calling the API', async () => {
    const api = installMockApi(() => {
      throw new Error('No API request should be made')
    })
    const { user } = await openRegisterPage()

    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(await screen.findByText('Enter a username.')).toBeInTheDocument()
    expect(screen.getByText('Enter your email address.')).toBeInTheDocument()
    expect(screen.getByText('Enter a password.')).toBeInTheDocument()
    expect(screen.getByText('Confirm your password.')).toBeInTheDocument()
    expect(screen.getByLabelText('Username')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
    expect(screen.getByLabelText('Email address')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
    expect(screen.getByLabelText('Password')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
    expect(screen.getByLabelText('Confirm password')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
    expect(api.calls).toHaveLength(0)
  })

  it('validates username characters, email format, password length and confirmation', async () => {
    const api = installMockApi(() => {
      throw new Error('No API request should be made')
    })
    const { user } = await openRegisterPage()

    await user.type(screen.getByLabelText('Username'), 'bad name!')
    await user.type(screen.getByLabelText('Email address'), 'not-an-email')
    await user.type(screen.getByLabelText('Password'), 'short')
    await user.type(screen.getByLabelText('Confirm password'), 'different')
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(
      await screen.findByText(
        'Username may contain only letters, digits and @/./+/-/_ characters.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Enter a valid email address.'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Password must be at least 8 characters.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Passwords do not match.')).toBeInTheDocument()
    expect(api.calls).toHaveLength(0)
  })

  it('registers a member account and signs the user in', async () => {
    const createdUser = createTestUser({
      username: 'newuser',
      email: 'newuser@example.com',
      first_name: 'Ada',
      last_name: 'Lovelace',
      role: 'member',
      organization: '',
    })
    const api = installMockApi((config) => {
      if (config.method === 'post' && config.url === '/accounts/register/') {
        return {
          status: 201,
          data: { token: TEST_TOKEN, user: createdUser },
        }
      }
      if (config.method === 'get' && config.url === '/health/') {
        return { data: HEALTHY_RESPONSE }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    const { user, router } = await openRegisterPage()

    await user.type(screen.getByLabelText('Username'), '  newuser  ')
    await user.type(
      screen.getByLabelText('Email address'),
      '  newuser@example.com  ',
    )
    await user.type(screen.getByLabelText('First name'), '  Ada  ')
    await user.type(screen.getByLabelText('Last name'), 'Lovelace')
    await user.type(
      screen.getByLabelText('Password'),
      'A-strong-password-123!',
    )
    await user.type(
      screen.getByLabelText('Confirm password'),
      'A-strong-password-123!',
    )
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Overview' }),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/overview')
    })

    expect(tokenStorage.get()).toBe(TEST_TOKEN)

    const registerCall = api.calls.find(
      (call) => call.url === '/accounts/register/',
    )
    expect(registerCall).toBeDefined()
    expect(registerCall!.headers.get('Authorization')).toBeFalsy()

    const body = readJsonBody<RegistrationPayload>(registerCall!)
    expect(body).toEqual({
      username: 'newuser',
      email: 'newuser@example.com',
      first_name: 'Ada',
      last_name: 'Lovelace',
      password: 'A-strong-password-123!',
      password_confirm: 'A-strong-password-123!',
    })
    expect(body).not.toHaveProperty('role')
    expect(body).not.toHaveProperty('is_staff')
    expect(body).not.toHaveProperty('is_admin')
  })

  it('maps backend field errors onto the registration form', async () => {
    installMockApi((config) => {
      if (config.method === 'post' && config.url === '/accounts/register/') {
        return {
          status: 400,
          data: {
            username: ['A user with this username already exists.'],
            email: ['A user with this email already exists.'],
            password: ['This password is too common.'],
          },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    const { user, router } = await openRegisterPage()

    await user.type(screen.getByLabelText('Username'), 'alice')
    await user.type(screen.getByLabelText('Email address'), 'alice@example.com')
    await user.type(
      screen.getByLabelText('Password'),
      'A-strong-password-123!',
    )
    await user.type(
      screen.getByLabelText('Confirm password'),
      'A-strong-password-123!',
    )
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(
      await screen.findByText('A user with this username already exists.'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('A user with this email already exists.'),
    ).toBeInTheDocument()
    expect(screen.getByText('This password is too common.')).toBeInTheDocument()

    const usernameInput = screen.getByLabelText('Username')
    expect(usernameInput).toHaveAttribute('aria-invalid', 'true')
    expect(usernameInput).toHaveAccessibleDescription(
      'A user with this username already exists.',
    )
    expect(screen.getByLabelText('Email address')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
    expect(screen.getByLabelText('Password')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/register')
    expect(tokenStorage.get()).toBeNull()
    expect(
      screen.getByRole('button', { name: 'Create account' }),
    ).toBeEnabled()
  })

  it('shows a form-level alert for non-field server errors', async () => {
    installMockApi((config) => {
      if (config.method === 'post' && config.url === '/accounts/register/') {
        return {
          status: 400,
          data: { detail: 'Registration is temporarily unavailable.' },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    const { user } = await openRegisterPage()

    await user.type(screen.getByLabelText('Username'), 'alice')
    await user.type(screen.getByLabelText('Email address'), 'alice@example.com')
    await user.type(
      screen.getByLabelText('Password'),
      'A-strong-password-123!',
    )
    await user.type(
      screen.getByLabelText('Confirm password'),
      'A-strong-password-123!',
    )
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Registration is temporarily unavailable.',
    )
    expect(tokenStorage.get()).toBeNull()
  })
})
