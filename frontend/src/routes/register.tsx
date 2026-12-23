import { createFileRoute, redirect } from "@tanstack/react-router"
import { isLoggedIn } from "@/hooks/useAuth"
import { SignUp } from "./signup"

export const Route = createFileRoute("/register")({
  component: SignUp,
  beforeLoad: async () => {
    if (isLoggedIn()) {
      throw redirect({
        to: "/user/dashboard",
      })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Đăng ký - eduFocus",
      },
    ],
  }),
})
