import { ShieldCheck } from 'lucide-react'

import { FormAlert } from '@/components/common/FormAlert'
import { StatusIndicator } from '@/components/common/StatusIndicator'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { formatNumber, formatPercentage } from '@/lib/format'

import type { SensitiveData, SensitiveMethod } from '../types/profiling'

interface SensitiveDataSectionProps {
  sensitive: SensitiveData | null | undefined
}

function humanizeToken(value: string): string {
  return value.replaceAll('_', ' ')
}

function formatMetadataValue(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (typeof value === 'number') return formatNumber(value)
  if (typeof value === 'string') return value || '—'
  if (Array.isArray(value)) {
    return value.length > 0
      ? value.map((item) => formatMetadataValue(item)).join(', ')
      : 'None'
  }
  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

function buildMethodFields(method: SensitiveMethod | null | undefined) {
  const fields: Array<{ label: string; value: string }> = []
  if (!method) return fields

  const add = (label: string, value: unknown) => {
    if (value === undefined || value === null || value === '') return
    fields.push({ label, value: formatMetadataValue(value) })
  }

  add('Presidio enabled', method.presidio_enabled)
  add('Presidio available', method.presidio_available)
  add('Presidio error', method.presidio_error)
  add('Regex fallback', method.regex_fallback)
  add(
    'Regex patterns',
    Array.isArray(method.regex_patterns) && method.regex_patterns.length > 0
      ? method.regex_patterns.join(', ')
      : method.regex_patterns
        ? 'None'
        : undefined,
  )
  add('Value sample limit', method.value_sample_limit)
  add('Presidio sample limit', method.presidio_value_sample_limit)
  add('PII worker status', method.pii_worker_status)
  add('PII worker error code', method.pii_worker_error_code)
  add('PII worker value cap', method.pii_worker_value_cap)

  if (method.pii_worker_engine) {
    for (const [key, value] of Object.entries(method.pii_worker_engine)) {
      add(`Worker engine · ${key.replaceAll('_', ' ')}`, value)
    }
  }

  if (method.sampling) {
    for (const [key, value] of Object.entries(method.sampling)) {
      add(`Sampling · ${key.replaceAll('_', ' ')}`, value)
    }
  }

  return fields
}

export function SensitiveDataSection({
  sensitive,
}: SensitiveDataSectionProps) {
  const columns = Array.isArray(sensitive?.columns)
    ? sensitive.columns
    : []
  const manualReviewColumns = Array.isArray(
    sensitive?.manual_review_columns,
  )
    ? sensitive.manual_review_columns
    : []
  const entityTypes = Array.isArray(sensitive?.detected_entity_types)
    ? sensitive.detected_entity_types
    : []
  const limitations = Array.isArray(sensitive?.limitations)
    ? sensitive.limitations
    : []
  const methodFields = buildMethodFields(sensitive?.method)
  const hasSensitiveSection = Boolean(sensitive)

  return (
    <Card id="sensitive-data" className="scroll-mt-24">
      <CardHeader>
        <CardTitle>Sensitive-data candidates</CardTitle>
        <CardDescription>
          Heuristic identifiers and sensitive-column candidates reported by
          the backend. These results support manual review and are not an
          anonymisation determination.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {!hasSensitiveSection ? (
          <p className="rounded-md border border-asde-border bg-asde-surface px-3.5 py-3 text-sm text-asde-muted-strong">
            No sensitive-data analysis section was included in this report.
          </p>
        ) : (
          <>
            {sensitive?.disclaimer ? (
              <div className="flex gap-3 rounded-md border border-asde-border bg-asde-surface px-3.5 py-3">
                <ShieldCheck
                  aria-hidden="true"
                  className="mt-0.5 h-4 w-4 shrink-0 text-asde-copper-strong"
                />
                <p className="text-sm leading-5 text-asde-muted-strong">
                  {sensitive.disclaimer}
                </p>
              </div>
            ) : null}

            {sensitive?.analysis_error ? (
              <FormAlert message={sensitive.analysis_error} />
            ) : null}

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-md border border-asde-border bg-asde-surface px-3.5 py-3">
                <h3 className="text-xs font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
                  Detected entity types (value-level, sampled)
                </h3>
                {entityTypes.length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {entityTypes.map((entityType) => (
                      <span
                        key={entityType}
                        className="rounded-md border border-asde-border bg-asde-card px-2.5 py-1 text-xs font-medium text-asde-charcoal"
                      >
                        {entityType}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="mt-2 text-sm leading-5 text-asde-muted-strong">
                    No value-level entity types were detected in the sampled
                    values. Sampling may miss rare or obfuscated values.
                  </p>
                )}
              </div>

              <div className="rounded-md border border-asde-border bg-asde-surface px-3.5 py-3">
                <h3 className="text-xs font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
                  Columns flagged for manual review
                </h3>
                {manualReviewColumns.length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {manualReviewColumns.map((column) => (
                      <span
                        key={column}
                        className="rounded-md border border-asde-warning/25 bg-asde-warning-soft px-2.5 py-1 text-xs font-medium text-asde-charcoal"
                      >
                        {column}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="mt-2 text-sm leading-5 text-asde-muted-strong">
                    No columns were flagged for manual review by the configured
                    heuristics.
                  </p>
                )}
              </div>
            </div>

            <div>
              <h3 className="text-sm font-semibold text-asde-ink">
                Sensitive-column candidates
              </h3>
              {columns.length === 0 ? (
                <p className="mt-2 rounded-md border border-asde-border bg-asde-surface px-3.5 py-3 text-sm text-asde-muted-strong">
                  No sensitive columns were flagged in this run.
                </p>
              ) : (
                <ul className="mt-2 space-y-3">
                  {columns.map((column, index) => {
                    const classifications = Array.isArray(
                      column.inferred_classifications,
                    )
                      ? column.inferred_classifications
                      : []
                    const entities = Array.isArray(column.detected_entities)
                      ? column.detected_entities
                      : []
                    const rules = Array.isArray(column.matched_rules)
                      ? column.matched_rules
                      : []

                    return (
                      <li
                        key={`${column.column}-${index}`}
                        className="rounded-md border border-asde-border bg-asde-surface px-4 py-3.5"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <h4 className="text-sm font-semibold text-asde-ink">
                            {column.column}
                          </h4>
                          <StatusIndicator tone="warning" label="Manual review" />
                          {column.values_redacted_in_profile ? (
                            <StatusIndicator
                              tone="info"
                              label="Values redacted"
                            />
                          ) : (
                            <StatusIndicator
                              tone="neutral"
                              label="Values not redacted"
                            />
                          )}
                        </div>

                        <dl className="mt-3 space-y-2 text-sm">
                          <div className="flex flex-col gap-1 sm:flex-row sm:gap-3">
                            <dt className="w-40 shrink-0 text-xs font-medium uppercase tracking-[0.08em] text-asde-muted-strong">
                              Classifications
                            </dt>
                            <dd className="min-w-0 break-words text-asde-ink">
                              {classifications.length > 0
                                ? classifications
                                    .map(humanizeToken)
                                    .join(', ')
                                : 'None from column-name heuristics'}
                            </dd>
                          </div>
                          {rules.length > 0 ? (
                            <div className="flex flex-col gap-1 sm:flex-row sm:gap-3">
                              <dt className="w-40 shrink-0 text-xs font-medium uppercase tracking-[0.08em] text-asde-muted-strong">
                                Matched rules
                              </dt>
                              <dd className="min-w-0 break-words text-asde-ink">
                                {rules
                                  .map((rule) =>
                                    [
                                      rule.category
                                        ? humanizeToken(String(rule.category))
                                        : '',
                                      rule.term ? String(rule.term) : '',
                                    ]
                                      .filter(Boolean)
                                      .join(': '),
                                  )
                                  .filter(Boolean)
                                  .join(' · ')}
                              </dd>
                            </div>
                          ) : null}
                          <div className="flex flex-col gap-1 sm:flex-row sm:gap-3">
                            <dt className="w-40 shrink-0 text-xs font-medium uppercase tracking-[0.08em] text-asde-muted-strong">
                              Value-level detections
                            </dt>
                            <dd className="min-w-0 text-asde-ink">
                              {entities.length === 0 ? (
                                <span className="text-asde-muted-strong">
                                  None detected in sampled values
                                </span>
                              ) : (
                                <ul className="space-y-1.5">
                                  {entities.map((entity, entityIndex) => {
                                    const details: string[] = []
                                    if (entity.source) {
                                      details.push(entity.source)
                                    }
                                    if (
                                      typeof entity.match_count === 'number' &&
                                      typeof entity.sample_size === 'number'
                                    ) {
                                      details.push(
                                        `${formatNumber(entity.match_count)} of ${formatNumber(entity.sample_size)} sampled`,
                                      )
                                    }
                                    if (
                                      typeof entity.match_ratio === 'number'
                                    ) {
                                      details.push(
                                        `${formatPercentage(entity.match_ratio * 100)} sample match rate`,
                                      )
                                    }
                                    return (
                                      <li
                                        key={`${entity.entity_type}-${entity.source ?? ''}-${entityIndex}`}
                                      >
                                        <span className="font-medium">
                                          {entity.entity_type}
                                        </span>
                                        {details.length > 0 ? (
                                          <span className="text-asde-muted-strong">
                                            {' '}
                                            · {details.join(' · ')}
                                          </span>
                                        ) : null}
                                      </li>
                                    )
                                  })}
                                </ul>
                              )}
                            </dd>
                          </div>
                        </dl>
                      </li>
                    )
                  })}
                </ul>
              )}
            </div>

            {limitations.length > 0 ? (
              <div>
                <h3 className="text-sm font-semibold text-asde-ink">
                  Method limitations
                </h3>
                <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm leading-5 text-asde-muted-strong">
                  {limitations.map((limitation, index) => (
                    <li key={`${limitation}-${index}`}>{limitation}</li>
                  ))}
                </ul>
              </div>
            ) : null}

            <details className="rounded-md border border-asde-border bg-asde-surface">
              <summary className="cursor-pointer rounded-md px-4 py-3 text-sm font-medium text-asde-charcoal outline-none focus-visible:ring-2 focus-visible:ring-asde-copper">
                Detection method and sampling details
              </summary>
              <div className="border-t border-asde-border px-4 py-4">
                {methodFields.length === 0 ? (
                  <p className="text-sm text-asde-muted-strong">
                    No method metadata was returned for this run.
                  </p>
                ) : (
                  <dl className="grid gap-x-6 gap-y-2.5 text-sm sm:grid-cols-2">
                    {methodFields.map((field) => (
                      <div
                        key={field.label}
                        className="flex items-start justify-between gap-3 border-b border-asde-border/70 pb-2 last:border-0"
                      >
                        <dt className="min-w-0 break-words text-xs text-asde-muted-strong">
                          {field.label}
                        </dt>
                        <dd className="min-w-0 max-w-[60%] break-words text-right font-medium text-asde-ink">
                          {field.value}
                        </dd>
                      </div>
                    ))}
                  </dl>
                )}
              </div>
            </details>
          </>
        )}
      </CardContent>
    </Card>
  )
}
