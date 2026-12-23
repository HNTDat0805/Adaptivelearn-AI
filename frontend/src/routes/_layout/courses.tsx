import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Outlet,
  useChildMatches,
  useRouterState,
} from "@tanstack/react-router"
import { KeyRound, Search, X } from "lucide-react"
import type { FormEvent } from "react"
import { useEffect, useState } from "react"

import {
  ClassesService,
  type StudentEnrolledCourseItem,
  StudentService,
} from "@/client"
import { StudentRouteGuard } from "@/components/Common/RoleGuard"
import {
  EmptyStateCard,
  ErrorStateCard,
  PageHeader,
} from "@/components/DesignSystem/AdaptivePrimitives"
import {
  CardGridSkeleton,
  EnrolledCourseCard,
} from "@/components/Student/StudentClassCards"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import useCustomToast from "@/hooks/useCustomToast"

function CoursesRouteShell() {
  const childMatches = useChildMatches()
  if (childMatches.length > 0) {
    return <Outlet />
  }
  return <CoursesPage />
}

export const Route = createFileRoute("/_layout/courses")({
  component: CoursesRouteShell,
  head: () => ({
    meta: [
      {
        title: "Lớp học của tôi - eduFocus",
      },
    ],
  }),
})

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

function CompactNoEnrollmentBanner({
  onOpenJoinDialog,
}: {
  onOpenJoinDialog: () => void
}) {
  return (
    <Card
      data-testid="enrolled-empty-banner"
      className="rounded-xl border border-border border-l-[3px] border-l-primary bg-surface p-5 shadow-none sm:p-6"
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <h2 className="text-base font-semibold tracking-tight text-foreground">
            Bạn chưa tham gia lớp học nào
          </h2>
          <p className="max-w-xl text-xs sm:text-sm text-muted-foreground leading-relaxed">
            Nhập mã lớp do giảng viên chia sẻ để truy cập đề cương, tài liệu và
            bài kiểm tra của lớp.
          </p>
        </div>

        <Button
          size="sm"
          variant="default"
          className="h-9 shrink-0 gap-1.5 font-medium cursor-pointer"
          onClick={onOpenJoinDialog}
        >
          <KeyRound className="size-4" aria-hidden="true" />
          Nhập mã lớp học
        </Button>
      </div>
    </Card>
  )
}

function CoursesPageContent() {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const routerState = useRouterState()
  const routerSearch = routerState.location.search as
    | { tab?: string; join?: string | number }
    | undefined
  const shouldOpenJoinFromQuery =
    routerSearch?.join === "1" ||
    routerSearch?.join === 1 ||
    routerSearch?.tab === "classes"

  const [searchTerm, setSearchTerm] = useState("")
  const [joinDialogOpen, setJoinDialogOpen] = useState(shouldOpenJoinFromQuery)
  const [joinClassCode, setJoinClassCode] = useState("")
  const [joinCodeError, setJoinCodeError] = useState<string | null>(null)

  useEffect(() => {
    if (shouldOpenJoinFromQuery) {
      setJoinDialogOpen(true)
    }
  }, [shouldOpenJoinFromQuery])

  const {
    data: enrolledData,
    isLoading: isLoadingEnrolled,
    isError: isErrorEnrolled,
    refetch: refetchEnrolled,
  } = useQuery({
    queryKey: ["studentCourses"],
    queryFn: async () => {
      const res =
        await StudentService.listStudentCoursesApiV1StudentCoursesGet()
      return res.data
    },
  })

  const joinClassMutation = useMutation({
    mutationFn: async (classId: string) => {
      return await ClassesService.enrollStudentApiV1ClassesClassIdEnrollmentsPost(
        {
          path: { class_id: classId },
          body: {},
        },
      )
    },
    onSuccess: () => {
      showSuccessToast("Tham gia lớp học thành công!")
      setJoinDialogOpen(false)
      setJoinClassCode("")
      setJoinCodeError(null)
      queryClient.invalidateQueries({ queryKey: ["myEnrollments"] })
      queryClient.invalidateQueries({ queryKey: ["studentCourses"] })
      queryClient.invalidateQueries({ queryKey: ["studentDashboard"] })
    },
    onError: (err: unknown) => {
      const errorObj = err as {
        response?: {
          status?: number
          data?: { error?: { message?: string }; detail?: string }
        }
      }
      const status = errorObj?.response?.status
      if (status === 409) {
        showErrorToast("Bạn đã tham gia lớp học này rồi.")
      } else if (status === 404) {
        showErrorToast("Không tìm thấy lớp học với mã này.")
      } else if (status === 403) {
        showErrorToast("Lớp học này hiện chưa mở cho phép tự tham gia.")
      } else {
        showErrorToast(
          errorObj?.response?.data?.error?.message ||
            errorObj?.response?.data?.detail ||
            "Không thể tham gia lớp học. Vui lòng thử lại.",
        )
      }
    },
  })

  const enrolledCourses: StudentEnrolledCourseItem[] = Array.isArray(
    enrolledData,
  )
    ? enrolledData
    : []

  const normalizedSearch = searchTerm.trim().toLowerCase()
  const filteredEnrolled = enrolledCourses.filter(
    (c: StudentEnrolledCourseItem) =>
      !normalizedSearch ||
      c.class_name.toLowerCase().includes(normalizedSearch) ||
      c.course_title.toLowerCase().includes(normalizedSearch) ||
      c.course_description?.toLowerCase().includes(normalizedSearch) ||
      c.teacher_name?.toLowerCase().includes(normalizedSearch),
  )

  const openJoinDialog = () => {
    setJoinCodeError(null)
    setJoinDialogOpen(true)
  }

  const handleJoinByCodeSubmit = (e: FormEvent) => {
    e.preventDefault()
    const trimmed = joinClassCode.trim()
    if (!trimmed) {
      setJoinCodeError("Vui lòng nhập mã lớp học.")
      return
    }
    if (!UUID_PATTERN.test(trimmed)) {
      const msg = "Mã lớp học chưa đúng định dạng."
      setJoinCodeError(msg)
      showErrorToast(msg)
      return
    }
    setJoinCodeError(null)
    joinClassMutation.mutate(trimmed)
  }

  const clearSearchAction = normalizedSearch ? (
    <Button
      size="sm"
      variant="outline"
      className="h-9 gap-1.5"
      onClick={() => setSearchTerm("")}
    >
      <X className="size-3.5" aria-hidden="true" />
      Xóa từ khóa tìm kiếm
    </Button>
  ) : undefined

  return (
    <div className="space-y-6">
      <PageHeader
        title="Lớp học của tôi"
        description="Các lớp học bạn đã tham gia. Nhập mã lớp từ giảng viên để tham gia lớp mới"
        actions={
          <Button
            size="sm"
            className="h-9 shrink-0 gap-1.5 font-medium cursor-pointer"
            onClick={openJoinDialog}
          >
            <KeyRound className="size-4" aria-hidden="true" />
            Tham gia bằng mã lớp
          </Button>
        }
      />

      {isLoadingEnrolled ? (
        <CardGridSkeleton />
      ) : isErrorEnrolled ? (
        <Card className="rounded-xl border-border">
          <ErrorStateCard
            title="Không thể tải danh sách lớp học đã tham gia"
            message="Đã xảy ra lỗi khi kết nối máy chủ. Vui lòng thử lại."
            onRetry={() => refetchEnrolled()}
            testId="enrolled-error-state"
          />
        </Card>
      ) : enrolledCourses.length === 0 && !normalizedSearch ? (
        <CompactNoEnrollmentBanner onOpenJoinDialog={openJoinDialog} />
      ) : (
        <div className="space-y-5">
          <div className="flex flex-col gap-3 border-b border-border pb-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm font-medium text-foreground">
              <span className="font-mono tabular-nums">
                {enrolledCourses.length}
              </span>{" "}
              lớp đã tham gia
            </p>

            <div className="relative w-full sm:w-72">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 size-4 text-muted-foreground"
                aria-hidden="true"
              />
              <Input
                placeholder="Tìm lớp học, giảng viên..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="h-9 bg-surface pl-9 pr-8 text-xs sm:text-sm"
                aria-label="Tìm kiếm lớp học"
              />
              {searchTerm && (
                <button
                  type="button"
                  onClick={() => setSearchTerm("")}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-sm p-0.5 text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer"
                  aria-label="Xóa tìm kiếm"
                >
                  <X className="size-3.5" aria-hidden="true" />
                </button>
              )}
            </div>
          </div>

          {filteredEnrolled.length === 0 ? (
            <Card className="rounded-xl border-dashed border-border">
              <EmptyStateCard
                icon={Search}
                title="Không tìm thấy lớp học phù hợp"
                description="Không có lớp đã tham gia nào khớp với từ khóa tìm kiếm của bạn."
                action={clearSearchAction}
                testId="enrolled-search-empty"
              />
            </Card>
          ) : (
            <div
              className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3"
              data-testid="enrolled-courses-grid"
            >
              {filteredEnrolled.map((course: StudentEnrolledCourseItem) => (
                <EnrolledCourseCard
                  key={`${course.course_id}-${course.class_id}`}
                  course={course}
                />
              ))}
            </div>
          )}
        </div>
      )}

      <Dialog
        open={joinDialogOpen}
        onOpenChange={(open) => {
          setJoinDialogOpen(open)
          if (!open) setJoinCodeError(null)
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Tham gia lớp học</DialogTitle>
            <DialogDescription className="text-xs leading-relaxed">
              Nhập mã lớp học được giảng viên chia sẻ để đăng ký tham gia.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleJoinByCodeSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="join-class-code" className="text-xs font-medium">
                Mã lớp học
              </Label>
              <Input
                id="join-class-code"
                placeholder="Dán mã lớp học (UUID) vào đây..."
                value={joinClassCode}
                onChange={(e) => {
                  setJoinClassCode(e.target.value)
                  if (joinCodeError) setJoinCodeError(null)
                }}
                aria-invalid={Boolean(joinCodeError)}
                className="h-10 font-mono text-xs"
              />
              {joinCodeError && (
                <p
                  className="text-xs font-medium text-destructive"
                  role="alert"
                >
                  {joinCodeError}
                </p>
              )}
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setJoinDialogOpen(false)}
              >
                Hủy
              </Button>
              <Button
                type="submit"
                size="sm"
                disabled={!joinClassCode.trim() || joinClassMutation.isPending}
              >
                {joinClassMutation.isPending
                  ? "Đang tham gia..."
                  : "Xác nhận tham gia"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  )
}

function CoursesPage() {
  return (
    <StudentRouteGuard>
      <CoursesPageContent />
    </StudentRouteGuard>
  )
}
export default CoursesPage
