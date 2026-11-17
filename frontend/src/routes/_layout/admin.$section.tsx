import { createFileRoute, redirect, useParams } from "@tanstack/react-router"
import { AdminSuite } from "@/components/Admin/AdminSuite"

export const Route = createFileRoute("/_layout/admin/$section")({
  component: AdminSectionRoute,
  beforeLoad: async () => {
    const token = localStorage.getItem("access_token")
    if (!token) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Quản trị Hệ thống - AdaptiveLearn AI",
      },
    ],
  }),
})

function AdminSectionRoute() {
  const { section } = useParams({ from: "/_layout/admin/$section" })
  return <AdminSuite section={section} />
}
