import { Slot } from '@radix-ui/react-slot'
import { cva, type VariantProps } from 'class-variance-authority'
import { LoaderCircle } from 'lucide-react'
import type { ComponentProps } from 'react'

import { cn } from '@/lib/utils'

const buttonVariants = cva(
  'inline-flex shrink-0 select-none items-center justify-center gap-2 whitespace-nowrap rounded-md border text-sm font-semibold outline-none transition-[color,background-color,border-color,transform] duration-150 focus-visible:ring-2 focus-visible:ring-asde-copper focus-visible:ring-offset-2 focus-visible:ring-offset-asde-card active:translate-y-px disabled:pointer-events-none disabled:translate-y-0 disabled:opacity-50 aria-busy:pointer-events-none [&_svg]:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0',
  {
    variants: {
      variant: {
        primary:
          'border-transparent bg-asde-copper-strong text-white hover:bg-asde-copper-deep',
        secondary:
          'border-asde-border bg-asde-card text-asde-ink hover:border-asde-border-strong hover:bg-white/60 active:bg-asde-workspace/60',
        destructive:
          'border-transparent bg-asde-danger text-white hover:bg-asde-danger-strong focus-visible:ring-asde-danger',
        outline:
          'border-asde-border bg-transparent text-asde-ink hover:border-asde-border-strong hover:bg-asde-card/70',
        ghost:
          'border-transparent bg-transparent text-asde-charcoal hover:bg-black/5 hover:text-asde-ink',
        link: 'border-transparent bg-transparent p-0 text-asde-copper-strong underline-offset-4 hover:underline active:translate-y-0',
      },
      size: {
        sm: 'h-9 rounded-md px-3 text-[13px]',
        default: 'h-10 px-4 py-2',
        lg: 'h-11 rounded-md px-5 text-[15px]',
        icon: 'h-10 w-10 p-0',
        'icon-sm': 'h-8 w-8 p-0',
      },
    },
    defaultVariants: {
      variant: 'primary',
      size: 'default',
    },
  },
)

export interface ButtonProps
  extends ComponentProps<'button'>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean
  isLoading?: boolean
  loadingText?: string
}

export function Button({
  className,
  variant = 'primary',
  size = 'default',
  asChild = false,
  isLoading = false,
  loadingText,
  disabled,
  children,
  type,
  ...props
}: ButtonProps) {
  const classes = cn(buttonVariants({ variant, size, className }))

  if (asChild) {
    return (
      <Slot
        data-slot="button"
        data-variant={variant}
        data-size={size}
        className={classes}
        {...props}
      >
        {children}
      </Slot>
    )
  }

  return (
    <button
      data-slot="button"
      data-variant={variant}
      data-size={size}
      type={type ?? 'button'}
      className={classes}
      {...props}
      disabled={disabled || isLoading}
      aria-busy={isLoading || undefined}
    >
      {isLoading ? (
        <LoaderCircle aria-hidden="true" className="animate-spin" />
      ) : null}
      {isLoading && loadingText ? loadingText : children}
    </button>
  )
}
