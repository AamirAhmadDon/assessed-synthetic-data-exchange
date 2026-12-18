import { StatusIndicator } from '@/components/common/StatusIndicator'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { formatNumber, formatPercentage } from '@/lib/format'

import { getFindingTone } from '@/features/datasets/lib/datasetPresentation'

import type { QualityReport } from '../types/profiling'

interface QualityReportSectionProps {
  quality: QualityReport
}

function severityLabel(severity: string): string {
  if (!severity) return 'Info'
  return severity.charAt(0).toUpperCase() + severity.slice(1)
}

function MetricItem({
  label,
  value,
}: {
  label: string
  value: string
}) {
  return (
    <div className="rounded-md border border-asde-border bg-asde-surface px-3.5 py-3">
      <dt className="text-xs font-medium uppercase tracking-[0.08em] text-asde-muted-strong">
        {label}
      </dt>
      <dd className="mt-1.5 text-base font-semibold text-asde-ink">
        {value}
      </dd>
    </div>
  )
}

export function QualityReportSection({ quality }: QualityReportSectionProps) {
  const findings = Array.isArray(quality.findings)
    ? quality.findings
    : []
  const emptyColumns = Array.isArray(quality.empty_columns)
    ? quality.empty_columns
    : []
  const constantColumns = Array.isArray(quality.constant_columns)
    ? quality.constant_columns
    : []

  return (
    <Card id="quality" className="scroll-mt-24">
      <CardHeader>
        <CardTitle>Quality report</CardTitle>
        <CardDescription>
          Cell completeness, duplicate rows and recorded quality findings from
          the persisted profiling run.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <MetricItem
            label="Total cells"
            value={formatNumber(quality.total_cells)}
          />
          <MetricItem
            label="Missing cells"
            value={formatNumber(quality.missing_cells)}
          />
          <MetricItem
            label="Completeness"
            value={formatPercentage(quality.completeness_percentage)}
          />
          <MetricItem
            label="Rows with missing values"
            value={formatNumber(quality.rows_with_missing)}
          />
          <MetricItem
            label="Duplicate rows"
            value={`${formatNumber(quality.duplicate_record_count)} (${formatPercentage(quality.duplicate_percentage)})`}
          />
          <MetricItem
            label="Non-finite numeric values"
            value={formatNumber(quality.non_finite_numeric_values)}
          />
          <MetricItem
            label="Empty columns"
            value={formatNumber(emptyColumns.length)}
          />
          <MetricItem
            label="Constant columns"
            value={formatNumber(constantColumns.length)}
          />
          <MetricItem
            label="Columns with missing values"
            value={formatNumber(
              Array.isArray(quality.columns_with_missing)
                ? quality.columns_with_missing.length
                : 0,
            )}
          />
        </dl>

        {emptyColumns.length > 0 ? (
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
              Empty columns
            </h3>
            <div className="mt-2 flex flex-wrap gap-2">
              {emptyColumns.map((column) => (
                <span
                  key={column}
                  className="rounded-md border border-asde-border bg-asde-surface px-2.5 py-1 text-xs font-medium text-asde-charcoal"
                >
                  {column}
                </span>
              ))}
            </div>
          </div>
        ) : null}

        {constantColumns.length > 0 ? (
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
              Constant columns
            </h3>
            <div className="mt-2 flex flex-wrap gap-2">
              {constantColumns.map((column) => (
                <span
                  key={column}
                  className="rounded-md border border-asde-border bg-asde-surface px-2.5 py-1 text-xs font-medium text-asde-charcoal"
                >
                  {column}
                </span>
              ))}
            </div>
          </div>
        ) : null}

        <div>
          <h3 className="text-sm font-semibold text-asde-ink">Findings</h3>
          {findings.length === 0 ? (
            <p className="mt-2 rounded-md border border-asde-border bg-asde-surface px-3.5 py-3 text-sm text-asde-muted-strong">
              No quality findings were recorded for this profiling run.
            </p>
          ) : (
            <ul className="mt-2 space-y-2.5">
              {findings.map((finding, index) => (
                <li
                  key={`${finding.code}-${index}`}
                  className="flex flex-col gap-2 rounded-md border border-asde-border bg-asde-surface px-3.5 py-3 sm:flex-row sm:items-start sm:justify-between"
                >
                  <span className="text-sm leading-5 text-asde-ink">
                    {finding.message}
                  </span>
                  <StatusIndicator
                    tone={getFindingTone(finding.severity)}
                    label={severityLabel(finding.severity)}
                    className="self-start"
                  />
                </li>
              ))}
            </ul>
          )}
        </div>
      </CardContent>
    </Card>
  )
}
