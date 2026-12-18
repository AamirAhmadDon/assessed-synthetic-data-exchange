import { ScanSearch } from 'lucide-react'
import { Link } from 'react-router'
import { PageHeader } from '@/components/common/PageHeader'
import { EmptyState } from '@/components/common/EmptyState'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'

export function NotFoundPage() {
  useDocumentTitle('Page not found')

  return (
    <div>
      <PageHeader
        title="Page not found"
        description="The page you requested does not exist in the ASDE workspace."
      />

      <Card>
        <EmptyState
          icon={ScanSearch}
          title="We couldn't find that page"
          description="Check the address or return to your workspace overview to continue."
          action={
            <Button asChild>
              <Link to="/overview">Go to Overview</Link>
            </Button>
          }
        />
      </Card>
    </div>
  )
}
