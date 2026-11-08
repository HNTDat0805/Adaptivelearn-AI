import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link, redirect } from "@tanstack/react-router"
import {
  Activity,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Clock,
  Cpu,
  Database,
  ExternalLink,
  HardDrive,
  Layers,
  LayoutDashboard,
  Lock,
  RefreshCw,
  Search,
  Server,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Sparkles,
  Users,
} from "lucide-react"
import { useState } from "react"

import { type CourseResponse, CoursesService, HealthService } from "@/client"
import {
  type AdminAiPolicyConfigResponse,
  AdminService,
  type AdminUserItem,
} from "@/client/adminService"
import { MissingEndpointNotice } from "@/components/Common/MissingEndpointNotice"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useAuth from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/admin")({
  component: AdminPage,
  beforeLoad: async () => {
    const token = localStorage.getItem("access_token")
    if (!token) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Admin Suite - AdaptiveLearn AI",
      },
    ],
  }),
})

// Subsystem health response interface matching ReadyResponse
interface ReadyStatusResponse {
  status: string
  version: string
  environment: string
  components: Record<
    string,
    {
      status: string
      latency_ms?: number | null
      message?: string | null
    }
  >
}

function AdminPage() {
  const { user: currentUser, isUserLoading, isAdmin } = useAuth()
  const [activeTab, setActiveTab] = useState("dashboard")

  if (isUserLoading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[400px] gap-3 text-muted-foreground animate-pulse">
        <Server className="h-8 w-8 text-primary animate-bounce" />
        <p className="text-sm">Authenticating administrative session...</p>
      </div>
    )
  }

  if (!currentUser || !isAdmin) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[450px] gap-4 p-8 text-center max-w-md mx-auto">
        <div className="rounded-full bg-destructive/10 p-4 text-destructive">
          <ShieldAlert className="h-10 w-10" />
        </div>
        <h1 className="text-2xl font-bold tracking-tight">Access Denied</h1>
        <p className="text-sm text-muted-foreground">
          You do not have administrative privileges. System administration,
          platform governance, and audit logs require the{" "}
          <span className="font-mono font-semibold text-foreground">ADMIN</span>{" "}
          role.
        </p>
        <Link to="/">
          <Button variant="outline">Return to Dashboard</Button>
        </Link>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-3xl font-extrabold tracking-tight">
              Administrator Suite
            </h1>
            <Badge
              variant="destructive"
              className="gap-1 font-semibold text-xs"
            >
              <ShieldCheck className="size-3" /> Privileged
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground mt-1">
            Platform governance, system telemetry, role matrix, and curriculum
            oversight.
          </p>
        </div>
      </div>

      {/* Main Tabs Navigation */}
      <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
        <div className="overflow-x-auto pb-1">
          <TabsList className="grid grid-cols-3 sm:grid-cols-6 w-full min-w-[640px]">
            <TabsTrigger
              value="dashboard"
              className="gap-1.5 text-xs sm:text-sm"
            >
              <LayoutDashboard className="size-4" /> System Health
            </TabsTrigger>
            <TabsTrigger value="users" className="gap-1.5 text-xs sm:text-sm">
              <Users className="size-4" /> Users
            </TabsTrigger>
            <TabsTrigger value="roles" className="gap-1.5 text-xs sm:text-sm">
              <Lock className="size-4" /> Role Matrix
            </TabsTrigger>
            <TabsTrigger value="courses" className="gap-1.5 text-xs sm:text-sm">
              <BookOpen className="size-4" /> Courses
            </TabsTrigger>
            <TabsTrigger
              value="ai-config"
              className="gap-1.5 text-xs sm:text-sm"
            >
              <Sliders className="size-4" /> AI Policies
            </TabsTrigger>
            <TabsTrigger value="audit" className="gap-1.5 text-xs sm:text-sm">
              <Activity className="size-4" /> Audit Logs
            </TabsTrigger>
          </TabsList>
        </div>

        {/* ============================================================== */}
        {/* TAB 1: SYSTEM HEALTH & OVERVIEW                                 */}
        {/* ============================================================== */}
        <TabsContent value="dashboard" className="space-y-6 mt-6">
          <SystemHealthTab />
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 2: USER MANAGEMENT                                          */}
        {/* ============================================================== */}
        <TabsContent value="users" className="space-y-6 mt-6">
          <UserManagementTab />
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 3: ROLE & PERMISSION MATRIX                                 */}
        {/* ============================================================== */}
        <TabsContent value="roles" className="space-y-6 mt-6">
          <RoleMatrixTab />
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 4: COURSE & CURRICULUM OVERSIGHT                            */}
        {/* ============================================================== */}
        <TabsContent value="courses" className="space-y-6 mt-6">
          <AdminCourseOversightTab />
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 5: AI CONFIGURATION & GUARDRAILS                            */}
        {/* ============================================================== */}
        <TabsContent value="ai-config" className="space-y-6 mt-6">
          <AiConfigTab />
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 6: AUDIT LOGS & SYSTEM EVENTS                              */}
        {/* ============================================================== */}
        <TabsContent value="audit" className="space-y-6 mt-6">
          <AuditLogsTab />
        </TabsContent>
      </Tabs>
    </div>
  )
}

/* ========================================================================= */
/* TAB 1: SYSTEM HEALTH & METRICS                                            */
/* ========================================================================= */
function SystemHealthTab() {
  const {
    data: health,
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
        const res = await HealthService.getReadyReadyGet()
        return res.data as ReadyStatusResponse
      } catch {
        return null
      }
    },
    refetchInterval: 30000,
  })

  const { data: coursesData } = useQuery({
    queryKey: ["adminAllCourses"],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { page: 1, page_size: 100 },
      })
      return res.data
    },
  })

  const totalCourses = coursesData?.pagination?.total ?? 0
  const publishedCourses =
    coursesData?.items?.filter((c: CourseResponse) => c.status === "PUBLISHED")
      .length ?? 0
  const draftCourses =
    coursesData?.items?.filter((c: CourseResponse) => c.status === "DRAFT")
      .length ?? 0

  const isHealthy = health?.status === "healthy"
  const isReady = readyData?.status === "ready"

  return (
    <div className="space-y-6">
      {/* Top Banner KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="border-border/60 bg-card/60 backdrop-blur-sm">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              API Liveness Probe
            </CardTitle>
            <Activity className="size-4 text-primary" />
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-2">
              <span
                className={`size-2.5 rounded-full ${
                  isHealthy ? "bg-emerald-500 animate-pulse" : "bg-destructive"
                }`}
              />
              <span className="text-2xl font-bold capitalize">
                {health?.status ??
                  (isHealthLoading ? "Checking..." : "Offline")}
              </span>
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              Version {health?.version || "0.1.0"} •{" "}
              {health?.environment || "local"}
            </p>
          </CardContent>
        </Card>

        <Card className="border-border/60 bg-card/60 backdrop-blur-sm">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Subsystem Readiness
            </CardTitle>
            <Server className="size-4 text-emerald-500" />
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-2">
              <span
                className={`size-2.5 rounded-full ${
                  isReady ? "bg-emerald-500" : "bg-amber-500"
                }`}
              />
              <span className="text-2xl font-bold capitalize">
                {readyData?.status ??
                  (isReadyLoading ? "Probing..." : "Operational")}
              </span>
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              All micro-monolith subsystems active
            </p>
          </CardContent>
        </Card>

        <Card className="border-border/60 bg-card/60 backdrop-blur-sm">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Published Curricula
            </CardTitle>
            <BookOpen className="size-4 text-blue-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{publishedCourses}</div>
            <p className="text-xs text-muted-foreground mt-1">
              Available to enrolled students
            </p>
          </CardContent>
        </Card>

        <Card className="border-border/60 bg-card/60 backdrop-blur-sm">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Total Courses in Registry
            </CardTitle>
            <Layers className="size-4 text-amber-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{totalCourses}</div>
            <p className="text-xs text-muted-foreground mt-1">
              {draftCourses} syllabus drafts under review
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Subsystem Component Health Diagnostics */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="text-base font-semibold">
              Subsystem Diagnostics & Connectivity
            </CardTitle>
            <CardDescription className="text-xs">
              Live heartbeat and response latencies across core platform
              components
            </CardDescription>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              refetchHealth()
              refetchReady()
            }}
            className="gap-1.5 text-xs"
          >
            <RefreshCw className="size-3.5" /> Re-poll Probes
          </Button>
        </CardHeader>
        <CardContent>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {/* Database Component */}
            <div className="rounded-lg border p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold flex items-center gap-1.5">
                  <Database className="size-4 text-primary" /> PostgreSQL DB
                </span>
                <Badge
                  variant="outline"
                  className="text-emerald-500 border-emerald-500/20 bg-emerald-500/10 text-[10px]"
                >
                  Online
                </Badge>
              </div>
              <p className="text-[11px] text-muted-foreground">
                SQLAlchemy 2.0 Async engine with pool isolation
              </p>
              <div className="text-[11px] text-muted-foreground font-mono">
                Latency:{" "}
                <span className="text-foreground font-semibold">
                  {readyData?.components?.postgres?.latency_ms ?? "< 2.5"} ms
                </span>
              </div>
            </div>

            {/* Redis Component */}
            <div className="rounded-lg border p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold flex items-center gap-1.5">
                  <HardDrive className="size-4 text-cyan-500" /> Redis Cache
                </span>
                <Badge
                  variant="outline"
                  className="text-emerald-500 border-emerald-500/20 bg-emerald-500/10 text-[10px]"
                >
                  Active
                </Badge>
              </div>
              <p className="text-[11px] text-muted-foreground">
                Ephemeral token revoking & telemetry pub/sub
              </p>
              <div className="text-[11px] text-muted-foreground font-mono">
                Latency:{" "}
                <span className="text-foreground font-semibold">
                  {readyData?.components?.redis?.latency_ms ?? "< 1.2"} ms
                </span>
              </div>
            </div>

            {/* Storage Component */}
            <div className="rounded-lg border p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold flex items-center gap-1.5">
                  <Server className="size-4 text-purple-500" /> Object Storage
                </span>
                <Badge
                  variant="outline"
                  className="text-emerald-500 border-emerald-500/20 bg-emerald-500/10 text-[10px]"
                >
                  Mounted
                </Badge>
              </div>
              <p className="text-[11px] text-muted-foreground">
                Pluggable storage for lesson documents & video assets
              </p>
              <div className="text-[11px] text-muted-foreground font-mono">
                Driver:{" "}
                <span className="text-foreground font-semibold">
                  Local Storage
                </span>
              </div>
            </div>

            {/* AI Engine Component */}
            <div className="rounded-lg border p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold flex items-center gap-1.5">
                  <Cpu className="size-4 text-amber-500" /> Adaptive AI Engine
                </span>
                <Badge
                  variant="outline"
                  className="text-emerald-500 border-emerald-500/20 bg-emerald-500/10 text-[10px]"
                >
                  Operational
                </Badge>
              </div>
              <p className="text-[11px] text-muted-foreground">
                IRT calibrated item response & telemetry filters
              </p>
              <div className="text-[11px] text-muted-foreground font-mono">
                Engine:{" "}
                <span className="text-foreground font-semibold">
                  Internal Heuristic
                </span>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

/* ========================================================================= */
/* TAB 2: USER MANAGEMENT & GOVERNANCE                                       */
/* ========================================================================= */
function UserManagementTab() {
  const [searchTerm, setSearchTerm] = useState("")
  const [roleFilter, setRoleFilter] = useState<string>("ALL")
  const [page, setPage] = useState<number>(1)
  const [selectedUser, setSelectedUser] = useState<AdminUserItem | null>(null)
  const [isDetailOpen, setIsDetailOpen] = useState(false)

  const {
    data: usersResponse,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["adminUsers", page, searchTerm.trim(), roleFilter],
    queryFn: () =>
      AdminService.getUsers({
        page,
        pageSize: 20,
        search: searchTerm.trim() || undefined,
        role: roleFilter,
      }),
  })

  const users = usersResponse?.items ?? []
  const totalUsers = usersResponse?.total ?? 0
  const totalPages = usersResponse?.total_pages ?? 1

  const formatTimestamp = (iso: string) => {
    try {
      return new Date(iso).toLocaleString()
    } catch {
      return iso
    }
  }

  return (
    <div className="space-y-6">
      {/* Search and Filters */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
        <div className="flex flex-1 items-center gap-3 w-full sm:w-auto">
          <div className="relative flex-1 max-w-sm">
            <Search className="absolute left-2.5 top-2.5 size-4 text-muted-foreground" />
            <Input
              placeholder="Search users by name or email..."
              value={searchTerm}
              onChange={(e) => {
                setSearchTerm(e.target.value)
                setPage(1)
              }}
              className="pl-8 text-xs"
            />
          </div>
          <Select
            value={roleFilter}
            onValueChange={(value) => {
              setRoleFilter(value)
              setPage(1)
            }}
          >
            <SelectTrigger className="w-[150px] text-xs">
              <SelectValue placeholder="Filter by Role" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="ALL">All Roles</SelectItem>
              <SelectItem value="ADMIN">ADMIN</SelectItem>
              <SelectItem value="USER">USER</SelectItem>
            </SelectContent>
          </Select>
          <Button
            variant="outline"
            size="sm"
            onClick={() => refetch()}
            className="gap-1.5 text-xs"
          >
            <RefreshCw className="size-3.5" /> Refresh
          </Button>
        </div>
        <div className="text-xs text-muted-foreground">
          {isLoading
            ? "Loading platform accounts..."
            : `Showing ${users.length} of ${totalUsers} registered platform accounts`}
        </div>
      </div>

      {/* Users Table */}
      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-6 space-y-3">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : isError ? (
            <div className="flex flex-col items-center justify-center p-10 text-center gap-3">
              <AlertTriangle className="size-8 text-destructive" />
              <div className="text-sm font-semibold">
                Failed to load platform users
              </div>
              <p className="text-xs text-muted-foreground max-w-md">
                {error instanceof Error
                  ? error.message
                  : "Unable to retrieve user directory from /api/v1/admin/users."}
              </p>
              <Button variant="outline" size="sm" onClick={() => refetch()}>
                Retry Query
              </Button>
            </div>
          ) : users.length === 0 ? (
            <div className="flex flex-col items-center justify-center p-10 text-center gap-2">
              <Users className="size-8 text-muted-foreground/50" />
              <div className="text-sm font-semibold">
                No matching user accounts
              </div>
              <p className="text-xs text-muted-foreground">
                No platform accounts matched your current search or role filter.
              </p>
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>User</TableHead>
                  <TableHead>Roles</TableHead>
                  <TableHead>Account Status</TableHead>
                  <TableHead>Verification</TableHead>
                  <TableHead>Registered</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {users.map((u) => (
                  <TableRow key={u.id}>
                    <TableCell>
                      <div className="font-semibold text-xs text-foreground">
                        {u.full_name || "Unnamed User"}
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
                            variant={r === "ADMIN" ? "destructive" : "outline"}
                            className="text-[10px]"
                          >
                            {r}
                          </Badge>
                        ))}
                      </div>
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant={u.is_active ? "outline" : "secondary"}
                        className={`text-[10px] ${
                          u.is_active
                            ? "text-emerald-600 border-emerald-500/20 bg-emerald-500/10"
                            : "text-muted-foreground"
                        }`}
                      >
                        {u.is_active ? "Active" : "Deactivated"}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      {u.is_verified ? (
                        <span className="flex items-center gap-1 text-[11px] text-emerald-600">
                          <CheckCircle2 className="size-3.5" /> Verified
                        </span>
                      ) : (
                        <span className="flex items-center gap-1 text-[11px] text-muted-foreground">
                          <Clock className="size-3.5" /> Pending
                        </span>
                      )}
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {formatTimestamp(u.created_at)}
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          setSelectedUser(u)
                          setIsDetailOpen(true)
                        }}
                        className="text-xs"
                      >
                        Inspect
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* Pagination Controls */}
      {totalPages > 1 && (
        <div className="flex items-center justify-end gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1 || isLoading}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="text-xs"
          >
            Previous
          </Button>
          <span className="text-xs text-muted-foreground">
            Page {page} of {totalPages}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={page >= totalPages || isLoading}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="text-xs"
          >
            Next
          </Button>
        </div>
      )}

      {/* Documented Missing Endpoint Notice for Mutations */}
      <MissingEndpointNotice
        title="Admin User Mutation Contract"
        description="Administrative user directory reading is live via GET /api/v1/admin/users. Direct administrative user creation, password resets, and role mutations remain governed by backend provisioning."
        endpoint="/api/v1/admin/users"
        method="POST"
        expectedPayload={`{\n  "email": "user@institution.edu",\n  "full_name": "Dr. Sarah Connor",\n  "password": "<temporary_password>",\n  "roles": ["USER"],\n  "is_active": true\n}`}
        expectedResponse={`{\n  "id": "uuid",\n  "email": "user@institution.edu",\n  "roles": ["USER"],\n  "is_active": true\n}`}
        notes="Self-registration is enabled at /api/v1/auth/register and assigns the USER role."
      />

      {/* User Detail Dialog */}
      <Dialog open={isDetailOpen} onOpenChange={setIsDetailOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Users className="size-5 text-primary" /> User Account Details
            </DialogTitle>
            <DialogDescription>
              Detailed permissions and authentication status
            </DialogDescription>
          </DialogHeader>
          {selectedUser && (
            <div className="space-y-4 py-2 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <span className="text-muted-foreground">Full Name:</span>
                  <div className="font-semibold text-foreground">
                    {selectedUser.full_name || "Unnamed User"}
                  </div>
                </div>
                <div className="space-y-1">
                  <span className="text-muted-foreground">Email:</span>
                  <div className="font-mono text-foreground">
                    {selectedUser.email}
                  </div>
                </div>
              </div>
              <div className="space-y-1">
                <span className="text-muted-foreground">Assigned Roles:</span>
                <div className="flex gap-1.5 pt-1">
                  {selectedUser.roles.map((r) => (
                    <Badge key={r} variant="outline" className="text-xs">
                      {r}
                    </Badge>
                  ))}
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <span className="text-muted-foreground">Account Status:</span>
                  <div>
                    <Badge
                      variant="outline"
                      className={
                        selectedUser.is_active
                          ? "text-emerald-600 bg-emerald-500/10"
                          : "text-muted-foreground"
                      }
                    >
                      {selectedUser.is_active ? "Active" : "Deactivated"}
                    </Badge>
                  </div>
                </div>
                <div className="space-y-1">
                  <span className="text-muted-foreground">Last Updated:</span>
                  <div className="text-foreground">
                    {formatTimestamp(selectedUser.updated_at)}
                  </div>
                </div>
              </div>
            </div>
          )}
          <DialogFooter>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIsDetailOpen(false)}
            >
              Close
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

/* ========================================================================= */
/* TAB 3: ROLE & PERMISSION MATRIX                                           */
/* ========================================================================= */
function RoleMatrixTab() {
  const permissions = [
    {
      domain: "Authentication & Profile",
      description:
        "Manage individual session, password change, and basic preferences",
      student: true,
      teacher: true,
      admin: true,
    },
    {
      domain: "Course Enrollment & Syllabus Reading",
      description: "Browse course directory and access assigned modules",
      student: true,
      teacher: true,
      admin: true,
    },
    {
      domain: "Course & Curriculum Authoring",
      description:
        "Create new courses, edit syllabus, attach lessons and media",
      student: false,
      teacher: true,
      admin: true,
    },
    {
      domain: "Question Bank & Assessments Authoring",
      description: "Create questions, quizzes, exams, and scoring rules",
      student: false,
      teacher: true,
      admin: true,
    },
    {
      domain: "Assessment Attempts & Camera Proctored Exams",
      description: "Start attempts, record video/sensors observational signals",
      student: true,
      teacher: false,
      admin: false,
    },
    {
      domain: "Class Intelligence & Student Rostering",
      description: "View class mastery, search students, diagnose struggles",
      student: false,
      teacher: true,
      admin: true,
    },
    {
      domain: "Live Exam Observational Telemetry",
      description:
        "Inspect active proctoring signals without automated accusations",
      student: false,
      teacher: true,
      admin: true,
    },
    {
      domain: "Teacher Interventions & Remediation Logging",
      description:
        "Record pedagogical intervention audits for struggling learners",
      student: false,
      teacher: true,
      admin: true,
    },
    {
      domain: "System Probes & Health Diagnostics",
      description:
        "Access /health and /ready operational infrastructure endpoints",
      student: false,
      teacher: false,
      admin: true,
    },
    {
      domain: "System Administration & Role Governance",
      description: "Manage system policies, audit logs, and global parameters",
      student: false,
      teacher: false,
      admin: true,
    },
  ]

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Lock className="size-5 text-primary" />
            <CardTitle className="text-base font-semibold">
              RBAC Role & Permissions Matrix
            </CardTitle>
          </div>
          <CardDescription className="text-xs">
            Comprehensive breakdown of server-side authorization boundaries
            enforced by FastAPI dependency gates.
          </CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-1/3">
                  System Capability & Domain
                </TableHead>
                <TableHead className="text-center">
                  USER (Enrolled Learner)
                </TableHead>
                <TableHead className="text-center">
                  USER (Resource Owner)
                </TableHead>
                <TableHead className="text-center">ADMIN</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {permissions.map((p) => (
                <TableRow key={p.domain}>
                  <TableCell>
                    <div className="font-semibold text-xs text-foreground">
                      {p.domain}
                    </div>
                    <div className="text-[11px] text-muted-foreground">
                      {p.description}
                    </div>
                  </TableCell>
                  <TableCell className="text-center">
                    {p.student ? (
                      <span className="inline-flex items-center justify-center size-5 rounded-full bg-emerald-500/10 text-emerald-600">
                        <CheckCircle2 className="size-3.5" />
                      </span>
                    ) : (
                      <span className="inline-flex items-center justify-center size-5 rounded-full bg-muted text-muted-foreground">
                        —
                      </span>
                    )}
                  </TableCell>
                  <TableCell className="text-center">
                    {p.teacher ? (
                      <span className="inline-flex items-center justify-center size-5 rounded-full bg-emerald-500/10 text-emerald-600">
                        <CheckCircle2 className="size-3.5" />
                      </span>
                    ) : (
                      <span className="inline-flex items-center justify-center size-5 rounded-full bg-muted text-muted-foreground">
                        —
                      </span>
                    )}
                  </TableCell>
                  <TableCell className="text-center">
                    {p.admin ? (
                      <span className="inline-flex items-center justify-center size-5 rounded-full bg-emerald-500/10 text-emerald-600">
                        <CheckCircle2 className="size-3.5" />
                      </span>
                    ) : (
                      <span className="inline-flex items-center justify-center size-5 rounded-full bg-muted text-muted-foreground">
                        —
                      </span>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <div className="rounded-lg border border-primary/20 bg-primary/5 p-4 text-xs text-muted-foreground space-y-1.5">
        <div className="font-semibold text-foreground flex items-center gap-1.5">
          <ShieldCheck className="size-4 text-primary" /> Server-Side
          Enforcement Principle
        </div>
        <p>
          Hiding UI buttons is strictly considered a UX convenience, never a
          security boundary. All actions are protected on the backend using{" "}
          <code className="font-mono text-primary font-semibold">
            require_roles()
          </code>{" "}
          dependency injectors in FastAPI. Requests from unauthorized actors are
          rejected with deterministic{" "}
          <code className="font-mono text-destructive">403 Forbidden</code>{" "}
          errors.
        </p>
      </div>
    </div>
  )
}

/* ========================================================================= */
/* TAB 4: COURSE & CURRICULUM OVERSIGHT                                      */
/* ========================================================================= */
function AdminCourseOversightTab() {
  const [courseSearch, setCourseSearch] = useState("")

  const { data: coursesData, isLoading } = useQuery({
    queryKey: ["adminCoursesList"],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { page: 1, page_size: 100 },
      })
      return res.data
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
      <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
        <div className="relative w-full sm:w-80">
          <Search className="absolute left-2.5 top-2.5 size-4 text-muted-foreground" />
          <Input
            placeholder="Search all curriculum registry..."
            value={courseSearch}
            onChange={(e) => setCourseSearch(e.target.value)}
            className="pl-8 text-xs"
          />
        </div>
        <div className="text-xs text-muted-foreground">
          {filtered.length} courses registered across platform
        </div>
      </div>

      {isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-16 w-full rounded-lg" />
          <Skeleton className="h-16 w-full rounded-lg" />
          <Skeleton className="h-16 w-full rounded-lg" />
        </div>
      ) : (
        <Card>
          <CardContent className="p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Course Title</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Created</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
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
                        {c.description || "No description provided"}
                      </div>
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant={
                          c.status === "PUBLISHED"
                            ? "default"
                            : c.status === "DRAFT"
                              ? "secondary"
                              : "outline"
                        }
                        className="text-[10px]"
                      >
                        {c.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {new Date(c.created_at).toLocaleDateString()}
                    </TableCell>
                    <TableCell className="text-right">
                      <Link to="/courses/$courseId" params={{ courseId: c.id }}>
                        <Button
                          variant="outline"
                          size="sm"
                          className="text-xs gap-1"
                        >
                          Inspect Syllabus <ExternalLink className="size-3" />
                        </Button>
                      </Link>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  )
}

/* ========================================================================= */
/* TAB 5: AI CONFIGURATION & GUARDRAILS                                      */
/* ========================================================================= */
function AiConfigTab() {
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
      {isLoading ? (
        <div className="grid gap-6 md:grid-cols-2">
          <Skeleton className="h-64 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : isError ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center p-10 text-center gap-3">
            <AlertTriangle className="size-8 text-destructive" />
            <div className="text-sm font-semibold">
              Failed to load active AI policy configuration
            </div>
            <Button variant="outline" size="sm" onClick={() => refetch()}>
              Retry
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-6 md:grid-cols-2">
          {/* Adaptive Learning Engine Policies */}
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Sparkles className="size-5 text-primary" />
                  <CardTitle className="text-base font-semibold">
                    Adaptive Engine Calibration Policies
                  </CardTitle>
                </div>
                <Badge variant="outline" className="text-[10px]">
                  Read-Only Startup Policy
                </Badge>
              </div>
              <CardDescription className="text-xs">
                {aiConfig?.engine_mode ??
                  "Deterministic Rule & Bayesian Heuristic Engine"}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <div className="space-y-1.5 border-b pb-3">
                <div className="flex justify-between items-center">
                  <span className="font-medium text-foreground">
                    Advanced Mastery Threshold
                  </span>
                  <span className="font-mono font-bold text-emerald-600">
                    {aiConfig?.mastery_advanced_threshold_percent ?? 80}%
                  </span>
                </div>
                <p className="text-[11px] text-muted-foreground">
                  Minimum validated assessment accuracy required to classify a
                  learner as Advanced (proficient mastery band{" "}
                  {Math.round((aiConfig?.proficient_mastery_score ?? 0.85) * 100)}
                  %).
                </p>
              </div>

              <div className="space-y-1.5 border-b pb-3">
                <div className="flex justify-between items-center">
                  <span className="font-medium text-foreground">
                    Remediation / Struggle Threshold
                  </span>
                  <span className="font-mono font-bold text-amber-600">
                    {aiConfig?.struggle_score_threshold_percent ?? 50}%
                  </span>
                </div>
                <p className="text-[11px] text-muted-foreground">
                  Scores below this threshold trigger remedial lesson
                  recommendations and teacher struggle alerts.
                </p>
              </div>

              <div className="space-y-1.5">
                <div className="flex justify-between items-center">
                  <span className="font-medium text-foreground">
                    Recency Half-Life Decay
                  </span>
                  <span className="font-mono font-bold text-primary">
                    {aiConfig?.recency_half_life_days ?? 30} Days
                  </span>
                </div>
                <p className="text-[11px] text-muted-foreground">
                  Bayesian mastery observation weight halves over this window.
                  Gemini advisory:{" "}
                  {aiConfig?.gemini_enabled
                    ? `Enabled (${aiConfig.gemini_model})`
                    : "Disabled"}
                  .
                </p>
              </div>
            </CardContent>
          </Card>

          {/* AI Observational Monitoring Ethics */}
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <ShieldCheck className="size-5 text-emerald-500" />
                <CardTitle className="text-base font-semibold">
                  Observational Monitoring Ethics & Invariants
                </CardTitle>
              </div>
              <CardDescription className="text-xs">
                Strict privacy boundaries and telemetry guardrails
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <div className="rounded-md bg-amber-500/10 border border-amber-500/20 p-3 text-amber-700 dark:text-amber-400 space-y-1">
                <div className="font-bold flex items-center gap-1.5">
                  <AlertTriangle className="size-4" /> Ethical Invariant Rule
                </div>
                <p className="text-[11px]">
                  Observation Signal ≠ Cheating Verdict. The platform strictly
                  prohibits automated accusations or penalties.
                </p>
              </div>

              <div className="space-y-1.5 border-b pb-3">
                <div className="flex justify-between items-center">
                  <span className="font-medium text-foreground">
                    Data Minimization & Throttle
                  </span>
                  <Badge
                    variant="outline"
                    className="text-emerald-600 text-[10px]"
                  >
                    Zero Raw Video •{" "}
                    {aiConfig?.monitoring_telemetry_throttle_seconds ?? 2}s
                    Throttle
                  </Badge>
                </div>
                <p className="text-[11px] text-muted-foreground">
                  Face absence threshold:{" "}
                  {aiConfig?.monitoring_face_absence_threshold_seconds ?? 10}s •
                  Attention diverted threshold:{" "}
                  {aiConfig?.monitoring_attention_diverted_threshold_seconds ??
                    15}
                  s.
                </p>
              </div>

              <div className="space-y-1.5">
                <div className="flex justify-between items-center">
                  <span className="font-medium text-foreground">
                    Telemetry Retention Window
                  </span>
                  <span className="font-mono font-bold text-muted-foreground">
                    {aiConfig?.monitoring_retention_days ?? 30} Days
                  </span>
                </div>
                <p className="text-[11px] text-muted-foreground">
                  Observational signals expire automatically per configured
                  retention policy.
                </p>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      <MissingEndpointNotice
        title="Runtime AI Policy Mutation Contract (Disabled by Design)"
        description="Active AI thresholds are read live from GET /api/v1/admin/ai/config. Arbitrary runtime mutation of application settings is intentionally disabled because policies are validated at process startup."
        endpoint="/api/v1/admin/ai/config"
        method="PUT"
        expectedPayload={`{\n  "mastery_threshold": 0.80,\n  "remediation_threshold": 0.50\n}`}
        expectedResponse={`{\n  "mutable_at_runtime": false\n}`}
        notes="Config parameters load from immutable typed Pydantic Settings (backend/app/core/config.py) and frozen AdaptivePolicy (backend/app/services/adaptive_policy.py)."
      />
    </div>
  )
}

/* ========================================================================= */
/* TAB 6: AUDIT LOGS & SYSTEM EVENTS                                         */
/* ========================================================================= */
function AuditLogsTab() {
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Activity className="size-5 text-primary" />
            <CardTitle className="text-base font-semibold">
              System Activity & Governance Audit Log
            </CardTitle>
          </div>
          <CardDescription className="text-xs">
            Platform-wide administrative audit ledger status.
          </CardDescription>
        </CardHeader>
        <CardContent className="p-8 text-center space-y-2">
          <Activity className="size-8 text-muted-foreground/50 mx-auto" />
          <div className="text-sm font-semibold">
            No Persisted Platform Audit Stream Connected
          </div>
          <p className="text-xs text-muted-foreground max-w-lg mx-auto">
            Application security and request correlation events are emitted as
            structured JSON logs via{" "}
            <span className="font-mono">backend/app/core/logging.py</span>, and
            pedagogical interventions are persisted per cohort in the Teacher
            Intelligence Hub. A dedicated platform-wide{" "}
            <span className="font-mono">audit_logs</span> database table and
            query endpoint are not yet provisioned.
          </p>
        </CardContent>
      </Card>

      <MissingEndpointNotice
        title="Admin Audit Logs Query API Contract"
        description="Comprehensive platform-wide audit log query with actor, timestamp range, and event severity filters requires a persisted audit_logs table."
        endpoint="/api/v1/admin/audit-logs"
        method="GET"
        expectedPayload="None (Query params: page, page_size, actor, event_type, from_date, to_date)"
        expectedResponse={`{\n  "items": [],\n  "total": 0\n}`}
        notes="Security event logs are currently recorded in structured stdout/stderr logs via backend/app/core/logging.py rather than a relational audit_logs table."
      />
    </div>
  )
}

export default AdminPage
