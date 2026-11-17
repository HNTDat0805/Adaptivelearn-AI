import { createFileRoute, redirect } from "@tanstack/react-router"
import { AdminSuite } from "@/components/Admin/AdminSuite"

export const Route = createFileRoute("/_layout/admin/")({
  component: () => <AdminSuite section="dashboard" />,
  beforeLoad: async () => {
    const token = localStorage.getItem("access_token")
    if (!token) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Tổng quan Quản trị - AdaptiveLearn AI",
      },
    ],
  }),
})
