import { LogOut } from 'lucide-react'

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
import { useAuth } from '@/features/auth/hooks/useAuth'
import { useSignOut } from '@/features/auth/hooks/useSignOut'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import {
  formatDateTime,
  getDisplayName,
  getRoleLabel,
} from '@/lib/format'

function ProfileRow({
  label,
  value,
}: {
  label: string
  value: string
}) {
  return (
    <div className="flex flex-col gap-1 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
      <dt className="text-xs font-medium uppercase tracking-[0.06em] text-asde-muted-strong">
        {label}
      </dt>
      <dd className="break-words text-sm font-medium text-asde-ink sm:text-right">
        {value}
      </dd>
    </div>
  )
}

export function SettingsPage() {
  useDocumentTitle('Settings')
  const { user } = useAuth()
  const { signOut, isSigningOut } = useSignOut()

  if (!user) return null

  const hasName = Boolean(user.first_name.trim() || user.last_name.trim())

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="Review your ASDE account details and manage the current session."
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Account profile</CardTitle>
            <CardDescription>
              Profile data returned by the ASDE accounts API.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <dl className="divide-y divide-asde-border">
              <ProfileRow
                label="Full name"
                value={hasName ? getDisplayName(user) : 'Not provided'}
              />
              <ProfileRow label="Username" value={user.username} />
              <ProfileRow label="Email" value={user.email} />
              <ProfileRow label="Role" value={getRoleLabel(user)} />
              <ProfileRow
                label="Organization"
                value={user.organization || 'Not provided'}
              />
              <ProfileRow
                label="Member since"
                value={formatDateTime(user.date_joined)}
              />
            </dl>

            <p className="mt-5 rounded-md border border-asde-border bg-asde-workspace/50 px-3.5 py-3 text-xs leading-5 text-asde-muted-strong">
              Profile editing and password changes are not available in the
              current ASDE backend API, so these details are read-only.
            </p>
          </CardContent>
        </Card>

        <div>
          <Card>
            <CardHeader>
              <CardTitle>Session</CardTitle>
              <CardDescription>API token authentication.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-center justify-between gap-3">
                <span className="text-sm text-asde-muted-strong">Status</span>
                <StatusIndicator tone="success" label="Signed in" />
              </div>
              <p className="text-xs leading-5 text-asde-muted-strong">
                Your session is authenticated with a DRF token stored in this
                browser. Signing out invalidates the token on the server and
                clears it from this browser.
              </p>
              <Button
                type="button"
                variant="secondary"
                className="w-full"
                onClick={() => {
                  void signOut()
                }}
                isLoading={isSigningOut}
                loadingText="Signing out..."
              >
                <LogOut aria-hidden="true" className="h-4 w-4" />
                Sign out
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}
