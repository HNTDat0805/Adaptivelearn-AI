import { createFileRoute } from "@tanstack/react-router"
import CoursesPage from "./courses"

export const Route = createFileRoute("/_layout/user/courses/")({
  component: CoursesPage,
  head: () => ({
    meta: [
      {
        title: "Khám phá & Đăng ký Khóa học - AdaptiveLearn AI",
      },
    ],
  }),
})
