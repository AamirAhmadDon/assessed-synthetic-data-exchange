import type { ReactNode } from 'react'

import { StatusIndicator } from '@/components/common/StatusIndicator'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { formatDataType } from '@/features/datasets/lib/datasetPresentation'
import { formatDateTime, formatNumber, formatPercentage, formatStatistic } from '@/lib/format'

import type { ColumnStatistic } from '../types/profiling'

interface ColumnStatisticsSectionProps {
  columns: ColumnStatistic[]
}

function isNumericType(dataType: string): boolean {
  return dataType === 'integer' || dataType === 'float'
}

function isCategoricalType(dataType: string): boolean {
  return dataType === 'categorical' || dataType === 'string'
}

function humanizeToken(value: string): string {
  return value.replaceAll('_', ' ')
}

function formatNullableTemporal(value: number | string | null | undefined): string {
  if (typeof value !== 'string' || !value.trim()) return '—'
  return formatDateTime(value)
}

function formatNullableNumber(
  value: number | string | null | undefined,
  temporal = false,
): string {
  if (temporal) return formatNullableTemporal(value)
  if (typeof value === 'number') return formatStatistic(value)
  if (typeof value === 'string' && value.trim() && Number.isFinite(Number(value))) {
    return formatStatistic(Number(value))
  }
  return '—'
}

function clampPercentage(value: number | null | undefined): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 0
  return Math.min(100, Math.max(0, value))
}

function DetailItem({
  label,
  children,
}: {
  label: string
  children: ReactNode
}) {
  return (
    <div className="rounded-md border border-asde-border bg-asde-card px-3 py-2.5">
      <dt className="text-[11px] font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
        {label}
      </dt>
      <dd className="mt-1 break-words text-sm font-medium text-asde-ink">
        {children}
      </dd>
    </div>
  )
}

function ColumnDetail({ column }: { column: ColumnStatistic }) {
  const dataType = column.data_type
  const sensitive = column.sensitive
  const requiresReview = Boolean(
    sensitive?.requires_manual_review ||
      (sensitive?.inferred_classifications &&
        sensitive.inferred_classifications.length > 0) ||
      (sensitive?.detected_entity_types &&
        sensitive.detected_entity_types.length > 0),
  )

  const showNumeric = isNumericType(dataType)
  const showBoolean = dataType === 'boolean'
  const showDatetime = dataType === 'datetime'
  const showCategorical = isCategoricalType(dataType)
  const isRedacted = Boolean(column.values_redacted)

  const truePercentage = clampPercentage(column.true_percentage)
  const falsePercentage = clampPercentage(column.false_percentage)

  return (
    <details className="group rounded-md border border-asde-border bg-asde-surface">
      <summary className="flex cursor-pointer flex-wrap items-center gap-x-3 gap-y-1.5 rounded-md px-4 py-3 text-left outline-none transition-colors hover:bg-black/[0.02] focus-visible:ring-2 focus-visible:ring-asde-copper">
        <span className="text-sm font-semibold text-asde-ink">
          {column.column}
        </span>
        <span className="inline-flex items-center rounded border border-asde-border bg-asde-card px-2 py-0.5 text-xs font-medium text-asde-charcoal">
          {formatDataType(dataType)}
        </span>
        <span className="text-xs text-asde-muted-strong">
          Missing {formatNumber(column.missing_count)} (
          {formatPercentage(column.missing_percentage)})
        </span>
        <span className="text-xs text-asde-muted-strong">
          Unique {formatNumber(column.unique_count)}
        </span>
        {requiresReview ? (
          <StatusIndicator
            tone="warning"
            label="Manual review"
            className="ml-auto"
          />
        ) : null}
      </summary>

      <div className="space-y-4 border-t border-asde-border px-4 py-4">
        <dl className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          <DetailItem label="Position">
            {formatNumber(column.position)}
          </DetailItem>
          <DetailItem label="Pandas dtype">
            <span className="font-mono text-xs">
              {column.pandas_dtype || '—'}
            </span>
          </DetailItem>
          <DetailItem label="Non-null count">
            {formatNumber(column.non_null_count)}
          </DetailItem>
          <DetailItem label="Missing count / rate">
            {formatNumber(column.missing_count)} (
            {formatPercentage(column.missing_percentage)})
          </DetailItem>
          <DetailItem label="Unique count">
            {formatNumber(column.unique_count)}
          </DetailItem>
          <DetailItem label="Unique % of records">
            {formatPercentage(column.unique_percentage)}
          </DetailItem>
        </dl>

        {sensitive && requiresReview ? (
          <div className="rounded-md border border-asde-warning/25 bg-asde-warning-soft/60 px-3.5 py-3 text-sm leading-5 text-asde-charcoal">
            <p className="font-medium text-asde-ink">
              Potential sensitive column — manual review required
            </p>
            {sensitive.inferred_classifications &&
            sensitive.inferred_classifications.length > 0 ? (
              <p className="mt-1 text-xs">
                Inferred classifications:{' '}
                {sensitive.inferred_classifications
                  .map(humanizeToken)
                  .join(', ')}
              </p>
            ) : null}
            {sensitive.detected_entity_types &&
            sensitive.detected_entity_types.length > 0 ? (
              <p className="mt-1 text-xs">
                Detected entity types:{' '}
                {sensitive.detected_entity_types.join(', ')}
              </p>
            ) : null}
            {sensitive.values_redacted_in_profile ? (
              <p className="mt-1 text-xs">
                Values and frequency statistics are redacted in this report.
              </p>
            ) : null}
          </div>
        ) : null}

        {showNumeric ? (
          isRedacted ? (
            <p className="rounded-md border border-asde-border bg-asde-card px-3.5 py-3 text-sm leading-5 text-asde-muted-strong">
              Numeric summary statistics were redacted for this potential
              identifier. Missingness and cardinality remain visible.
            </p>
          ) : (
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
                Numeric statistics
              </h4>
              <dl className="mt-2.5 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                <DetailItem label="Count">
                  {formatNumber(column.count)}
                </DetailItem>
                <DetailItem label="Mean">
                  {formatStatistic(column.mean)}
                </DetailItem>
                <DetailItem label="Median">
                  {formatStatistic(column.median)}
                </DetailItem>
                <DetailItem label="Std. deviation">
                  {formatStatistic(column.std)}
                </DetailItem>
                <DetailItem label="Minimum">
                  {formatStatistic(
                    typeof column.min === 'number' ? column.min : null,
                  )}
                </DetailItem>
                <DetailItem label="Q1">
                  {formatStatistic(column.q1)}
                </DetailItem>
                <DetailItem label="Q3">
                  {formatStatistic(column.q3)}
                </DetailItem>
                <DetailItem label="Maximum">
                  {formatStatistic(
                    typeof column.max === 'number' ? column.max : null,
                  )}
                </DetailItem>
                <DetailItem label="IQR">
                  {formatStatistic(column.iqr)}
                </DetailItem>
                <DetailItem label="Zeros">
                  {formatNumber(column.zeros_count)}
                </DetailItem>
                <DetailItem label="Negative values">
                  {formatNumber(column.negative_count)}
                </DetailItem>
                <DetailItem label="Non-finite values">
                  {formatNumber(column.non_finite_count)}
                </DetailItem>
              </dl>
              <p className="mt-2 text-xs leading-5 text-asde-muted-strong">
                Numeric summaries only; the backend does not return histogram
                bins or raw distribution buckets.
              </p>
            </div>
          )
        ) : null}

        {showBoolean ? (
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
              Boolean distribution
            </h4>
            <dl className="mt-2.5 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              <DetailItem label="True count">
                {formatNumber(column.true_count)}
              </DetailItem>
              <DetailItem label="False count">
                {formatNumber(column.false_count)}
              </DetailItem>
              <DetailItem label="Parse failures">
                {formatNumber(column.parse_failures)}
              </DetailItem>
              <DetailItem label="True percentage">
                {formatPercentage(column.true_percentage)}
              </DetailItem>
              <DetailItem label="False percentage">
                {formatPercentage(column.false_percentage)}
              </DetailItem>
            </dl>
            <div className="mt-3 space-y-2">
              <div
                className="flex h-2.5 w-full overflow-hidden rounded-full bg-asde-border"
                role="img"
                aria-label={`Boolean counts: true ${formatNumber(column.true_count)} (${formatPercentage(column.true_percentage)}), false ${formatNumber(column.false_count)} (${formatPercentage(column.false_percentage)})`}
              >
                {truePercentage > 0 ? (
                  <span
                    className="h-full bg-asde-copper-strong"
                    style={{ width: `${truePercentage}%` }}
                  />
                ) : null}
                {falsePercentage > 0 ? (
                  <span
                    className="h-full bg-asde-muted"
                    style={{ width: `${falsePercentage}%` }}
                  />
                ) : null}
              </div>
              <div className="flex flex-wrap items-center gap-4 text-xs text-asde-muted-strong">
                <span className="inline-flex items-center gap-1.5">
                  <span
                    aria-hidden="true"
                    className="h-2 w-2 rounded-full bg-asde-copper-strong"
                  />
                  True: {formatNumber(column.true_count)} (
                  {formatPercentage(column.true_percentage)})
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span
                    aria-hidden="true"
                    className="h-2 w-2 rounded-full bg-asde-muted"
                  />
                  False: {formatNumber(column.false_count)} (
                  {formatPercentage(column.false_percentage)})
                </span>
              </div>
            </div>
          </div>
        ) : null}

        {showDatetime ? (
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
              Datetime statistics
            </h4>
            <dl className="mt-2.5 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              <DetailItem label="Minimum">
                {formatNullableTemporal(column.min)}
              </DetailItem>
              <DetailItem label="Maximum">
                {formatNullableTemporal(column.max)}
              </DetailItem>
              <DetailItem label="Range (days)">
                {formatNullableNumber(column.range_days)}
              </DetailItem>
              <DetailItem label="Parse failures">
                {formatNumber(column.parse_failures)}
              </DetailItem>
              <DetailItem label="Timezone">
                {column.timezone || '—'}
              </DetailItem>
            </dl>
          </div>
        ) : null}

        {showCategorical ? (
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
              Categorical statistics
            </h4>
            <dl className="mt-2.5 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              <DetailItem label="Cardinality ratio">
                {formatStatistic(column.cardinality_ratio)}
              </DetailItem>
              <DetailItem label="Most frequent value">
                {isRedacted || !column.most_frequent ? (
                  isRedacted ? (
                    '[redacted]'
                  ) : (
                    '—'
                  )
                ) : (
                  <span className="break-words">
                    {column.most_frequent.value === ''
                      ? '(empty string)'
                      : column.most_frequent.value}
                    {' · '}
                    {formatNumber(column.most_frequent.count)} (
                    {formatPercentage(column.most_frequent.percentage)})
                  </span>
                )}
              </DetailItem>
              <DetailItem label="Values redacted">
                {isRedacted ? 'Yes' : 'No'}
              </DetailItem>
            </dl>

            {isRedacted ? (
              <p className="mt-3 rounded-md border border-asde-border bg-asde-card px-3.5 py-3 text-sm leading-5 text-asde-muted-strong">
                Top-frequency values were redacted for this potential
                identifier. Missingness and cardinality remain visible.
              </p>
            ) : column.top_values && column.top_values.length > 0 ? (
              <div className="mt-3 overflow-x-auto rounded-md border border-asde-border bg-asde-card">
                <table className="w-full text-sm">
                  <caption className="sr-only">
                    Top values for {column.column}
                  </caption>
                  <thead>
                    <tr className="border-b border-asde-border">
                      <th className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
                        Top value
                      </th>
                      <th className="px-3 py-2 text-right text-xs font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
                        Count
                      </th>
                      <th className="px-3 py-2 text-right text-xs font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
                        % of records
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {column.top_values.map((item, index) => (
                      <tr
                        key={`${item.value}-${index}`}
                        className="border-b border-asde-border last:border-0"
                      >
                        <td className="max-w-sm break-words px-3 py-2 text-asde-ink">
                          {item.value === ''
                            ? '(empty string)'
                            : item.value}
                          {item.truncated ? (
                            <span className="ml-1.5 text-xs text-asde-muted-strong">
                              (truncated)
                            </span>
                          ) : null}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums text-asde-ink">
                          {formatNumber(item.count)}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums text-asde-ink">
                          {formatPercentage(item.percentage)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="mt-3 text-sm text-asde-muted-strong">
                No top values were returned for this column.
              </p>
            )}
          </div>
        ) : null}

        {!showNumeric &&
        !showBoolean &&
        !showDatetime &&
        !showCategorical ? (
          <p className="rounded-md border border-asde-border bg-asde-card px-3.5 py-3 text-sm leading-5 text-asde-muted-strong">
            Only missingness and cardinality statistics are available for this
            column type.
          </p>
        ) : null}
      </div>
    </details>
  )
}

export function ColumnStatisticsSection({
  columns,
}: ColumnStatisticsSectionProps) {
  return (
    <Card id="column-statistics" className="scroll-mt-24">
      <CardHeader>
        <CardTitle>Column statistics</CardTitle>
        <CardDescription>
          Common and type-specific statistics for each profiled column. Expand
          a column to inspect its persisted metrics.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {columns.length === 0 ? (
          <p className="rounded-md border border-asde-border bg-asde-surface px-3.5 py-3 text-sm text-asde-muted-strong">
            No column statistics were returned for this report.
          </p>
        ) : (
          <div className="space-y-2.5">
            {columns.map((column) => (
              <ColumnDetail
                key={`${column.column}-${column.position}`}
                column={column}
              />
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
