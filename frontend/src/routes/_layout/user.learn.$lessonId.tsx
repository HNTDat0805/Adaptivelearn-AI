import { createFileRoute } from "@tanstack/react-router"
import { LessonLearningPage } from "./courses.$courseId.lessons.$lessonId"

export const Route = createFileRoute("/_layout/user/learn/$lessonId")({
  component: LessonLearningPage,
  head: () => ({
    meta: [
      {
        title: "Học bài giảng - AdaptiveLearn AI",
      },
    ],
  }),
})
