import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router'

import { EmptyState } from '@/components/common/EmptyState'
import { PageHeader } from '@/components/common/PageHeader'
import { StatusIndicator } from '@/components/common/StatusIndicator'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import {
  getPlaceholderModule,
  type PlaceholderModuleId,
} from '@/config/modules'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'

interface PlaceholderModulePageProps {
  moduleId: PlaceholderModuleId
}

/**
 * Honest placeholder for modules whose backend APIs exist but whose frontend
 * screens are scheduled for a later sprint. No fake data or inactive controls
 * are shown.
 */
export function PlaceholderModulePage({
  moduleId,
}: PlaceholderModulePageProps) {
  const module = getPlaceholderModule(moduleId)
  useDocumentTitle(module.label)
  const Icon = module.icon

  return (
    <div>
      <PageHeader
        title={module.label}
        description={module.description}
        breadcrumbs={[
          { label: 'Overview', to: '/overview' },
          { label: module.label },
        ]}
        actions={<StatusIndicator tone="neutral" label="Planned" />}
      />

      <Card>
        <EmptyState
          icon={Icon}
          title={`${module.label} is planned for a later sprint`}
          description={module.detail}
          action={
            <Button variant="secondary" asChild>
              <Link to="/overview">
                <ArrowLeft aria-hidden="true" className="h-4 w-4" />
                Back to Overview
              </Link>
            </Button>
          }
        />
      </Card>
    </div>
  )
}
