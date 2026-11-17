import { createFileRoute } from "@tanstack/react-router"
import { CourseOverviewPage } from "./courses.$courseId"

export const Route = createFileRoute("/_layout/user/courses/$courseId")({
  component: CourseOverviewPage,
  head: () => ({
    meta: [
      {
        title: "Đề cương & Nội dung Khóa học - AdaptiveLearn AI",
      },
    ],
  }),
})
