import { createFileRoute } from "@tanstack/react-router"
import StudentDashboard from "./index"

export const Route = createFileRoute("/_layout/user/dashboard")({
  component: StudentDashboard,
  head: () => ({
    meta: [
      {
        title: "Bảng điều khiển học tập - AdaptiveLearn AI",
      },
    ],
  }),
})
