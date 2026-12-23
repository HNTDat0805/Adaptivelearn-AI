import { createFileRoute, redirect } from "@tanstack/react-router"
import { AdminSuite } from "@/components/Admin/AdminSuite"
import { isLoggedIn } from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/admin/")({
  component: () => <AdminSuite section="dashboard" />,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Tổng quan Quản trị - eduFocus",
      },
    ],
  }),
})
