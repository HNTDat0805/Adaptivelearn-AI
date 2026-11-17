import { createFileRoute } from "@tanstack/react-router"
import { AssessmentLaunchPage } from "./assessments.$assessmentId"

export const Route = createFileRoute("/_layout/user/assessments/$assessmentId")(
  {
    component: AssessmentLaunchPage,
    head: () => ({
      meta: [
        {
          title: "Bài kiểm tra - AdaptiveLearn AI",
        },
      ],
    }),
  },
)
