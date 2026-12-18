import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import App from '@/App'

describe('App', () => {
  it('renders the sign-in screen when no session exists', async () => {
    window.localStorage.clear()
    window.history.replaceState({}, '', '/')

    render(<App />)

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Sign in to ASDE',
      }),
    ).toBeInTheDocument()
    expect(screen.getAllByText('ASDE').length).toBeGreaterThan(0)
    expect(
      screen.getByRole('button', { name: 'Sign in' }),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Username or email')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toBeInTheDocument()
  })
})
