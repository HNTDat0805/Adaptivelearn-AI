import { createRootRoute, HeadContent, Outlet } from "@tanstack/react-router"
import { lazy, Suspense } from "react"
import ErrorComponent from "@/components/Common/ErrorComponent"
import NotFound from "@/components/Common/NotFound"

const ENABLE_DEVTOOLS =
  import.meta.env.DEV && import.meta.env.VITE_ENABLE_DEVTOOLS === "true"

const TanStackRouterDevtools = ENABLE_DEVTOOLS
  ? lazy(() =>
      import("@tanstack/react-router-devtools").then((res) => ({
        default: res.TanStackRouterDevtools,
      })),
    )
  : null

const ReactQueryDevtools = ENABLE_DEVTOOLS
  ? lazy(() =>
      import("@tanstack/react-query-devtools").then((res) => ({
        default: res.ReactQueryDevtools,
      })),
    )
  : null

export const Route = createRootRoute({
  component: RootLayout,
  notFoundComponent: () => <NotFound />,
  errorComponent: () => <ErrorComponent />,
})

function RootLayout() {
  return (
    <>
      <HeadContent />
      <Outlet />
      {ENABLE_DEVTOOLS && TanStackRouterDevtools && ReactQueryDevtools && (
        <Suspense fallback={null}>
          <TanStackRouterDevtools position="bottom-right" />
          <ReactQueryDevtools initialIsOpen={false} />
        </Suspense>
      )}
    </>
  )
}
