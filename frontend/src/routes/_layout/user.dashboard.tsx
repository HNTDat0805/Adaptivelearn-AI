import { createFileRoute } from "@tanstack/react-router"
import LearningDashboardPage from "./index"

export const Route = createFileRoute("/_layout/user/dashboard")({
  component: LearningDashboardPage,
  head: () => ({
    meta: [
      {
        title: "Bảng điều khiển học tập - AdaptiveLearn AI",
      },
    ],
  }),
})
