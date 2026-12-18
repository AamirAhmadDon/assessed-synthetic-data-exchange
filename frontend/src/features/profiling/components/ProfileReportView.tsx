import { CategoricalDistributionsSection } from './CategoricalDistributionsSection'
import { ColumnStatisticsSection } from './ColumnStatisticsSection'
import { MissingValuesSection } from './MissingValuesSection'
import { ProfileSummaryMetrics } from './ProfileSummaryMetrics'
import { QualityReportSection } from './QualityReportSection'
import { SensitiveDataSection } from './SensitiveDataSection'
import type { ProfilingReport } from '../types/profiling'

interface ProfileReportViewProps {
  report: ProfilingReport
}

const REPORT_SECTIONS = [
  { id: 'quality', label: 'Quality' },
  { id: 'missing-values', label: 'Missing values' },
  { id: 'distributions', label: 'Distributions' },
  { id: 'column-statistics', label: 'Column statistics' },
  { id: 'sensitive-data', label: 'Sensitive data' },
] as const

export function ProfileReportView({ report }: ProfileReportViewProps) {
  const columns = Array.isArray(report.column_statistics)
    ? report.column_statistics
    : []

  return (
    <div className="space-y-6">
      <ProfileSummaryMetrics report={report} />

      <nav aria-label="Report sections" className="flex flex-wrap gap-2">
        {REPORT_SECTIONS.map((section) => (
          <a
            key={section.id}
            href={`#${section.id}`}
            className="rounded-md border border-asde-border bg-asde-card px-3 py-1.5 text-xs font-medium text-asde-charcoal underline-offset-4 transition-colors hover:border-asde-border-strong hover:text-asde-ink hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-asde-copper"
          >
            {section.label}
          </a>
        ))}
      </nav>

      <QualityReportSection quality={report.quality_report} />
      <MissingValuesSection
        columns={columns}
        quality={report.quality_report}
      />
      <CategoricalDistributionsSection columns={columns} />
      <ColumnStatisticsSection columns={columns} />
      <SensitiveDataSection sensitive={report.sensitive_data} />
    </div>
  )
}
