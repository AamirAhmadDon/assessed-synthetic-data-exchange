import { BarChart3, Database, Layers, ShieldCheck } from 'lucide-react'

import { MetricCard } from '@/components/common/MetricCard'
import {
  formatDateTime,
  formatDurationMs,
  formatFileSize,
  formatNumber,
  formatPercentage,
} from '@/lib/format'

import { getTypeBreakdown } from '../lib/chartData'
import type { ProfilingReport } from '../types/profiling'

interface ProfileSummaryMetricsProps {
  report: ProfilingReport
}

export function ProfileSummaryMetrics({ report }: ProfileSummaryMetricsProps) {
  const { summary, quality_report: quality } = report
  const typeBreakdown = getTypeBreakdown(summary)
  const memoryUsage =
    summary.memory_usage_human ?? formatFileSize(summary.memory_usage_bytes)

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <MetricCard
          label="Records"
          icon={Database}
          value={formatNumber(summary.total_records)}
          description={`${formatNumber(summary.total_columns)} columns`}
        />
        <MetricCard
          label="Columns"
          icon={Layers}
          value={formatNumber(summary.total_columns)}
          description="Profiled fields"
        />
        <MetricCard
          label="Completeness"
          icon={ShieldCheck}
          value={formatPercentage(quality.completeness_percentage)}
          description={`${formatNumber(quality.missing_cells)} missing cells`}
        />
        <MetricCard
          label="Missing cells"
          icon={BarChart3}
          value={formatNumber(summary.total_missing_values)}
          description={`${formatPercentage(summary.missing_value_percentage)} of all cells`}
        />
        <MetricCard
          label="Duplicate rows"
          icon={Layers}
          value={formatNumber(summary.duplicate_record_count)}
          description={`${formatPercentage(summary.duplicate_percentage)} of records`}
        />
      </div>

      <div className="flex flex-col gap-2 rounded-md border border-asde-border bg-asde-surface px-4 py-3">
        {typeBreakdown.length > 0 ? (
          <div
            className="flex flex-wrap items-center gap-2"
            aria-label="Column type breakdown"
          >
            {typeBreakdown.map((item) => (
              <span
                key={item.label}
                className="inline-flex items-center rounded-full border border-asde-border bg-asde-card px-2.5 py-0.5 text-xs font-medium text-asde-charcoal"
              >
                {item.label}: {formatNumber(item.count)}
              </span>
            ))}
          </div>
        ) : null}
        <p className="text-xs leading-5 text-asde-muted-strong">
          Report generated {formatDateTime(report.created_at)} · Engine{' '}
          {report.engine_version} · Completed in{' '}
          {formatDurationMs(report.duration_ms)} · File size{' '}
          {formatFileSize(summary.file_size_bytes)} · In-memory usage{' '}
          {memoryUsage || '—'}
        </p>
      </div>
    </div>
  )
}
