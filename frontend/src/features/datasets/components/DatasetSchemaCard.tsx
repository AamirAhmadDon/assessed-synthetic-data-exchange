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
import { formatNumber } from '@/lib/format'

import { formatDataType } from '../lib/datasetPresentation'
import type { Dataset } from '../types/dataset'

interface DatasetSchemaCardProps {
  dataset: Dataset
}

export function DatasetSchemaCard({ dataset }: DatasetSchemaCardProps) {
  const schema = Array.isArray(dataset.schema) ? dataset.schema : []

  return (
    <Card>
      <CardHeader>
        <CardTitle>Schema</CardTitle>
        <CardDescription>
          Column order and best-effort inferred types from backend validation
          and profiling. Positions are zero-based API values.
        </CardDescription>
      </CardHeader>
      <CardContent className="px-0 pb-0 sm:px-0 sm:pb-0">
        {schema.length === 0 ? (
          <p className="border-t border-asde-border px-5 py-4 text-sm text-asde-muted-strong sm:px-6">
            No schema metadata is available yet. Schema information is
            populated when the dataset is validated.
          </p>
        ) : (
          <div className="border-t border-asde-border">
            <Table>
              <TableCaption className="sr-only">
                Dataset column schema
              </TableCaption>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className="w-24 pl-5 sm:pl-6">
                    Position
                  </TableHead>
                  <TableHead>Column</TableHead>
                  <TableHead>Inferred type</TableHead>
                  <TableHead className="pr-5 text-right sm:pr-6">
                    Nullable
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {schema.map((column, index) => (
                  <TableRow key={`${column.position}-${column.name}-${index}`}>
                    <TableCell className="pl-5 tabular-nums text-asde-muted-strong sm:pl-6">
                      {formatNumber(column.position)}
                    </TableCell>
                    <TableCell className="font-medium">
                      {column.name}
                    </TableCell>
                    <TableCell>
                      <span className="inline-flex items-center rounded border border-asde-border bg-asde-surface px-2 py-0.5 text-xs font-medium text-asde-charcoal">
                        {formatDataType(column.inferred_type)}
                      </span>
                    </TableCell>
                    <TableCell className="pr-5 text-right sm:pr-6">
                      {column.nullable ? 'Yes' : 'No'}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
