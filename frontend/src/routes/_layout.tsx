import {
  createFileRoute,
  Outlet,
  redirect,
  useRouterState,
} from "@tanstack/react-router"

import { AdminLayout } from "@/components/Admin/AdminLayout"
import { Footer } from "@/components/Common/Footer"
import { TopNavbar } from "@/components/Navigation/TopNavbar"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({
        to: "/login",
      })
    }
  },
})

function Layout() {
  const pathname = useRouterState({ select: (s) => s.location.pathname })
  const { isAdmin, isUserLoading } = useAuth()
  const isAdminPath = pathname === "/admin" || pathname.startsWith("/admin/")

  if (isAdminPath && (isAdmin || isUserLoading)) {
    return (
      <AdminLayout chromeReady={isAdmin}>
        <Outlet />
      </AdminLayout>
    )
  }

  return (
    <div className="min-h-screen flex flex-col bg-background text-foreground">
      <TopNavbar />
      <main className="flex-1 min-w-0 px-4 py-5 md:px-6 md:py-7 lg:py-8">
        <div className="mx-auto w-full max-w-7xl min-w-0">
          <Outlet />
        </div>
      </main>
      <Footer />
    </div>
  )
}
export default Layout
