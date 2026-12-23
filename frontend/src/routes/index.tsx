import { createFileRoute } from "@tanstack/react-router"
import { LandingPage } from "@/components/Landing/LandingPage"

export const Route = createFileRoute("/")({
  component: LandingPage,
  head: () => ({
    meta: [
      {
        title:
          "AdaptiveLearn AI (eduFocus) — Nền tảng học tập trực tuyến thông minh",
      },
    ],
  }),
})
