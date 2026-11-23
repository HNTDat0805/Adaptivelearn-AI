import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  Outlet,
  useChildMatches,
} from "@tanstack/react-router"
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  GraduationCap,
  KeyRound,
  Layers,
  Search,
  UserPlus,
  Users,
} from "lucide-react"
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
  StatusBadge,
} from "@/components/DesignSystem/AdaptivePrimitives"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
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

  // 1. Fetch Enrolled Courses
  const { data: enrolledData, isLoading: isLoadingEnrolled } = useQuery({
    queryKey: ["studentCourses"],
    queryFn: async () => {
      const res =
        await StudentService.listStudentCoursesApiV1StudentCoursesGet()
      return res.data
    },
  })

  // 2. Fetch Available Open Classes (PUBLISHED)
  const { data: availableClassesData, isLoading: isLoadingClasses } = useQuery({
    queryKey: ["availableClasses"],
    queryFn: () => TeacherService.listAvailableClasses({ pageSize: 100 }),
  })

  // 3. Fetch All Available Courses
  const { data: catalogData, isLoading: isLoadingCatalog } = useQuery({
    queryKey: ["courseCatalog"],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { status: "PUBLISHED" },
      })
      return res.data
    },
  })

  // Join Class Mutation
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

  // Check enrollment map
  const enrolledCourseIds = new Set(
    enrolledCourses.map((c: StudentEnrolledCourseItem) => c.course_id),
  )

  // Filtered lists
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
      {/* Header */}
      <PageHeader
        title="Khóa học & Lớp học"
        description="Khám phá các lớp học đang mở, nhập mã lớp để tham gia nhanh hoặc theo dõi tiến độ giáo trình của bạn."
        actions={
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 w-full sm:w-auto">
            <div className="relative w-full sm:w-64">
              <Search
                className="absolute left-2.5 top-2.5 size-4 text-muted-foreground"
                aria-hidden="true"
              />
              <Input
                placeholder="Tìm kiếm khóa học, lớp học..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="pl-9 bg-surface"
                aria-label="Tìm kiếm khóa học hoặc lớp học"
              />
            </div>
            <Button
              size="sm"
              className="gap-1.5 shrink-0 h-9"
              onClick={() => setJoinDialogOpen(true)}
            >
              <KeyRound className="size-4" aria-hidden="true" />
              Tham gia bằng mã lớp
            </Button>
          </div>
        }
      />

      {/* Tabs */}
      <Tabs
        value={activeTab}
        onValueChange={setActiveTab}
        className="space-y-6"
      >
        <TabsList className="bg-muted p-1 border border-border/60">
          <TabsTrigger value="enrolled" className="gap-2">
            <BookOpen className="size-4" aria-hidden="true" />
            Lớp đã tham gia ({enrolledCourses.length})
          </TabsTrigger>
          <TabsTrigger value="classes" className="gap-2">
            <Users className="size-4" aria-hidden="true" />
            Lớp học đang mở ({availableClasses.length})
          </TabsTrigger>
          <TabsTrigger value="catalog" className="gap-2">
            <Layers className="size-4" aria-hidden="true" />
            Danh mục Khóa học ({catalogCourses.length})
          </TabsTrigger>
        </TabsList>

        {/* Tab 1: Enrolled Courses */}
        <TabsContent value="enrolled" className="space-y-6">
          {isLoadingEnrolled ? (
            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {[1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-64 rounded-xl" />
              ))}
            </div>
          ) : filteredEnrolled.length === 0 ? (
            <Card className="border-dashed border-border bg-card shadow-none">
              <EmptyStateCard
                icon={GraduationCap}
                title="Bạn chưa tham gia lớp học nào"
                description={
                  searchTerm
                    ? "Không có lớp học nào phù hợp với từ khóa tìm kiếm."
                    : "Hãy duyệt danh sách Lớp học đang mở hoặc nhập Mã lớp để tham gia học ngay."
                }
                action={
                  <div className="flex flex-wrap items-center justify-center gap-2">
                    <Button
                      size="sm"
                      className="gap-1.5"
                      onClick={() => setActiveTab("classes")}
                    >
                      <UserPlus className="size-4" aria-hidden="true" />
                      Xem Lớp học đang mở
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
            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {filteredEnrolled.map((course: StudentEnrolledCourseItem) => (
                <Card
                  key={course.course_id}
                  className="flex flex-col justify-between border-border bg-card shadow-none transition-colors hover:border-primary/40"
                >
                  <CardHeader>
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <Badge
                        variant="secondary"
                        className="text-xs truncate max-w-[170px]"
                      >
                        Lớp: {course.class_name}
                      </Badge>
                      <span className="text-xs font-mono font-bold text-primary tabular-nums">
                        {course.progress_percentage}%
                      </span>
                    </div>
                    <CardTitle className="text-lg font-bold line-clamp-1">
                      {course.course_title}
                    </CardTitle>
                    {course.course_description && (
                      <CardDescription className="text-xs line-clamp-2 mt-1">
                        {course.course_description}
                      </CardDescription>
                    )}
                  </CardHeader>

                  <CardContent className="space-y-3">
                    <MasteryIndicator
                      label="Mức độ hoàn thành"
                      value={course.progress_percentage ?? 0}
                      tone={
                        course.progress_percentage === 100
                          ? "success"
                          : "learning"
                      }
                      meta={`${course.completed_lessons} / ${course.total_lessons} bài học`}
                    />
                  </CardContent>

                  <CardFooter className="pt-2 flex gap-2">
                    <Link
                      to="/courses/$courseId"
                      params={{ courseId: course.course_id }}
                      className="w-full"
                    >
                      <Button className="w-full gap-2 font-medium shadow-none">
                        Vào học ngay
                        <ArrowRight className="size-4" aria-hidden="true" />
                      </Button>
                    </Link>
                  </CardFooter>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>

        {/* Tab 2: Open Published Classes (Join Class Hub) */}
        <TabsContent value="classes" className="space-y-6">
          {isLoadingClasses ? (
            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {[1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-64 rounded-xl" />
              ))}
            </div>
          ) : filteredClasses.length === 0 ? (
            <Card className="border-dashed border-border bg-card shadow-none">
              <EmptyStateCard
                icon={Users}
                title="Chưa có lớp học nào đang mở"
                description={
                  searchTerm
                    ? "Không có lớp học nào khớp với từ khóa tìm kiếm."
                    : "Hiện chưa có lớp học công khai nào được mở ghi danh. Bạn có thể dùng Mã lớp nếu được người quản lý cung cấp."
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
            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {filteredClasses.map((cls: AvailableClassItem) => (
                <Card
                  key={cls.id}
                  className="flex flex-col justify-between border-border bg-card shadow-none transition-colors hover:border-primary/40"
                >
                  <CardHeader>
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <StatusBadge status={cls.status} />
                      {cls.is_enrolled ? (
                        <Badge
                          variant="outline"
                          className="text-[11px] text-success bg-success/10 border-success/25 flex items-center gap-1"
                        >
                          <CheckCircle2 className="size-3" aria-hidden="true" />
                          Đã tham gia
                        </Badge>
                      ) : (
                        <Badge variant="secondary" className="text-[11px]">
                          {cls.student_count} người học
                        </Badge>
                      )}
                    </div>
                    <CardTitle className="text-lg font-bold line-clamp-1">
                      {cls.name}
                    </CardTitle>
                    <CardDescription className="text-xs font-medium text-primary line-clamp-1">
                      Khóa học: {cls.course_title}
                    </CardDescription>
                    {cls.description && (
                      <p className="text-xs text-muted-foreground line-clamp-2 mt-1">
                        {cls.description}
                      </p>
                    )}
                  </CardHeader>

                  <CardContent className="space-y-1.5 text-xs text-muted-foreground">
                    {cls.teacher_name && (
                      <div>Phụ trách: {cls.teacher_name}</div>
                    )}
                    <div className="font-mono text-[11px] truncate">
                      Mã lớp: {cls.id}
                    </div>
                  </CardContent>

                  <CardFooter className="pt-2 flex gap-2">
                    {cls.is_enrolled ? (
                      <Link
                        to="/courses/$courseId"
                        params={{ courseId: cls.course_id }}
                        className="w-full"
                      >
                        <Button className="w-full gap-2 font-medium shadow-none">
                          Vào học ngay
                          <ArrowRight className="size-4" aria-hidden="true" />
                        </Button>
                      </Link>
                    ) : (
                      <>
                        <Button
                          className="flex-1 gap-1.5 font-medium shadow-none"
                          disabled={joinClassMutation.isPending}
                          onClick={() => joinClassMutation.mutate(cls.id)}
                        >
                          <UserPlus className="size-4" aria-hidden="true" />
                          {joinClassMutation.isPending
                            ? "Đang tham gia..."
                            : "Tham gia lớp học"}
                        </Button>
                        <Link
                          to="/courses/$courseId"
                          params={{ courseId: cls.course_id }}
                        >
                          <Button
                            variant="outline"
                            size="icon"
                            title="Xem đề cương"
                          >
                            <BookOpen className="size-4" />
                          </Button>
                        </Link>
                      </>
                    )}
                  </CardFooter>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>

        {/* Tab 3: Catalog Courses */}
        <TabsContent value="catalog" className="space-y-6">
          {isLoadingCatalog ? (
            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {[1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-64 rounded-xl" />
              ))}
            </div>
          ) : filteredCatalog.length === 0 ? (
            <Card className="border-dashed border-border bg-card shadow-none">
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
            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {filteredCatalog.map((course: CourseResponse) => {
                const isEnrolled = enrolledCourseIds.has(course.id)

                return (
                  <Card
                    key={course.id}
                    className="flex flex-col justify-between border-border bg-card shadow-none transition-colors hover:border-primary/40"
                  >
                    <CardHeader>
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <Badge variant="outline" className="text-xs font-mono">
                          {course.slug || "Khóa học"}
                        </Badge>
                        {isEnrolled && (
                          <Badge
                            variant="outline"
                            className="text-[11px] text-success bg-success/10 border-success/25 flex items-center gap-1"
                          >
                            <CheckCircle2
                              className="size-3"
                              aria-hidden="true"
                            />{" "}
                            Đã đăng ký
                          </Badge>
                        )}
                      </div>
                      <CardTitle className="text-lg font-bold line-clamp-1">
                        {course.title}
                      </CardTitle>
                      {course.description && (
                        <CardDescription className="text-xs line-clamp-2 mt-1">
                          {course.description}
                        </CardDescription>
                      )}
                    </CardHeader>

                    <CardContent className="space-y-2 text-xs text-muted-foreground">
                      <div className="flex items-center gap-2">
                        <BookOpen className="size-3.5 text-primary" />
                        <StatusBadge status={course.status} />
                      </div>
                    </CardContent>

                    <CardFooter className="pt-2">
                      <Link
                        to="/courses/$courseId"
                        params={{ courseId: course.id }}
                        className="w-full"
                      >
                        <Button
                          variant={isEnrolled ? "default" : "secondary"}
                          className="w-full gap-2 font-medium"
                        >
                          {isEnrolled
                            ? "Đi tới khóa học"
                            : "Xem Đề cương & Tham gia lớp"}
                          <ArrowRight className="size-4" />
                        </Button>
                      </Link>
                    </CardFooter>
                  </Card>
                )
              })}
            </div>
          )}
        </TabsContent>
      </Tabs>

      {/* Join by Class Code Modal */}
      <Dialog open={joinDialogOpen} onOpenChange={setJoinDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <KeyRound className="size-5 text-primary" /> Tham gia lớp học bằng
              mã
            </DialogTitle>
            <DialogDescription className="text-xs">
              Nhập Mã lớp học (UUID) được quản trị viên hoặc người phụ trách lớp
              chia sẻ để ghi danh trực tiếp.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 py-2 text-xs">
            <div className="space-y-1.5">
              <Label htmlFor="join-class-code">Mã Lớp học</Label>
              <Input
                id="join-class-code"
                placeholder="VD: 44ec3be9-df85-44a7-8d88-4e5a34ac51a0"
                value={joinClassCode}
                onChange={(e) => setJoinClassCode(e.target.value)}
                className="font-mono text-xs"
              />
            </div>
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
                  showErrorToast("Mã lớp học không đúng định dạng UUID.")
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
