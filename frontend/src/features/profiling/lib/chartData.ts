import type {
  ColumnStatistic,
  MissingColumn,
  ProfileSummary,
} from '../types/profiling'

export interface MissingChartDatum {
  column: string
  label: string
  missingCount: number
  missingPercentage: number | null
}

export interface MissingChartResult {
  data: MissingChartDatum[]
  totalColumnsWithMissing: number
  truncated: boolean
}

export interface CategoricalChartDatum {
  label: string
  fullValue: string
  count: number
  percentage: number | null
  truncated: boolean
}

export const MISSING_CHART_LIMIT = 10

export function truncateChartLabel(value: string, maxLength = 28): string {
  if (value.length <= maxLength) return value
  return `${value.slice(0, Math.max(1, maxLength - 1))}…`
}

/**
 * Builds chart rows from persisted per-column statistics. Columns with zero
 * missing values are excluded from the chart; ranking is by missing count
 * descending (then column name) so a truncated view shows the largest counts.
 */
export function buildMissingChartData(
  columns: ColumnStatistic[],
  limit = MISSING_CHART_LIMIT,
): MissingChartResult {
  const rows: MissingChartDatum[] = columns
    .filter((column) => column.missing_count > 0)
    .map((column) => ({
      column: column.column,
      label: truncateChartLabel(column.column),
      missingCount: column.missing_count,
      missingPercentage: column.missing_percentage,
    }))
    .sort(
      (a, b) =>
        b.missingCount - a.missingCount ||
        a.column.localeCompare(b.column),
    )

  const safeLimit = Math.max(1, limit)
  return {
    data: rows.slice(0, safeLimit),
    totalColumnsWithMissing: rows.length,
    truncated: rows.length > safeLimit,
  }
}

export function getMissingColumnsForTable(
  qualityColumns: MissingColumn[] | undefined,
  columns: ColumnStatistic[],
): MissingColumn[] {
  if (Array.isArray(qualityColumns) && qualityColumns.length > 0) {
    return [...qualityColumns].sort(
      (a, b) =>
        b.missing_count - a.missing_count ||
        a.column.localeCompare(b.column),
    )
  }
  return columns
    .filter((column) => column.missing_count > 0)
    .map((column) => ({
      column: column.column,
      missing_count: column.missing_count,
      missing_percentage: column.missing_percentage,
    }))
    .sort(
      (a, b) =>
        b.missing_count - a.missing_count ||
        a.column.localeCompare(b.column),
    )
}

/**
 * Builds categorical top-value chart rows strictly from the backend's capped
 * `top_values`. Redacted columns are not charted.
 */
export function buildCategoricalChartData(
  column: ColumnStatistic | undefined,
  maxLabelLength = 28,
): CategoricalChartDatum[] {
  if (!column || column.values_redacted || !Array.isArray(column.top_values)) {
    return []
  }

  return column.top_values.map((item) => ({
    label: truncateChartLabel(
      item.value === '' ? '(empty string)' : item.value,
      maxLabelLength,
    ),
    fullValue: item.value,
    count: item.count,
    percentage: item.percentage,
    truncated: Boolean(item.truncated),
  }))
}

export function getCategoricalChartColumns(
  columns: ColumnStatistic[],
): ColumnStatistic[] {
  return columns.filter(
    (column) =>
      !column.values_redacted &&
      Array.isArray(column.top_values) &&
      column.top_values.length > 0,
  )
}

export function getTypeBreakdown(
  summary: ProfileSummary | undefined,
): Array<{ label: string; count: number }> {
  if (!summary) return []
  return [
    { label: 'Numeric', count: (summary.numeric_columns ?? 0) },
    { label: 'Categorical', count: summary.categorical_columns ?? 0 },
    { label: 'String', count: summary.string_columns ?? 0 },
    { label: 'Boolean', count: summary.boolean_columns ?? 0 },
    { label: 'Datetime', count: summary.datetime_columns ?? 0 },
    { label: 'Unknown', count: summary.unknown_columns ?? 0 },
  ].filter((item) => item.count > 0)
}
