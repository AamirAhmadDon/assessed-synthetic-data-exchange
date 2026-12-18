import type { ReactNode } from 'react'

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  formatDateTime,
  formatFileSize,
  formatNumber,
} from '@/lib/format'

import { formatFileFormat } from '../lib/datasetPresentation'
import type { Dataset } from '../types/dataset'
import {
  ProfileStatusBadge,
  ValidationStatusBadge,
} from './DatasetStatusBadges'

interface DatasetMetadataCardProps {
  dataset: Dataset
}

function MetadataItem({
  label,
  children,
  className,
}: {
  label: string
  children: ReactNode
  className?: string
}) {
  return (
    <div className={className}>
      <dt className="text-xs font-medium uppercase tracking-[0.08em] text-asde-muted-strong">
        {label}
      </dt>
      <dd className="mt-1.5 break-words text-sm font-medium text-asde-ink">
        {children}
      </dd>
    </div>
  )
}

export function DatasetMetadataCard({ dataset }: DatasetMetadataCardProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Dataset metadata</CardTitle>
        <CardDescription>
          Persisted metadata returned by the datasets API. No stored file path
          or file contents are exposed.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="grid gap-x-6 gap-y-5 sm:grid-cols-2 lg:grid-cols-3">
          <MetadataItem
            label="Description"
            className="sm:col-span-2 lg:col-span-3"
          >
            {dataset.description ? (
              <span className="whitespace-pre-wrap font-normal">
                {dataset.description}
              </span>
            ) : (
              <span className="font-normal text-asde-muted-strong">
                No description provided.
              </span>
            )}
          </MetadataItem>

          <MetadataItem label="Validation status">
            <ValidationStatusBadge
              status={dataset.status}
              label={dataset.status_display}
            />
          </MetadataItem>
          <MetadataItem label="Profiling status">
            <ProfileStatusBadge
              status={dataset.profile_status}
              label={dataset.profile_status_display}
            />
          </MetadataItem>
          <MetadataItem label="Owner">@{dataset.owner_username}</MetadataItem>

          <MetadataItem label="Original filename">
            {dataset.original_filename}
          </MetadataItem>
          <MetadataItem label="File format">
            {formatFileFormat(dataset.file_format)}
          </MetadataItem>
          <MetadataItem label="File size">
            {formatFileSize(dataset.file_size)}
          </MetadataItem>

          <MetadataItem label="Records">
            {dataset.record_count !== null
              ? formatNumber(dataset.record_count)
              : 'Not available'}
          </MetadataItem>
          <MetadataItem label="Columns">
            {dataset.column_count !== null
              ? formatNumber(dataset.column_count)
              : 'Not available'}
          </MetadataItem>
          <MetadataItem label="Created">
            {formatDateTime(dataset.created_at)}
          </MetadataItem>

          <MetadataItem label="Last updated">
            {formatDateTime(dataset.updated_at)}
          </MetadataItem>
          <MetadataItem
            label="Dataset ID"
            className="sm:col-span-2 lg:col-span-2"
          >
            <span className="break-all font-mono text-xs font-normal text-asde-muted-strong">
              {dataset.id}
            </span>
          </MetadataItem>
        </dl>
      </CardContent>
    </Card>
  )
}
