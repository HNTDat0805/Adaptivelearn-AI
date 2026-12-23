import { createFileRoute, redirect, useParams } from "@tanstack/react-router"
import { AdminSuite } from "@/components/Admin/AdminSuite"
import { isLoggedIn } from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/admin/$section")({
  component: AdminSectionRoute,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Quản trị Hệ thống - eduFocus",
      },
    ],
  }),
})

function AdminSectionRoute() {
  const { section } = useParams({ from: "/_layout/admin/$section" })
  return <AdminSuite section={section} />
}
