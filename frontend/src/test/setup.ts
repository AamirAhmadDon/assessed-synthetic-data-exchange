import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterEach } from 'vitest'

import { restoreMockApi } from './mockApi'

// Lazy route modules (including Recharts on the profiling report) can take
// several seconds to transform when a cold test worker loads them under
// parallel load, so allow generous wait time for route content to appear.
configure({ asyncUtilTimeout: 15000 })

afterEach(() => {
  cleanup()
  restoreMockApi()
  window.localStorage.clear()
  document.title = ''
})

if (typeof Element !== 'undefined') {
  if (!Element.prototype.hasPointerCapture) {
    Element.prototype.hasPointerCapture = () => false
  }
  if (!Element.prototype.setPointerCapture) {
    Element.prototype.setPointerCapture = () => undefined
  }
  if (!Element.prototype.releasePointerCapture) {
    Element.prototype.releasePointerCapture = () => undefined
  }
  if (!Element.prototype.scrollIntoView) {
    Element.prototype.scrollIntoView = () => undefined
  }
}

// Recharts intentionally falls back to its `initialDimension` prop when
// ResizeObserver is unavailable (as in jsdom). Do not polyfill ResizeObserver
// here: a no-op stub makes Recharts measure the unlaid-out container as 0×0.

if (
  typeof window !== 'undefined' &&
  typeof window.matchMedia !== 'function'
) {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    configurable: true,
    value: (query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => undefined,
      removeListener: () => undefined,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      dispatchEvent: () => false,
    }),
  })
}
