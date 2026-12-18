import { Suspense, useState } from 'react'
import { Outlet, useLocation } from 'react-router'

import { LoadingIndicator } from '@/components/common/LoadingIndicator'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetTitle,
} from '@/components/ui/sheet'
import { getModuleByPath } from '@/config/modules'

import { AppSidebar, SidebarContent } from './AppSidebar'
import { Topbar } from './Topbar'

export function AppLayout() {
  const location = useLocation()
  // Track which location the sheet was opened on. A navigation changes the
  // location key, so the sheet closes without a setState-in-effect pass.
  const [mobileNav, setMobileNav] = useState({
    open: false,
    locationKey: location.key,
  })
  const isMobileNavOpen =
    mobileNav.open && mobileNav.locationKey === location.key

  const setMobileNavOpen = (open: boolean) => {
    setMobileNav({ open, locationKey: location.key })
  }

  const currentModule = getModuleByPath(location.pathname)
  const pageLabel = currentModule?.label ?? 'Page not found'

  return (
    <div className="min-h-dvh bg-asde-workspace">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-asde-primary focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-asde-card focus:outline-none focus:ring-2 focus:ring-asde-copper"
      >
        Skip to main content
      </a>

      <AppSidebar />

      <Sheet open={isMobileNavOpen} onOpenChange={setMobileNavOpen}>
        <SheetContent
          side="left"
          showCloseButton={false}
          className="border-r-white/10 bg-asde-sidebar p-0 text-asde-card"
        >
          <SheetTitle className="sr-only">Navigation menu</SheetTitle>
          <SheetDescription className="sr-only">
            Navigate between ASDE workspace modules and account settings.
          </SheetDescription>
          <SidebarContent
            onNavigate={() => setMobileNavOpen(false)}
            onClose={() => setMobileNavOpen(false)}
          />
        </SheetContent>
      </Sheet>

      <div className="flex min-h-dvh flex-col lg:pl-64">
        <Topbar
          pageLabel={pageLabel}
          onOpenNavigation={() => setMobileNavOpen(true)}
        />

        <main
          id="main-content"
          tabIndex={-1}
          className="flex-1 px-4 py-6 outline-none sm:px-6 lg:px-8 lg:py-8"
        >
          <div className="mx-auto w-full max-w-6xl">
            <Suspense
              fallback={
                <div className="flex min-h-[40vh] items-center justify-center">
                  <LoadingIndicator label="Loading page..." showLabel />
                </div>
              }
            >
              <Outlet />
            </Suspense>
          </div>
        </main>
      </div>
    </div>
  )
}
