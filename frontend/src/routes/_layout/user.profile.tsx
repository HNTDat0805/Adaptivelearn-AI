import { createFileRoute } from "@tanstack/react-router"
import { UserSettings } from "./settings"

export const Route = createFileRoute("/_layout/user/profile")({
  component: UserSettings,
  head: () => ({
    meta: [
      {
        title: "Hồ sơ cá nhân & Phiên đăng nhập - AdaptiveLearn AI",
      },
    ],
  }),
})
