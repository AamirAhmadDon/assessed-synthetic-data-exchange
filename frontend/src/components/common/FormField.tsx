import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

export interface FormFieldRenderProps {
  describedBy?: string
  invalid: boolean
}

interface FormFieldProps {
  id: string
  label: string
  error?: string
  hint?: string
  optional?: boolean
  className?: string
  children: (props: FormFieldRenderProps) => ReactNode
}

export function FormField({
  id,
  label,
  error,
  hint,
  optional = false,
  className,
  children,
}: FormFieldProps) {
  const errorId = `${id}-error`
  const hintId = `${id}-hint`
  const describedBy = error ? errorId : hint ? hintId : undefined

  return (
    <div className={cn('space-y-1.5', className)}>
      <div className="flex items-baseline justify-between gap-2">
        <label
          htmlFor={id}
          className="text-sm font-medium text-asde-charcoal"
        >
          {label}
        </label>
        {optional ? (
          <span className="text-xs text-asde-muted-strong">Optional</span>
        ) : null}
      </div>
      {children({ describedBy, invalid: Boolean(error) })}
      {error ? (
        <p
          id={errorId}
          className="text-xs font-medium leading-5 text-asde-danger"
        >
          {error}
        </p>
      ) : hint ? (
        <p id={hintId} className="text-xs leading-5 text-asde-muted-strong">
          {hint}
        </p>
      ) : null}
    </div>
  )
}
