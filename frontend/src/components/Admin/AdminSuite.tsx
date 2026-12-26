import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  Copy,
  Edit3,
  ExternalLink,
  Layers,
  Plus,
  RefreshCw,
  Search,
  Server,
  ShieldAlert,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react"
import { useEffect, useMemo, useState } from "react"
import { toast } from "sonner"

import {
  AssessmentsService,
  ClassesService,
  type ClassResponse,
  type CourseResponse,
  CoursesService,
  type EnrollmentResponse,
  HealthService,
  type QuestionResponse,
  QuestionsService,
  type StudentAssessmentResponse,
} from "@/client"
import {
  AiInsightCard,
  EmptyStateCard,
  ErrorStateCard,
  FilterToolbar,
  KpiMetricCard,
  LoadingSkeletonState,
  PageHeader,
  StatusBadge,
} from "@/components/DesignSystem/AdaptivePrimitives"
import { getAssessmentTypeLabel } from "@/components/Student/StudentAssessmentCard"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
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
import { PasswordInput } from "@/components/ui/password-input"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import useAuth from "@/hooks/useAuth"
import { useMediaBelow } from "@/hooks/useMobile"
import type { ServerMonitoringConfigDTO } from "@/lib/monitoring/config"
import {
  type AdminAiPolicyConfigResponse,
  type AdminRolesListResponse,
  AdminService,
  type AdminUserItem,
} from "@/services/adminService"
import { MonitoringService } from "@/services/monitoringService"
import {
  type TeacherClassItem,
  TeacherService,
} from "@/services/teacherService"
import { getApiErrorMessage, hasRole, normalizeRole, SystemRole } from "@/utils"

interface ReadyStatusResponse {
  status: string
  version?: string
  environment?: string
  components?: Record<
    string,
    {
      status: string
      latency_ms?: number | null
      message?: string | null
    }
  >
}

export const VALID_ADMIN_SECTIONS = new Set([
  "dashboard",
  "users",
  "roles",
  "courses",
  "classes",
  "lessons",
  "question-bank",
  "assessments",
  "analytics",
  "monitoring",
  "ai-configuration",
  "system",
  "audit-logs",
])

/* ========================================================================= */
/* MAIN ADMIN SUITE SHELL                                                    */
/* ========================================================================= */

export function formatAdminRoleLabel(role: string): string {
  switch (normalizeRole(role)) {
    case SystemRole.ADMIN:
      return "Quản trị viên"
    case SystemRole.TEACHER:
      return "Giảng viên"
    case SystemRole.STUDENT:
      return "Học viên"
    case SystemRole.USER:
      return "Người dùng (cũ)"
    default:
      return role
  }
}

export function AdminSuite({ section = "dashboard" }: { section?: string }) {
  const { user: currentUser, isUserLoading, isAdmin, isTeacher } = useAuth()
  const activeSection = VALID_ADMIN_SECTIONS.has(section)
    ? section
    : "dashboard"

  if (isUserLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-14 w-1/3" />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-28 w-full" />
        </div>
        <Skeleton className="h-72 w-full" />
      </div>
    )
  }

  if (!currentUser || !isAdmin) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[420px] gap-4 p-8 text-center max-w-md mx-auto">
        <div className="rounded-full bg-destructive/10 p-4 text-destructive">
          <ShieldAlert className="h-10 w-10" aria-hidden="true" />
        </div>
        <h1 className="text-2xl font-bold tracking-tight">
          Truy cập bị từ chối
        </h1>
        <p className="text-sm text-muted-foreground">
          Bạn không có quyền quản trị viên. Quản trị hệ thống, điều hành nền
          tảng và nhật ký kiểm tra yêu cầu vai trò{" "}
          <span className="font-mono font-semibold text-foreground">
            {SystemRole.ADMIN}
          </span>
          .
        </p>
        {isTeacher ? (
          <Link to="/teacher">
            <Button variant="outline">Quay lại Không gian Giảng dạy</Button>
          </Link>
        ) : (
          <Link to="/user/dashboard">
            <Button variant="outline">Quay lại Bảng điều khiển Học tập</Button>
          </Link>
        )}
      </div>
    )
  }

  switch (activeSection) {
    case "users":
      return <UserManagementSection />
    case "roles":
      return <RoleMatrixSection />
    case "courses":
      return <AdminCourseOversightSection />
    case "classes":
      return <AdminClassesManagementSection />
    case "lessons":
      return <AdminLessonsManagementSection />
    case "question-bank":
      return <AdminQuestionBankSection />
    case "assessments":
      return <AdminAssessmentsSection />
    case "analytics":
      return <AdminPlatformAnalyticsSection />
    case "monitoring":
      return <AdminMonitoringSection />
    case "ai-configuration":
      return <AiConfigSection />
    case "system":
      return <SystemMonitoringSection />
    case "audit-logs":
      return <AuditLogsSection />
    default:
      return <AdminOverviewDashboard />
  }
}

/* ========================================================================= */
/* 1. ADMIN OVERVIEW DASHBOARD (/admin/dashboard)                            */
/* ========================================================================= */

function AdminOverviewDashboard() {
  const isCompactViewport = useMediaBelow(768)
  const reportingDate = useMemo(
    () =>
      new Date().toLocaleDateString("vi-VN", {
        year: "numeric",
        month: "short",
        day: "numeric",
      }),
    [],
  )

  const {
    data: usersData,
    isLoading: isUsersLoading,
    refetch: refetchUsers,
  } = useQuery({
    queryKey: ["adminUsers", 1, "", "ALL", 6],
    queryFn: () => AdminService.getUsers({ page: 1, pageSize: 6 }),
  })

  const { data: studentUsersSummary, refetch: refetchStudentSummary } =
    useQuery({
      queryKey: ["adminUsers", "count", SystemRole.STUDENT],
      retry: false,
      queryFn: async () => {
        try {
          return await AdminService.getUsers({
            page: 1,
            pageSize: 1,
            role: SystemRole.STUDENT,
          })
        } catch {
          return null
        }
      },
    })

  const { data: teacherUsersSummary, refetch: refetchTeacherSummary } =
    useQuery({
      queryKey: ["adminUsers", "count", SystemRole.TEACHER],
      retry: false,
      queryFn: async () => {
        try {
          return await AdminService.getUsers({
            page: 1,
            pageSize: 1,
            role: SystemRole.TEACHER,
          })
        } catch {
          return null
        }
      },
    })

  const {
    data: coursesData,
    isLoading: isCoursesLoading,
    refetch: refetchCourses,
  } = useQuery({
    queryKey: ["adminCoursesList", 100],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { page: 1, page_size: 100 },
      })
      return res.data
    },
  })

  const {
    data: classesData,
    isLoading: isClassesLoading,
    refetch: refetchClasses,
  } = useQuery<TeacherClassItem[]>({
    queryKey: ["adminAllClasses"],
    queryFn: async () => {
      const data = await TeacherService.getClasses()
      return Array.isArray(data) ? data : []
    },
  })

  const { data: assessmentsSummary, isLoading: isAssessmentsLoading } =
    useQuery({
      queryKey: [
        "adminAssessmentsOverview",
        (coursesData?.items ?? []).map((c) => c.id).join(","),
      ],
      queryFn: async () => {
        const courseList = coursesData?.items ?? []
        if (courseList.length === 0) {
          return { total: 0, published: 0 }
        }
        const results = await Promise.all(
          courseList.slice(0, 10).map(async (c) => {
            try {
              const res =
                await AssessmentsService.listAssessmentsApiV1AssessmentsGet({
                  query: { course_id: c.id },
                })
              return res.data?.items ?? []
            } catch {
              return []
            }
          }),
        )
        const all = results.flat()
        const published = all.filter((a) => a.status === "PUBLISHED").length
        return { total: all.length, published }
      },
      enabled: Boolean(coursesData),
    })

  const {
    data: healthData,
    isLoading: isHealthLoading,
    refetch: refetchHealth,
  } = useQuery({
    queryKey: ["adminHealth"],
    queryFn: async () => {
      const res = await HealthService.getHealthApiV1HealthGet()
      return res.data
    },
    refetchInterval: 30000,
  })

  const {
    data: readyData,
    isLoading: isReadyLoading,
    refetch: refetchReady,
  } = useQuery<ReadyStatusResponse | null>({
    queryKey: ["adminReady"],
    queryFn: async () => {
      try {
        const res = await HealthService.getReadyApiV1ReadyGet({
          throwOnError: false,
        })
        return (res.data as ReadyStatusResponse | undefined) ?? null
      } catch {
        return null
      }
    },
    refetchInterval: 30000,
  })

  const { data: aiConfig, isLoading: isAiLoading } =
    useQuery<AdminAiPolicyConfigResponse>({
      queryKey: ["adminAiConfig"],
      queryFn: () => AdminService.getAiConfig(),
    })

  const totalUsers = usersData?.total ?? 0
  const recentUsers = usersData?.items ?? []
  const courses = coursesData?.items ?? []
  const totalCourses = coursesData?.pagination?.total ?? courses.length
  const publishedCoursesCount = courses.filter(
    (c) => c.status === "PUBLISHED",
  ).length
  const classesList = Array.isArray(classesData) ? classesData : []
  const activeClassesCount = classesList.filter(
    (c) => c.status === "PUBLISHED" || c.status === "ACTIVE",
  ).length
  const totalEnrollments = classesList.reduce(
    (acc, c) => acc + (Number(c.student_count) || 0),
    0,
  )

  const handleRefreshAll = () => {
    refetchUsers()
    refetchStudentSummary()
    refetchTeacherSummary()
    refetchCourses()
    refetchClasses()
    refetchHealth()
    refetchReady()
    toast.success("Đã làm mới dữ liệu bảng điều khiển")
  }

  const studentRoleTotal = studentUsersSummary?.total
  const teacherRoleTotal = teacherUsersSummary?.total
  const usersRoleSubtext =
    typeof studentRoleTotal === "number" && typeof teacherRoleTotal === "number"
      ? `${studentRoleTotal} Học viên · ${teacherRoleTotal} Giảng viên`
      : "Tài khoản Học viên, Giảng viên & Quản trị viên"

  return (
    <div className="space-y-8">
      {/* 1. PAGE HEADING */}
      <PageHeader
        title="Tổng quan"
        meta={`Cập nhật ngày ${reportingDate}`}
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={handleRefreshAll}
              className="gap-1.5 text-xs"
            >
              <RefreshCw className="size-3.5" aria-hidden="true" />
              Làm mới
            </Button>
            <Button size="sm" asChild className="text-xs">
              <Link to="/admin/$section" params={{ section: "classes" }}>
                Quản lý Lớp học
              </Link>
            </Button>
          </>
        }
      />

      {/* 2. KPI SECTION (4 High-Value Backend Metrics) */}
      <section aria-label="Chỉ số Hiệu suất Chính">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiMetricCard
            label="Người dùng đã đăng ký"
            value={totalUsers}
            subtext={usersRoleSubtext}
            icon={Users}
            tone="default"
            isLoading={isUsersLoading}
          />
          <KpiMetricCard
            label="Tổng số Khóa học"
            value={totalCourses}
            subtext={`${publishedCoursesCount} đã xuất bản • ${Math.max(0, totalCourses - publishedCoursesCount)} bản nháp`}
            icon={BookOpen}
            tone="learning"
            isLoading={isCoursesLoading}
          />
          <KpiMetricCard
            label="Lớp học đang hoạt động"
            value={activeClassesCount || classesList.length}
            subtext={`${totalEnrollments} lượt ghi danh lớp học`}
            icon={Layers}
            tone="success"
            isLoading={isClassesLoading}
          />
          <KpiMetricCard
            label="Bài kiểm tra đã xuất bản"
            value={assessmentsSummary?.published ?? 0}
            subtext={`${assessmentsSummary?.total ?? 0} bài kiểm tra & đánh giá đã cấu hình`}
            icon={ClipboardCheck}
            tone="ai"
            isLoading={isCoursesLoading || isAssessmentsLoading}
          />
        </div>
      </section>

      {/* 3. PLATFORM ACTIVITY (Recent Users & Class Cohorts) */}
      <section
        aria-label="Hoạt động Nền tảng"
        className="grid gap-6 lg:grid-cols-12"
      >
        {/* Recent Users Table */}
        <Card className="lg:col-span-6 min-w-0 shadow-none">
          <CardHeader className="flex flex-row items-center justify-between gap-2 pb-3">
            <div className="min-w-0">
              <CardTitle className="text-base font-semibold">
                Tài khoản Người dùng Gần đây
              </CardTitle>
            </div>
            <Button
              variant="ghost"
              size="sm"
              asChild
              className="text-xs h-8 shrink-0"
            >
              <Link to="/admin/$section" params={{ section: "users" }}>
                Xem tất cả
              </Link>
            </Button>
          </CardHeader>
          <CardContent className="p-0 overflow-x-auto">
            {isUsersLoading ? (
              <div className="p-5 space-y-2">
                <Skeleton className="h-9 w-full" />
                <Skeleton className="h-9 w-full" />
                <Skeleton className="h-9 w-full" />
              </div>
            ) : recentUsers.length === 0 ? (
              <div className="p-8 text-center text-xs text-muted-foreground">
                Chưa có tài khoản người dùng nào.
              </div>
            ) : isCompactViewport ? (
              <div className="divide-y divide-border">
                {recentUsers.slice(0, 5).map((u) => (
                  <div
                    key={u.id}
                    className="flex items-center justify-between gap-3 px-4 py-3"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-xs text-foreground truncate">
                        {u.full_name || "Người dùng chưa đặt tên"}
                      </div>
                      <div className="text-[11px] font-mono text-muted-foreground truncate">
                        {u.email}
                      </div>
                      <div className="mt-1 flex flex-wrap gap-1">
                        {u.roles.map((r) => (
                          <Badge
                            key={r}
                            variant={
                              normalizeRole(r) === SystemRole.ADMIN
                                ? "default"
                                : "secondary"
                            }
                            className="text-[10px] font-mono"
                          >
                            {r}
                          </Badge>
                        ))}
                      </div>
                    </div>
                    <StatusBadge
                      status={u.is_active ? "ACTIVE" : "DEACTIVATED"}
                      className="shrink-0"
                    />
                  </div>
                ))}
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Tài khoản</TableHead>
                    <TableHead>Vai trò</TableHead>
                    <TableHead>Trạng thái</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {recentUsers.slice(0, 5).map((u) => (
                    <TableRow key={u.id}>
                      <TableCell>
                        <div className="font-medium text-xs text-foreground">
                          {u.full_name || "Người dùng chưa đặt tên"}
                        </div>
                        <div className="text-[11px] font-mono text-muted-foreground">
                          {u.email}
                        </div>
                      </TableCell>
                      <TableCell>
                        <div className="flex gap-1">
                          {u.roles.map((r) => (
                            <Badge
                              key={r}
                              variant={
                                normalizeRole(r) === SystemRole.ADMIN
                                  ? "default"
                                  : "secondary"
                              }
                              className="text-[10px] font-mono"
                            >
                              {r}
                            </Badge>
                          ))}
                        </div>
                      </TableCell>
                      <TableCell>
                        <StatusBadge
                          status={u.is_active ? "ACTIVE" : "DEACTIVATED"}
                        />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>

        {/* Active Class Cohorts */}
        <Card className="lg:col-span-6 min-w-0 shadow-none">
          <CardHeader className="flex flex-row items-center justify-between gap-2 pb-3">
            <div className="min-w-0">
              <CardTitle className="text-base font-semibold">
                Hoạt động Lớp học &amp; Khóa học
              </CardTitle>
            </div>
            <Button
              variant="ghost"
              size="sm"
              asChild
              className="text-xs h-8 shrink-0"
            >
              <Link to="/admin/$section" params={{ section: "classes" }}>
                Quản lý lớp học
              </Link>
            </Button>
          </CardHeader>
          <CardContent className="p-0 overflow-x-auto">
            {isClassesLoading ? (
              <div className="p-5 space-y-2">
                <Skeleton className="h-9 w-full" />
                <Skeleton className="h-9 w-full" />
                <Skeleton className="h-9 w-full" />
              </div>
            ) : classesList.length === 0 ? (
              <div className="p-8 text-center space-y-2">
                <p className="text-xs text-muted-foreground">
                  Chưa có lớp học nào được tạo.
                </p>
                <Button variant="outline" size="sm" asChild className="text-xs">
                  <Link to="/admin/$section" params={{ section: "classes" }}>
                    Tạo lớp học đầu tiên
                  </Link>
                </Button>
              </div>
            ) : isCompactViewport ? (
              <div className="divide-y divide-border">
                {classesList.slice(0, 5).map((cls) => (
                  <div
                    key={cls.id}
                    className="flex items-center justify-between gap-3 px-4 py-3"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-xs text-foreground truncate">
                        {cls.name}
                      </div>
                      <div className="text-[11px] text-muted-foreground truncate">
                        {cls.course_title}
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <StatusBadge status={cls.status} />
                      <span className="font-mono text-xs font-semibold">
                        {cls.student_count}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Lớp học</TableHead>
                    <TableHead>Khóa học</TableHead>
                    <TableHead>Trạng thái</TableHead>
                    <TableHead className="text-right">Đã ghi danh</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {classesList.slice(0, 5).map((cls) => (
                    <TableRow key={cls.id}>
                      <TableCell className="font-medium text-xs">
                        {cls.name}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground max-w-[180px] truncate">
                        {cls.course_title}
                      </TableCell>
                      <TableCell>
                        <StatusBadge status={cls.status} />
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs font-semibold">
                        {cls.student_count}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </section>

      {/* 4. OPERATIONAL TELEMETRY: SYSTEM HEALTH & AI PLATFORM STATUS */}
      <section
        aria-label="Sức khỏe Hệ thống và Trạng thái Nền tảng AI"
        className="grid gap-6 lg:grid-cols-12"
      >
        {/* System Health */}
        <Card className="lg:col-span-7 min-w-0 shadow-none">
          <CardHeader className="flex flex-row items-center justify-between gap-2 pb-3">
            <div className="min-w-0">
              <CardTitle className="text-base font-semibold flex items-center gap-2">
                <Server
                  className="size-4 text-primary shrink-0"
                  aria-hidden="true"
                />
                Hạ tầng &amp; Độ sẵn sàng Dịch vụ
              </CardTitle>
              <CardDescription className="text-xs">
                Dữ liệu kiểm tra trực tiếp từ điểm cuối /health và /ready
              </CardDescription>
            </div>
            <StatusBadge
              className="shrink-0"
              status={
                isHealthLoading || isReadyLoading
                  ? "LOADING"
                  : readyData?.status || healthData?.status || "UNKNOWN"
              }
            />
          </CardHeader>
          <CardContent>
            <div className="grid gap-3 sm:grid-cols-2">
              {(["application", "database", "redis", "storage"] as const).map(
                (compKey) => {
                  const comp = readyData?.components?.[compKey]
                  const statusStr =
                    comp?.status ||
                    (compKey === "application" && healthData?.status
                      ? healthData.status
                      : "UNKNOWN")
                  const latency =
                    typeof comp?.latency_ms === "number"
                      ? `${comp.latency_ms.toFixed(2)} ms`
                      : "Chưa có"
                  const compLabels: Record<string, string> = {
                    application: "Ứng dụng",
                    database: "Cơ sở dữ liệu",
                    redis: "Bộ nhớ đệm Redis",
                    storage: "Lưu trữ tệp",
                  }
                  return (
                    <div
                      key={compKey}
                      className="rounded-lg border border-border p-3.5 flex flex-col justify-between gap-2"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-foreground">
                          {compLabels[compKey] || compKey}
                        </span>
                        <StatusBadge status={statusStr} />
                      </div>
                      <div className="flex items-center justify-between text-[11px] text-muted-foreground font-mono">
                        <span>Độ trễ đo được</span>
                        <span>{latency}</span>
                      </div>
                    </div>
                  )
                },
              )}
            </div>
          </CardContent>
        </Card>

        {/* AI Platform Status */}
        <AiInsightCard
          title="Trạng thái Nền tảng AI"
          subtitle="Giám sát mức độ tập trung (MediaPipe)"
          badgeLabel="Hoạt động"
          className="lg:col-span-5 min-w-0"
          headerAction={
            <Button variant="ghost" size="sm" asChild className="text-xs h-8">
              <Link
                to="/admin/$section"
                params={{ section: "ai-configuration" }}
              >
                Cấu hình
              </Link>
            </Button>
          }
        >
          <div className="space-y-3 text-xs">
            {isAiLoading ? (
              <LoadingSkeletonState rows={2} />
            ) : !aiConfig ? (
              <div className="p-4 text-center text-muted-foreground">
                Không thể tải cấu hình AI.
              </div>
            ) : (
              <>
                <div className="rounded-lg border border-border bg-surface p-3 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-foreground">
                      Hệ thống Giám sát Tập trung AI
                    </span>
                    <StatusBadge
                      status={
                        aiConfig.mediapipe_enabled !== false
                          ? "ACTIVE"
                          : "DISABLED"
                      }
                    />
                  </div>
                  <p className="text-[11px] text-muted-foreground">
                    {aiConfig.engine_mode ||
                      "MediaPipe Observational Attention Monitoring"}
                  </p>
                  <div className="flex items-center justify-between pt-1 font-mono text-[11px] text-muted-foreground">
                    <span>
                      MediaPipe:{" "}
                      {aiConfig.mediapipe_enabled === false ? "Tắt" : "Bật"} (
                      {aiConfig.mediapipe_processing_fps ?? 2} FPS)
                    </span>
                  </div>
                </div>

                <div className="rounded-lg border border-border bg-surface p-3 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-foreground">
                      Chu kỳ &amp; Lưu trữ
                    </span>
                  </div>
                  <div className="flex items-center justify-between pt-1 font-mono text-[11px] text-muted-foreground">
                    <span>
                      Chu kỳ gửi:{" "}
                      {aiConfig.monitoring_telemetry_throttle_seconds}s
                    </span>
                    <span>
                      Lưu trữ: {aiConfig.monitoring_retention_days} ngày
                    </span>
                  </div>
                </div>
              </>
            )}
          </div>
        </AiInsightCard>
      </section>
    </div>
  )
}

/* ========================================================================= */
/* 2. CLASS MANAGEMENT (/admin/classes) — FULL BACKEND INTEGRATION           */
/* ========================================================================= */

function AdminClassesManagementSection() {
  const isCompactViewport = useMediaBelow(1024)
  const queryClient = useQueryClient()
  const [searchQuery, setSearchQuery] = useState("")
  const [courseFilter, setCourseFilter] = useState("ALL")
  const [statusFilter, setStatusFilter] = useState("ALL")
  const [page, setPage] = useState(1)
  const pageSize = 10

  // Create Class Dialog State
  const [isCreateOpen, setIsCreateOpen] = useState(false)
  const [createCourseId, setCreateCourseId] = useState("")
  const [createName, setCreateName] = useState("")
  const [createDescription, setCreateDescription] = useState("")
  const [createStatus, setCreateStatus] = useState<"PUBLISHED" | "DRAFT">(
    "PUBLISHED",
  )

  // Edit Class Dialog State
  const [editingClass, setEditingClass] = useState<TeacherClassItem | null>(
    null,
  )
  const [editName, setEditName] = useState("")
  const [editDescription, setEditDescription] = useState("")
  const [editStatus, setEditStatus] = useState<
    "PUBLISHED" | "DRAFT" | "ARCHIVED"
  >("PUBLISHED")

  // Delete Class Dialog State
  const [deletingClass, setDeletingClass] = useState<TeacherClassItem | null>(
    null,
  )

  // Inspect Class Details & Roster Dialog State
  const [inspectingClass, setInspectingClass] =
    useState<TeacherClassItem | null>(null)
  const [enrollUserId, setEnrollUserId] = useState("")

  // 1. Fetch all classes accessible to ADMIN
  const {
    data: classesData,
    isLoading: isClassesLoading,
    isError: isClassesError,
    error: classesError,
    refetch: refetchClasses,
  } = useQuery<TeacherClassItem[]>({
    queryKey: ["adminAllClasses"],
    queryFn: async () => {
      const data = await TeacherService.getClasses()
      return Array.isArray(data) ? data : []
    },
    retry: 1,
  })

  // 2. Fetch courses for filtering and class creation association
  const { data: coursesData } = useQuery({
    queryKey: ["adminCoursesList", 100],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { page: 1, page_size: 100 },
      })
      return res.data
    },
  })

  // 3. Fetch selected class details (`GET /api/v1/classes/{class_id}`)
  const { data: classDetailData, isLoading: isDetailLoading } =
    useQuery<ClassResponse | null>({
      queryKey: ["adminClassDetail", inspectingClass?.id],
      queryFn: async () => {
        if (!inspectingClass) return null
        const res = await ClassesService.getClassApiV1ClassesClassIdGet({
          path: { class_id: inspectingClass.id },
        })
        return res.data
      },
      enabled: Boolean(inspectingClass?.id),
    })

  // 4. Fetch selected class enrollments (`GET /api/v1/classes/{class_id}/enrollments`)
  const { data: enrollmentsData, isLoading: isEnrollmentsLoading } = useQuery({
    queryKey: ["adminClassEnrollments", inspectingClass?.id],
    queryFn: async () => {
      if (!inspectingClass) return null
      const res =
        await ClassesService.listClassEnrollmentsApiV1ClassesClassIdEnrollmentsGet(
          {
            path: { class_id: inspectingClass.id },
            query: { page: 1, page_size: 50 },
          },
        )
      return res.data
    },
    enabled: Boolean(inspectingClass?.id),
  })

  // 5. Fetch platform users when inspecting roster to allow direct enrollment
  const { data: assignableUsersData } = useQuery({
    queryKey: ["adminAssignableUsers"],
    queryFn: () => AdminService.getUsers({ page: 1, pageSize: 100 }),
    enabled: Boolean(inspectingClass?.id),
  })

  const enrollUserMutation = useMutation({
    mutationFn: async (params: { classId: string; studentId: string }) => {
      const res =
        await ClassesService.enrollStudentApiV1ClassesClassIdEnrollmentsPost({
          path: { class_id: params.classId },
          body: { student_id: params.studentId },
        })
      return res.data
    },
    onSuccess: () => {
      toast.success("Đã thêm người học vào lớp thành công")
      setEnrollUserId("")
      queryClient.invalidateQueries({
        queryKey: ["adminClassEnrollments", inspectingClass?.id],
      })
      queryClient.invalidateQueries({ queryKey: ["adminAllClasses"] })
    },
    onError: (err: unknown) => {
      const msg =
        err instanceof Error ? err.message : "Không thể thêm người học vào lớp"
      toast.error(msg)
    },
  })

  const unenrollUserMutation = useMutation({
    mutationFn: async (params: { classId: string; studentId: string }) => {
      await ClassesService.unenrollStudentApiV1ClassesClassIdEnrollmentsStudentIdDelete(
        {
          path: { class_id: params.classId, student_id: params.studentId },
        },
      )
    },
    onSuccess: () => {
      toast.success("Đã gỡ người học khỏi lớp")
      queryClient.invalidateQueries({
        queryKey: ["adminClassEnrollments", inspectingClass?.id],
      })
      queryClient.invalidateQueries({ queryKey: ["adminAllClasses"] })
    },
    onError: () => {
      toast.error("Không thể gỡ người học khỏi lớp")
    },
  })

  const publishClassMutation = useMutation({
    mutationFn: async (params: {
      classId: string
      status: "PUBLISHED" | "DRAFT" | "ARCHIVED"
    }) => {
      const res = await ClassesService.updateClassApiV1ClassesClassIdPatch({
        path: { class_id: params.classId },
        body: { status: params.status },
      })
      return res.data
    },
    onSuccess: (updated) => {
      toast.success(
        updated.status === "PUBLISHED"
          ? `Đã mở lớp học "${updated.name}" cho người học tham gia`
          : `Đã cập nhật trạng thái lớp "${updated.name}"`,
      )
      queryClient.invalidateQueries({ queryKey: ["adminAllClasses"] })
      queryClient.invalidateQueries({
        queryKey: ["adminClassDetail", updated.id],
      })
    },
    onError: () => {
      toast.error("Không thể cập nhật trạng thái lớp học")
    },
  })

  // Create Class Mutation (`POST /api/v1/courses/{course_id}/classes`)
  const createClassMutation = useMutation({
    mutationFn: async () => {
      const res =
        await CoursesService.createClassApiV1CoursesCourseIdClassesPost({
          path: { course_id: createCourseId },
          body: {
            name: createName.trim(),
            description: createDescription.trim() || null,
          },
        })
      const created = res.data
      if (createStatus !== "DRAFT") {
        const updated =
          await ClassesService.updateClassApiV1ClassesClassIdPatch({
            path: { class_id: created.id },
            body: { status: createStatus },
          })
        return updated.data
      }
      return created
    },
    onSuccess: (created) => {
      toast.success(`Đã tạo lớp học "${created.name}"`)
      setIsCreateOpen(false)
      setCreateName("")
      setCreateDescription("")
      setCreateStatus("PUBLISHED")
      queryClient.invalidateQueries({ queryKey: ["adminAllClasses"] })
    },
    onError: (err: unknown) => {
      const msg = err instanceof Error ? err.message : "Không thể tạo lớp học"
      toast.error(msg)
    },
  })

  // Update Class Mutation (`PATCH /api/v1/classes/{class_id}`)
  const updateClassMutation = useMutation({
    mutationFn: async () => {
      if (!editingClass) throw new Error("Chưa chọn lớp học nào")
      const res = await ClassesService.updateClassApiV1ClassesClassIdPatch({
        path: { class_id: editingClass.id },
        body: {
          name: editName.trim(),
          description: editDescription.trim() || null,
          status: editStatus,
        },
      })
      return res.data
    },
    onSuccess: (updated) => {
      toast.success(`Đã cập nhật lớp học "${updated.name}"`)
      setEditingClass(null)
      queryClient.invalidateQueries({ queryKey: ["adminAllClasses"] })
      queryClient.invalidateQueries({
        queryKey: ["adminClassDetail", updated.id],
      })
    },
    onError: (err: unknown) => {
      const msg =
        err instanceof Error ? err.message : "Không thể cập nhật lớp học"
      toast.error(msg)
    },
  })

  // Delete Class Mutation (`DELETE /api/v1/classes/{class_id}`)
  const deleteClassMutation = useMutation({
    mutationFn: async (classId: string) => {
      await ClassesService.deleteClassApiV1ClassesClassIdDelete({
        path: { class_id: classId },
      })
    },
    onSuccess: () => {
      toast.success("Đã xóa lớp học")
      setDeletingClass(null)
      queryClient.invalidateQueries({ queryKey: ["adminAllClasses"] })
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể xóa lớp học"))
    },
  })

  const courses: CourseResponse[] = coursesData?.items ?? []
  const allClasses: TeacherClassItem[] = Array.isArray(classesData)
    ? classesData
    : []

  const filteredClasses = useMemo(() => {
    return allClasses.filter((cls) => {
      const matchesSearch =
        !searchQuery.trim() ||
        cls.name.toLowerCase().includes(searchQuery.trim().toLowerCase()) ||
        cls.course_title
          .toLowerCase()
          .includes(searchQuery.trim().toLowerCase())
      const matchesCourse =
        courseFilter === "ALL" || cls.course_id === courseFilter
      const matchesStatus =
        statusFilter === "ALL" ||
        cls.status.toUpperCase() === statusFilter.toUpperCase()
      return matchesSearch && matchesCourse && matchesStatus
    })
  }, [allClasses, searchQuery, courseFilter, statusFilter])

  const totalPages = Math.max(1, Math.ceil(filteredClasses.length / pageSize))
  const currentPage = Math.min(page, totalPages)
  const paginatedClasses = filteredClasses.slice(
    (currentPage - 1) * pageSize,
    currentPage * pageSize,
  )

  const totalEnrolledStudents = allClasses.reduce(
    (sum, c) => sum + (Number(c.student_count) || 0),
    0,
  )

  return (
    <div className="space-y-6">
      <PageHeader
        title="Quản lý Lớp học"
        meta={`Tổng cộng ${allClasses.length} lớp học`}
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => refetchClasses()}
              className="gap-1.5 text-xs"
            >
              <RefreshCw className="size-3.5" aria-hidden="true" />
              Làm mới
            </Button>
            <Button
              size="sm"
              onClick={() => {
                if (!createCourseId && courses.length > 0) {
                  setCreateCourseId(courses[0].id)
                }
                setIsCreateOpen(true)
              }}
              className="gap-1.5 text-xs"
            >
              <Plus className="size-3.5" aria-hidden="true" />
              Tạo lớp học
            </Button>
          </>
        }
      />

      {/* Summary Strip */}
      <div className="grid gap-4 sm:grid-cols-3">
        <KpiMetricCard
          label="Tổng số Lớp học"
          value={allClasses.length}
          subtext="Các lớp học đã khởi tạo trong danh mục"
          icon={Layers}
          tone="default"
          isLoading={isClassesLoading}
        />
        <KpiMetricCard
          label="Tổng lượt Ghi danh"
          value={totalEnrolledStudents}
          subtext="Thành viên người học đang tham gia lớp"
          icon={Users}
          tone="success"
          isLoading={isClassesLoading}
        />
        <KpiMetricCard
          label="Khóa học Liên kết"
          value={new Set(allClasses.map((c) => c.course_id)).size}
          subtext={`Trong tổng số ${courses.length} khóa học`}
          icon={BookOpen}
          tone="learning"
          isLoading={isClassesLoading}
        />
      </div>

      {/* Search and Filters */}
      <FilterToolbar
        searchValue={searchQuery}
        onSearchChange={(value) => {
          setSearchQuery(value)
          setPage(1)
        }}
        searchPlaceholder="Tìm lớp học theo tên hoặc khóa học..."
        searchAriaLabel="Tìm kiếm lớp học"
        summaryText={`Hiển thị ${paginatedClasses.length} / ${filteredClasses.length} lớp học`}
        filters={
          <>
            <Select
              value={courseFilter}
              onValueChange={(v) => {
                setCourseFilter(v)
                setPage(1)
              }}
            >
              <SelectTrigger
                className="w-full sm:w-[200px] text-xs h-9 bg-surface"
                aria-label="Lọc theo khóa học"
              >
                <SelectValue placeholder="Tất cả Khóa học" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="ALL">Tất cả Khóa học</SelectItem>
                {courses.map((c) => (
                  <SelectItem key={c.id} value={c.id}>
                    {c.title}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Select
              value={statusFilter}
              onValueChange={(v) => {
                setStatusFilter(v)
                setPage(1)
              }}
            >
              <SelectTrigger
                className="w-full sm:w-[150px] text-xs h-9 bg-surface"
                aria-label="Lọc theo trạng thái"
              >
                <SelectValue placeholder="Tất cả Trạng thái" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="ALL">Tất cả Trạng thái</SelectItem>
                <SelectItem value="PUBLISHED">ĐÃ XUẤT BẢN</SelectItem>
                <SelectItem value="DRAFT">BẢN NHÁP</SelectItem>
                <SelectItem value="ARCHIVED">ĐÃ LƯU TRỮ</SelectItem>
              </SelectContent>
            </Select>
          </>
        }
      />

      {/* Classes Data Table (Loading / Error / Empty / Success States) */}
      <Card className="shadow-none">
        <CardContent className="p-0">
          {isClassesLoading ? (
            <LoadingSkeletonState rows={3} testId="admin-classes-loading" />
          ) : isClassesError ? (
            <ErrorStateCard
              title="Không thể tải danh sách lớp"
              message={
                classesError instanceof Error
                  ? classesError.message
                  : "Đã xảy ra lỗi khi tải danh sách lớp học từ máy chủ."
              }
              onRetry={() => refetchClasses()}
              testId="admin-classes-error"
            />
          ) : filteredClasses.length === 0 ? (
            <EmptyStateCard
              icon={Layers}
              title="Chưa có Lớp học nào"
              description={
                allClasses.length === 0
                  ? "Chưa có lớp học nào được tạo. Hãy tạo lớp học để ghi danh người học vào khóa học."
                  : "Không có lớp học nào khớp với tiêu chí tìm kiếm hoặc bộ lọc hiện tại."
              }
              testId="admin-classes-empty"
              action={
                allClasses.length === 0 && courses.length > 0 ? (
                  <Button
                    size="sm"
                    onClick={() => {
                      setCreateCourseId(courses[0].id)
                      setIsCreateOpen(true)
                    }}
                    className="text-xs"
                  >
                    <Plus className="mr-1.5 size-3.5" aria-hidden="true" />
                    Tạo lớp học đầu tiên
                  </Button>
                ) : undefined
              }
            />
          ) : isCompactViewport ? (
            <div className="divide-y divide-border">
              {paginatedClasses.map((cls) => (
                <div key={cls.id} className="p-4 space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-sm text-foreground truncate">
                        {cls.name}
                      </div>
                      <div className="text-[11px] font-mono text-muted-foreground">
                        ID: {cls.id.slice(0, 8)}
                      </div>
                    </div>
                    <StatusBadge status={cls.status} className="shrink-0" />
                  </div>
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <Link
                      to="/user/courses/$courseId"
                      params={{ courseId: cls.course_id }}
                      className="font-medium text-primary hover:underline inline-flex items-center gap-1 truncate"
                    >
                      <span className="truncate">{cls.course_title}</span>
                      <ExternalLink
                        className="size-3 shrink-0"
                        aria-hidden="true"
                      />
                    </Link>
                    <Badge
                      variant="secondary"
                      className="font-mono text-xs shrink-0"
                    >
                      {cls.student_count} người học
                    </Badge>
                  </div>
                  <div className="flex items-center gap-2 pt-1">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setInspectingClass(cls)}
                      className="flex-1 h-8 px-2.5 text-xs"
                    >
                      Chi tiết &amp; Danh sách
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={async () => {
                        setEditingClass(cls)
                        setEditName(cls.name)
                        setEditStatus(
                          (cls.status as "PUBLISHED" | "DRAFT" | "ARCHIVED") ||
                            "PUBLISHED",
                        )
                        setEditDescription("")
                        try {
                          const detail =
                            await ClassesService.getClassApiV1ClassesClassIdGet(
                              {
                                path: { class_id: cls.id },
                              },
                            )
                          if (detail.data?.description) {
                            setEditDescription(detail.data.description)
                          }
                        } catch {
                          // fallback empty description
                        }
                      }}
                      className="h-8 px-2.5 text-xs"
                      aria-label={`Chỉnh sửa ${cls.name}`}
                    >
                      <Edit3 className="size-3.5" aria-hidden="true" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => setDeletingClass(cls)}
                      className="h-8 px-2.5 text-xs text-destructive hover:text-destructive"
                      aria-label={`Xóa ${cls.name}`}
                    >
                      <Trash2 className="size-3.5" aria-hidden="true" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Tên Lớp học</TableHead>
                  <TableHead>Khóa học Liên kết</TableHead>
                  <TableHead>Trạng thái</TableHead>
                  <TableHead>Người học đã ghi danh</TableHead>
                  <TableHead className="text-right">Thao tác</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {paginatedClasses.map((cls) => (
                  <TableRow key={cls.id}>
                    <TableCell>
                      <div className="font-semibold text-xs text-foreground">
                        {cls.name}
                      </div>
                      <div className="text-[11px] font-mono text-muted-foreground">
                        ID: {cls.id.slice(0, 8)}
                      </div>
                    </TableCell>
                    <TableCell className="max-w-[180px]">
                      <Link
                        to="/user/courses/$courseId"
                        params={{ courseId: cls.course_id }}
                        className="text-xs font-medium text-primary hover:underline inline-flex items-center gap-1 max-w-full"
                      >
                        <span className="truncate">{cls.course_title}</span>
                        <ExternalLink
                          className="size-3 shrink-0"
                          aria-hidden="true"
                        />
                      </Link>
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={cls.status} />
                    </TableCell>
                    <TableCell>
                      <Badge variant="secondary" className="font-mono text-xs">
                        {cls.student_count} người học
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setInspectingClass(cls)}
                          className="h-8 px-2.5 text-xs"
                        >
                          Chi tiết &amp; Danh sách
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={async () => {
                            setEditingClass(cls)
                            setEditName(cls.name)
                            setEditStatus(
                              (cls.status as
                                | "PUBLISHED"
                                | "DRAFT"
                                | "ARCHIVED") || "PUBLISHED",
                            )
                            setEditDescription("")
                            try {
                              const detail =
                                await ClassesService.getClassApiV1ClassesClassIdGet(
                                  {
                                    path: { class_id: cls.id },
                                  },
                                )
                              if (detail.data?.description) {
                                setEditDescription(detail.data.description)
                              }
                            } catch {
                              // fallback empty description
                            }
                          }}
                          className="h-8 px-2 text-xs"
                          aria-label={`Chỉnh sửa ${cls.name}`}
                        >
                          <Edit3 className="size-3.5" aria-hidden="true" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setDeletingClass(cls)}
                          className="h-8 px-2 text-xs text-destructive hover:text-destructive"
                          aria-label={`Xóa ${cls.name}`}
                        >
                          <Trash2 className="size-3.5" aria-hidden="true" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-end gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={currentPage <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="text-xs"
          >
            Trước
          </Button>
          <span className="text-xs text-muted-foreground font-mono">
            Trang {currentPage} / {totalPages}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={currentPage >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="text-xs"
          >
            Sau
          </Button>
        </div>
      )}

      {/* Create Class Dialog */}
      <Dialog open={isCreateOpen} onOpenChange={setIsCreateOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Tạo Lớp học mới</DialogTitle>
            <DialogDescription className="text-xs">
              Khởi tạo một lớp học mới thuộc chương trình giảng dạy của khóa học
              hiện có.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-2 text-xs">
            <div className="space-y-1.5">
              <Label htmlFor="create-class-course" className="text-xs">
                Khóa học Liên kết
              </Label>
              <Select value={createCourseId} onValueChange={setCreateCourseId}>
                <SelectTrigger id="create-class-course" className="text-xs">
                  <SelectValue placeholder="Chọn khóa học..." />
                </SelectTrigger>
                <SelectContent>
                  {courses.map((c) => (
                    <SelectItem key={c.id} value={c.id}>
                      {c.title}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="create-class-name" className="text-xs">
                Tên Lớp học
              </Label>
              <Input
                id="create-class-name"
                placeholder="VD: CS-501 Khóa Thu Nhóm A"
                value={createName}
                onChange={(e) => setCreateName(e.target.value)}
                className="text-xs"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="create-class-desc" className="text-xs">
                Mô tả (Tùy chọn)
              </Label>
              <Input
                id="create-class-desc"
                placeholder="Lịch học hoặc ghi chú lớp học..."
                value={createDescription}
                onChange={(e) => setCreateDescription(e.target.value)}
                className="text-xs"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="create-class-status" className="text-xs">
                Trạng thái mở lớp
              </Label>
              <Select
                value={createStatus}
                onValueChange={(v) =>
                  setCreateStatus(v as "PUBLISHED" | "DRAFT")
                }
              >
                <SelectTrigger id="create-class-status" className="text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="PUBLISHED">Mở ghi danh ngay</SelectItem>
                  <SelectItem value="DRAFT">Lưu bản nháp</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIsCreateOpen(false)}
            >
              Hủy
            </Button>
            <Button
              size="sm"
              disabled={
                !createCourseId ||
                !createName.trim() ||
                createClassMutation.isPending
              }
              onClick={() => createClassMutation.mutate()}
            >
              {createClassMutation.isPending ? "Đang tạo..." : "Tạo lớp học"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Edit Class Dialog */}
      <Dialog
        open={Boolean(editingClass)}
        onOpenChange={(open) => !open && setEditingClass(null)}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Chỉnh sửa Lớp học</DialogTitle>
            <DialogDescription className="text-xs">
              Cập nhật tên, mô tả hoặc trạng thái hiển thị của lớp học.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-2 text-xs">
            <div className="space-y-1.5">
              <Label htmlFor="edit-class-name" className="text-xs">
                Tên Lớp học
              </Label>
              <Input
                id="edit-class-name"
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                className="text-xs"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="edit-class-desc" className="text-xs">
                Mô tả (Tùy chọn)
              </Label>
              <Input
                id="edit-class-desc"
                value={editDescription}
                onChange={(e) => setEditDescription(e.target.value)}
                placeholder="Mô tả lớp học mới..."
                className="text-xs"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="edit-class-status" className="text-xs">
                Trạng thái Lớp học
              </Label>
              <Select
                value={editStatus}
                onValueChange={(v) =>
                  setEditStatus(v as "PUBLISHED" | "DRAFT" | "ARCHIVED")
                }
              >
                <SelectTrigger id="edit-class-status" className="text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="PUBLISHED">Mở ghi danh</SelectItem>
                  <SelectItem value="DRAFT">Bản nháp</SelectItem>
                  <SelectItem value="ARCHIVED">Đã lưu trữ</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setEditingClass(null)}
            >
              Hủy
            </Button>
            <Button
              size="sm"
              disabled={!editName.trim() || updateClassMutation.isPending}
              onClick={() => updateClassMutation.mutate()}
            >
              {updateClassMutation.isPending ? "Đang lưu..." : "Lưu thay đổi"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Delete Class Confirmation Dialog */}
      <Dialog
        open={Boolean(deletingClass)}
        onOpenChange={(open) => !open && setDeletingClass(null)}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Xóa Lớp học</DialogTitle>
            <DialogDescription className="text-xs">
              Bạn có chắc chắn muốn xóa lớp{" "}
              <span className="font-semibold text-foreground">
                {deletingClass?.name}
              </span>
              ? Hành động này sẽ xóa lớp học và danh sách ghi danh liên quan.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDeletingClass(null)}
            >
              Hủy
            </Button>
            <Button
              variant="destructive"
              size="sm"
              disabled={deleteClassMutation.isPending}
              onClick={() =>
                deletingClass && deleteClassMutation.mutate(deletingClass.id)
              }
            >
              {deleteClassMutation.isPending ? "Đang xóa..." : "Xóa lớp học"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Inspect Class Details & Student Roster Dialog */}
      <Dialog
        open={Boolean(inspectingClass)}
        onOpenChange={(open) => !open && setInspectingClass(null)}
      >
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>{inspectingClass?.name}</DialogTitle>
            <DialogDescription className="text-xs">
              Khóa học: {inspectingClass?.course_title}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-2 text-xs">
            {isDetailLoading ? (
              <Skeleton className="h-16 w-full" />
            ) : (
              <div className="grid grid-cols-2 gap-3 rounded-lg border p-3 bg-muted/30">
                <div className="col-span-2 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <span className="text-muted-foreground">
                      Mã Lớp học (dùng để tham gia lớp):
                    </span>
                    <div className="font-mono text-[11px] truncate text-foreground">
                      {classDetailData?.id || inspectingClass?.id}
                    </div>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="h-7 px-2 text-xs gap-1 shrink-0"
                    onClick={() => {
                      const code =
                        classDetailData?.id || inspectingClass?.id || ""
                      if (code) {
                        navigator.clipboard?.writeText(code)
                        toast.success("Đã sao chép mã lớp học")
                      }
                    }}
                  >
                    <Copy className="size-3" aria-hidden="true" />
                    Sao chép mã
                  </Button>
                </div>
                <div>
                  <span className="text-muted-foreground">Trạng thái:</span>
                  <div className="mt-1 flex items-center gap-2">
                    <StatusBadge
                      status={
                        classDetailData?.status || inspectingClass?.status
                      }
                    />
                    {(classDetailData?.status || inspectingClass?.status) ===
                      "DRAFT" &&
                      inspectingClass && (
                        <Button
                          size="sm"
                          variant="secondary"
                          className="h-6 px-2 text-[11px]"
                          disabled={publishClassMutation.isPending}
                          onClick={() =>
                            publishClassMutation.mutate({
                              classId: inspectingClass.id,
                              status: "PUBLISHED",
                            })
                          }
                        >
                          Mở ghi danh
                        </Button>
                      )}
                  </div>
                </div>
                <div>
                  <span className="text-muted-foreground">Ngày tạo:</span>
                  <div className="font-mono text-[11px]">
                    {classDetailData?.created_at
                      ? new Date(classDetailData.created_at).toLocaleDateString(
                          "vi-VN",
                        )
                      : "—"}
                  </div>
                </div>
                <div className="col-span-2">
                  <span className="text-muted-foreground">Mô tả:</span>
                  <div className="text-foreground mt-0.5">
                    {classDetailData?.description || "Chưa có mô tả."}
                  </div>
                </div>
              </div>
            )}

            {/* Add Learner to Class */}
            {inspectingClass && (
              <div className="rounded-lg border p-3 space-y-2">
                <Label className="text-xs font-semibold flex items-center gap-1.5">
                  <UserPlus className="size-3.5 text-primary" />
                  Thêm người học vào lớp
                </Label>
                <div className="flex items-center gap-2">
                  <Select value={enrollUserId} onValueChange={setEnrollUserId}>
                    <SelectTrigger className="text-xs h-8 flex-1">
                      <SelectValue placeholder="Chọn tài khoản người học..." />
                    </SelectTrigger>
                    <SelectContent>
                      {(assignableUsersData?.items ?? []).map((u) => (
                        <SelectItem key={u.id} value={u.id}>
                          {u.full_name || u.email} ({u.email})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <Button
                    size="sm"
                    className="h-8 text-xs shrink-0"
                    disabled={!enrollUserId || enrollUserMutation.isPending}
                    onClick={() =>
                      enrollUserMutation.mutate({
                        classId: inspectingClass.id,
                        studentId: enrollUserId,
                      })
                    }
                  >
                    {enrollUserMutation.isPending
                      ? "Đang thêm..."
                      : "Thêm vào lớp"}
                  </Button>
                </div>
              </div>
            )}

            <div className="space-y-2">
              <div className="font-semibold text-foreground">
                Người học đã ghi danh ({enrollmentsData?.items?.length ?? 0})
              </div>
              {isEnrollmentsLoading ? (
                <Skeleton className="h-20 w-full" />
              ) : (enrollmentsData?.items ?? []).length === 0 ? (
                <div className="rounded-lg border p-4 text-center text-muted-foreground">
                  Chưa có người học nào ghi danh vào lớp này.
                </div>
              ) : (
                <div className="max-h-52 overflow-y-auto rounded-lg border">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Người học</TableHead>
                        <TableHead>Trạng thái</TableHead>
                        <TableHead className="text-right">Thao tác</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {(enrollmentsData?.items ?? []).map(
                        (enr: EnrollmentResponse) => (
                          <TableRow key={enr.id}>
                            <TableCell>
                              <div className="font-medium text-xs">
                                {enr.student_name || "Người học"}
                              </div>
                              <div className="text-[11px] font-mono text-muted-foreground">
                                {enr.student_email || enr.student_id}
                              </div>
                            </TableCell>
                            <TableCell>
                              <StatusBadge status={enr.status} />
                            </TableCell>
                            <TableCell className="text-right">
                              <Button
                                variant="ghost"
                                size="sm"
                                className="h-7 px-2 text-xs text-destructive hover:text-destructive"
                                disabled={unenrollUserMutation.isPending}
                                onClick={() =>
                                  inspectingClass &&
                                  unenrollUserMutation.mutate({
                                    classId: inspectingClass.id,
                                    studentId: enr.student_id,
                                  })
                                }
                              >
                                Gỡ
                              </Button>
                            </TableCell>
                          </TableRow>
                        ),
                      )}
                    </TableBody>
                  </Table>
                </div>
              )}
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setInspectingClass(null)}
            >
              Đóng
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

/* ========================================================================= */
/* 3. USER MANAGEMENT (/admin/users)                                         */
/* ========================================================================= */

function UserManagementSection() {
  const isCompactViewport = useMediaBelow(1024)
  const queryClient = useQueryClient()
  const { user: currentAdmin } = useAuth()
  const [searchTerm, setSearchTerm] = useState("")
  const [roleFilter, setRoleFilter] = useState<string>("ALL")
  const [page, setPage] = useState<number>(1)
  const [selectedUser, setSelectedUser] = useState<AdminUserItem | null>(null)
  const [editFullName, setEditFullName] = useState<string>("")
  const [editEmail, setEditEmail] = useState<string>("")
  const [editNewPassword, setEditNewPassword] = useState<string>("")
  const [editRole, setEditRole] = useState<string[]>([SystemRole.STUDENT])
  const [editActive, setEditActive] = useState<boolean>(true)
  const [isDetailOpen, setIsDetailOpen] = useState(false)

  // Create User Dialog State
  const [isCreateUserOpen, setIsCreateUserOpen] = useState(false)
  const [newUserFullName, setNewUserFullName] = useState("")
  const [newUserEmail, setNewUserEmail] = useState("")
  const [newUserPassword, setNewUserPassword] = useState("")
  const [newUserRoles, setNewUserRoles] = useState<string[]>([
    SystemRole.STUDENT,
  ])
  const [newUserActive, setNewUserActive] = useState<boolean>(true)

  // Delete User Dialog State
  const [deletingUser, setDeletingUser] = useState<AdminUserItem | null>(null)

  const resolveEditableRoles = (u: AdminUserItem): string[] => {
    const valid = [
      SystemRole.ADMIN,
      SystemRole.TEACHER,
      SystemRole.STUDENT,
    ].filter((r) => hasRole(u, r))
    return valid.length > 0 ? valid : [SystemRole.STUDENT]
  }

  const toggleRoleInList = (list: string[], role: string): string[] => {
    if (list.includes(role)) {
      return list.filter((r) => r !== role)
    }
    return [...list, role]
  }

  const openManageUserDialog = (u: AdminUserItem) => {
    setSelectedUser(u)
    setEditFullName(u.full_name ?? "")
    setEditEmail(u.email)
    setEditNewPassword("")
    setEditRole(resolveEditableRoles(u))
    setEditActive(u.is_active)
    setIsDetailOpen(true)
  }

  const {
    data: usersResponse,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["adminUsers", page, searchTerm.trim(), roleFilter, 20],
    queryFn: () =>
      AdminService.getUsers({
        page,
        pageSize: 20,
        search: searchTerm.trim() || undefined,
        role: roleFilter,
      }),
  })

  const createUserMutation = useMutation({
    mutationFn: () =>
      AdminService.createUser({
        email: newUserEmail.trim(),
        password: newUserPassword,
        full_name: newUserFullName.trim() || null,
        roles: newUserRoles,
        is_active: newUserActive,
      }),
    onSuccess: (created) => {
      toast.success(`Đã tạo tài khoản ${created.email}`)
      setIsCreateUserOpen(false)
      setNewUserFullName("")
      setNewUserEmail("")
      setNewUserPassword("")
      setNewUserRoles([SystemRole.STUDENT])
      setNewUserActive(true)
      queryClient.invalidateQueries({ queryKey: ["adminUsers"] })
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể tạo tài khoản người dùng"))
    },
  })

  const updateUserMutation = useMutation({
    mutationFn: (params: {
      userId: string
      full_name: string | null
      email: string
      new_password?: string
      roles: string[]
      is_active: boolean
    }) =>
      AdminService.updateUser(params.userId, {
        full_name: params.full_name,
        email: params.email,
        ...(params.new_password ? { new_password: params.new_password } : {}),
        roles: params.roles,
        is_active: params.is_active,
      }),
    onSuccess: (updated) => {
      toast.success(`Đã cập nhật tài khoản ${updated.email}`)
      setSelectedUser(updated)
      setEditNewPassword("")
      setIsDetailOpen(false)
      queryClient.invalidateQueries({ queryKey: ["adminUsers"] })
    },
    onError: (err: unknown) => {
      toast.error(
        getApiErrorMessage(err, "Không thể cập nhật tài khoản người dùng"),
      )
    },
  })

  const deleteUserMutation = useMutation({
    mutationFn: (userId: string) => AdminService.deleteUser(userId),
    onSuccess: () => {
      toast.success("Đã xóa tài khoản người dùng")
      setDeletingUser(null)
      setIsDetailOpen(false)
      setSelectedUser(null)
      queryClient.invalidateQueries({ queryKey: ["adminUsers"] })
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể xóa tài khoản người dùng"))
    },
  })

  const users = usersResponse?.items ?? []
  const totalUsers = usersResponse?.total ?? 0
  const totalPages = usersResponse?.total_pages ?? 1

  return (
    <div className="space-y-6">
      <PageHeader
        title="Người dùng"
        meta={`${totalUsers} Đã đăng ký`}
        actions={
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              onClick={() => setIsCreateUserOpen(true)}
              className="gap-1.5 text-xs"
            >
              <UserPlus className="size-3.5" aria-hidden="true" /> Tạo người
              dùng
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => refetch()}
              className="gap-1.5 text-xs"
            >
              <RefreshCw className="size-3.5" aria-hidden="true" /> Làm mới
            </Button>
          </div>
        }
      />

      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <div className="flex flex-1 items-center gap-3">
          <div className="relative flex-1 max-w-sm">
            <Search
              className="absolute left-2.5 top-2.5 size-4 text-muted-foreground"
              aria-hidden="true"
            />
            <Input
              aria-label="Tìm người dùng theo tên hoặc email"
              placeholder="Tìm người dùng theo tên hoặc email..."
              value={searchTerm}
              onChange={(e) => {
                setSearchTerm(e.target.value)
                setPage(1)
              }}
              className="pl-8 text-xs h-9"
            />
          </div>
          <Select
            value={roleFilter}
            onValueChange={(value) => {
              setRoleFilter(value)
              setPage(1)
            }}
          >
            <SelectTrigger
              aria-label="Lọc theo vai trò"
              className="w-[175px] text-xs h-9"
            >
              <SelectValue placeholder="Lọc theo vai trò" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="ALL">Tất cả Vai trò</SelectItem>
              <SelectItem value={SystemRole.STUDENT}>
                Học viên ({SystemRole.STUDENT})
              </SelectItem>
              <SelectItem value={SystemRole.TEACHER}>
                Giảng viên ({SystemRole.TEACHER})
              </SelectItem>
              <SelectItem value={SystemRole.ADMIN}>
                Quản trị viên ({SystemRole.ADMIN})
              </SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div className="text-xs text-muted-foreground">
          Hiển thị {users.length} / {totalUsers} tài khoản
        </div>
      </div>

      <Card className="shadow-none">
        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-6 space-y-3">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : isError ? (
            <div className="flex flex-col items-center justify-center p-10 text-center gap-3">
              <AlertTriangle
                className="size-8 text-destructive"
                aria-hidden="true"
              />
              <div className="text-sm font-semibold">
                Không thể tải danh sách người dùng
              </div>
              <p className="text-xs text-muted-foreground max-w-md">
                {error instanceof Error
                  ? error.message
                  : "Không thể tải danh sách người dùng."}
              </p>
              <Button variant="outline" size="sm" onClick={() => refetch()}>
                Thử lại
              </Button>
            </div>
          ) : users.length === 0 ? (
            <div className="flex flex-col items-center justify-center p-10 text-center gap-2">
              <Users
                className="size-8 text-muted-foreground/50"
                aria-hidden="true"
              />
              <div className="text-sm font-semibold">
                Không có tài khoản nào khớp bộ lọc
              </div>
            </div>
          ) : isCompactViewport ? (
            <div className="divide-y divide-border">
              {users.map((u) => (
                <div key={u.id} className="p-4 space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-sm text-foreground truncate">
                        {u.full_name || "Người dùng chưa đặt tên"}
                      </div>
                      <div className="text-xs text-muted-foreground font-mono truncate">
                        {u.email}
                      </div>
                    </div>
                    <StatusBadge
                      status={u.is_active ? "ACTIVE" : "DEACTIVATED"}
                      className="shrink-0"
                    />
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {u.roles.map((r) => (
                        <Badge
                          key={r}
                          variant={
                            normalizeRole(r) === SystemRole.ADMIN
                              ? "default"
                              : normalizeRole(r) === SystemRole.TEACHER
                                ? "outline"
                                : "secondary"
                          }
                          className="text-[10px]"
                        >
                          {formatAdminRoleLabel(r)}
                        </Badge>
                      ))}
                      <span className="text-muted-foreground font-mono">
                        · {(u.permissions ?? []).length} quyền
                      </span>
                    </div>
                    <span className="text-muted-foreground font-mono">
                      {new Date(u.created_at).toLocaleDateString("vi-VN")}
                    </span>
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => openManageUserDialog(u)}
                    className="w-full h-9 text-xs"
                  >
                    Quản lý
                  </Button>
                </div>
              ))}
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Người dùng</TableHead>
                  <TableHead>Vai trò</TableHead>
                  <TableHead>Quyền hạn</TableHead>
                  <TableHead>Trạng thái</TableHead>
                  <TableHead>Ngày đăng ký</TableHead>
                  <TableHead className="text-right">Thao tác</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {users.map((u) => (
                  <TableRow key={u.id}>
                    <TableCell>
                      <div className="font-semibold text-xs text-foreground">
                        {u.full_name || "Người dùng chưa đặt tên"}
                      </div>
                      <div className="text-[11px] text-muted-foreground font-mono">
                        {u.email}
                      </div>
                    </TableCell>
                    <TableCell>
                      <div className="flex flex-wrap gap-1">
                        {u.roles.map((r) => (
                          <Badge
                            key={r}
                            variant={
                              normalizeRole(r) === SystemRole.ADMIN
                                ? "default"
                                : normalizeRole(r) === SystemRole.TEACHER
                                  ? "outline"
                                  : "secondary"
                            }
                            className="text-[10px]"
                          >
                            {formatAdminRoleLabel(r)}
                          </Badge>
                        ))}
                      </div>
                    </TableCell>
                    <TableCell>
                      <span className="text-xs text-muted-foreground font-mono">
                        {(u.permissions ?? []).length} đã cấp
                      </span>
                    </TableCell>
                    <TableCell>
                      <StatusBadge
                        status={u.is_active ? "ACTIVE" : "DEACTIVATED"}
                      />
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground font-mono">
                      {new Date(u.created_at).toLocaleDateString("vi-VN")}
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => openManageUserDialog(u)}
                        className="h-8 px-2.5 text-xs"
                      >
                        Quản lý
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {totalPages > 1 && (
        <div className="flex items-center justify-end gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1 || isLoading}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="text-xs"
          >
            Trước
          </Button>
          <span className="text-xs text-muted-foreground font-mono">
            Trang {page} / {totalPages}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={page >= totalPages || isLoading}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="text-xs"
          >
            Sau
          </Button>
        </div>
      )}

      <Dialog open={isCreateUserOpen} onOpenChange={setIsCreateUserOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Tạo Tài khoản Người dùng</DialogTitle>
            <DialogDescription className="text-xs">
              Thêm tài khoản mới trực tiếp vào hệ thống với vai trò được chỉ
              định.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-2 text-xs">
            <div className="space-y-1.5">
              <Label htmlFor="create-user-name" className="text-xs">
                Họ và tên
              </Label>
              <Input
                id="create-user-name"
                value={newUserFullName}
                onChange={(e) => setNewUserFullName(e.target.value)}
                placeholder="Nguyễn Văn A"
                className="text-xs"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="create-user-email" className="text-xs">
                Email
              </Label>
              <Input
                id="create-user-email"
                type="email"
                value={newUserEmail}
                onChange={(e) => setNewUserEmail(e.target.value)}
                placeholder="user@example.com"
                className="text-xs"
                required
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="create-user-password" className="text-xs">
                Mật khẩu khởi tạo (tối thiểu 8 ký tự)
              </Label>
              <PasswordInput
                id="create-user-password"
                value={newUserPassword}
                onChange={(e) => setNewUserPassword(e.target.value)}
                placeholder="Nhập mật khẩu khởi tạo"
                className="text-xs"
              />
            </div>
            <fieldset className="space-y-2 border-0 p-0 m-0">
              <legend className="text-xs font-medium mb-1">
                Vai trò Hệ thống (chọn một hoặc nhiều)
              </legend>
              <div className="space-y-2">
                {(
                  [
                    { role: SystemRole.STUDENT, label: "Học viên" },
                    { role: SystemRole.TEACHER, label: "Giảng viên" },
                    { role: SystemRole.ADMIN, label: "Quản trị viên" },
                  ] as const
                ).map(({ role, label }) => {
                  const id = `create-user-role-${role.toLowerCase()}`
                  return (
                    <div key={role} className="flex items-center gap-2">
                      <Checkbox
                        id={id}
                        checked={newUserRoles.includes(role)}
                        onCheckedChange={() =>
                          setNewUserRoles((prev) =>
                            toggleRoleInList(prev, role),
                          )
                        }
                      />
                      <Label htmlFor={id} className="text-xs font-normal">
                        {label} ({role})
                      </Label>
                    </div>
                  )
                })}
              </div>
              {newUserRoles.length === 0 && (
                <p className="text-[11px] text-destructive">
                  Phải chọn ít nhất một vai trò.
                </p>
              )}
            </fieldset>
            <div className="flex items-center gap-2 pt-1">
              <Checkbox
                id="create-user-active"
                checked={newUserActive}
                onCheckedChange={(checked) =>
                  setNewUserActive(Boolean(checked))
                }
              />
              <Label htmlFor="create-user-active" className="text-xs">
                Kích hoạt tài khoản ngay
              </Label>
            </div>
          </div>
          <DialogFooter className="gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIsCreateUserOpen(false)}
            >
              Hủy
            </Button>
            <Button
              size="sm"
              disabled={
                !newUserEmail.trim() ||
                newUserPassword.length < 8 ||
                newUserRoles.length === 0 ||
                createUserMutation.isPending
              }
              onClick={() => createUserMutation.mutate()}
            >
              {createUserMutation.isPending ? "Đang tạo..." : "Tạo tài khoản"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={isDetailOpen} onOpenChange={setIsDetailOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Quản lý Tài khoản Người dùng</DialogTitle>
            <DialogDescription className="text-xs">
              Cập nhật hồ sơ, đặt lại mật khẩu, thay đổi vai trò hệ thống hoặc
              trạng thái tài khoản
            </DialogDescription>
          </DialogHeader>
          {selectedUser && (
            <div className="space-y-4 py-2 text-xs">
              <div className="space-y-1.5">
                <Label htmlFor="edit-user-name" className="text-xs">
                  Họ và tên
                </Label>
                <Input
                  id="edit-user-name"
                  value={editFullName}
                  onChange={(e) => setEditFullName(e.target.value)}
                  placeholder="Chưa đặt tên"
                  className="text-xs"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="edit-user-email" className="text-xs">
                  Email
                </Label>
                <Input
                  id="edit-user-email"
                  type="email"
                  value={editEmail}
                  onChange={(e) => setEditEmail(e.target.value)}
                  className="text-xs font-mono"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="edit-user-password" className="text-xs">
                  Mật khẩu mới (để trống nếu không đổi)
                </Label>
                <PasswordInput
                  id="edit-user-password"
                  value={editNewPassword}
                  onChange={(e) => setEditNewPassword(e.target.value)}
                  placeholder="Tối thiểu 8 ký tự để đặt lại"
                  className="text-xs"
                />
              </div>

              <fieldset className="space-y-2 border-0 p-0 m-0">
                <legend className="text-xs font-medium mb-1">
                  Vai trò Hệ thống được gán (chọn một hoặc nhiều)
                </legend>
                <div className="space-y-2">
                  {(
                    [
                      { role: SystemRole.STUDENT, label: "Học viên" },
                      { role: SystemRole.TEACHER, label: "Giảng viên" },
                      { role: SystemRole.ADMIN, label: "Quản trị viên" },
                    ] as const
                  ).map(({ role, label }) => {
                    const id = `edit-user-role-${role.toLowerCase()}`
                    const isSelfAdminLock =
                      selectedUser.id === currentAdmin?.id &&
                      role === SystemRole.ADMIN
                    return (
                      <div key={role} className="flex items-center gap-2">
                        <Checkbox
                          id={id}
                          checked={editRole.includes(role)}
                          disabled={isSelfAdminLock}
                          onCheckedChange={() =>
                            setEditRole((prev) => toggleRoleInList(prev, role))
                          }
                        />
                        <Label htmlFor={id} className="text-xs font-normal">
                          {label} ({role})
                        </Label>
                      </div>
                    )
                  })}
                </div>
                {editRole.length === 0 && (
                  <p className="text-[11px] text-destructive">
                    Phải chọn ít nhất một vai trò.
                  </p>
                )}
              </fieldset>

              <div className="flex items-center gap-2 pt-1">
                <Checkbox
                  id="edit-user-active"
                  checked={editActive}
                  onCheckedChange={(checked) => setEditActive(Boolean(checked))}
                />
                <Label htmlFor="edit-user-active" className="text-xs">
                  Tài khoản đang hoạt động (Cho phép đăng nhập)
                </Label>
              </div>
            </div>
          )}
          <DialogFooter className="gap-2 sm:justify-between">
            {selectedUser ? (
              <Button
                type="button"
                variant="destructive"
                size="sm"
                disabled={
                  selectedUser.id === currentAdmin?.id ||
                  deleteUserMutation.isPending
                }
                onClick={() => setDeletingUser(selectedUser)}
                className="gap-1"
              >
                <Trash2 className="size-3.5" aria-hidden="true" />
                Xóa tài khoản
              </Button>
            ) : (
              <span />
            )}
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setIsDetailOpen(false)}
              >
                Hủy
              </Button>
              {selectedUser && (
                <Button
                  size="sm"
                  disabled={
                    !editEmail.trim() ||
                    editRole.length === 0 ||
                    (editNewPassword.length > 0 &&
                      editNewPassword.length < 8) ||
                    updateUserMutation.isPending
                  }
                  onClick={() =>
                    updateUserMutation.mutate({
                      userId: selectedUser.id,
                      full_name: editFullName.trim() || null,
                      email: editEmail.trim(),
                      new_password: editNewPassword || undefined,
                      roles: editRole,
                      is_active: editActive,
                    })
                  }
                >
                  Lưu thay đổi
                </Button>
              )}
            </div>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog
        open={deletingUser !== null}
        onOpenChange={(open) => {
          if (!open) setDeletingUser(null)
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Xác nhận xóa người dùng</DialogTitle>
            <DialogDescription className="text-xs">
              Bạn có chắc chắn muốn xóa vĩnh viễn tài khoản{" "}
              <span className="font-mono font-semibold text-foreground">
                {deletingUser?.email}
              </span>
              ? Hành động này không thể hoàn tác.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDeletingUser(null)}
              disabled={deleteUserMutation.isPending}
            >
              Hủy
            </Button>
            <Button
              variant="destructive"
              size="sm"
              disabled={deleteUserMutation.isPending}
              onClick={() =>
                deletingUser && deleteUserMutation.mutate(deletingUser.id)
              }
            >
              {deleteUserMutation.isPending ? "Đang xóa..." : "Xác nhận xóa"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

/* ========================================================================= */
/* 4. ROLES & PERMISSIONS (/admin/roles)                                     */
/* ========================================================================= */

function RoleMatrixSection() {
  const isCompactViewport = useMediaBelow(768)
  const queryClient = useQueryClient()
  const {
    data: rolesData,
    isLoading,
    isError,
    refetch,
  } = useQuery<AdminRolesListResponse>({
    queryKey: ["adminRoles"],
    queryFn: () => AdminService.getRoles(),
  })

  const updatePermsMutation = useMutation({
    mutationFn: (params: { roleName: string; permissions: string[] }) =>
      AdminService.updateRolePermissions(params.roleName, params.permissions),
    onSuccess: (updated) => {
      toast.success(`Đã cập nhật quyền cho vai trò ${updated.name}`)
      queryClient.invalidateQueries({ queryKey: ["adminRoles"] })
      queryClient.invalidateQueries({ queryKey: ["currentUser"] })
    },
    onError: () => {
      toast.error("Không thể cập nhật quyền của vai trò")
    },
  })

  const rawRoles =
    rolesData?.roles ??
    (rolesData as { items?: AdminRolesListResponse["roles"] } | undefined)
      ?.items ??
    []
  const availablePermissions = rolesData?.available_permissions ?? []
  const studentRole = rawRoles.find(
    (r) => normalizeRole(r.name) === SystemRole.STUDENT,
  )
  const teacherRole = rawRoles.find(
    (r) => normalizeRole(r.name) === SystemRole.TEACHER,
  )
  const userRole = rawRoles.find(
    (r) => normalizeRole(r.name) === SystemRole.USER,
  )
  const adminRole = rawRoles.find(
    (r) => normalizeRole(r.name) === SystemRole.ADMIN,
  )

  const editableRoles =
    studentRole || teacherRole
      ? [
          {
            roleName: SystemRole.STUDENT,
            label: "Học viên (STUDENT)",
            shortLabel: "STUDENT",
            role: studentRole,
          },
          {
            roleName: SystemRole.TEACHER,
            label: "Giảng viên (TEACHER)",
            shortLabel: "TEACHER",
            role: teacherRole,
          },
        ]
      : [
          {
            roleName: SystemRole.USER,
            label: "Người dùng (USER)",
            shortLabel: "USER",
            role: userRole,
          },
        ]

  const toggleRolePermission = (
    roleName: string,
    targetRole: { permissions: string[] } | undefined,
    perm: string,
    checked: boolean,
  ) => {
    if (!targetRole) return
    const current = new Set(targetRole.permissions)
    if (checked) {
      current.add(perm)
    } else {
      current.delete(perm)
    }
    updatePermsMutation.mutate({
      roleName,
      permissions: Array.from(current),
    })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Vai trò & Phân quyền"
        meta={`${editableRoles.length + 1} Vai trò Hệ thống`}
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => refetch()}
            className="gap-1.5 text-xs"
          >
            <RefreshCw className="size-3.5" aria-hidden="true" /> Làm mới
          </Button>
        }
      />

      <Card className="shadow-none">
        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-6 space-y-3">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : isError ? (
            <div className="p-10 text-center space-y-3">
              <AlertTriangle
                className="size-8 text-destructive mx-auto"
                aria-hidden="true"
              />
              <div className="text-sm font-semibold">
                Không thể tải ma trận phân quyền vai trò
              </div>
              <Button variant="outline" size="sm" onClick={() => refetch()}>
                Thử lại
              </Button>
            </div>
          ) : isCompactViewport ? (
            <div className="divide-y divide-border">
              {availablePermissions.map((perm) => {
                const hasAdminPerm =
                  adminRole?.permissions.includes(perm) ?? true
                return (
                  <div key={perm} className="space-y-2.5 px-4 py-3">
                    <div className="flex items-center justify-between gap-2">
                      <div className="font-mono text-xs font-medium text-foreground break-all">
                        {perm}
                      </div>
                      <span className="text-[11px] text-muted-foreground shrink-0">
                        ADMIN: {hasAdminPerm ? "Toàn quyền" : "—"}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {editableRoles.map((entry) => {
                        const hasPerm =
                          entry.role?.permissions.includes(perm) ?? false
                        return (
                          <Button
                            key={entry.roleName}
                            type="button"
                            size="sm"
                            variant={hasPerm ? "default" : "outline"}
                            className="h-8 text-xs"
                            disabled={
                              !entry.role || updatePermsMutation.isPending
                            }
                            aria-pressed={hasPerm}
                            aria-label={`Cấp quyền ${perm} cho vai trò ${entry.roleName}`}
                            onClick={() =>
                              toggleRolePermission(
                                entry.roleName,
                                entry.role,
                                perm,
                                !hasPerm,
                              )
                            }
                          >
                            {entry.shortLabel}:{" "}
                            {hasPerm ? "Đã cấp" : "Chưa cấp"}
                          </Button>
                        )
                      })}
                    </div>
                  </div>
                )
              })}
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Mã Quyền hạn</TableHead>
                  {editableRoles.map((entry) => (
                    <TableHead key={entry.roleName} className="text-center">
                      {entry.label}
                    </TableHead>
                  ))}
                  <TableHead className="text-center">
                    Quản trị viên (ADMIN)
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {availablePermissions.map((perm) => {
                  const hasAdminPerm =
                    adminRole?.permissions.includes(perm) ?? true
                  return (
                    <TableRow key={perm}>
                      <TableCell className="font-mono text-xs font-medium">
                        {perm}
                      </TableCell>
                      {editableRoles.map((entry) => {
                        const hasPerm =
                          entry.role?.permissions.includes(perm) ?? false
                        return (
                          <TableCell
                            key={entry.roleName}
                            className="text-center"
                          >
                            <Checkbox
                              checked={hasPerm}
                              disabled={
                                !entry.role || updatePermsMutation.isPending
                              }
                              onCheckedChange={(checked) =>
                                toggleRolePermission(
                                  entry.roleName,
                                  entry.role,
                                  perm,
                                  Boolean(checked),
                                )
                              }
                              aria-label={`Cấp quyền ${perm} cho vai trò ${entry.roleName}`}
                            />
                          </TableCell>
                        )
                      })}
                      <TableCell className="text-center">
                        {hasAdminPerm ? (
                          <CheckCircle2
                            className="size-4 text-success mx-auto"
                            aria-label="Đã cấp"
                          />
                        ) : (
                          <span className="text-xs text-muted-foreground">
                            —
                          </span>
                        )}
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

/* ========================================================================= */
/* 5. COURSE MANAGEMENT (/admin/courses)                                     */
/* ========================================================================= */

function AdminCourseOversightSection() {
  const isCompactViewport = useMediaBelow(768)
  const queryClient = useQueryClient()
  const [courseSearch, setCourseSearch] = useState("")
  const [newTitle, setNewTitle] = useState("")
  const [newDesc, setNewDesc] = useState("")
  const [deletingCourse, setDeletingCourse] = useState<CourseResponse | null>(
    null,
  )

  const { data: coursesData, isLoading } = useQuery({
    queryKey: ["adminCoursesList", 100],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { page: 1, page_size: 100 },
      })
      return res.data
    },
  })

  const createCourseMutation = useMutation({
    mutationFn: async () => {
      const res = await CoursesService.createCourseApiV1CoursesPost({
        body: {
          title: newTitle.trim(),
          description: newDesc.trim() || null,
        },
      })
      return res.data
    },
    onSuccess: () => {
      toast.success("Đã tạo khóa học thành công")
      setNewTitle("")
      setNewDesc("")
      queryClient.invalidateQueries({ queryKey: ["adminCoursesList"] })
    },
    onError: () => {
      toast.error("Không thể tạo khóa học")
    },
  })

  const toggleCourseStatusMutation = useMutation({
    mutationFn: async (params: {
      courseId: string
      nextStatus: "PUBLISHED" | "DRAFT"
    }) => {
      const res = await CoursesService.updateCourseApiV1CoursesCourseIdPatch({
        path: { course_id: params.courseId },
        body: { status: params.nextStatus },
      })
      return res.data
    },
    onSuccess: (updated) => {
      toast.success(
        updated.status === "PUBLISHED"
          ? `Đã xuất bản khóa học "${updated.title}"`
          : `Đã chuyển khóa học "${updated.title}" về bản nháp`,
      )
      queryClient.invalidateQueries({ queryKey: ["adminCoursesList"] })
    },
    onError: () => {
      toast.error("Không thể cập nhật trạng thái khóa học")
    },
  })

  const deleteCourseMutation = useMutation({
    mutationFn: async (courseId: string) => {
      await CoursesService.deleteCourseApiV1CoursesCourseIdDelete({
        path: { course_id: courseId },
      })
    },
    onSuccess: () => {
      toast.success("Đã xóa khóa học")
      setDeletingCourse(null)
      void queryClient.invalidateQueries({ queryKey: ["adminCoursesList"] })
      void queryClient.invalidateQueries({ queryKey: ["adminAllClasses"] })
      void queryClient.invalidateQueries({ queryKey: ["teacherCoursesList"] })
      void queryClient.invalidateQueries({ queryKey: ["teacherClasses"] })
      void queryClient.invalidateQueries({ queryKey: ["availableClasses"] })
      void queryClient.invalidateQueries({ queryKey: ["courseCatalog"] })
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể xóa khóa học"))
    },
  })

  const courses = coursesData?.items || []
  const filtered = courses.filter(
    (c: CourseResponse) =>
      c.title.toLowerCase().includes(courseSearch.toLowerCase()) ||
      c.description?.toLowerCase().includes(courseSearch.toLowerCase()),
  )

  return (
    <div className="space-y-6">
      <PageHeader
        title="Quản lý Khóa học"
        meta={`${courses.length} Khóa học`}
      />

      <Card className="shadow-none">
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-semibold">
            Tạo Khóa học mới
          </CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-3">
          <Input
            aria-label="Tiêu đề khóa học mới"
            placeholder="Tiêu đề khóa học..."
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            className="text-xs h-9"
          />
          <Input
            aria-label="Mô tả khóa học mới"
            placeholder="Mô tả khóa học..."
            value={newDesc}
            onChange={(e) => setNewDesc(e.target.value)}
            className="text-xs h-9"
          />
          <Button
            size="sm"
            disabled={!newTitle.trim() || createCourseMutation.isPending}
            onClick={() => createCourseMutation.mutate()}
            className="text-xs h-9"
          >
            <Plus className="mr-1.5 size-3.5" aria-hidden="true" />
            Tạo Khóa học
          </Button>
        </CardContent>
      </Card>

      <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
        <div className="relative w-full sm:w-80">
          <Search
            className="absolute left-2.5 top-2.5 size-4 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            aria-label="Tìm kiếm khóa học"
            placeholder="Tìm kiếm khóa học..."
            value={courseSearch}
            onChange={(e) => setCourseSearch(e.target.value)}
            className="pl-8 text-xs h-9"
          />
        </div>
        <div className="text-xs text-muted-foreground">
          Hiển thị {filtered.length} / {courses.length} khóa học
        </div>
      </div>

      <Card className="shadow-none">
        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-6 space-y-2">
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </div>
          ) : isCompactViewport ? (
            <div className="divide-y divide-border">
              {filtered.map((c: CourseResponse) => (
                <div key={c.id} className="p-4 space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-sm text-foreground truncate">
                        {c.title}
                      </div>
                      <div className="text-xs text-muted-foreground line-clamp-2">
                        {c.description || "Chưa có mô tả"}
                      </div>
                    </div>
                    <StatusBadge status={c.status} className="shrink-0" />
                  </div>
                  <div className="text-[11px] text-muted-foreground font-mono">
                    Ngày tạo:{" "}
                    {new Date(c.created_at).toLocaleDateString("vi-VN")}
                  </div>
                  <div className="flex flex-wrap items-center gap-2 pt-0.5">
                    <Button
                      variant={c.status === "PUBLISHED" ? "ghost" : "default"}
                      size="sm"
                      className="h-8 px-2.5 text-xs"
                      disabled={toggleCourseStatusMutation.isPending}
                      onClick={() =>
                        toggleCourseStatusMutation.mutate({
                          courseId: c.id,
                          nextStatus:
                            c.status === "PUBLISHED" ? "DRAFT" : "PUBLISHED",
                        })
                      }
                    >
                      {c.status === "PUBLISHED" ? "Chuyển nháp" : "Xuất bản"}
                    </Button>
                    <Link
                      to="/user/courses/$courseId"
                      params={{ courseId: c.id }}
                      className="flex-1"
                    >
                      <Button
                        variant="outline"
                        size="sm"
                        className="w-full h-8 px-2.5 text-xs gap-1"
                      >
                        Đề cương{" "}
                        <ExternalLink className="size-3" aria-hidden="true" />
                      </Button>
                    </Link>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => setDeletingCourse(c)}
                      className="h-8 px-2.5 text-xs text-destructive hover:text-destructive hover:bg-destructive/10"
                      aria-label={`Xóa khóa học ${c.title}`}
                    >
                      <Trash2 className="size-3.5" aria-hidden="true" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Tiêu đề Khóa học</TableHead>
                  <TableHead>Trạng thái</TableHead>
                  <TableHead>Ngày tạo</TableHead>
                  <TableHead className="text-right">Thao tác</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filtered.map((c: CourseResponse) => (
                  <TableRow key={c.id}>
                    <TableCell>
                      <div className="font-semibold text-xs text-foreground">
                        {c.title}
                      </div>
                      <div className="text-[11px] text-muted-foreground truncate max-w-md">
                        {c.description || "Chưa có mô tả"}
                      </div>
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={c.status} />
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground font-mono">
                      {new Date(c.created_at).toLocaleDateString("vi-VN")}
                    </TableCell>
                    <TableCell className="text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        <Button
                          variant={
                            c.status === "PUBLISHED" ? "ghost" : "default"
                          }
                          size="sm"
                          className="h-8 px-2.5 text-xs"
                          disabled={toggleCourseStatusMutation.isPending}
                          onClick={() =>
                            toggleCourseStatusMutation.mutate({
                              courseId: c.id,
                              nextStatus:
                                c.status === "PUBLISHED"
                                  ? "DRAFT"
                                  : "PUBLISHED",
                            })
                          }
                        >
                          {c.status === "PUBLISHED"
                            ? "Chuyển nháp"
                            : "Xuất bản"}
                        </Button>
                        <Link
                          to="/user/courses/$courseId"
                          params={{ courseId: c.id }}
                        >
                          <Button
                            variant="outline"
                            size="sm"
                            className="h-8 px-2.5 text-xs gap-1"
                          >
                            Đề cương{" "}
                            <ExternalLink
                              className="size-3"
                              aria-hidden="true"
                            />
                          </Button>
                        </Link>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setDeletingCourse(c)}
                          className="h-8 px-2 text-xs text-destructive hover:text-destructive hover:bg-destructive/10"
                          aria-label={`Xóa khóa học ${c.title}`}
                        >
                          <Trash2 className="size-3.5" aria-hidden="true" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog
        open={!!deletingCourse}
        onOpenChange={(open) => {
          if (!open) setDeletingCourse(null)
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Xác nhận xóa khóa học</DialogTitle>
            <DialogDescription className="text-xs leading-relaxed">
              Bạn có chắc muốn xóa khóa học{" "}
              <span className="font-semibold text-foreground">
                {deletingCourse?.title}
              </span>
              ? Toàn bộ bài học, lớp học, ngân hàng câu hỏi và bài kiểm tra
              thuộc khóa học này sẽ bị xóa vĩnh viễn.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDeletingCourse(null)}
              disabled={deleteCourseMutation.isPending}
            >
              Hủy
            </Button>
            <Button
              variant="destructive"
              size="sm"
              disabled={deleteCourseMutation.isPending}
              onClick={() => {
                if (deletingCourse) {
                  deleteCourseMutation.mutate(deletingCourse.id)
                }
              }}
            >
              {deleteCourseMutation.isPending
                ? "Đang xóa..."
                : "Xác nhận xóa khóa học"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

/* ========================================================================= */
/* 6. LESSON & MATERIAL MANAGEMENT (/admin/lessons)                          */
/* ========================================================================= */

function AdminLessonsManagementSection() {
  const { data: coursesData, isLoading } = useQuery({
    queryKey: ["adminCoursesList", 50],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { page: 1, page_size: 50 },
      })
      return res.data
    },
  })

  const courses = coursesData?.items ?? []

  return (
    <div className="space-y-6">
      <PageHeader title="Quản lý Bài học & Tài liệu" />
      <Card className="shadow-none">
        <CardContent className="p-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {isLoading ? (
            <Skeleton className="h-20 w-full" />
          ) : courses.length === 0 ? (
            <div className="col-span-full text-center py-8 text-xs text-muted-foreground">
              Chưa có khóa học nào. Hãy tạo khóa học trước khi thêm bài học.
            </div>
          ) : (
            courses.map((c) => (
              <div
                key={c.id}
                className="flex items-center justify-between rounded-lg border p-3.5"
              >
                <div className="min-w-0 pr-2 space-y-1">
                  <div className="text-xs font-semibold truncate">
                    {c.title}
                  </div>
                  <StatusBadge status={c.status} />
                </div>
                <Button variant="outline" size="sm" asChild className="text-xs">
                  <Link
                    to="/user/courses/$courseId"
                    params={{ courseId: c.id }}
                  >
                    Mở Bài học
                  </Link>
                </Button>
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  )
}

/* ========================================================================= */
/* 7. QUESTION BANK MANAGEMENT (/admin/question-bank)                        */
/* ========================================================================= */

function AdminQuestionBankSection() {
  const { data: coursesData } = useQuery({
    queryKey: ["adminCoursesList", 50],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { page: 1, page_size: 50 },
      })
      return res.data
    },
  })
  const firstCourseId = coursesData?.items?.[0]?.id ?? ""
  const [selectedCourseId, setSelectedCourseId] = useState<string>("")
  const activeCourseId = selectedCourseId || firstCourseId

  const { data: questionsData, isLoading } = useQuery({
    queryKey: ["adminQuestions", activeCourseId],
    queryFn: async () => {
      const res = await QuestionsService.listCourseQuestionsApiV1QuestionsGet({
        query: { course_id: activeCourseId },
      })
      return res.data
    },
    enabled: Boolean(activeCourseId),
  })

  const questions: QuestionResponse[] = questionsData?.items ?? []

  return (
    <div className="space-y-6">
      <PageHeader
        title="Ngân hàng Câu hỏi"
        actions={
          coursesData?.items && coursesData.items.length > 0 ? (
            <Select value={activeCourseId} onValueChange={setSelectedCourseId}>
              <SelectTrigger className="w-64 text-xs h-9">
                <SelectValue placeholder="Chọn Khóa học" />
              </SelectTrigger>
              <SelectContent>
                {coursesData.items.map((c) => (
                  <SelectItem key={c.id} value={c.id}>
                    {c.title}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : undefined
        }
      />

      <Card className="shadow-none">
        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-6">
              <Skeleton className="h-12 w-full" />
            </div>
          ) : questions.length === 0 ? (
            <div className="p-10 text-center text-xs text-muted-foreground">
              Chưa có câu hỏi nào cho khóa học đã chọn.
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Nội dung Câu hỏi</TableHead>
                  <TableHead>Loại</TableHead>
                  <TableHead>Độ khó</TableHead>
                  <TableHead>Điểm</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {questions.map((q: QuestionResponse) => (
                  <TableRow key={q.id}>
                    <TableCell className="text-xs font-medium max-w-md truncate">
                      {q.question_text}
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant="outline"
                        className="text-[10px] font-mono"
                      >
                        {q.question_type}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground font-mono">
                      {q.difficulty}
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {q.points}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

/* ========================================================================= */
/* 8. ASSESSMENTS MANAGEMENT (/admin/assessments)                            */
/* ========================================================================= */

function AdminAssessmentsSection() {
  const { data: coursesData } = useQuery({
    queryKey: ["adminCoursesList", 50],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { page: 1, page_size: 50 },
      })
      return res.data
    },
  })
  const firstCourseId = coursesData?.items?.[0]?.id ?? ""
  const [selectedCourseId, setSelectedCourseId] = useState<string>("")
  const activeCourseId = selectedCourseId || firstCourseId

  const { data: assessmentsData, isLoading } = useQuery({
    queryKey: ["adminAssessments", activeCourseId],
    queryFn: async () => {
      const res = await AssessmentsService.listAssessmentsApiV1AssessmentsGet({
        query: { course_id: activeCourseId },
      })
      return res.data
    },
    enabled: Boolean(activeCourseId),
  })

  const assessments: StudentAssessmentResponse[] = assessmentsData?.items ?? []

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bài kiểm tra & Đánh giá"
        actions={
          coursesData?.items && coursesData.items.length > 0 ? (
            <Select value={activeCourseId} onValueChange={setSelectedCourseId}>
              <SelectTrigger className="w-64 text-xs h-9">
                <SelectValue placeholder="Chọn Khóa học" />
              </SelectTrigger>
              <SelectContent>
                {coursesData.items.map((c) => (
                  <SelectItem key={c.id} value={c.id}>
                    {c.title}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : undefined
        }
      />

      <Card className="shadow-none">
        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-6">
              <Skeleton className="h-12 w-full" />
            </div>
          ) : assessments.length === 0 ? (
            <div className="p-10 text-center text-xs text-muted-foreground">
              Chưa có bài kiểm tra nào được cấu hình cho khóa học đã chọn.
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Tiêu đề</TableHead>
                  <TableHead>Loại</TableHead>
                  <TableHead>Trạng thái</TableHead>
                  <TableHead className="text-right">Thao tác</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {assessments.map((a: StudentAssessmentResponse) => (
                  <TableRow key={a.id}>
                    <TableCell className="text-xs font-semibold">
                      {a.title}
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline" className="text-[10px]">
                        {getAssessmentTypeLabel(a.assessment_type)}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={a.status} />
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        variant="outline"
                        size="sm"
                        asChild
                        className="h-7 px-2.5 text-xs"
                      >
                        <Link
                          to="/user/assessments/$assessmentId"
                          params={{ assessmentId: a.id }}
                        >
                          Xem chi tiết
                        </Link>
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

/* ========================================================================= */
/* 9. PLATFORM ANALYTICS (/admin/analytics)                                  */
/* ========================================================================= */

function AdminPlatformAnalyticsSection() {
  const isCompactViewport = useMediaBelow(768)
  const { data: classes, isLoading } = useQuery<TeacherClassItem[]>({
    queryKey: ["adminAllClasses"],
    queryFn: async () => {
      const data = await TeacherService.getClasses()
      return Array.isArray(data) ? data : []
    },
  })

  const classList = classes ?? []
  const totalStudents = classList.reduce(
    (sum, item) => sum + (item.student_count ?? 0),
    0,
  )

  return (
    <div className="space-y-6">
      <PageHeader
        title="Phân tích Toàn Nền tảng"
        actions={
          <Button size="sm" asChild>
            <Link to="/admin/$section" params={{ section: "classes" }}>
              Quản lý Lớp học
            </Link>
          </Button>
        }
      />
      <Card className="shadow-none">
        <CardContent className="p-6">
          {isLoading ? (
            <Skeleton className="h-24 w-full" />
          ) : classList.length === 0 ? (
            <EmptyStateCard
              icon={Layers}
              title="Chưa có dữ liệu lớp học"
              description="Tạo khóa học và lớp học để theo dõi mức độ tham gia trên toàn nền tảng."
            />
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                <span>
                  Tổng cộng{" "}
                  <strong className="text-foreground">
                    {classList.length}
                  </strong>{" "}
                  lớp học ·{" "}
                  <strong className="text-foreground">{totalStudents}</strong>{" "}
                  lượt ghi danh
                </span>
              </div>
              {isCompactViewport ? (
                <div className="divide-y divide-border rounded-lg border">
                  {classList.map((cls) => (
                    <div
                      key={cls.id}
                      className="flex items-center justify-between gap-3 px-3.5 py-2.5"
                    >
                      <div className="min-w-0">
                        <div className="text-xs font-medium text-foreground truncate">
                          {cls.name}
                        </div>
                        <div className="text-[11px] text-muted-foreground truncate">
                          {cls.course_title}
                        </div>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <StatusBadge status={cls.status} />
                        <span className="font-mono text-xs">
                          {cls.student_count}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="text-xs">Lớp học</TableHead>
                      <TableHead className="text-xs">Khóa học</TableHead>
                      <TableHead className="text-xs">Trạng thái</TableHead>
                      <TableHead className="text-right text-xs">
                        Học viên
                      </TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {classList.map((cls) => (
                      <TableRow key={cls.id}>
                        <TableCell className="text-xs font-medium">
                          {cls.name}
                        </TableCell>
                        <TableCell className="text-xs text-muted-foreground">
                          {cls.course_title}
                        </TableCell>
                        <TableCell>
                          <StatusBadge status={cls.status} />
                        </TableCell>
                        <TableCell className="text-right font-mono text-xs">
                          {cls.student_count}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

/* ========================================================================= */
/* 10. AI MONITORING (/admin/monitoring)                                     */
/* ========================================================================= */

function AdminMonitoringSection() {
  const { data: monConfig } = useQuery({
    queryKey: ["adminMonitoringConfig"],
    queryFn: () => MonitoringService.getConfig(),
  })

  return (
    <div className="space-y-6">
      <PageHeader
        title="Giám sát Quan sát AI (MediaPipe)"
        description="Quản trị ngưỡng xử lý thị giác máy tính (MediaPipe)."
        actions={
          <Button variant="outline" size="sm" asChild>
            <Link to="/admin/$section" params={{ section: "ai-configuration" }}>
              Chính sách &amp; Cấu hình AI
            </Link>
          </Button>
        }
      />

      {monConfig && (
        <div className="grid gap-4 sm:grid-cols-2 text-xs">
          <Card className="p-4 space-y-1 shadow-none">
            <div className="text-muted-foreground">MediaPipe Cục bộ</div>
            <div className="font-bold text-sm">
              {monConfig.mediapipe_enabled ? "Đang bật" : "Đang tắt"} (
              {monConfig.processing_fps} FPS)
            </div>
            <div className="text-[11px] text-muted-foreground font-mono">
              Yaw: ±{monConfig.head_yaw_threshold_degrees}° • Pitch: ±
              {monConfig.head_pitch_threshold_degrees}°
            </div>
            <div className="text-[11px] text-muted-foreground font-mono">
              Vắng mặt: {monConfig.face_absence_threshold_seconds ?? 5}s •
              Quay/lệch: {monConfig.off_screen_gaze_threshold_seconds ?? 6}s •
              Cúi đầu: {monConfig.head_down_threshold_seconds ?? 12}s • Nhắm
              mắt: {monConfig.eye_closure_threshold_seconds ?? 3}s
            </div>
          </Card>
          <Card className="p-4 space-y-1 shadow-none">
            <div className="text-muted-foreground">Chính sách Lưu trữ</div>
            <div className="font-bold text-sm">
              Tự động hết hạn sau {monConfig.retention_days} ngày
            </div>
          </Card>
        </div>
      )}
    </div>
  )
}

/* ========================================================================= */
/* 11. AI CONFIGURATION (/admin/ai-configuration)                            */
/* ========================================================================= */

function AiConfigSection() {
  const {
    data: aiConfig,
    isLoading,
    isError,
    refetch,
  } = useQuery<AdminAiPolicyConfigResponse>({
    queryKey: ["adminAiConfig"],
    queryFn: () => AdminService.getAiConfig(),
  })

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cấu hình AI"
        description="Thông số cấu hình hệ thống giám sát đang hoạt động."
      />

      {isLoading ? (
        <div className="grid gap-6 md:grid-cols-2">
          <Skeleton className="h-56 w-full" />
          <Skeleton className="h-56 w-full" />
        </div>
      ) : isError ? (
        <Card className="shadow-none">
          <CardContent className="flex flex-col items-center justify-center p-10 text-center gap-3">
            <AlertTriangle
              className="size-8 text-destructive"
              aria-hidden="true"
            />
            <div className="text-sm font-semibold">
              Không thể tải cấu hình chính sách AI đang hoạt động
            </div>
            <Button variant="outline" size="sm" onClick={() => refetch()}>
              Thử lại
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-6 md:grid-cols-2">
          <Card className="shadow-none">
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle className="text-base font-semibold">
                  Chính sách AI Giám sát Tập trung
                </CardTitle>
                <Badge variant="outline" className="text-[10px] font-mono">
                  Chính sách Khởi động
                </Badge>
              </div>
              <CardDescription className="text-xs">
                {aiConfig?.engine_mode ||
                  "MediaPipe Observational Attention Monitoring"}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="flex justify-between border-b pb-2">
                <span className="text-muted-foreground">Phạm vi AI</span>
                <span className="font-mono font-semibold">
                  Attention Monitoring Only
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">
                  Ngưỡng cảnh báo chệch hướng
                </span>
                <span className="font-mono font-semibold">
                  {aiConfig?.monitoring_attention_diverted_threshold_seconds}s
                </span>
              </div>
            </CardContent>
          </Card>

          <Card className="shadow-none">
            <CardHeader>
              <CardTitle className="text-base font-semibold">
                Giới hạn Giám sát Quan sát
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="flex justify-between border-b pb-2">
                <span className="text-muted-foreground">
                  Chu kỳ gửi tín hiệu
                </span>
                <span className="font-mono font-semibold">
                  {aiConfig?.monitoring_telemetry_throttle_seconds}s
                </span>
              </div>
              <div className="flex justify-between border-b pb-2">
                <span className="text-muted-foreground">
                  Ngưỡng cảnh báo vắng mặt
                </span>
                <span className="font-mono font-semibold">
                  {aiConfig?.monitoring_face_absence_threshold_seconds}s
                </span>
              </div>
              <div className="flex justify-between border-b pb-2">
                <span className="text-muted-foreground">MediaPipe CV</span>
                <span className="font-mono font-semibold">
                  {aiConfig?.mediapipe_enabled === false ? "Tắt" : "Bật"} (
                  {aiConfig?.mediapipe_processing_fps ?? 2} FPS)
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Thời hạn lưu trữ</span>
                <span className="font-mono font-semibold">
                  {aiConfig?.monitoring_retention_days} Ngày
                </span>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      <RuntimeMonitoringConfigCard />
    </div>
  )
}

function RuntimeMonitoringConfigCard() {
  const queryClient = useQueryClient()
  const { data: runtimeConfig, isLoading } =
    useQuery<ServerMonitoringConfigDTO>({
      queryKey: ["adminRuntimeMonitoringConfig"],
      queryFn: () => MonitoringService.getConfig(),
    })

  const [mediapipeEnabled, setMediapipeEnabled] = useState(true)
  const [processingFps, setProcessingFps] = useState("2")
  const [faceAbsenceSeconds, setFaceAbsenceSeconds] = useState("5")
  const [offScreenGazeSeconds, setOffScreenGazeSeconds] = useState("6")
  const [headDownSeconds, setHeadDownSeconds] = useState("12")
  const [eyeClosureSeconds, setEyeClosureSeconds] = useState("3")
  const [headYawDeg, setHeadYawDeg] = useState("25")
  const [headPitchDeg, setHeadPitchDeg] = useState("20")
  const [confidenceThreshold, setConfidenceThreshold] = useState("0.5")
  const [retentionDays, setRetentionDays] = useState("90")

  useEffect(() => {
    if (!runtimeConfig) return
    setMediapipeEnabled(Boolean(runtimeConfig.mediapipe_enabled))
    setProcessingFps(String(runtimeConfig.processing_fps))
    setFaceAbsenceSeconds(String(runtimeConfig.face_absence_threshold_seconds))
    setOffScreenGazeSeconds(
      String(runtimeConfig.off_screen_gaze_threshold_seconds),
    )
    setHeadDownSeconds(String(runtimeConfig.head_down_threshold_seconds ?? 12))
    setEyeClosureSeconds(
      String(runtimeConfig.eye_closure_threshold_seconds ?? 3),
    )
    setHeadYawDeg(String(runtimeConfig.head_yaw_threshold_degrees))
    setHeadPitchDeg(String(runtimeConfig.head_pitch_threshold_degrees))
    setConfidenceThreshold(String(runtimeConfig.confidence_threshold))
    setRetentionDays(String(runtimeConfig.retention_days))
  }, [runtimeConfig])

  const saveConfigMutation = useMutation({
    mutationFn: () =>
      MonitoringService.updateConfig({
        mediapipe_enabled: mediapipeEnabled,
        processing_fps: Number(processingFps),
        face_absence_threshold_seconds: Number(faceAbsenceSeconds),
        off_screen_gaze_threshold_seconds: Number(offScreenGazeSeconds),
        head_down_threshold_seconds: Number(headDownSeconds),
        eye_closure_threshold_seconds: Number(eyeClosureSeconds),
        head_yaw_threshold_degrees: Number(headYawDeg),
        head_pitch_threshold_degrees: Number(headPitchDeg),
        confidence_threshold: Number(confidenceThreshold),
        retention_days: Math.round(Number(retentionDays)),
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["adminRuntimeMonitoringConfig"], updated)
      queryClient.setQueryData(["adminMonitoringConfig"], updated)
      toast.success("Đã lưu cấu hình ngưỡng giám sát hoạt động.")
    },
    onError: (err: unknown) => {
      toast.error(
        getApiErrorMessage(err, "Không thể cập nhật cấu hình giám sát."),
      )
    },
  })

  return (
    <Card className="shadow-none">
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          Cấu hình ngưỡng giám sát hoạt động (Runtime)
        </CardTitle>
        <CardDescription className="text-xs">
          Điều chỉnh trực tiếp các ngưỡng phát hiện toàn cục áp dụng ngay qua{" "}
          <span className="font-mono">PUT /api/v1/monitoring/config</span>.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <Skeleton className="h-40 w-full" />
        ) : (
          <form
            className="space-y-4 text-xs"
            onSubmit={(e) => {
              e.preventDefault()
              saveConfigMutation.mutate()
            }}
          >
            <div className="flex items-center gap-2">
              <Checkbox
                id="runtime-mediapipe-enabled"
                checked={mediapipeEnabled}
                onCheckedChange={(checked) =>
                  setMediapipeEnabled(Boolean(checked))
                }
              />
              <Label htmlFor="runtime-mediapipe-enabled" className="text-xs">
                Bật phân tích MediaPipe CV phía trình duyệt
              </Label>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="space-y-1.5">
                <Label htmlFor="cfg-fps" className="text-xs">
                  Tốc độ xử lý (FPS: 0.2–15)
                </Label>
                <Input
                  id="cfg-fps"
                  type="number"
                  step="0.1"
                  min={0.2}
                  max={15}
                  value={processingFps}
                  onChange={(e) => setProcessingFps(e.target.value)}
                  className="h-9 text-xs font-mono"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="cfg-absence" className="text-xs">
                  Ngưỡng vắng mặt (giây)
                </Label>
                <Input
                  id="cfg-absence"
                  type="number"
                  step="0.5"
                  min={1}
                  max={300}
                  value={faceAbsenceSeconds}
                  onChange={(e) => setFaceAbsenceSeconds(e.target.value)}
                  className="h-9 text-xs font-mono"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="cfg-gaze" className="text-xs">
                  Ngưỡng quay đầu / nhìn lệch (giây)
                </Label>
                <Input
                  id="cfg-gaze"
                  type="number"
                  step="0.5"
                  min={1}
                  max={300}
                  value={offScreenGazeSeconds}
                  onChange={(e) => setOffScreenGazeSeconds(e.target.value)}
                  className="h-9 text-xs font-mono"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="cfg-head-down" className="text-xs">
                  Ngưỡng cúi đầu kéo dài (giây)
                </Label>
                <Input
                  id="cfg-head-down"
                  type="number"
                  step="0.5"
                  min={1}
                  max={300}
                  value={headDownSeconds}
                  onChange={(e) => setHeadDownSeconds(e.target.value)}
                  className="h-9 text-xs font-mono"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="cfg-eye-closure" className="text-xs">
                  Ngưỡng nhắm mắt kéo dài (giây)
                </Label>
                <Input
                  id="cfg-eye-closure"
                  type="number"
                  step="0.5"
                  min={1}
                  max={60}
                  value={eyeClosureSeconds}
                  onChange={(e) => setEyeClosureSeconds(e.target.value)}
                  className="h-9 text-xs font-mono"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="cfg-confidence" className="text-xs">
                  Ngưỡng độ tin cậy (0–1)
                </Label>
                <Input
                  id="cfg-confidence"
                  type="number"
                  step="0.05"
                  min={0}
                  max={1}
                  value={confidenceThreshold}
                  onChange={(e) => setConfidenceThreshold(e.target.value)}
                  className="h-9 text-xs font-mono"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="cfg-yaw" className="text-xs">
                  Góc quay đầu ngang (°: 5–75)
                </Label>
                <Input
                  id="cfg-yaw"
                  type="number"
                  step="1"
                  min={5}
                  max={75}
                  value={headYawDeg}
                  onChange={(e) => setHeadYawDeg(e.target.value)}
                  className="h-9 text-xs font-mono"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="cfg-pitch" className="text-xs">
                  Góc cúi/ngửa đầu (°: 5–75)
                </Label>
                <Input
                  id="cfg-pitch"
                  type="number"
                  step="1"
                  min={5}
                  max={75}
                  value={headPitchDeg}
                  onChange={(e) => setHeadPitchDeg(e.target.value)}
                  className="h-9 text-xs font-mono"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="cfg-retention" className="text-xs">
                  Thời hạn lưu trữ (ngày)
                </Label>
                <Input
                  id="cfg-retention"
                  type="number"
                  step="1"
                  min={1}
                  max={3650}
                  value={retentionDays}
                  onChange={(e) => setRetentionDays(e.target.value)}
                  className="h-9 text-xs font-mono"
                />
              </div>
            </div>
            <div className="flex justify-end pt-1">
              <Button
                type="submit"
                size="sm"
                disabled={saveConfigMutation.isPending}
              >
                {saveConfigMutation.isPending ? "Đang lưu..." : "Lưu cấu hình"}
              </Button>
            </div>
          </form>
        )}
      </CardContent>
    </Card>
  )
}

/* ========================================================================= */
/* 12. SYSTEM MONITORING (/admin/system)                                     */
/* ========================================================================= */

function SystemMonitoringSection() {
  const isCompactViewport = useMediaBelow(768)
  const {
    data: healthData,
    isLoading: isHealthLoading,
    refetch: refetchHealth,
  } = useQuery({
    queryKey: ["adminHealth"],
    queryFn: async () => {
      const res = await HealthService.getHealthApiV1HealthGet()
      return res.data
    },
  })

  const {
    data: readyData,
    isLoading: isReadyLoading,
    refetch: refetchReady,
  } = useQuery<ReadyStatusResponse | null>({
    queryKey: ["adminReady"],
    queryFn: async () => {
      try {
        const res = await HealthService.getReadyApiV1ReadyGet({
          throwOnError: false,
        })
        return (res.data as ReadyStatusResponse | undefined) ?? null
      } catch {
        return null
      }
    },
  })

  return (
    <div className="space-y-6">
      <PageHeader
        title="Giám sát Hệ thống"
        description="Kiểm tra tình trạng hoạt động thời gian thực (/health) và mức độ sẵn sàng dịch vụ phụ thuộc (/ready)."
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              refetchHealth()
              refetchReady()
            }}
            className="gap-1.5 text-xs"
          >
            <RefreshCw className="size-3.5" aria-hidden="true" /> Kiểm tra lại
          </Button>
        }
      />

      <Card className="shadow-none">
        <CardContent className="p-0">
          {isHealthLoading || isReadyLoading ? (
            <div className="p-6 space-y-2">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : isCompactViewport ? (
            <div className="divide-y divide-border">
              {(["application", "database", "redis", "storage"] as const).map(
                (key) => {
                  const comp = readyData?.components?.[key]
                  const statusVal =
                    comp?.status ||
                    (key === "application" ? healthData?.status : "UNKNOWN")
                  const compLabels: Record<string, string> = {
                    application: "Ứng dụng",
                    database: "Cơ sở dữ liệu",
                    redis: "Bộ nhớ đệm Redis",
                    storage: "Lưu trữ tệp",
                  }
                  return (
                    <div key={key} className="p-4 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-xs text-foreground">
                          {compLabels[key] || key}
                        </span>
                        <StatusBadge status={statusVal} />
                      </div>
                      <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
                        <span className="font-mono">
                          Độ trễ:{" "}
                          {typeof comp?.latency_ms === "number"
                            ? `${comp.latency_ms.toFixed(2)} ms`
                            : "Chưa có"}
                        </span>
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {comp?.message || "Đã xác minh qua kiểm tra sẵn sàng"}
                      </p>
                    </div>
                  )
                },
              )}
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Thành phần</TableHead>
                  <TableHead>Trạng thái</TableHead>
                  <TableHead>Độ trễ đo được</TableHead>
                  <TableHead>Ghi chú chẩn đoán</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(["application", "database", "redis", "storage"] as const).map(
                  (key) => {
                    const comp = readyData?.components?.[key]
                    const statusVal =
                      comp?.status ||
                      (key === "application" ? healthData?.status : "UNKNOWN")
                    const compLabels: Record<string, string> = {
                      application: "Ứng dụng",
                      database: "Cơ sở dữ liệu",
                      redis: "Bộ nhớ đệm Redis",
                      storage: "Lưu trữ tệp",
                    }
                    return (
                      <TableRow key={key}>
                        <TableCell className="font-semibold text-xs">
                          {compLabels[key] || key}
                        </TableCell>
                        <TableCell>
                          <StatusBadge status={statusVal} />
                        </TableCell>
                        <TableCell className="font-mono text-xs">
                          {typeof comp?.latency_ms === "number"
                            ? `${comp.latency_ms.toFixed(2)} ms`
                            : "Chưa có"}
                        </TableCell>
                        <TableCell className="text-xs text-muted-foreground whitespace-normal">
                          {comp?.message || "Đã xác minh qua kiểm tra sẵn sàng"}
                        </TableCell>
                      </TableRow>
                    )
                  },
                )}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

/* ========================================================================= */
/* 13. AUDIT LOGS (/admin/audit-logs)                                        */
/* ========================================================================= */

function AuditLogsSection() {
  const isCompactViewport = useMediaBelow(1024)
  const queryClient = useQueryClient()
  const [actionFilter, setActionFilter] = useState("ALL")
  const [page, setPage] = useState(1)
  const [purgeConfirmOpen, setPurgeConfirmOpen] = useState(false)
  const pageSize = 15

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["adminAuditLogs", page, actionFilter],
    queryFn: () =>
      AdminService.getAuditLogs({
        page,
        pageSize,
        action: actionFilter,
      }),
  })

  const purgeMutation = useMutation({
    mutationFn: () => AdminService.runRetentionPurge(),
    onSuccess: (summary) => {
      toast.success(
        `Đã dọn dẹp theo chính sách lưu trữ: ${summary.audit_logs_purged} nhật ký, ${summary.expired_attempts_purged} lượt hết hạn, ${summary.dropped_enrollments_purged} ghi danh đã hủy.`,
      )
      void queryClient.invalidateQueries({ queryKey: ["adminAuditLogs"] })
    },
    onError: () => {
      toast.error("Không thể thực thi dọn dẹp lưu trữ dữ liệu.")
    },
  })

  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / pageSize))

  return (
    <div className="space-y-6">
      <PageHeader
        title="Nhật ký Kiểm tra & Lưu trữ"
        actions={
          <Button
            variant="outline"
            size="sm"
            className="gap-1.5 text-xs shrink-0 bg-surface"
            disabled={purgeMutation.isPending}
            onClick={() => setPurgeConfirmOpen(true)}
          >
            <Trash2 className="size-3.5 text-destructive" aria-hidden="true" />
            {purgeMutation.isPending
              ? "Đang dọn dẹp..."
              : "Thực thi Dọn dẹp Lưu trữ"}
          </Button>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <Select
          value={actionFilter}
          onValueChange={(val) => {
            setActionFilter(val)
            setPage(1)
          }}
        >
          <SelectTrigger className="w-[240px] h-8 text-xs">
            <SelectValue placeholder="Lọc theo hành động" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="ALL">Tất cả Sự kiện</SelectItem>
            <SelectItem value="AUTH_LOGIN_SUCCESS">
              Đăng nhập Thành công
            </SelectItem>
            <SelectItem value="AUTH_LOGIN_FAILED">
              Đăng nhập Thất bại
            </SelectItem>
            <SelectItem value="AUTH_REGISTER">Đăng ký Tài khoản</SelectItem>
            <SelectItem value="AUTH_REFRESH">Làm mới Phiên</SelectItem>
            <SelectItem value="AUTH_LOGOUT">Đăng xuất</SelectItem>
            <SelectItem value="ADMIN_USER_UPDATED">
              Cập nhật Người dùng
            </SelectItem>
            <SelectItem value="ADMIN_ROLE_PERMISSIONS_UPDATED">
              Cập nhật Phân quyền
            </SelectItem>
            <SelectItem value="COURSE_CREATED">Tạo Khóa học</SelectItem>
            <SelectItem value="COURSE_UPDATED">Cập nhật Khóa học</SelectItem>
            <SelectItem value="DATA_RETENTION_PURGE">
              Dọn dẹp Lưu trữ
            </SelectItem>
          </SelectContent>
        </Select>
        <Button
          variant="ghost"
          size="sm"
          className="h-8 text-xs gap-1"
          onClick={() => void refetch()}
        >
          <RefreshCw className="size-3.5" aria-hidden="true" />
          Làm mới
        </Button>
      </div>

      <Card className="shadow-none">
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-semibold">
            Lịch sử Sự kiện Quản trị ({data?.total ?? 0})
          </CardTitle>
          <CardDescription className="text-xs">
            Thông tin nhạy cảm (mật khẩu, khóa xác thực, bí mật) luôn được ẩn tự
            động.
          </CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-6">
              <LoadingSkeletonState rows={5} />
            </div>
          ) : isError ? (
            <div className="p-6">
              <ErrorStateCard
                title="Không thể tải nhật ký kiểm tra"
                message="Vui lòng thử lại hoặc kiểm tra quyền quản trị viên."
                onRetry={() => void refetch()}
              />
            </div>
          ) : !data?.items?.length ? (
            <div className="p-6">
              <EmptyStateCard
                icon={ShieldAlert}
                title="Chưa có bản ghi phù hợp"
                description="Không tìm thấy sự kiện nào khớp với bộ lọc hiện tại."
              />
            </div>
          ) : isCompactViewport ? (
            <div className="divide-y divide-border">
              {data.items.map((item) => (
                <div key={item.id} className="p-4 space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <Badge variant="outline" className="text-[10px] font-mono">
                      {item.action}
                    </Badge>
                    <span className="font-mono text-[11px] text-muted-foreground">
                      {new Date(item.created_at).toLocaleString("vi-VN")}
                    </span>
                  </div>
                  <div className="text-xs text-foreground truncate">
                    {item.actor_email || item.actor_user_id || "Hệ thống"}
                  </div>
                  <div className="text-[11px] font-mono text-muted-foreground">
                    {item.resource_type}
                    {item.resource_id ? `:${item.resource_id.slice(0, 8)}` : ""}
                  </div>
                  {item.audit_metadata && (
                    <p className="text-[11px] text-muted-foreground font-mono break-all">
                      {JSON.stringify(item.audit_metadata)}
                    </p>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="text-xs">Thời gian</TableHead>
                  <TableHead className="text-xs">Hành động</TableHead>
                  <TableHead className="text-xs">Tác nhân</TableHead>
                  <TableHead className="text-xs">Tài nguyên</TableHead>
                  <TableHead className="text-xs">Chi tiết</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((item) => (
                  <TableRow key={item.id}>
                    <TableCell className="font-mono text-[11px] whitespace-nowrap">
                      {new Date(item.created_at).toLocaleString("vi-VN")}
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant="outline"
                        className="text-[10px] font-mono"
                      >
                        {item.action}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-xs max-w-[160px] truncate">
                      {item.actor_email || item.actor_user_id || "Hệ thống"}
                    </TableCell>
                    <TableCell className="text-xs font-mono">
                      {item.resource_type}
                      {item.resource_id
                        ? `:${item.resource_id.slice(0, 8)}`
                        : ""}
                    </TableCell>
                    <TableCell className="text-[11px] text-muted-foreground font-mono max-w-[200px] truncate">
                      {item.audit_metadata
                        ? JSON.stringify(item.audit_metadata)
                        : "—"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {totalPages > 1 && (
        <div className="flex items-center justify-end gap-2 text-xs">
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            Trang trước
          </Button>
          <span className="text-muted-foreground">
            Trang {page} / {totalPages}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
          >
            Trang sau
          </Button>
        </div>
      )}

      <Dialog open={purgeConfirmOpen} onOpenChange={setPurgeConfirmOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Xác nhận Dọn dẹp Dữ liệu Lưu trữ</DialogTitle>
            <DialogDescription>
              Thao tác này sẽ xóa vĩnh viễn nhật ký kiểm tra hết hạn, lượt làm
              bài hết hạn và các ghi danh đã hủy theo chính sách lưu trữ dữ liệu
              hiện tại. Hành động này không thể hoàn tác.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setPurgeConfirmOpen(false)}
              disabled={purgeMutation.isPending}
            >
              Hủy
            </Button>
            <Button
              variant="destructive"
              size="sm"
              disabled={purgeMutation.isPending}
              onClick={() =>
                purgeMutation.mutate(undefined, {
                  onSuccess: () => setPurgeConfirmOpen(false),
                })
              }
            >
              {purgeMutation.isPending ? "Đang dọn dẹp..." : "Xác nhận dọn dẹp"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export default AdminSuite
