import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Outlet,
  useChildMatches,
} from "@tanstack/react-router"
import {
  BookOpen,
  GraduationCap,
  KeyRound,
  Layers,
  Search,
  UserPlus,
  Users,
  X,
} from "lucide-react"
import type { FormEvent } from "react"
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
  CardGridSkeleton,
  CatalogCourseCard,
  EnrolledCourseCard,
  OpenClassCard,
} from "@/components/Courses/CourseDiscoveryCards"
import {
  EmptyStateCard,
  ErrorStateCard,
  PageHeader,
  SectionHeader,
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

const DISCOVERY_PREVIEW_LIMIT = 6

function CompactNoEnrollmentBanner({
  onBrowseClasses,
  onOpenJoinDialog,
}: {
  onBrowseClasses: () => void
  onOpenJoinDialog: () => void
}) {
  return (
    <Card
      data-testid="enrolled-empty-banner"
      className="overflow-hidden rounded-2xl border-primary/20 bg-gradient-to-r from-[#F4F8FF] via-surface to-surface p-5 shadow-xs dark:from-[#101C36] dark:via-card dark:to-card sm:p-6"
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-4">
          <div className="flex size-12 shrink-0 items-center justify-center rounded-xl border border-primary/20 bg-primary-soft text-primary">
            <GraduationCap className="size-6" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <h2 className="text-base font-semibold tracking-tight text-foreground">
              Bạn chưa tham gia lớp học nào
            </h2>
            <p className="max-w-xl text-xs sm:text-sm text-muted-foreground leading-relaxed">
              Khám phá các lớp học đang mở và thư mục khóa học bên dưới, hoặc
              nhập mã lớp được giảng viên chia sẻ để bắt đầu học tập.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          <Button size="sm" className="h-9 gap-1.5" onClick={onOpenJoinDialog}>
            <KeyRound className="size-4" aria-hidden="true" />
            Tham gia bằng mã lớp
          </Button>
          <Button
            size="sm"
            variant="outline"
            className="h-9 gap-1.5"
            onClick={onBrowseClasses}
          >
            <UserPlus className="size-4" aria-hidden="true" />
            Xem lớp học đang mở
          </Button>
        </div>
      </div>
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
  const [joinCodeError, setJoinCodeError] = useState<string | null>(null)
  const [joiningClassId, setJoiningClassId] = useState<string | null>(null)

  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search)
      const tab = params.get("tab")
      if (tab === "classes" || tab === "catalog" || tab === "enrolled") {
        setActiveTab(tab)
      }
    }
  }, [])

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

  const {
    data: availableClassesData,
    isLoading: isLoadingClasses,
    isError: isErrorClasses,
    refetch: refetchClasses,
  } = useQuery({
    queryKey: ["availableClasses"],
    queryFn: () => TeacherService.listAvailableClasses({ pageSize: 100 }),
  })

  const {
    data: catalogData,
    isLoading: isLoadingCatalog,
    isError: isErrorCatalog,
    refetch: refetchCatalog,
  } = useQuery({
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
      setJoiningClassId(classId)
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
    onSettled: () => {
      setJoiningClassId(null)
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
      c.class_name.toLowerCase().includes(normalizedSearch) ||
      c.course_description?.toLowerCase().includes(normalizedSearch) ||
      c.teacher_name?.toLowerCase().includes(normalizedSearch),
  )
  const filteredClasses = availableClasses.filter(
    (cls: AvailableClassItem) =>
      !normalizedSearch ||
      cls.name.toLowerCase().includes(normalizedSearch) ||
      cls.course_title.toLowerCase().includes(normalizedSearch) ||
      cls.description?.toLowerCase().includes(normalizedSearch) ||
      cls.teacher_name?.toLowerCase().includes(normalizedSearch),
  )
  const filteredCatalog = catalogCourses.filter(
    (c: CourseResponse) =>
      !normalizedSearch ||
      c.title.toLowerCase().includes(normalizedSearch) ||
      c.description?.toLowerCase().includes(normalizedSearch),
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

  const renderOpenClassesGrid = (classes: AvailableClassItem[]) => (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
      {classes.map((cls: AvailableClassItem) => (
        <OpenClassCard
          key={cls.id}
          cls={cls}
          isJoining={joinClassMutation.isPending && joiningClassId === cls.id}
          isMutating={joinClassMutation.isPending}
          onJoin={(id) => joinClassMutation.mutate(id)}
        />
      ))}
    </div>
  )

  const renderCatalogGrid = (courses: CourseResponse[]) => (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
      {courses.map((course: CourseResponse) => (
        <CatalogCourseCard
          key={course.id}
          course={course}
          isEnrolled={enrolledCourseIds.has(course.id)}
        />
      ))}
    </div>
  )

  return (
    <div className="space-y-6">
      <PageHeader
        title="Khóa học & Lớp học"
        description="Khám phá khóa học, tham gia lớp học và tiếp tục hành trình học tập."
        hideBorder
        actions={
          <div className="flex w-full flex-col items-stretch gap-2.5 sm:w-auto sm:flex-row sm:items-center">
            <div className="relative w-full sm:w-72">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 size-4 text-muted-foreground"
                aria-hidden="true"
              />
              <Input
                placeholder="Tìm khóa học, lớp học..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="h-9 bg-surface pl-9 pr-8 text-xs sm:text-sm"
                aria-label="Tìm kiếm khóa học hoặc lớp học"
              />
              {searchTerm && (
                <button
                  type="button"
                  onClick={() => setSearchTerm("")}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-sm p-0.5 text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  aria-label="Xóa tìm kiếm"
                >
                  <X className="size-3.5" aria-hidden="true" />
                </button>
              )}
            </div>
            <Button
              size="sm"
              className="h-9 shrink-0 gap-1.5 font-medium"
              onClick={openJoinDialog}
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
        className="space-y-5"
      >
        <TabsList variant="underline">
          {[
            {
              value: "enrolled",
              label: "Lớp đã tham gia",
              count: enrolledCourses.length,
              icon: BookOpen,
            },
            {
              value: "classes",
              label: "Lớp học đang mở",
              count: availableClasses.length,
              icon: Users,
            },
            {
              value: "catalog",
              label: "Danh mục khóa học",
              count: catalogCourses.length,
              icon: Layers,
            },
          ].map(({ value, label, count, icon: TabIcon }) => (
            <TabsTrigger key={value} value={value}>
              <TabIcon aria-hidden="true" />
              <span>{label}</span>
              <span className="inline-flex min-w-5 items-center justify-center rounded-full bg-surface-secondary px-1.5 py-0.5 text-[11px] font-semibold tabular-nums text-muted-foreground transition-colors group-data-[state=active]:bg-primary-soft group-data-[state=active]:text-primary">
                {count}
              </span>
            </TabsTrigger>
          ))}
        </TabsList>

        {/* Tab 1: Enrolled Courses (adaptive layout when user has 0 enrollments) */}
        <TabsContent value="enrolled" className="space-y-6">
          {isLoadingEnrolled ? (
            <CardGridSkeleton />
          ) : isErrorEnrolled ? (
            <Card className="rounded-2xl border-border/80">
              <ErrorStateCard
                title="Không thể tải khóa học đã tham gia"
                message="Đã xảy ra lỗi khi kết nối máy chủ. Vui lòng thử lại."
                onRetry={() => refetchEnrolled()}
                testId="enrolled-error-state"
              />
            </Card>
          ) : enrolledCourses.length === 0 && !normalizedSearch ? (
            <div className="space-y-8">
              <CompactNoEnrollmentBanner
                onBrowseClasses={() => setActiveTab("classes")}
                onOpenJoinDialog={openJoinDialog}
              />

              {/* Discovery Section 1: Open Classes */}
              <section
                aria-label="Lớp học đang mở"
                className="space-y-4"
                data-testid="discovery-open-classes"
              >
                <SectionHeader
                  title="Lớp học đang mở"
                  description="Chọn lớp học phù hợp để đăng ký tham gia ngay."
                  action={
                    availableClasses.length > 0 && (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="text-xs text-primary hover:text-primary-hover"
                        onClick={() => setActiveTab("classes")}
                      >
                        Xem tất cả ({availableClasses.length})
                      </Button>
                    )
                  }
                />

                {isLoadingClasses ? (
                  <CardGridSkeleton count={3} />
                ) : isErrorClasses ? (
                  <Card className="rounded-2xl border-border/80">
                    <ErrorStateCard
                      title="Không thể tải lớp học đang mở"
                      message="Vui lòng thử tải lại danh sách lớp học."
                      onRetry={() => refetchClasses()}
                    />
                  </Card>
                ) : availableClasses.length === 0 ? (
                  <Card className="rounded-2xl border-dashed border-border/80">
                    <EmptyStateCard
                      icon={Users}
                      title="Hiện chưa có lớp học công khai"
                      description="Bạn vẫn có thể nhập mã lớp được giảng viên hoặc quản trị viên cung cấp."
                      action={
                        <Button
                          size="sm"
                          variant="outline"
                          className="gap-1.5"
                          onClick={openJoinDialog}
                        >
                          <KeyRound className="size-4" aria-hidden="true" />
                          Nhập mã lớp học
                        </Button>
                      }
                    />
                  </Card>
                ) : (
                  renderOpenClassesGrid(
                    availableClasses.slice(0, DISCOVERY_PREVIEW_LIMIT),
                  )
                )}
              </section>

              {/* Discovery Section 2: Course Catalog */}
              <section
                aria-label="Danh mục khóa học"
                className="space-y-4"
                data-testid="discovery-course-catalog"
              >
                <SectionHeader
                  title="Danh mục khóa học"
                  description="Tham khảo đề cương và nội dung các khóa học đã xuất bản."
                  action={
                    catalogCourses.length > 0 && (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="text-xs text-primary hover:text-primary-hover"
                        onClick={() => setActiveTab("catalog")}
                      >
                        Xem tất cả ({catalogCourses.length})
                      </Button>
                    )
                  }
                />

                {isLoadingCatalog ? (
                  <CardGridSkeleton count={3} />
                ) : isErrorCatalog ? (
                  <Card className="rounded-2xl border-border/80">
                    <ErrorStateCard
                      title="Không thể tải danh mục khóa học"
                      message="Vui lòng thử tải lại danh mục khóa học."
                      onRetry={() => refetchCatalog()}
                    />
                  </Card>
                ) : catalogCourses.length === 0 ? (
                  <Card className="rounded-2xl border-dashed border-border/80">
                    <EmptyStateCard
                      icon={BookOpen}
                      title="Chưa có khóa học trong danh mục"
                      description="Hiện chưa có khóa học nào được xuất bản trên hệ thống."
                    />
                  </Card>
                ) : (
                  renderCatalogGrid(
                    catalogCourses.slice(0, DISCOVERY_PREVIEW_LIMIT),
                  )
                )}
              </section>
            </div>
          ) : filteredEnrolled.length === 0 ? (
            <Card className="rounded-2xl border-dashed border-border/80">
              <EmptyStateCard
                icon={Search}
                title="Không tìm thấy khóa học phù hợp"
                description="Không có lớp đã tham gia nào khớp với từ khóa tìm kiếm của bạn."
                action={clearSearchAction}
                testId="enrolled-search-empty"
              />
            </Card>
          ) : (
            <div
              className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3"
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
        </TabsContent>

        {/* Tab 2: Open Classes */}
        <TabsContent value="classes">
          {isLoadingClasses ? (
            <CardGridSkeleton />
          ) : isErrorClasses ? (
            <Card className="rounded-2xl border-border/80">
              <ErrorStateCard
                title="Không thể tải danh sách lớp học"
                message="Đã xảy ra lỗi khi kết nối máy chủ. Vui lòng thử lại."
                onRetry={() => refetchClasses()}
                testId="classes-error-state"
              />
            </Card>
          ) : filteredClasses.length === 0 ? (
            <Card className="rounded-2xl border-dashed border-border/80">
              <EmptyStateCard
                icon={normalizedSearch ? Search : Users}
                title={
                  normalizedSearch
                    ? "Không tìm thấy lớp học phù hợp"
                    : "Chưa có lớp học nào đang mở"
                }
                description={
                  normalizedSearch
                    ? "Không có lớp học nào khớp với từ khóa tìm kiếm."
                    : "Hiện chưa có lớp học công khai. Bạn có thể nhập mã lớp được giảng viên chia sẻ."
                }
                action={
                  normalizedSearch ? (
                    clearSearchAction
                  ) : (
                    <Button
                      size="sm"
                      variant="outline"
                      className="gap-1.5"
                      onClick={openJoinDialog}
                    >
                      <KeyRound className="size-4" aria-hidden="true" />
                      Nhập mã lớp học
                    </Button>
                  )
                }
                testId="classes-empty-state"
              />
            </Card>
          ) : (
            renderOpenClassesGrid(filteredClasses)
          )}
        </TabsContent>

        {/* Tab 3: Course Catalog */}
        <TabsContent value="catalog">
          {isLoadingCatalog ? (
            <CardGridSkeleton />
          ) : isErrorCatalog ? (
            <Card className="rounded-2xl border-border/80">
              <ErrorStateCard
                title="Không thể tải danh mục khóa học"
                message="Đã xảy ra lỗi khi kết nối máy chủ. Vui lòng thử lại."
                onRetry={() => refetchCatalog()}
                testId="catalog-error-state"
              />
            </Card>
          ) : filteredCatalog.length === 0 ? (
            <Card className="rounded-2xl border-dashed border-border/80">
              <EmptyStateCard
                icon={normalizedSearch ? Search : BookOpen}
                title={
                  normalizedSearch
                    ? "Không tìm thấy khóa học phù hợp"
                    : "Không có khóa học trong danh mục"
                }
                description={
                  normalizedSearch
                    ? "Không có khóa học nào khớp với tiêu chí tìm kiếm."
                    : "Hiện chưa có khóa học nào được xuất bản."
                }
                action={clearSearchAction}
                testId="catalog-empty-state"
              />
            </Card>
          ) : (
            renderCatalogGrid(filteredCatalog)
          )}
        </TabsContent>
      </Tabs>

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
              Nhập mã lớp học được giảng viên hoặc quản trị viên chia sẻ để đăng
              ký tham gia.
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
export default CoursesPage
