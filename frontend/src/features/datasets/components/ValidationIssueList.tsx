import type { DatasetValidationIssue } from '../types/dataset'

interface ValidationIssueListProps {
  issues: DatasetValidationIssue[]
  title?: string
  className?: string
}

export function ValidationIssueList({
  issues,
  title = 'Validation issues',
  className,
}: ValidationIssueListProps) {
  if (issues.length === 0) return null

  return (
    <div
      className={
        className ??
        'rounded-md border border-asde-danger/25 bg-asde-danger-soft/60 px-3.5 py-3'
      }
    >
      <p className="text-xs font-semibold uppercase tracking-[0.08em] text-asde-danger">
        {title}
      </p>
      <ul className="mt-2 space-y-1.5 text-sm leading-5 text-asde-ink">
        {issues.map((issue, index) => {
          const location = [
            issue.row_number !== undefined
              ? `Row ${issue.row_number.toLocaleString('en-US')}`
              : null,
            issue.column ? `Column "${issue.column}"` : null,
          ]
            .filter(Boolean)
            .join(' · ')
          return (
            <li
              key={`${issue.code}-${issue.row_number ?? 'row'}-${issue.column ?? ''}-${index}`}
              className="flex flex-col gap-0.5 sm:flex-row sm:gap-2"
            >
              <span>{issue.message}</span>
              {location ? (
                <span className="text-xs text-asde-muted-strong sm:pt-0.5">
                  ({location})
                </span>
              ) : null}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
