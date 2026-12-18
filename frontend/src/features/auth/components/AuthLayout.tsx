import type { ReactNode } from 'react'

import { BrandMark } from '@/components/common/BrandMark'

const HIGHLIGHTS = [
  'Token-authenticated access to the ASDE REST API',
  'A unified workspace for datasets, profiling, synthesis and evaluation',
  'A consistent foundation for upcoming ASDE modules',
]

interface AuthLayoutProps {
  children: ReactNode
}

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="grid min-h-dvh bg-asde-workspace lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      <aside className="hidden flex-col justify-between border-r border-white/10 bg-asde-sidebar p-12 text-asde-card lg:flex">
        <BrandMark surface="dark" />

        <div className="max-w-md">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-asde-copper">
            Assessed Synthetic Data Exchange
          </p>
          <h2 className="mt-4 text-4xl font-semibold leading-tight tracking-tight text-asde-card">
            A disciplined workspace for responsible synthetic data.
          </h2>
          <p className="mt-5 text-[15px] leading-7 text-asde-sidebar-muted-strong">
            ASDE brings dataset governance, profiling, synthesis and evaluation
            into a single assessed workflow.
          </p>
          <ul className="mt-8 space-y-3 border-t border-white/10 pt-6">
            {HIGHLIGHTS.map((item) => (
              <li
                key={item}
                className="flex gap-3 text-sm leading-6 text-asde-sidebar-muted-strong"
              >
                <span
                  aria-hidden="true"
                  className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-asde-gold"
                />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        <p className="text-xs text-asde-sidebar-muted">
          Frontend Foundation · Sprint 1
        </p>
      </aside>

      <main className="flex items-center justify-center px-5 py-10 sm:px-8 lg:px-12">
        <div className="w-full max-w-[420px]">
          <BrandMark surface="light" className="mb-8 lg:hidden" />
          {children}
        </div>
      </main>
    </div>
  )
}
