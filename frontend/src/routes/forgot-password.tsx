import { createFileRoute, redirect } from "@tanstack/react-router"
import { isLoggedIn } from "@/hooks/useAuth"
import { RecoverPassword } from "./recover-password"

export const Route = createFileRoute("/forgot-password")({
  component: RecoverPassword,
  beforeLoad: async () => {
    if (isLoggedIn()) {
      throw redirect({ to: "/user/dashboard" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Quên mật khẩu - eduFocus",
      },
    ],
  }),
})
