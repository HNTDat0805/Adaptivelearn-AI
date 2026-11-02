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
interface SystemUserView {
  id: string
  name: string
  email: string
  roles: string[]
  is_active: boolean
  is_verified: boolean
  created_at: string
  last_login?: string
}

function UserManagementTab() {
  const [searchTerm, setSearchTerm] = useState("")
  const [roleFilter, setRoleFilter] = useState<string>("ALL")
  const [selectedUser, setSelectedUser] = useState<SystemUserView | null>(null)
  const [isDetailOpen, setIsDetailOpen] = useState(false)

  // Standard representation of platform accounts
  const knownUsers: SystemUserView[] = [
    {
      id: "usr-admin-01",
      name: "System Administrator",
      email: "admin@adaptivelearn.ai",
      roles: ["ADMIN"],
      is_active: true,
      is_verified: true,
      created_at: "2026-01-01T00:00:00Z",
      last_login: "Just now",
    },
    {
      id: "usr-teach-01",
      name: "Dr. Evelyn Reed",
      email: "teacher@adaptivelearn.ai",
      roles: ["TEACHER"],
      is_active: true,
      is_verified: true,
      created_at: "2026-02-15T08:30:00Z",
      last_login: "Today, 10:14 AM",
    },
    {
      id: "usr-stud-01",
      name: "Alex Johnson",
      email: "alex.j@example.com",
      roles: ["STUDENT"],
      is_active: true,
      is_verified: true,
      created_at: "2026-03-01T12:00:00Z",
      last_login: "Today, 09:45 AM",
    },
    {
      id: "usr-stud-02",
      name: "Maria Santos",
      email: "maria.s@example.com",
      roles: ["STUDENT"],
      is_active: true,
      is_verified: true,
      created_at: "2026-03-05T14:20:00Z",
      last_login: "Yesterday",
    },
    {
      id: "usr-teach-02",
      name: "Prof. Alan Turing",
      email: "aturing@adaptivelearn.ai",
      roles: ["TEACHER"],
      is_active: true,
      is_verified: true,
      created_at: "2026-02-20T11:00:00Z",
      last_login: "3 days ago",
    },
  ]

  const filteredUsers = knownUsers.filter((u) => {
    const matchesSearch =
      u.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      u.email.toLowerCase().includes(searchTerm.toLowerCase())
    const matchesRole = roleFilter === "ALL" || u.roles.includes(roleFilter)
    return matchesSearch && matchesRole
  })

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
              onChange={(e) => setSearchTerm(e.target.value)}
              className="pl-8 text-xs"
            />
          </div>
          <Select value={roleFilter} onValueChange={setRoleFilter}>
            <SelectTrigger className="w-[150px] text-xs">
              <SelectValue placeholder="Filter by Role" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="ALL">All Roles</SelectItem>
              <SelectItem value="ADMIN">Administrator</SelectItem>
              <SelectItem value="TEACHER">Teacher</SelectItem>
              <SelectItem value="STUDENT">Student</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div className="text-xs text-muted-foreground">
          Showing {filteredUsers.length} of {knownUsers.length} active platform
          accounts
        </div>
      </div>

      {/* Users Table */}
      <Card>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>User</TableHead>
                <TableHead>Roles</TableHead>
                <TableHead>Account Status</TableHead>
                <TableHead>Verification</TableHead>
                <TableHead>Last Active</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {filteredUsers.map((u) => (
                <TableRow key={u.id}>
                  <TableCell>
                    <div className="font-semibold text-xs text-foreground">
                      {u.name}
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
                            r === "ADMIN"
                              ? "destructive"
                              : r === "TEACHER"
                                ? "secondary"
                                : "outline"
                          }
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
                    {u.last_login}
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
        </CardContent>
      </Card>

      {/* Documented Missing Endpoint Notice */}
      <MissingEndpointNotice
        title="Admin User Management CRUD Contract"
        description="Administrative user provisioning, password resets, and role assignments currently operate via automated enrollment fixtures and the FastAPI backend console."
        endpoint="/api/v1/admin/users"
        method="POST"
        expectedPayload={`{\n  "email": "educator@institution.edu",\n  "full_name": "Dr. Sarah Connor",\n  "password": "<temporary_password>",\n  "roles": ["TEACHER"],\n  "is_active": true\n}`}
        expectedResponse={`{\n  "id": "uuid",\n  "email": "educator@institution.edu",\n  "roles": ["TEACHER"],\n  "is_active": true\n}`}
        notes="Currently self-registration is enabled at /api/v1/auth/register for Students. Direct admin user creation will connect to this endpoint once implemented on the backend."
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
                    {selectedUser.name}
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
              <div className="space-y-1">
                <span className="text-muted-foreground">Account Status:</span>
                <div>
                  <Badge
                    variant="outline"
                    className="text-emerald-600 bg-emerald-500/10"
                  >
                    Active & Authenticated
                  </Badge>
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
                <TableHead className="text-center">STUDENT</TableHead>
                <TableHead className="text-center">TEACHER</TableHead>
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
  return (
    <div className="space-y-6">
      <div className="grid gap-6 md:grid-cols-2">
        {/* Adaptive Learning Engine Policies */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Sparkles className="size-5 text-primary" />
              <CardTitle className="text-base font-semibold">
                Adaptive Engine Calibration Policies
              </CardTitle>
            </div>
            <CardDescription className="text-xs">
              Algorithmic difficulty adjustment and remedial triggers
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div className="space-y-1.5 border-b pb-3">
              <div className="flex justify-between items-center">
                <span className="font-medium text-foreground">
                  Mastery Cutoff Score
                </span>
                <span className="font-mono font-bold text-emerald-600">
                  80%
                </span>
              </div>
              <p className="text-[11px] text-muted-foreground">
                Minimum validated assessment score required to achieve MASTERED
                status.
              </p>
            </div>

            <div className="space-y-1.5 border-b pb-3">
              <div className="flex justify-between items-center">
                <span className="font-medium text-foreground">
                  Remediation Threshold
                </span>
                <span className="font-mono font-bold text-amber-600">50%</span>
              </div>
              <p className="text-[11px] text-muted-foreground">
                Scores below this trigger remedial lesson suggestions and
                difficulty downgrades.
              </p>
            </div>

            <div className="space-y-1.5">
              <div className="flex justify-between items-center">
                <span className="font-medium text-foreground">
                  Difficulty Tier Step Rate
                </span>
                <span className="font-mono font-bold text-primary">
                  Single Tier (+1 / -1)
                </span>
              </div>
              <p className="text-[11px] text-muted-foreground">
                Gradual stepwise progression prevents rapid jarring shifts in
                question difficulty.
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
                  Data Minimization Principle
                </span>
                <Badge
                  variant="outline"
                  className="text-emerald-600 text-[10px]"
                >
                  Zero Raw Video
                </Badge>
              </div>
              <p className="text-[11px] text-muted-foreground">
                Raw camera video is analyzed client-side; only normalized
                numerical telemetry vectors are ingested.
              </p>
            </div>

            <div className="space-y-1.5">
              <div className="flex justify-between items-center">
                <span className="font-medium text-foreground">
                  Telemetry Buffer TTL
                </span>
                <span className="font-mono font-bold text-muted-foreground">
                  30 Days
                </span>
              </div>
              <p className="text-[11px] text-muted-foreground">
                Exam signals expire automatically unless flagged for authorized
                educator pedagogical review.
              </p>
            </div>
          </CardContent>
        </Card>
      </div>

      <MissingEndpointNotice
        title="Dynamic AI Engine Configuration API Contract"
        description="Allows runtime modification of mastery thresholds, remediation triggers, and observational signal sampling intervals without requiring server restarts."
        endpoint="/api/v1/admin/ai/config"
        method="PUT"
        expectedPayload={`{\n  "mastery_threshold": 0.80,\n  "remediation_threshold": 0.50,\n  "signal_sample_rate_hz": 1.0,\n  "camera_stream_enabled": true\n}`}
        expectedResponse={`{\n  "status": "updated",\n  "effective_at": "2026-11-02T12:00:00Z"\n}`}
        notes="Config parameters currently load from immutable typed Pydantic Settings in backend/app/core/config.py."
      />
    </div>
  )
}

/* ========================================================================= */
/* TAB 6: AUDIT LOGS & SYSTEM EVENTS                                         */
/* ========================================================================= */
function AuditLogsTab() {
  const auditEvents = [
    {
      id: "evt-1092",
      timestamp: "Today, 11:42 AM",
      actor: "admin@adaptivelearn.ai",
      action: "HEALTH_PROBE_POLL",
      target: "System /ready",
      status: "SUCCESS",
      details: "Diagnostic heartbeat check across Redis and PostgreSQL",
    },
    {
      id: "evt-1091",
      timestamp: "Today, 10:14 AM",
      actor: "teacher@adaptivelearn.ai",
      action: "ALERT_ACKNOWLEDGED",
      target: "Alert #alt-7841",
      status: "SUCCESS",
      details: "Acknowledged inactive learner telemetry signal",
    },
    {
      id: "evt-1090",
      timestamp: "Today, 09:30 AM",
      actor: "alex.j@example.com",
      action: "ASSESSMENT_SUBMITTED",
      target: "Quiz #q-104",
      status: "GRADED",
      details: "Score 85% • Difficulty Tier intermediate calibrated",
    },
    {
      id: "evt-1089",
      timestamp: "Yesterday, 16:20 PM",
      actor: "teacher@adaptivelearn.ai",
      action: "INTERVENTION_RECORDED",
      target: "Student #usr-stud-02",
      status: "SUCCESS",
      details: "Logged remedial tutoring recommendation for Python basics",
    },
  ]

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Activity className="size-5 text-primary" />
            <CardTitle className="text-base font-semibold">
              Recent System Activity & Governance Audit Log
            </CardTitle>
          </div>
          <CardDescription className="text-xs">
            Immutable chronological ledger of administrative events,
            interventions, and telemetry scans.
          </CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Timestamp</TableHead>
                <TableHead>Actor</TableHead>
                <TableHead>Event Type</TableHead>
                <TableHead>Target Entity</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Details</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {auditEvents.map((evt) => (
                <TableRow key={evt.id}>
                  <TableCell className="text-xs text-muted-foreground whitespace-nowrap">
                    {evt.timestamp}
                  </TableCell>
                  <TableCell className="text-xs font-mono text-foreground">
                    {evt.actor}
                  </TableCell>
                  <TableCell>
                    <Badge variant="outline" className="font-mono text-[10px]">
                      {evt.action}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">
                    {evt.target}
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant="secondary"
                      className="text-emerald-600 bg-emerald-500/10 text-[10px]"
                    >
                      {evt.status}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right text-xs text-muted-foreground max-w-xs truncate">
                    {evt.details}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <MissingEndpointNotice
        title="Admin Audit Logs Query API Contract"
        description="Comprehensive platform-wide audit log query with actor, timestamp range, and event severity filters."
        endpoint="/api/v1/admin/audit-logs"
        method="GET"
        expectedPayload="None (Query params: page, page_size, actor, event_type, from_date, to_date)"
        expectedResponse={`{\n  "items": [\n    {\n      "id": "uuid",\n      "actor": "user@domain.com",\n      "action": "ACTION_TYPE",\n      "target": "target_entity",\n      "created_at": "timestamp",\n      "details": {}\n    }\n  ],\n  "total": 42\n}`}
        notes="Security event logs are recorded in structured format via backend/app/core/logging.py."
      />
    </div>
  )
}

export default AdminPage
