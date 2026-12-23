import { Link, useNavigate } from "@tanstack/react-router"
import { GraduationCap, Loader2 } from "lucide-react"
import { type ReactNode, useEffect } from "react"

import { ErrorStateCard } from "@/components/DesignSystem/AdaptivePrimitives"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import useAuth from "@/hooks/useAuth"

/**
 * Route guard protecting Student learning pages from pure TEACHER accounts.
 * Pure TEACHER users (without STUDENT or ADMIN role) are redirected to /teacher.
 */
export function StudentRouteGuard({ children }: { children: ReactNode }) {
  const {
    user,
    isUserLoading,
    isUserError,
    refetchUser,
    isTeacher,
    isStudent,
    isAdmin,
  } = useAuth()
  const navigate = useNavigate()

  const isPureTeacher = Boolean(
    !isUserLoading && user && isTeacher && !isStudent && !isAdmin,
  )

  useEffect(() => {
    if (isPureTeacher) {
      void navigate({ to: "/teacher", replace: true })
    }
  }, [isPureTeacher, navigate])

  if (isUserLoading) {
    return (
      <div
        role="status"
        data-testid="student-route-loading"
        className="flex flex-col items-center justify-center min-h-[320px] gap-3 text-muted-foreground"
      >
        <Loader2
          className="h-7 w-7 animate-spin text-primary"
          aria-hidden="true"
        />
        <p className="text-sm">Đang tải không gian học tập...</p>
      </div>
    )
  }

  if (isUserError && !user) {
    return (
      <Card className="mx-auto my-8 max-w-lg">
        <ErrorStateCard
          title="Không thể xác minh phiên đăng nhập"
          message="Kết nối tạm thời gặp sự cố. Phiên của bạn vẫn được giữ nguyên, vui lòng thử lại."
          onRetry={() => void refetchUser()}
          testId="auth-verify-error"
        />
      </Card>
    )
  }

  if (isPureTeacher) {
    return null
  }

  return <>{children}</>
}

/**
 * Route guard protecting Teacher workspace routes.
 * Only TEACHER or ADMIN users can access; STUDENT accounts receive Access Denied.
 */
export function TeacherRouteGuard({ children }: { children: ReactNode }) {
  const { user, isUserLoading, isUserError, refetchUser, isTeacher, isAdmin } =
    useAuth()

  if (isUserLoading) {
    return (
      <div
        role="status"
        data-testid="teacher-loading"
        className="flex flex-col items-center justify-center min-h-[400px] gap-3 text-muted-foreground"
      >
        <Loader2
          className="h-8 w-8 animate-spin text-primary"
          aria-hidden="true"
        />
        <p className="text-sm">Đang tải Trung tâm Quản lý Lớp học...</p>
      </div>
    )
  }

  if (isUserError && !user) {
    return (
      <Card className="mx-auto my-8 max-w-lg">
        <ErrorStateCard
          title="Không thể xác minh phiên đăng nhập"
          message="Kết nối tạm thời gặp sự cố. Phiên của bạn vẫn được giữ nguyên, vui lòng thử lại."
          onRetry={() => void refetchUser()}
          testId="auth-verify-error"
        />
      </Card>
    )
  }

  if (!user || (!isTeacher && !isAdmin)) {
    return (
      <div
        data-testid="teacher-access-denied"
        className="flex flex-col items-center justify-center min-h-[400px] gap-4 text-center px-4"
      >
        <GraduationCap
          className="h-12 w-12 text-muted-foreground"
          aria-hidden="true"
        />
        <h1 className="text-2xl font-semibold">Truy cập bị từ chối</h1>
        <p className="text-muted-foreground max-w-md text-sm">
          Không gian Giảng dạy chỉ dành cho tài khoản Giảng viên hoặc Quản trị
          viên hệ thống.
        </p>
        <Button asChild size="sm">
          <Link to="/user/dashboard">Về không gian Học tập</Link>
        </Button>
      </div>
    )
  }

  return <>{children}</>
}
