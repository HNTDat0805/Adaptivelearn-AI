import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { useEffect } from "react"
import { LandingPage } from "@/components/Landing/LandingPage"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { getDefaultHomeRoute } from "@/utils"

export const Route = createFileRoute("/")({
  component: IndexRoute,
  head: () => ({
    meta: [
      {
        title:
          "AdaptiveLearn AI (eduFocus) — Nền tảng học tập trực tuyến thông minh",
      },
    ],
  }),
})

function IndexRoute() {
  const navigate = useNavigate()
  const loggedIn = isLoggedIn()
  const { user, isUserLoading } = useAuth()

  useEffect(() => {
    if (!loggedIn || isUserLoading || !user) return
    void navigate({
      to: getDefaultHomeRoute(user) as never,
      replace: true,
    })
  }, [loggedIn, isUserLoading, user, navigate])

  // Avoid flashing the landing page while resolving an active session
  if (loggedIn && (isUserLoading || user)) {
    return null
  }

  return <LandingPage />
}
