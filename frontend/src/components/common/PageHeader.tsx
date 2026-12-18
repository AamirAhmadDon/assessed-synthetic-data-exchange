import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { cn } from '@/lib/utils'

export interface PageHeaderBreadcrumb {
  label: string
  to?: string
}

interface PageHeaderProps {
  title: string
  description?: string
  actions?: ReactNode
  breadcrumbs?: PageHeaderBreadcrumb[]
  className?: string
}

export function PageHeader({
  title,
  description,
  actions,
  breadcrumbs,
  className,
}: PageHeaderProps) {
  return (
    <div
      className={cn(
        'flex flex-col gap-4 pb-6 sm:flex-row sm:items-start sm:justify-between',
        className,
      )}
    >
      <div className="min-w-0">
        {breadcrumbs && breadcrumbs.length > 0 ? (
          <nav aria-label="Breadcrumb" className="mb-3">
            <ol className="flex flex-wrap items-center gap-1.5 text-xs text-asde-muted-strong">
              {breadcrumbs.map((crumb, index) => {
                const isLast = index === breadcrumbs.length - 1
                return (
                  <li
                    key={`${crumb.label}-${index}`}
                    className="flex items-center gap-1.5"
                  >
                    {crumb.to && !isLast ? (
                      <Link
                        to={crumb.to}
                        className="rounded-sm underline-offset-4 hover:text-asde-ink hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-asde-copper"
                      >
                        {crumb.label}
                      </Link>
                    ) : (
                      <span
                        aria-current={isLast ? 'page' : undefined}
                        className={isLast ? 'text-asde-ink' : undefined}
                      >
                        {crumb.label}
                      </span>
                    )}
                    {!isLast ? (
                      <span aria-hidden="true" className="text-asde-border-strong">
                        /
                      </span>
                    ) : null}
                  </li>
                )
              })}
            </ol>
          </nav>
        ) : null}

        <h1 className="text-2xl font-semibold tracking-tight text-asde-ink sm:text-[28px] sm:leading-9">
          {title}
        </h1>
        {description ? (
          <p className="mt-1.5 max-w-2xl text-sm leading-6 text-asde-muted-strong">
            {description}
          </p>
        ) : null}
      </div>

      {actions ? (
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {actions}
        </div>
      ) : null}
    </div>
  )
}
