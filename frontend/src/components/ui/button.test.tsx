import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { Button } from './button'

describe('Button', () => {
  it('handles clicks and keyboard activation', async () => {
    const user = userEvent.setup()
    const onClick = vi.fn()

    render(<Button onClick={onClick}>Save changes</Button>)
    const button = screen.getByRole('button', { name: 'Save changes' })

    expect(button).toHaveAttribute('type', 'button')

    await user.click(button)
    expect(onClick).toHaveBeenCalledTimes(1)

    button.focus()
    await user.keyboard('{Enter}')
    expect(onClick).toHaveBeenCalledTimes(2)
  })

  it('renders distinguishable primary, secondary and destructive variants', () => {
    render(
      <>
        <Button>Primary action</Button>
        <Button variant="secondary">Secondary action</Button>
        <Button variant="destructive">Delete dataset</Button>
      </>,
    )

    const primary = screen.getByRole('button', { name: 'Primary action' })
    const secondary = screen.getByRole('button', {
      name: 'Secondary action',
    })
    const destructive = screen.getByRole('button', {
      name: 'Delete dataset',
    })

    expect(primary).toHaveAttribute('data-variant', 'primary')
    expect(primary.className).toContain('bg-asde-copper-strong')
    expect(primary.className).toContain('hover:bg-asde-copper-deep')
    expect(secondary).toHaveAttribute('data-variant', 'secondary')
    expect(secondary.className).toContain('border-asde-border')
    expect(secondary.className).toContain('bg-asde-card')
    expect(destructive).toHaveAttribute('data-variant', 'destructive')
    expect(destructive.className).toContain('bg-asde-danger')

    // Tactile press, visible focus and distinct class sets per variant.
    expect(primary.className).toContain('active:translate-y-px')
    expect(primary.className).toContain('focus-visible:ring-2')
    expect(
      new Set([
        primary.className,
        secondary.className,
        destructive.className,
      ]).size,
    ).toBe(3)
  })

  it('does not fire clicks while disabled', async () => {
    const user = userEvent.setup()
    const onClick = vi.fn()

    render(
      <Button disabled onClick={onClick}>
        Unavailable
      </Button>,
    )
    const button = screen.getByRole('button', { name: 'Unavailable' })

    expect(button).toBeDisabled()
    await user.click(button)
    expect(onClick).not.toHaveBeenCalled()
  })

  it('shows a loading state, stays disabled and suppresses clicks', async () => {
    const user = userEvent.setup()
    const onClick = vi.fn()

    render(
      <Button isLoading loadingText="Saving..." onClick={onClick}>
        Save
      </Button>,
    )
    const button = screen.getByRole('button', { name: 'Saving...' })

    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('aria-busy', 'true')
    expect(button.querySelector('.animate-spin')).not.toBeNull()

    await user.click(button)
    expect(onClick).not.toHaveBeenCalled()
  })

  it('supports asChild composition for links', () => {
    render(
      <Button asChild variant="secondary">
        <a href="/overview">Go to Overview</a>
      </Button>,
    )

    const link = screen.getByRole('link', { name: 'Go to Overview' })

    expect(link).toHaveAttribute('data-slot', 'button')
    expect(link).toHaveAttribute('data-variant', 'secondary')
    expect(link.className).toContain('border-asde-border')
  })
})
