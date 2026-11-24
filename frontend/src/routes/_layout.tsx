import { createFileRoute, Outlet, redirect } from "@tanstack/react-router"

import { Footer } from "@/components/Common/Footer"
import { TopNavbar } from "@/components/Navigation/TopNavbar"
import { isLoggedIn } from "@/hooks/useAuth"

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
