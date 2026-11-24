import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  Outlet,
  useChildMatches,
} from "@tanstack/react-router"
import {
  BookOpen,
  CheckCircle2,
  GraduationCap,
  KeyRound,
  Layers,
  Search,
  UserPlus,
  Users,
} from "lucide-react"
import type { ReactNode } from "react"
import { useEffect, useState } from "react"

import {
  ClassesService,
  type CourseResponse,
  CoursesService,
  type StudentEnrolledCourseItem,
  StudentService,
} from "@/client"
import {
  type AvailableClassItem,
  TeacherService,
} from "@/client/teacherService"
import {
  EmptyStateCard,
  MasteryIndicator,
  PageHeader,
} from "@/components/DesignSystem/AdaptivePrimitives"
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
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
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
        title: "Khóa học & Lớp học - AdaptiveLearn AI",
      },
    ],
  }),
})

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

/** One scannable line per item: identity on the left, the single action on the right. */
function ListRow({
  children,
  action,
}: {
  children: ReactNode
  action: ReactNode
}) {
  return (
    <div className="flex flex-col gap-3 px-4 py-3.5 sm:flex-row sm:items-center sm:gap-4">
      <div className="min-w-0 flex-1">{children}</div>
      <div className="flex shrink-0 items-center gap-2">{action}</div>
    </div>
  )
}

function ListSkeleton() {
  return (
    <Card className="gap-0 divide-y divide-border overflow-hidden py-0">
      {[1, 2, 3].map((i) => (
        <div key={i} className="px-4 py-4">
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="mt-2 h-3 w-1/2" />
        </div>
      ))}
    </Card>
  )
}

function CoursesPage() {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [searchTerm, setSearchTerm] = useState("")
  const [activeTab, setActiveTab] = useState<string>("enrolled")
  const [joinDialogOpen, setJoinDialogOpen] = useState(false)
  const [joinClassCode, setJoinClassCode] = useState("")

  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search)
      const tab = params.get("tab")
      if (tab === "classes" || tab === "catalog" || tab === "enrolled") {
        setActiveTab(tab)
      }
    }
  }, [])

  const { data: enrolledData, isLoading: isLoadingEnrolled } = useQuery({
    queryKey: ["studentCourses"],
    queryFn: async () => {
      const res =
        await StudentService.listStudentCoursesApiV1StudentCoursesGet()
      return res.data
    },
  })

  const { data: availableClassesData, isLoading: isLoadingClasses } = useQuery({
    queryKey: ["availableClasses"],
    queryFn: () => TeacherService.listAvailableClasses({ pageSize: 100 }),
  })

  const { data: catalogData, isLoading: isLoadingCatalog } = useQuery({
    queryKey: ["courseCatalog"],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { status: "PUBLISHED" },
      })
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
      queryClient.invalidateQueries({ queryKey: ["availableClasses"] })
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
  const availableClasses: AvailableClassItem[] =
    availableClassesData?.items || []
  const catalogCourses: CourseResponse[] = catalogData?.items || []

  const enrolledCourseIds = new Set(
    enrolledCourses.map((c: StudentEnrolledCourseItem) => c.course_id),
  )

  const normalizedSearch = searchTerm.trim().toLowerCase()
  const filteredEnrolled = enrolledCourses.filter(
    (c: StudentEnrolledCourseItem) =>
      !normalizedSearch ||
      c.course_title.toLowerCase().includes(normalizedSearch) ||
      c.class_name.toLowerCase().includes(normalizedSearch),
  )
  const filteredClasses = availableClasses.filter(
    (cls: AvailableClassItem) =>
      !normalizedSearch ||
      cls.name.toLowerCase().includes(normalizedSearch) ||
      cls.course_title.toLowerCase().includes(normalizedSearch) ||
      cls.description?.toLowerCase().includes(normalizedSearch),
  )
  const filteredCatalog = catalogCourses.filter(
    (c: CourseResponse) =>
      !normalizedSearch ||
      c.title.toLowerCase().includes(normalizedSearch) ||
      c.description?.toLowerCase().includes(normalizedSearch),
  )

  return (
    <div className="space-y-6">
      <PageHeader
        title="Khóa học & Lớp học"
        actions={
          <div className="flex w-full flex-col items-stretch gap-2.5 sm:w-auto sm:flex-row sm:items-center">
            <div className="relative w-full sm:w-64">
              <Search
                className="absolute left-2.5 top-2.5 size-4 text-muted-foreground"
                aria-hidden="true"
              />
              <Input
                placeholder="Tìm khóa học, lớp học..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="h-9 bg-surface pl-9 text-xs"
                aria-label="Tìm kiếm khóa học hoặc lớp học"
              />
            </div>
            <Button
              size="sm"
              className="h-9 shrink-0 gap-1.5"
              onClick={() => setJoinDialogOpen(true)}
            >
              <KeyRound className="size-4" aria-hidden="true" />
              Tham gia bằng mã lớp
            </Button>
          </div>
        }
      />

      <Tabs
        value={activeTab}
        onValueChange={setActiveTab}
        className="space-y-4"
      >
        <div className="overflow-x-auto pb-1">
          <TabsList className="border border-border/60 bg-muted p-1">
            <TabsTrigger value="enrolled" className="gap-1.5">
              <BookOpen className="size-3.5" aria-hidden="true" />
              Lớp đã tham gia ({enrolledCourses.length})
            </TabsTrigger>
            <TabsTrigger value="classes" className="gap-1.5">
              <Users className="size-3.5" aria-hidden="true" />
              Lớp học đang mở ({availableClasses.length})
            </TabsTrigger>
            <TabsTrigger value="catalog" className="gap-1.5">
              <Layers className="size-3.5" aria-hidden="true" />
              Danh mục khóa học ({catalogCourses.length})
            </TabsTrigger>
          </TabsList>
        </div>

        {/* Enrolled: progress is the point, so progress is inline */}
        <TabsContent value="enrolled">
          {isLoadingEnrolled ? (
            <ListSkeleton />
          ) : filteredEnrolled.length === 0 ? (
            <Card className="border-dashed">
              <EmptyStateCard
                icon={GraduationCap}
                title="Bạn chưa tham gia lớp học nào"
                description={
                  searchTerm
                    ? "Không có lớp học nào phù hợp với từ khóa tìm kiếm."
                    : "Duyệt danh sách lớp đang mở hoặc nhập mã lớp để bắt đầu học."
                }
                action={
                  <div className="flex flex-wrap items-center justify-center gap-2">
                    <Button
                      size="sm"
                      className="gap-1.5"
                      onClick={() => setActiveTab("classes")}
                    >
                      <UserPlus className="size-4" aria-hidden="true" />
                      Xem lớp học đang mở
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      className="gap-1.5"
                      onClick={() => setJoinDialogOpen(true)}
                    >
                      <KeyRound className="size-4" aria-hidden="true" />
                      Nhập mã lớp học
                    </Button>
                  </div>
                }
              />
            </Card>
          ) : (
            <Card className="gap-0 divide-y divide-border overflow-hidden py-0">
              {filteredEnrolled.map((course: StudentEnrolledCourseItem) => {
                const isDone = (course.progress_percentage ?? 0) === 100
                return (
                  <ListRow
                    key={`${course.course_id}-${course.class_id}`}
                    action={
                      <Link
                        to="/courses/$courseId"
                        params={{ courseId: course.course_id }}
                      >
                        <Button
                          size="sm"
                          variant={isDone ? "outline" : "default"}
                        >
                          Vào học ngay
                        </Button>
                      </Link>
                    }
                  >
                    <p className="truncate text-sm font-medium text-foreground">
                      {course.course_title}
                    </p>
                    <p className="mb-2 truncate text-xs text-muted-foreground">
                      {course.class_name}
                    </p>
                    <MasteryIndicator
                      label="Tiến độ"
                      value={course.progress_percentage ?? 0}
                      tone={isDone ? "success" : "learning"}
                      meta={`${course.completed_lessons}/${course.total_lessons} bài`}
                    />
                  </ListRow>
                )
              })}
            </Card>
          )}
        </TabsContent>

        {/* Open classes: the decision is "join or not", so teacher + size are shown */}
        <TabsContent value="classes">
          {isLoadingClasses ? (
            <ListSkeleton />
          ) : filteredClasses.length === 0 ? (
            <Card className="border-dashed">
              <EmptyStateCard
                icon={Users}
                title="Chưa có lớp học nào đang mở"
                description={
                  searchTerm
                    ? "Không có lớp học nào khớp với từ khóa tìm kiếm."
                    : "Hiện chưa có lớp học công khai. Bạn có thể nhập mã lớp được giảng viên chia sẻ."
                }
                action={
                  <Button
                    size="sm"
                    variant="outline"
                    className="gap-1.5"
                    onClick={() => setJoinDialogOpen(true)}
                  >
                    <KeyRound className="size-4" aria-hidden="true" />
                    Nhập mã lớp học
                  </Button>
                }
              />
            </Card>
          ) : (
            <Card className="gap-0 divide-y divide-border overflow-hidden py-0">
              {filteredClasses.map((cls: AvailableClassItem) => (
                <ListRow
                  key={cls.id}
                  action={
                    cls.is_enrolled ? (
                      <Link
                        to="/courses/$courseId"
                        params={{ courseId: cls.course_id }}
                      >
                        <Button size="sm">Vào học ngay</Button>
                      </Link>
                    ) : (
                      <>
                        <Link
                          to="/courses/$courseId"
                          params={{ courseId: cls.course_id }}
                          className="text-xs font-medium text-primary hover:underline"
                        >
                          Đề cương
                        </Link>
                        <Button
                          size="sm"
                          className="gap-1.5"
                          disabled={joinClassMutation.isPending}
                          onClick={() => joinClassMutation.mutate(cls.id)}
                        >
                          <UserPlus className="size-4" aria-hidden="true" />
                          {joinClassMutation.isPending
                            ? "Đang tham gia..."
                            : "Tham gia lớp học"}
                        </Button>
                      </>
                    )
                  }
                >
                  <p className="truncate text-sm font-medium text-foreground">
                    {cls.name}
                  </p>
                  <p className="truncate text-xs text-muted-foreground">
                    {cls.course_title}
                    {cls.teacher_name && ` · ${cls.teacher_name}`}
                    {` · ${cls.student_count} học viên`}
                  </p>
                  {cls.description && (
                    <p className="mt-1 line-clamp-1 text-xs text-muted-foreground">
                      {cls.description}
                    </p>
                  )}
                  {cls.is_enrolled && (
                    <p className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-success">
                      <CheckCircle2 className="size-3" aria-hidden="true" />
                      Đã tham gia
                    </p>
                  )}
                </ListRow>
              ))}
            </Card>
          )}
        </TabsContent>

        {/* Catalog: browse by title; enrol happens inside the syllabus page */}
        <TabsContent value="catalog">
          {isLoadingCatalog ? (
            <ListSkeleton />
          ) : filteredCatalog.length === 0 ? (
            <Card className="border-dashed">
              <EmptyStateCard
                icon={BookOpen}
                title="Không có khóa học trong danh mục"
                description={
                  searchTerm
                    ? "Không có khóa học nào khớp với tiêu chí tìm kiếm."
                    : "Hiện chưa có khóa học nào được xuất bản."
                }
              />
            </Card>
          ) : (
            <Card className="gap-0 divide-y divide-border overflow-hidden py-0">
              {filteredCatalog.map((course: CourseResponse) => {
                const isEnrolled = enrolledCourseIds.has(course.id)
                return (
                  <ListRow
                    key={course.id}
                    action={
                      <Link
                        to="/courses/$courseId"
                        params={{ courseId: course.id }}
                      >
                        <Button
                          size="sm"
                          variant={isEnrolled ? "default" : "outline"}
                        >
                          {isEnrolled ? "Vào học ngay" : "Xem đề cương"}
                        </Button>
                      </Link>
                    }
                  >
                    <p className="truncate text-sm font-medium text-foreground">
                      {course.title}
                      {isEnrolled && (
                        <span className="ml-2 text-xs font-medium text-success">
                          Đã tham gia
                        </span>
                      )}
                    </p>
                    {course.description && (
                      <p className="line-clamp-1 text-xs text-muted-foreground">
                        {course.description}
                      </p>
                    )}
                  </ListRow>
                )
              })}
            </Card>
          )}
        </TabsContent>
      </Tabs>

      <Dialog open={joinDialogOpen} onOpenChange={setJoinDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Tham gia lớp học bằng mã</DialogTitle>
            <DialogDescription className="text-xs">
              Nhập mã lớp học được giảng viên hoặc quản trị viên chia sẻ.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-1.5 py-2 text-xs">
            <Label htmlFor="join-class-code">Mã lớp học</Label>
            <Input
              id="join-class-code"
              placeholder="Dán mã lớp học vào đây..."
              value={joinClassCode}
              onChange={(e) => setJoinClassCode(e.target.value)}
              className="font-mono text-xs"
            />
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setJoinDialogOpen(false)}
            >
              Hủy
            </Button>
            <Button
              size="sm"
              disabled={!joinClassCode.trim() || joinClassMutation.isPending}
              onClick={() => {
                const trimmed = joinClassCode.trim()
                if (!UUID_PATTERN.test(trimmed)) {
                  showErrorToast("Mã lớp học chưa đúng định dạng.")
                  return
                }
                joinClassMutation.mutate(trimmed)
              }}
            >
              {joinClassMutation.isPending
                ? "Đang tham gia..."
                : "Tham gia lớp học"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
export default CoursesPage
