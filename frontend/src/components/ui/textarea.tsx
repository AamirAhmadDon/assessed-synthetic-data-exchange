import type { ComponentProps } from 'react'

import { cn } from '@/lib/utils'

export function Textarea({
  className,
  ...props
}: ComponentProps<'textarea'>) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(
        'flex min-h-[96px] w-full rounded-md border border-asde-border bg-asde-surface px-3 py-2 text-sm leading-5 text-asde-ink shadow-none outline-none transition-[border-color,box-shadow,background-color] duration-150 placeholder:text-asde-muted-strong selection:bg-asde-copper-soft selection:text-asde-ink focus-visible:border-asde-copper-strong focus-visible:ring-2 focus-visible:ring-asde-copper/35 disabled:cursor-not-allowed disabled:bg-asde-workspace/50 disabled:opacity-60 aria-[invalid=true]:border-asde-danger aria-[invalid=true]:focus-visible:border-asde-danger aria-[invalid=true]:focus-visible:ring-asde-danger/25',
        className,
      )}
      {...props}
    />
  )
}
