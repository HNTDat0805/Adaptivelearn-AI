import { createFileRoute } from "@tanstack/react-router"
import StudentAnalyticsPage from "./analytics"

export const Route = createFileRoute("/_layout/user/analytics")({
  component: StudentAnalyticsPage,
  head: () => ({
    meta: [
      {
        title: "Phân tích Học tập & Mức độ Thành thạo - AdaptiveLearn AI",
      },
    ],
  }),
})
