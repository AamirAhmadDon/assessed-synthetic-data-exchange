import {
  Activity,
  ArrowRight,
  Layers,
  RefreshCw,
  ShieldCheck,
  UserRound,
} from 'lucide-react'
import { Link } from 'react-router'

import { ErrorState } from '@/components/common/ErrorState'
import { LoadingIndicator } from '@/components/common/LoadingIndicator'
import { MetricCard } from '@/components/common/MetricCard'
import { PageHeader } from '@/components/common/PageHeader'
import { StatusIndicator } from '@/components/common/StatusIndicator'
import { Button } from '@/components/ui/button'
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
import { platformModules } from '@/config/modules'
import { useAuth } from '@/features/auth/hooks/useAuth'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { ApiError } from '@/lib/api/errors'
import { formatDate, getDisplayName, getRoleLabel } from '@/lib/format'

import { useHealthQuery } from '../hooks/useHealthQuery'

export function OverviewPage() {
  useDocumentTitle('Overview')
  const { user } = useAuth()
  const {
    data: health,
    error: healthError,
    isPending: healthPending,
    isFetching,
    refetch,
  } = useHealthQuery()

  if (!user) return null

  const displayName = getDisplayName(user)
  const roleLabel = getRoleLabel(user)
  const availableCount = platformModules.filter(
    (module) => module.status === 'available',
  ).length
  const plannedCount = platformModules.length - availableCount
  const isOperational =
    health?.status === 'ok' && health?.database === 'ok'
  const healthErrorMessage =
    healthError instanceof ApiError
      ? healthError.message
      : 'The health check could not be completed.'

  return (
    <div className="space-y-6">
      <PageHeader
        title="Overview"
        description="Account summary, platform modules and live service status for your ASDE workspace."
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <MetricCard
          label="Account"
          icon={UserRound}
          value={
            <span className="block truncate" title={displayName}>
              {displayName}
            </span>
          }
          description={user.email}
        />
        <MetricCard
          label="Role"
          icon={ShieldCheck}
          value={<span className="block truncate">{roleLabel}</span>}
          description={user.organization || 'Organization not provided'}
        />
        <MetricCard
          label="Modules available"
          icon={Layers}
          value={`${availableCount} of ${platformModules.length}`}
          description={`${plannedCount} modules planned for upcoming sprints`}
          className="sm:col-span-2 xl:col-span-1"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="overflow-hidden lg:col-span-2">
          <CardHeader>
            <CardTitle>Platform modules</CardTitle>
            <CardDescription>
              Current frontend availability for each ASDE workspace module.
              Planned modules open honest placeholder pages in this sprint.
            </CardDescription>
          </CardHeader>
          <CardContent className="px-0 pb-1 sm:px-0 sm:pb-1">
            <div className="border-t border-asde-border">
              <Table>
                <TableCaption className="sr-only">
                  Platform modules and their current frontend availability
                </TableCaption>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead className="pl-5 sm:pl-6">Module</TableHead>
                    <TableHead className="hidden md:table-cell">
                      Purpose
                    </TableHead>
                    <TableHead className="pr-5 text-right sm:pr-6">
                      Status
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {platformModules.map((module) => {
                    const Icon = module.icon
                    const isAvailable = module.status === 'available'
                    return (
                      <TableRow key={module.id}>
                        <TableCell className="pl-5 sm:pl-6">
                          <Link
                            to={module.path}
                            className="group inline-flex items-center gap-2.5 rounded-sm font-medium text-asde-ink underline-offset-4 hover:text-asde-copper-strong hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-asde-copper"
                          >
                            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-asde-border bg-asde-workspace/60 text-asde-copper-strong">
                              <Icon
                                aria-hidden="true"
                                className="h-4 w-4"
                              />
                            </span>
                            <span className="whitespace-nowrap">
                              {module.label}
                            </span>
                          </Link>
                        </TableCell>
                        <TableCell className="hidden max-w-sm md:table-cell">
                          <span className="text-xs leading-5 text-asde-muted-strong">
                            {module.description}
                          </span>
                        </TableCell>
                        <TableCell className="pr-5 text-right sm:pr-6">
                          <StatusIndicator
                            tone={isAvailable ? 'success' : 'neutral'}
                            label={isAvailable ? 'Available' : 'Planned'}
                          />
                        </TableCell>
                      </TableRow>
                    )
                  })}
                </TableBody>
              </Table>
            </div>
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader className="flex-row items-start justify-between gap-3">
              <div className="space-y-1.5">
                <CardTitle>Service status</CardTitle>
                <CardDescription>
                  Live result from the ASDE health endpoint.
                </CardDescription>
              </div>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => {
                  void refetch()
                }}
                isLoading={isFetching}
                loadingText="Refreshing..."
              >
                <RefreshCw aria-hidden="true" className="h-3.5 w-3.5" />
                Refresh
              </Button>
            </CardHeader>
            <CardContent>
              {healthPending ? (
                <div className="rounded-md border border-asde-border bg-asde-surface px-3.5 py-4">
                  <LoadingIndicator
                    label="Checking service status..."
                    showLabel
                  />
                </div>
              ) : healthError ? (
                <ErrorState
                  title="Service status unavailable"
                  description={healthErrorMessage}
                />
              ) : health ? (
                <div className="space-y-4">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <p className="text-xs font-medium uppercase tracking-[0.08em] text-asde-muted-strong">
                        Connection
                      </p>
                      <div className="mt-1.5">
                        <StatusIndicator
                          tone={isOperational ? 'success' : 'warning'}
                          label={isOperational ? 'Operational' : 'Degraded'}
                        />
                      </div>
                    </div>
                    <Activity
                      aria-hidden="true"
                      className="h-5 w-5 text-asde-muted"
                    />
                  </div>

                  <dl className="divide-y divide-asde-border rounded-md border border-asde-border bg-asde-surface text-sm">
                    <div className="flex items-center justify-between gap-3 px-3.5 py-2.5">
                      <dt className="text-asde-muted-strong">API status</dt>
                      <dd className="font-medium text-asde-ink">
                        {health.status}
                      </dd>
                    </div>
                    <div className="flex items-center justify-between gap-3 px-3.5 py-2.5">
                      <dt className="text-asde-muted-strong">Database</dt>
                      <dd className="font-medium text-asde-ink">
                        {health.database}
                      </dd>
                    </div>
                  </dl>

                  <p className="text-xs leading-5 text-asde-muted-strong">
                    The public health check verifies the API and its database
                    connection.
                  </p>
                </div>
              ) : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Account</CardTitle>
              <CardDescription>
                Signed-in profile from the ASDE API.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <p className="text-sm leading-6 text-asde-ink">
                Welcome back,{' '}
                <span className="font-semibold">{displayName}</span>.
              </p>

              <dl className="mt-4 space-y-3 text-sm">
                <div className="flex items-start justify-between gap-4">
                  <dt className="text-asde-muted-strong">Username</dt>
                  <dd className="min-w-0 break-all text-right font-medium text-asde-ink">
                    @{user.username}
                  </dd>
                </div>
                <div className="flex items-start justify-between gap-4">
                  <dt className="shrink-0 text-asde-muted-strong">
                    Organization
                  </dt>
                  <dd className="min-w-0 break-words text-right font-medium text-asde-ink">
                    {user.organization || 'Not provided'}
                  </dd>
                </div>
                <div className="flex items-start justify-between gap-4">
                  <dt className="text-asde-muted-strong">Member since</dt>
                  <dd className="text-right font-medium text-asde-ink">
                    {formatDate(user.date_joined)}
                  </dd>
                </div>
              </dl>

              <Button
                asChild
                variant="secondary"
                size="sm"
                className="mt-5 w-full"
              >
                <Link to="/settings">
                  Account settings
                  <ArrowRight aria-hidden="true" className="h-3.5 w-3.5" />
                </Link>
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}
