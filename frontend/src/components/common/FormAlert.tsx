import { CircleAlert } from 'lucide-react'

import { cn } from '@/lib/utils'

interface FormAlertProps {
  message?: string | null
  className?: string
}

export function FormAlert({ message, className }: FormAlertProps) {
  if (!message) return null

  return (
    <div
      role="alert"
      className={cn(
        'flex items-start gap-2.5 rounded-md border border-asde-danger/25 bg-asde-danger-soft px-3.5 py-3 text-sm leading-5 text-asde-danger',
        className,
      )}
    >
      <CircleAlert
        aria-hidden="true"
        className="mt-0.5 h-4 w-4 shrink-0"
      />
      <p>{message}</p>
    </div>
  )
}
