import { useState } from 'react'

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { formatDataType } from '@/features/datasets/lib/datasetPresentation'
import {
  formatNumber,
  formatPercentage,
  formatStatistic,
} from '@/lib/format'

import {
  buildCategoricalChartData,
  getCategoricalChartColumns,
} from '../lib/chartData'
import type { ColumnStatistic } from '../types/profiling'
import { CategoricalValuesChart } from './CategoricalValuesChart'

interface CategoricalDistributionsSectionProps {
  columns: ColumnStatistic[]
}

export function CategoricalDistributionsSection({
  columns,
}: CategoricalDistributionsSectionProps) {
  const [selectedColumnName, setSelectedColumnName] = useState('')
  const chartColumns = getCategoricalChartColumns(columns)
  const redactedColumns = columns.filter(
    (column) =>
      column.values_redacted &&
      (column.data_type === 'categorical' || column.data_type === 'string'),
  )

  const selectedColumn =
    chartColumns.find((column) => column.column === selectedColumnName) ??
    chartColumns[0]
  const chartData = buildCategoricalChartData(selectedColumn)
  const chartHeight = Math.max(200, chartData.length * 44 + 48)

  return (
    <Card id="distributions" className="scroll-mt-24">
      <CardHeader>
        <CardTitle>Distribution visualisations</CardTitle>
        <CardDescription>
          Categorical top-value frequencies returned by the backend profiling
          engine. The backend does not return numeric histogram bins, so
          numeric columns are presented as statistics only.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        {chartColumns.length === 0 ? (
          <p className="rounded-md border border-asde-border bg-asde-surface px-3.5 py-3 text-sm text-asde-muted-strong">
            No unredacted categorical or string top-value distributions are
            available in this report.
          </p>
        ) : selectedColumn ? (
          <>
            <div className="max-w-md space-y-1.5">
              <label
                htmlFor="categorical-column-select"
                className="text-sm font-medium text-asde-charcoal"
              >
                Categorical or string column
              </label>
              <select
                id="categorical-column-select"
                value={selectedColumn.column}
                onChange={(event) =>
                  setSelectedColumnName(event.target.value)
                }
                className="h-10 w-full rounded-md border border-asde-border bg-asde-surface px-3 py-2 text-sm text-asde-ink outline-none transition-[border-color,box-shadow] duration-150 focus-visible:border-asde-copper-strong focus-visible:ring-2 focus-visible:ring-asde-copper/35"
              >
                {chartColumns.map((column) => (
                  <option key={column.column} value={column.column}>
                    {column.column} ({formatDataType(column.data_type)})
                  </option>
                ))}
              </select>
              <p className="text-xs leading-5 text-asde-muted-strong">
                {formatNumber(selectedColumn.unique_count)} unique values across{' '}
                {formatNumber(selectedColumn.non_null_count)} non-null records.
                Cardinality ratio:{' '}
                {formatStatistic(selectedColumn.cardinality_ratio)}.
              </p>
            </div>

            {chartData.length > 0 ? (
              <figure
                aria-label={`Top values for ${selectedColumn.column}`}
                className="min-w-0"
              >
                <figcaption className="mb-3 text-xs font-medium text-asde-muted-strong">
                  Top values for “{selectedColumn.column}” by record count.
                </figcaption>
                <div className="rounded-md border border-asde-border bg-asde-surface p-3">
                  <CategoricalValuesChart
                    data={chartData}
                    height={chartHeight}
                    ariaLabel={`Top values for ${selectedColumn.column}`}
                  />
                </div>
                <p className="mt-2 text-xs leading-5 text-asde-muted-strong">
                  Frequencies are capped by the backend profiling configuration
                  and are not a complete frequency table.
                </p>
              </figure>
            ) : (
              <p className="text-sm text-asde-muted-strong">
                No top values were returned for this column.
              </p>
            )}

            {selectedColumn.top_values &&
            selectedColumn.top_values.length > 0 ? (
              <div className="overflow-x-auto rounded-md border border-asde-border">
                <Table>
                  <TableCaption className="sr-only">
                    Top values for {selectedColumn.column}
                  </TableCaption>
                  <TableHeader>
                    <TableRow className="hover:bg-transparent">
                      <TableHead className="pl-4">Value</TableHead>
                      <TableHead className="text-right">Count</TableHead>
                      <TableHead className="pr-4 text-right">
                        % of records
                      </TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {selectedColumn.top_values.map((item, index) => (
                      <TableRow key={`${item.value}-${index}`}>
                        <TableCell className="max-w-md pl-4">
                          <span className="break-words">
                            {item.value === ''
                              ? '(empty string)'
                              : item.value}
                          </span>
                          {item.truncated ? (
                            <span className="ml-2 text-xs text-asde-muted-strong">
                              (truncated in report)
                            </span>
                          ) : null}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {formatNumber(item.count)}
                        </TableCell>
                        <TableCell className="pr-4 text-right tabular-nums">
                          {formatPercentage(item.percentage)}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            ) : null}
          </>
        ) : null}

        {redactedColumns.length > 0 ? (
          <p className="rounded-md border border-asde-warning/25 bg-asde-warning-soft/60 px-3.5 py-3 text-xs leading-5 text-asde-charcoal">
            Values were redacted for potential identifiers and are not charted:{' '}
            {redactedColumns.map((column) => column.column).join(', ')}.
          </p>
        ) : null}
      </CardContent>
    </Card>
  )
}
