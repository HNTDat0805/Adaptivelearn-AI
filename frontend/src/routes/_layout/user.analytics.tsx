import { createFileRoute } from "@tanstack/react-router"
import LearningAnalyticsPage from "./analytics"

export const Route = createFileRoute("/_layout/user/analytics")({
  component: LearningAnalyticsPage,
  head: () => ({
    meta: [
      {
        title: "Phân tích Học tập & Mức độ Thành thạo - AdaptiveLearn AI",
      },
    ],
  }),
})
