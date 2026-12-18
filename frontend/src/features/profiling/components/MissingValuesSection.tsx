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
import { formatNumber, formatPercentage } from '@/lib/format'

import {
  buildMissingChartData,
  getMissingColumnsForTable,
} from '../lib/chartData'
import type { ColumnStatistic, QualityReport } from '../types/profiling'
import { MissingValuesChart } from './MissingValuesChart'

interface MissingValuesSectionProps {
  columns: ColumnStatistic[]
  quality: QualityReport
}

export function MissingValuesSection({
  columns,
  quality,
}: MissingValuesSectionProps) {
  const chart = buildMissingChartData(columns)
  const tableRows = getMissingColumnsForTable(
    quality.columns_with_missing,
    columns,
  )
  const chartHeight = Math.max(200, chart.data.length * 44 + 48)

  return (
    <Card id="missing-values" className="scroll-mt-24">
      <CardHeader>
        <CardTitle>Missing values by column</CardTitle>
        <CardDescription>
          Missing-cell counts and rates from the persisted column statistics.
          Only columns with at least one missing value are charted and listed.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {tableRows.length === 0 ? (
          <p className="rounded-md border border-asde-border bg-asde-surface px-3.5 py-3 text-sm text-asde-muted-strong">
            No missing values were detected in this dataset.
          </p>
        ) : (
          <>
            <figure aria-label="Missing values by column chart" className="min-w-0">
              <figcaption className="mb-3 text-xs font-medium text-asde-muted-strong">
                {chart.truncated
                  ? `Top ${chart.data.length} columns by missing count (${chart.totalColumnsWithMissing} columns have missing values).`
                  : 'Missing cells per column.'}
              </figcaption>
              <div className="rounded-md border border-asde-border bg-asde-surface p-3">
                <MissingValuesChart data={chart.data} height={chartHeight} />
              </div>
              <p className="mt-2 text-xs leading-5 text-asde-muted-strong">
                Bar length shows the number of missing cells. Hover or focus a
                bar for its missing rate.
              </p>
            </figure>

            <div className="overflow-x-auto rounded-md border border-asde-border">
              <Table>
                <TableCaption className="sr-only">
                  Missing value counts and percentages by column
                </TableCaption>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead className="pl-4">Column</TableHead>
                    <TableHead className="text-right">Missing cells</TableHead>
                    <TableHead className="pr-4 text-right">
                      Missing rate
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {tableRows.map((row) => (
                    <TableRow key={row.column}>
                      <TableCell className="pl-4 font-medium">
                        {row.column}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {formatNumber(row.missing_count)}
                      </TableCell>
                      <TableCell className="pr-4 text-right tabular-nums">
                        {formatPercentage(row.missing_percentage)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}
