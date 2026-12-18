import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'

import { FormField } from '@/components/common/FormField'
import { PasswordInput } from '@/components/common/PasswordInput'

import { Input } from './input'

function ValidatedUsernameInput() {
  const [value, setValue] = useState('')
  const error =
    value.length === 0
      ? 'Username is required.'
      : value.length < 3
        ? 'Username must be at least 3 characters.'
        : undefined

  return (
    <FormField id="username" label="Username" error={error}>
      {({ describedBy, invalid }) => (
        <Input
          id="username"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
        />
      )}
    </FormField>
  )
}

describe('Input and FormField', () => {
  it('links validation messages to the input and clears invalid state', async () => {
    const user = userEvent.setup()
    render(<ValidatedUsernameInput />)

    const input = screen.getByLabelText('Username')
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(input).toHaveAttribute('aria-describedby', 'username-error')
    expect(screen.getByText('Username is required.')).toBeInTheDocument()
    expect(input.className).toContain(
      'aria-[invalid=true]:border-asde-danger',
    )
    expect(input.className).toContain(
      'focus-visible:border-asde-copper-strong',
    )

    await user.type(input, 'a')
    expect(
      screen.getByText('Username must be at least 3 characters.'),
    ).toBeInTheDocument()
    expect(input).toHaveAttribute('aria-invalid', 'true')

    await user.type(input, 'lice')
    expect(
      screen.queryByText('Username must be at least 3 characters.'),
    ).not.toBeInTheDocument()
    expect(input).not.toHaveAttribute('aria-invalid')
    expect(input).not.toHaveAttribute('aria-describedby')
  })
})

describe('PasswordInput', () => {
  it('toggles visibility with an accessible control', async () => {
    const user = userEvent.setup()
    render(<PasswordInput aria-label="Password" />)

    const input = screen.getByLabelText('Password')
    expect(input).toHaveAttribute('type', 'password')

    const toggle = screen.getByRole('button', { name: 'Show password' })
    expect(toggle).toHaveAttribute('aria-pressed', 'false')

    await user.click(toggle)
    expect(input).toHaveAttribute('type', 'text')
    expect(toggle).toHaveAccessibleName('Hide password')
    expect(toggle).toHaveAttribute('aria-pressed', 'true')

    await user.click(toggle)
    expect(input).toHaveAttribute('type', 'password')
    expect(toggle).toHaveAccessibleName('Show password')
  })
})
