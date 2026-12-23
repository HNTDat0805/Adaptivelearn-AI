import {
  createFileRoute,
  Link,
  Outlet,
  redirect,
  useRouterState,
} from "@tanstack/react-router"
import { ArrowRight, PhoneOff, Video } from "lucide-react"
import { useEffect, useState } from "react"

import { AdminLayout } from "@/components/Admin/AdminLayout"
import { Footer } from "@/components/Common/Footer"
import { TopNavbar } from "@/components/Navigation/TopNavbar"
import { Button } from "@/components/ui/button"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { ClassroomService } from "@/services/classroomService"
import {
  type ActiveClassroomState,
  getActiveClassroom,
  setActiveClassroom,
  subscribeActiveClassroom,
} from "@/utils/activeClassroom"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({
        to: "/login",
      })
    }
  },
})

function Layout() {
  const pathname = useRouterState({ select: (s) => s.location.pathname })
  const { isAdmin, isUserLoading } = useAuth()
  const isAdminPath = pathname === "/admin" || pathname.startsWith("/admin/")
  const [activeRoom, setActiveRoom] = useState<ActiveClassroomState | null>(
    () => getActiveClassroom(),
  )

  useEffect(() => {
    return subscribeActiveClassroom(setActiveRoom)
  }, [])

  const showActiveRoomBanner = Boolean(
    activeRoom && pathname !== `/classroom/${activeRoom.sessionId}`,
  )

  const handleLeaveActiveRoom = () => {
    if (!activeRoom) return
    const targetId = activeRoom.sessionId
    setActiveClassroom(null)
    void ClassroomService.leaveSession(targetId).catch(() => undefined)
  }

  if (isAdminPath && (isAdmin || isUserLoading)) {
    return (
      <AdminLayout chromeReady={isAdmin}>
        <Outlet />
      </AdminLayout>
    )
  }

  return (
    <div className="min-h-screen flex flex-col bg-background text-foreground">
      <TopNavbar />
      {showActiveRoomBanner && activeRoom && (
        <div
          data-testid="active-classroom-banner"
          className="border-b border-primary/25 bg-primary-soft/50 px-4 py-2"
        >
          <div className="mx-auto flex w-full max-w-[1400px] flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2 font-medium text-foreground">
              <Video
                className="size-4 text-primary shrink-0"
                aria-hidden="true"
              />
              <span>
                Bạn đang ở trong phòng học:{" "}
                <strong>{activeRoom.className}</strong>
              </span>
            </div>
            <div className="flex items-center gap-2">
              <Link
                to="/classroom/$sessionId"
                params={{ sessionId: activeRoom.sessionId }}
              >
                <Button size="sm" className="h-7 px-3 text-xs gap-1">
                  Quay lại phòng
                  <ArrowRight className="size-3.5" aria-hidden="true" />
                </Button>
              </Link>
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="h-7 px-2.5 text-xs gap-1 text-destructive border-destructive/30"
                onClick={handleLeaveActiveRoom}
              >
                <PhoneOff className="size-3" aria-hidden="true" />
                Rời phòng
              </Button>
            </div>
          </div>
        </div>
      )}
      <main className="flex-1 min-w-0 px-4 py-5 md:px-6 md:py-7 lg:px-8 lg:py-8">
        <div className="mx-auto w-full max-w-[1400px] min-w-0">
          <Outlet />
        </div>
      </main>
      <Footer />
    </div>
  )
}
export default Layout
