import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import {
  AlertTriangle,
  Bell,
  CheckCircle,
  Eye,
  GraduationCap,
  History,
  Loader2,
  Radio,
  Search,
  Sparkles,
  TrendingUp,
  Users,
  Video,
} from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"

import {
  TeacherService,
  type TeacherStudentDetailResponse,
} from "@/client/teacherService"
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
import { Progress } from "@/components/ui/progress"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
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

export const Route = createFileRoute("/_layout/teacher")({
  component: TeacherDashboardPage,
  beforeLoad: async () => {
    const token = localStorage.getItem("access_token")
    if (!token) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Teacher Intelligence Hub - AdaptiveLearn AI",
      },
    ],
  }),
})

function TeacherDashboardPage() {
  const { user: currentUser } = useAuth()
  const queryClient = useQueryClient()

  const isTeacherOrAdmin =
    currentUser?.roles?.includes("teacher") ||
    currentUser?.roles?.includes("admin") ||
    (currentUser as any)?.is_superuser

  // State
  const [selectedClassId, setSelectedClassId] = useState<string>("")
  const [activeTab, setActiveTab] = useState("overview")
  const [studentSearch, setStudentSearch] = useState("")
  const [studentPage, setStudentPage] = useState(1)
  const [wsStatus, setWsStatus] = useState<
    "connected" | "connecting" | "disconnected"
  >("disconnected")

  // Modals & Sheets
  const [selectedStudentDetail, setSelectedStudentDetail] =
    useState<TeacherStudentDetailResponse | null>(null)
  const [detailSheetOpen, setDetailSheetOpen] = useState(false)
  const [resolveAlertId, setResolveAlertId] = useState<string | null>(null)
  const [resolveNotes, setResolveNotes] = useState("")
  const [resolveDialogOpen, setResolveDialogOpen] = useState(false)

  // Intervention Modal
  const [interventionDialogOpen, setInterventionDialogOpen] = useState(false)
  const [interventionStudentId, setInterventionStudentId] = useState("")
  const [interventionAlertId, setInterventionAlertId] = useState<string | null>(
    null,
  )
  const [interventionType, setInterventionType] = useState("CONTACTED_STUDENT")
  const [interventionNotes, setInterventionNotes] = useState("")
  const [interventionAction, setInterventionAction] = useState("")

  // WebSocket Ref
  const wsRef = useRef<WebSocket | null>(null)

  // 1. Fetch Teacher Classes
  const {
    data: classes = [],
    isLoading: isClassesLoading,
    isError: isClassesError,
    refetch: refetchClasses,
  } = useQuery({
    queryKey: ["teacherClasses"],
    queryFn: TeacherService.getClasses,
    enabled: !!isTeacherOrAdmin,
  })

  // Set default selected class once loaded
  useEffect(() => {
    if (classes.length > 0 && !selectedClassId) {
      setSelectedClassId(classes[0].id)
    }
  }, [classes, selectedClassId])

  // 2. Fetch Class Overview KPIs
  const { data: dashboard, refetch: refetchDashboard } = useQuery({
    queryKey: ["teacherDashboard", selectedClassId],
    queryFn: () => TeacherService.getClassDashboard(selectedClassId),
    enabled: !!selectedClassId,
  })

  // 3. Fetch Student Roster
  const { data: studentsData } = useQuery({
    queryKey: ["teacherStudents", selectedClassId, studentPage, studentSearch],
    queryFn: () =>
      TeacherService.getClassStudents(
        selectedClassId,
        studentPage,
        10,
        studentSearch,
      ),
    enabled: !!selectedClassId,
  })

  // 4. Fetch Alerts
  const { data: alertsData, refetch: refetchAlerts } = useQuery({
    queryKey: ["teacherAlerts", selectedClassId],
    queryFn: () => TeacherService.getAlerts(selectedClassId),
    enabled: !!selectedClassId,
  })

  // 5. Fetch Live Monitoring Telemetry
  const { data: liveSessions = [] } = useQuery({
    queryKey: ["teacherLiveMonitoring", selectedClassId],
    queryFn: () => TeacherService.getLiveMonitoring(selectedClassId),
    enabled: !!selectedClassId,
    refetchInterval: 15000, // Background polling fallback
  })

  // 6. Fetch Class Analytics
  const { data: analytics } = useQuery({
    queryKey: ["teacherAnalytics", selectedClassId],
    queryFn: () => TeacherService.getClassAnalytics(selectedClassId),
    enabled: !!selectedClassId && activeTab === "analytics",
  })

  // 7. Fetch Interventions
  const { data: interventions = [], refetch: refetchInterventions } = useQuery({
    queryKey: ["teacherInterventions", selectedClassId],
    queryFn: () => TeacherService.getInterventions(selectedClassId),
    enabled: !!selectedClassId && activeTab === "interventions",
  })

  // Realtime WebSocket Connection Lifecycle
  useEffect(() => {
    if (!selectedClassId) return

    setWsStatus("connecting")
    const wsUrl = TeacherService.getWebSocketUrl(selectedClassId)
    const ws = new WebSocket(wsUrl)
    wsRef.current = ws

    let pingTimer: any = null

    ws.onopen = () => {
      setWsStatus("connected")
      // Send heartbeat ping every 25s
      pingTimer = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ping" }))
        }
      }, 25000)
    }

    ws.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data)
        if (
          payload.event === "alert_acknowledged" ||
          payload.event === "alert_resolved" ||
          payload.event === "alerts_evaluated"
        ) {
          queryClient.invalidateQueries({
            queryKey: ["teacherAlerts", selectedClassId],
          })
          queryClient.invalidateQueries({
            queryKey: ["teacherDashboard", selectedClassId],
          })
          toast.info(`Alerts updated: ${payload.event.replace("_", " ")}`)
        } else if (payload.event === "intervention_created") {
          queryClient.invalidateQueries({
            queryKey: ["teacherInterventions", selectedClassId],
          })
          queryClient.invalidateQueries({
            queryKey: ["teacherAlerts", selectedClassId],
          })
          toast.success("New intervention recorded")
        }
      } catch {
        // Silently ignore ping/pong or unparseable packets
      }
    }

    ws.onerror = () => {
      setWsStatus("disconnected")
    }

    ws.onclose = () => {
      setWsStatus("disconnected")
      if (pingTimer) clearInterval(pingTimer)
    }

    return () => {
      if (pingTimer) clearInterval(pingTimer)
      ws.close()
    }
  }, [selectedClassId, queryClient])

  // Mutations
  const evaluateMutation = useMutation({
    mutationFn: () => TeacherService.evaluateAlerts(selectedClassId),
    onSuccess: (data) => {
      toast.success(
        `Evaluated signals. Generated/updated ${data.length} alerts.`,
      )
      refetchAlerts()
      refetchDashboard()
    },
    onError: () => toast.error("Failed to evaluate class signals"),
  })

  const ackMutation = useMutation({
    mutationFn: (alertId: string) => TeacherService.acknowledgeAlert(alertId),
    onSuccess: () => {
      toast.success("Alert acknowledged")
      refetchAlerts()
      refetchDashboard()
    },
    onError: () => toast.error("Failed to acknowledge alert"),
  })

  const resolveMutation = useMutation({
    mutationFn: ({ id, notes }: { id: string; notes: string }) =>
      TeacherService.resolveAlert(id, notes),
    onSuccess: () => {
      toast.success("Alert marked resolved")
      setResolveDialogOpen(false)
      setResolveNotes("")
      setResolveAlertId(null)
      refetchAlerts()
      refetchDashboard()
    },
    onError: () => toast.error("Failed to resolve alert"),
  })

  const interventionMutation = useMutation({
    mutationFn: (payload: {
      student_id: string
      class_id: string
      intervention_type: string
      notes: string
      alert_id?: string | null
      action_taken?: string | null
    }) => TeacherService.createIntervention(payload),
    onSuccess: () => {
      toast.success("Intervention recorded successfully")
      setInterventionDialogOpen(false)
      setInterventionNotes("")
      setInterventionAction("")
      setInterventionAlertId(null)
      refetchInterventions()
      refetchAlerts()
    },
    onError: () => toast.error("Failed to record intervention"),
  })

  const handleOpenStudentDetail = async (studentId: string) => {
    try {
      const detail = await TeacherService.getStudentDetail(
        selectedClassId,
        studentId,
      )
      setSelectedStudentDetail(detail)
      setDetailSheetOpen(true)
    } catch {
      toast.error("Failed to load student diagnostic intelligence")
    }
  }

  if (currentUser && !isTeacherOrAdmin) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[400px] gap-4">
        <GraduationCap className="h-12 w-12 text-muted-foreground" />
        <h1 className="text-2xl font-bold">Access Denied</h1>
        <p className="text-muted-foreground">
          The Teacher Intelligence Hub is restricted to teachers and
          administrators.
        </p>
      </div>
    )
  }

  if (isClassesLoading) {
    return (
      <div
        data-testid="teacher-loading"
        className="flex flex-col items-center justify-center min-h-[400px] gap-3 text-muted-foreground"
      >
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
        <p className="text-sm">Loading Teacher Intelligence Hub...</p>
      </div>
    )
  }

  if (isClassesError) {
    return (
      <div
        data-testid="teacher-error"
        className="p-8 border border-destructive/30 rounded-lg text-center flex flex-col items-center justify-center gap-3 my-8"
      >
        <AlertTriangle className="h-10 w-10 text-destructive" />
        <h2 className="text-xl font-semibold">
          Unable to Load Class Intelligence
        </h2>
        <p className="text-sm text-muted-foreground max-w-md">
          An error occurred while communicating with the server. Please verify
          your network connection or try again.
        </p>
        <Button variant="outline" onClick={() => refetchClasses()}>
          Retry
        </Button>
      </div>
    )
  }

  if (classes.length === 0) {
    return (
      <div
        data-testid="teacher-empty-classes"
        className="p-8 border rounded-lg text-center flex flex-col items-center justify-center gap-3 my-8"
      >
        <GraduationCap className="h-10 w-10 text-muted-foreground" />
        <h2 className="text-xl font-semibold">No Classes Assigned</h2>
        <p className="text-sm text-muted-foreground max-w-md">
          You do not currently have any active classes assigned. Once classes
          are created and assigned to your account, live telemetry, rosters, and
          operational alerts will appear here.
        </p>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Top Header & Cohort Selection */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight flex items-center gap-2">
            <GraduationCap className="h-8 w-8 text-primary" /> Teacher
            Intelligence Hub
          </h1>
          <p className="text-muted-foreground">
            Realtime classroom analytics, observational telemetry, and
            pedagogical intervention.
          </p>
        </div>

        <div className="flex items-center gap-3">
          {/* Realtime Stream Status */}
          <Badge
            variant={wsStatus === "connected" ? "default" : "secondary"}
            className="flex items-center gap-1.5 py-1 px-2.5 font-medium"
          >
            <Radio
              className={`h-3.5 w-3.5 ${
                wsStatus === "connected"
                  ? "text-emerald-400 animate-pulse"
                  : "text-amber-400"
              }`}
            />
            {wsStatus === "connected" ? "Live Stream Active" : "Polling Mode"}
          </Badge>

          {/* Class Cohort Picker */}
          <div className="w-[240px]">
            <Select
              value={selectedClassId}
              onValueChange={(val) => {
                setSelectedClassId(val)
                setStudentPage(1)
              }}
            >
              <SelectTrigger>
                <SelectValue placeholder="Select Class Cohort" />
              </SelectTrigger>
              <SelectContent>
                {classes.map((cls) => (
                  <SelectItem key={cls.id} value={cls.id}>
                    {cls.name} ({cls.student_count} students)
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <Button
            variant="outline"
            size="sm"
            onClick={() => evaluateMutation.mutate()}
            disabled={evaluateMutation.isPending || !selectedClassId}
            className="gap-2"
          >
            <Sparkles className="h-4 w-4 text-primary" />
            Scan Signals
          </Button>
        </div>
      </div>

      {/* High-Level Class KPIs */}
      {dashboard && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
          <Card>
            <CardHeader className="p-4 pb-2">
              <CardDescription>Enrolled Students</CardDescription>
              <CardTitle className="text-2xl font-bold flex items-center justify-between">
                {dashboard.total_students}
                <Users className="h-4 w-4 text-muted-foreground" />
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 pt-0">
              <p className="text-xs text-muted-foreground">
                {dashboard.active_students} active this week
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="p-4 pb-2">
              <CardDescription>Learning Today</CardDescription>
              <CardTitle className="text-2xl font-bold text-emerald-600 dark:text-emerald-400">
                {dashboard.currently_learning_students}
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 pt-0">
              <p className="text-xs text-muted-foreground">
                Active in past 24 hours
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="p-4 pb-2">
              <CardDescription>Attention Required</CardDescription>
              <CardTitle className="text-2xl font-bold text-amber-600 dark:text-amber-400">
                {dashboard.students_requiring_attention}
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 pt-0">
              <p className="text-xs text-muted-foreground">
                {dashboard.inactive_students} inactive &gt; 7d
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="p-4 pb-2">
              <CardDescription>Average Progress</CardDescription>
              <CardTitle className="text-2xl font-bold">
                {dashboard.average_progress_percent}%
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 pt-0">
              <Progress
                value={dashboard.average_progress_percent}
                className="h-1.5"
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="p-4 pb-2">
              <CardDescription>Class Accuracy</CardDescription>
              <CardTitle className="text-2xl font-bold">
                {dashboard.average_accuracy_percent}%
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 pt-0">
              <p className="text-xs text-muted-foreground">
                Score avg: {dashboard.average_assessment_score} pts
              </p>
            </CardContent>
          </Card>

          <Card
            className={
              dashboard.active_alerts_count > 0 ? "border-amber-500/50" : ""
            }
          >
            <CardHeader className="p-4 pb-2">
              <CardDescription>Active Alerts</CardDescription>
              <CardTitle className="text-2xl font-bold text-rose-600 dark:text-rose-400 flex items-center justify-between">
                {dashboard.active_alerts_count}
                <Bell className="h-4 w-4" />
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 pt-0">
              <p className="text-xs text-muted-foreground">
                {dashboard.critical_alerts_count} critical priority
              </p>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Main Tabs Navigation */}
      <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
        <TabsList className="grid grid-cols-4 w-full max-w-xl">
          <TabsTrigger value="overview" className="gap-2">
            <Bell className="h-4 w-4" /> Alerts &amp; Live
          </TabsTrigger>
          <TabsTrigger value="roster" className="gap-2">
            <Users className="h-4 w-4" /> Student Roster
          </TabsTrigger>
          <TabsTrigger value="analytics" className="gap-2">
            <TrendingUp className="h-4 w-4" /> Analytics
          </TabsTrigger>
          <TabsTrigger value="interventions" className="gap-2">
            <History className="h-4 w-4" /> Interventions
          </TabsTrigger>
        </TabsList>

        {/* ============================================================== */}
        {/* TAB 1: ALERTS & LIVE OBSERVATIONAL MONITORING                  */}
        {/* ============================================================== */}
        <TabsContent value="overview" className="flex flex-col gap-6 mt-6">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Live Alerts Stream */}
            <div className="lg:col-span-2 flex flex-col gap-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-lg font-semibold">
                    Class Operational Alerts
                  </h2>
                  <p className="text-sm text-muted-foreground">
                    Actionable learning signals, prolonged inactivity, and
                    telemetry notifications.
                  </p>
                </div>
                <Badge variant="outline">
                  {alertsData?.items.filter((a) => a.status === "ACTIVE")
                    .length || 0}{" "}
                  Active
                </Badge>
              </div>

              {alertsData && alertsData.items.length > 0 ? (
                <div className="flex flex-col gap-3">
                  {alertsData.items.map((alert) => (
                    <Card
                      key={alert.id}
                      className={`transition-all ${
                        alert.severity === "CRITICAL"
                          ? "border-rose-500 bg-rose-50/20 dark:bg-rose-950/10"
                          : alert.severity === "HIGH"
                            ? "border-amber-500 bg-amber-50/20 dark:bg-amber-950/10"
                            : ""
                      }`}
                    >
                      <CardHeader className="p-4 pb-2">
                        <div className="flex items-start justify-between gap-4">
                          <div className="flex items-center gap-2">
                            <Badge
                              variant={
                                alert.severity === "CRITICAL" ||
                                alert.severity === "HIGH"
                                  ? "destructive"
                                  : "secondary"
                              }
                            >
                              {alert.severity}
                            </Badge>
                            <Badge variant="outline">{alert.alert_type}</Badge>
                            <span className="text-xs text-muted-foreground">
                              {new Date(alert.created_at).toLocaleTimeString(
                                [],
                                {
                                  hour: "2-digit",
                                  minute: "2-digit",
                                },
                              )}
                            </span>
                          </div>

                          <Badge
                            variant={
                              alert.status === "ACTIVE"
                                ? "default"
                                : alert.status === "ACKNOWLEDGED"
                                  ? "secondary"
                                  : "outline"
                            }
                          >
                            {alert.status}
                          </Badge>
                        </div>
                        <CardTitle className="text-base font-semibold mt-2">
                          {alert.title}
                        </CardTitle>
                      </CardHeader>
                      <CardContent className="p-4 pt-0">
                        <p className="text-sm text-muted-foreground">
                          {alert.message}
                        </p>
                        {alert.student_name && (
                          <p className="text-xs font-medium text-foreground mt-2">
                            Student: {alert.student_name}
                          </p>
                        )}
                        {alert.resolution_notes && (
                          <div className="mt-2 p-2 bg-muted rounded text-xs">
                            <span className="font-semibold">
                              Resolution Notes:
                            </span>{" "}
                            {alert.resolution_notes}
                          </div>
                        )}
                      </CardContent>
                      <CardFooter className="p-4 pt-0 flex justify-end gap-2">
                        {alert.status === "ACTIVE" && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => ackMutation.mutate(alert.id)}
                            disabled={ackMutation.isPending}
                          >
                            <CheckCircle className="h-3.5 w-3.5 mr-1" />{" "}
                            Acknowledge
                          </Button>
                        )}
                        {alert.status !== "RESOLVED" && (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => {
                              setResolveAlertId(alert.id)
                              setResolveDialogOpen(true)
                            }}
                          >
                            Resolve
                          </Button>
                        )}
                        <Button
                          size="sm"
                          onClick={() => {
                            setInterventionStudentId(alert.student_id)
                            setInterventionAlertId(alert.id)
                            setInterventionDialogOpen(true)
                          }}
                        >
                          Intervene
                        </Button>
                      </CardFooter>
                    </Card>
                  ))}
                </div>
              ) : (
                <div className="p-8 border rounded-lg flex flex-col items-center justify-center text-center gap-2">
                  <CheckCircle className="h-8 w-8 text-emerald-500" />
                  <p className="font-medium">No Active Alerts</p>
                  <p className="text-xs text-muted-foreground">
                    All students are engaged and progressing within normal
                    bounds.
                  </p>
                </div>
              )}
            </div>

            {/* Live Observational Monitoring Section */}
            <div className="flex flex-col gap-4">
              <div>
                <h2 className="text-lg font-semibold flex items-center gap-2">
                  <Video className="h-5 w-5 text-primary" /> Live Exam
                  Observability
                </h2>
                <p className="text-sm text-muted-foreground">
                  Neutral observational telemetry for exams in progress.
                </p>
              </div>

              {liveSessions.length > 0 ? (
                <div className="flex flex-col gap-3">
                  {liveSessions.map((session) => (
                    <Card key={session.session_id} className="p-4">
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-sm">
                          {session.student_name}
                        </span>
                        <Badge
                          variant={
                            session.attention_status === "REVIEW_SUGGESTED"
                              ? "destructive"
                              : "outline"
                          }
                          className="text-xs"
                        >
                          {session.attention_status === "REVIEW_SUGGESTED"
                            ? "Review Suggested"
                            : "Normal"}
                        </Badge>
                      </div>
                      <p className="text-xs text-muted-foreground mt-1">
                        Exam: {session.assessment_title}
                      </p>
                      <div className="flex items-center justify-between text-xs text-muted-foreground mt-2">
                        <span>
                          Camera: {session.camera_state.replace("camera_", "")}
                        </span>
                        <span>Anomalies: {session.recent_anomalies_count}</span>
                      </div>
                    </Card>
                  ))}
                </div>
              ) : (
                <Card className="p-6 text-center text-muted-foreground text-sm">
                  No students are currently taking proctored exams.
                </Card>
              )}
            </div>
          </div>
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 2: STUDENT STATUS ROSTER (PAGINATED & SEARCHABLE)          */}
        {/* ============================================================== */}
        <TabsContent value="roster" className="flex flex-col gap-4 mt-6">
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="relative w-full sm:w-80">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="Search students by name or email..."
                value={studentSearch}
                onChange={(e) => {
                  setStudentSearch(e.target.value)
                  setStudentPage(1)
                }}
                className="pl-8"
              />
            </div>
            <div className="text-sm text-muted-foreground">
              Total Students: {studentsData?.total || 0}
            </div>
          </div>

          <div className="border rounded-lg overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Student</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Progress</TableHead>
                  <TableHead>Accuracy</TableHead>
                  <TableHead>Difficulty Tier</TableHead>
                  <TableHead>Telemetry Marker</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {studentsData && studentsData.items.length > 0 ? (
                  studentsData.items.map((student) => (
                    <TableRow key={student.student_id}>
                      <TableCell>
                        <div className="font-medium">
                          {student.student_name}
                        </div>
                        <div className="text-xs text-muted-foreground">
                          {student.student_email}
                        </div>
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={
                            student.learning_status === "LEARNING"
                              ? "default"
                              : student.learning_status === "IDLE"
                                ? "secondary"
                                : "destructive"
                          }
                        >
                          {student.learning_status}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center gap-2">
                          <Progress
                            value={student.progress_percent}
                            className="w-16 h-2"
                          />
                          <span className="text-xs">
                            {student.progress_percent}%
                          </span>
                        </div>
                      </TableCell>
                      <TableCell>
                        {student.accuracy_percent !== null ? (
                          <span className="font-semibold">
                            {student.accuracy_percent}%
                          </span>
                        ) : (
                          <span className="text-muted-foreground text-xs">
                            No attempts
                          </span>
                        )}
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline">
                          {student.difficulty_tier}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        {student.monitoring_signal_summary ? (
                          <Badge variant="secondary" className="text-xs">
                            {student.monitoring_signal_summary}
                          </Badge>
                        ) : (
                          <span className="text-muted-foreground text-xs">
                            —
                          </span>
                        )}
                      </TableCell>
                      <TableCell className="text-right space-x-2">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() =>
                            handleOpenStudentDetail(student.student_id)
                          }
                        >
                          <Eye className="h-4 w-4 mr-1" /> Inspect
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setInterventionStudentId(student.student_id)
                            setInterventionAlertId(null)
                            setInterventionDialogOpen(true)
                          }}
                        >
                          Intervene
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))
                ) : (
                  <TableRow>
                    <TableCell
                      colSpan={7}
                      className="text-center py-6 text-muted-foreground"
                    >
                      No students found matching your criteria.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </div>

          {/* Pagination Controls */}
          {studentsData && studentsData.total_pages > 1 && (
            <div className="flex justify-between items-center mt-2">
              <span className="text-xs text-muted-foreground">
                Page {studentsData.page} of {studentsData.total_pages}
              </span>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setStudentPage((p) => Math.max(1, p - 1))}
                  disabled={studentPage <= 1}
                >
                  Previous
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    setStudentPage((p) =>
                      Math.min(studentsData.total_pages, p + 1),
                    )
                  }
                  disabled={studentPage >= studentsData.total_pages}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 3: CLASS ANALYTICS                                         */}
        {/* ============================================================== */}
        <TabsContent value="analytics" className="flex flex-col gap-6 mt-6">
          {analytics ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Mastery Overview */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-lg">
                    Class Mastery Distribution
                  </CardTitle>
                  <CardDescription>
                    Average topic mastery:{" "}
                    {Math.round(analytics.mastery.average_mastery * 100)}%
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-col gap-4">
                  <div>
                    <h4 className="text-sm font-semibold text-emerald-600 mb-2 flex items-center gap-1">
                      <CheckCircle className="h-4 w-4" /> Strong Topics
                    </h4>
                    {analytics.mastery.strong_topics.length > 0 ? (
                      <div className="flex flex-wrap gap-2">
                        {analytics.mastery.strong_topics.map((t) => (
                          <Badge key={t.topic_id} variant="secondary">
                            {t.title} ({Math.round(t.average_mastery * 100)}%)
                          </Badge>
                        ))}
                      </div>
                    ) : (
                      <p className="text-xs text-muted-foreground">
                        None identified yet.
                      </p>
                    )}
                  </div>

                  <div>
                    <h4 className="text-sm font-semibold text-amber-600 mb-2 flex items-center gap-1">
                      <AlertTriangle className="h-4 w-4" /> Remediation Focus
                      (Weak Topics)
                    </h4>
                    {analytics.mastery.weak_topics.length > 0 ? (
                      <div className="flex flex-wrap gap-2">
                        {analytics.mastery.weak_topics.map((t) => (
                          <Badge key={t.topic_id} variant="destructive">
                            {t.title} ({Math.round(t.average_mastery * 100)}%)
                          </Badge>
                        ))}
                      </div>
                    ) : (
                      <p className="text-xs text-muted-foreground">
                        No weak topics detected.
                      </p>
                    )}
                  </div>
                </CardContent>
              </Card>

              {/* Performance Section */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-lg">
                    Assessment Performance
                  </CardTitle>
                  <CardDescription>
                    Total attempts: {analytics.performance.total_attempts} |
                    Pass rate: {analytics.performance.pass_rate ?? 0}%
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="flex justify-between items-center">
                    <span className="text-sm">Average Accuracy</span>
                    <span className="font-bold text-lg">
                      {analytics.performance.average_accuracy ?? 0}%
                    </span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-sm">
                      Active Learning Days (Cohort Avg)
                    </span>
                    <span className="font-bold text-lg">
                      {analytics.engagement.active_learning_days_avg} days
                    </span>
                  </div>
                </CardContent>
              </Card>
            </div>
          ) : (
            <div className="p-8 text-center text-muted-foreground">
              Loading analytics...
            </div>
          )}
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 4: INTERVENTION HISTORY                                    */}
        {/* ============================================================== */}
        <TabsContent value="interventions" className="flex flex-col gap-4 mt-6">
          <div className="flex justify-between items-center">
            <div>
              <h2 className="text-lg font-semibold">
                Teacher Intervention Audit Log
              </h2>
              <p className="text-sm text-muted-foreground">
                Documented pedagogical actions taken to support struggling or
                inactive learners.
              </p>
            </div>
            <Button
              onClick={() => {
                setInterventionStudentId("")
                setInterventionAlertId(null)
                setInterventionDialogOpen(true)
              }}
            >
              + Record Intervention
            </Button>
          </div>

          <div className="border rounded-lg overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Date</TableHead>
                  <TableHead>Student</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Action Taken</TableHead>
                  <TableHead>Notes</TableHead>
                  <TableHead>Teacher</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {interventions.length > 0 ? (
                  interventions.map((item) => (
                    <TableRow key={item.id}>
                      <TableCell className="text-xs text-muted-foreground whitespace-nowrap">
                        {new Date(item.created_at).toLocaleDateString()}
                      </TableCell>
                      <TableCell className="font-medium">
                        {item.student_name || item.student_id}
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline">
                          {item.intervention_type}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-sm">
                        {item.action_taken || "Standard follow-up"}
                      </TableCell>
                      <TableCell className="text-sm max-w-xs truncate">
                        {item.notes}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {item.teacher_name || "Teacher"}
                      </TableCell>
                    </TableRow>
                  ))
                ) : (
                  <TableRow>
                    <TableCell
                      colSpan={6}
                      className="text-center py-6 text-muted-foreground"
                    >
                      No interventions recorded yet for this class cohort.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </div>
        </TabsContent>
      </Tabs>

      {/* ============================================================== */}
      {/* STUDENT DIAGNOSTIC INTELLIGENCE SHEET                          */}
      {/* ============================================================== */}
      <Sheet open={detailSheetOpen} onOpenChange={setDetailSheetOpen}>
        <SheetContent className="w-full sm:max-w-xl overflow-y-auto">
          {selectedStudentDetail && (
            <div className="flex flex-col gap-6 py-4">
              <SheetHeader>
                <SheetTitle className="text-2xl font-bold flex items-center justify-between">
                  {selectedStudentDetail.student_name}
                  <Badge variant="outline">
                    {selectedStudentDetail.current_difficulty_tier}
                  </Badge>
                </SheetTitle>
                <SheetDescription>
                  {selectedStudentDetail.student_email} • Class:{" "}
                  {selectedStudentDetail.class_name}
                </SheetDescription>
              </SheetHeader>

              {/* Progress & Scores */}
              <div className="grid grid-cols-2 gap-4">
                <Card className="p-4">
                  <div className="text-xs text-muted-foreground">
                    Overall Progress
                  </div>
                  <div className="text-xl font-bold mt-1">
                    {selectedStudentDetail.progress_percent}%
                  </div>
                  <div className="text-xs text-muted-foreground mt-1">
                    {selectedStudentDetail.completed_lessons} of{" "}
                    {selectedStudentDetail.total_lessons} lessons
                  </div>
                </Card>

                <Card className="p-4">
                  <div className="text-xs text-muted-foreground">
                    Assessment Accuracy
                  </div>
                  <div className="text-xl font-bold mt-1">
                    {selectedStudentDetail.accuracy_percent ?? 0}%
                  </div>
                  <div className="text-xs text-muted-foreground mt-1">
                    Pacing: {selectedStudentDetail.adaptive_pacing_state}
                  </div>
                </Card>
              </div>

              {/* Topic Mastery */}
              <div>
                <h3 className="font-semibold text-sm mb-2">
                  Topic Diagnostic Status
                </h3>
                <div className="flex flex-wrap gap-2">
                  {selectedStudentDetail.strong_topics.map((t) => (
                    <Badge
                      key={t}
                      variant="secondary"
                      className="bg-emerald-500/10 text-emerald-600"
                    >
                      Mastered: {t}
                    </Badge>
                  ))}
                  {selectedStudentDetail.weak_topics.map((t) => (
                    <Badge key={t} variant="destructive">
                      Needs Review: {t}
                    </Badge>
                  ))}
                </div>
              </div>

              {/* Recent Attempts */}
              <div>
                <h3 className="font-semibold text-sm mb-2">
                  Recent Assessment Attempts
                </h3>
                {selectedStudentDetail.attempts.length > 0 ? (
                  <div className="flex flex-col gap-2">
                    {selectedStudentDetail.attempts.slice(0, 5).map((att) => (
                      <div
                        key={att.attempt_id}
                        className="p-3 border rounded text-xs flex justify-between items-center"
                      >
                        <div>
                          <div className="font-medium">
                            {att.assessment_title}
                          </div>
                          <div className="text-muted-foreground">
                            {att.score} / {att.max_score} pts ({att.percentage}
                            %)
                          </div>
                        </div>
                        <Badge variant={att.passed ? "default" : "destructive"}>
                          {att.passed ? "Passed" : "Not Passed"}
                        </Badge>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    No attempts logged.
                  </p>
                )}
              </div>

              {/* Observational Telemetry Sessions */}
              <div>
                <h3 className="font-semibold text-sm mb-2">
                  Monitoring Telemetry History
                </h3>
                {selectedStudentDetail.monitoring_sessions.length > 0 ? (
                  <div className="flex flex-col gap-2">
                    {selectedStudentDetail.monitoring_sessions
                      .slice(0, 3)
                      .map((sess) => (
                        <div
                          key={sess.session_id}
                          className="p-3 border rounded text-xs flex justify-between items-center"
                        >
                          <div>
                            <div>Camera: {sess.camera_state}</div>
                            <div className="text-muted-foreground">
                              Signals: {sess.total_signals}
                            </div>
                          </div>
                          <Badge variant="outline">
                            {sess.anomalies_detected.length} observation markers
                          </Badge>
                        </div>
                      ))}
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    No monitoring sessions found.
                  </p>
                )}
              </div>
            </div>
          )}
        </SheetContent>
      </Sheet>

      {/* ============================================================== */}
      {/* RESOLVE ALERT DIALOG                                           */}
      {/* ============================================================== */}
      <Dialog open={resolveDialogOpen} onOpenChange={setResolveDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Resolve Alert</DialogTitle>
            <DialogDescription>
              Document the pedagogical resolution for the audit trail.
            </DialogDescription>
          </DialogHeader>
          <div className="py-4">
            <Label htmlFor="resolveNotes">Resolution Notes</Label>
            <Input
              id="resolveNotes"
              placeholder="e.g. Discussed chapter 3 with student in 1-on-1 session."
              value={resolveNotes}
              onChange={(e) => setResolveNotes(e.target.value)}
              className="mt-2"
            />
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setResolveDialogOpen(false)}
            >
              Cancel
            </Button>
            <Button
              onClick={() => {
                if (resolveAlertId) {
                  resolveMutation.mutate({
                    id: resolveAlertId,
                    notes: resolveNotes || "Resolved by teacher",
                  })
                }
              }}
              disabled={resolveMutation.isPending}
            >
              Confirm Resolution
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ============================================================== */}
      {/* CREATE INTERVENTION DIALOG                                     */}
      {/* ============================================================== */}
      <Dialog
        open={interventionDialogOpen}
        onOpenChange={setInterventionDialogOpen}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Record Pedagogical Intervention</DialogTitle>
            <DialogDescription>
              Log an intervention action against this student to track
              educational outcomes.
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-4 py-4">
            <div>
              <Label>Intervention Type</Label>
              <Select
                value={interventionType}
                onValueChange={setInterventionType}
              >
                <SelectTrigger className="mt-1">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="CONTACTED_STUDENT">
                    Direct Student Outreach
                  </SelectItem>
                  <SelectItem value="RECOMMENDED_REMEDIATION">
                    Recommended Remediation
                  </SelectItem>
                  <SelectItem value="ADJUSTED_DIFFICULTY">
                    Adjusted Learning Difficulty
                  </SelectItem>
                  <SelectItem value="REVIEWED_ALERT">
                    Reviewed Telemetry Alert
                  </SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div>
              <Label htmlFor="actionTaken">Action Taken</Label>
              <Input
                id="actionTaken"
                placeholder="e.g. Sent review guide for quadratic formulas."
                value={interventionAction}
                onChange={(e) => setInterventionAction(e.target.value)}
                className="mt-1"
              />
            </div>

            <div>
              <Label htmlFor="notes">Pedagogical Notes (Audit Required)</Label>
              <Input
                id="notes"
                placeholder="Detailed rationale and observations..."
                value={interventionNotes}
                onChange={(e) => setInterventionNotes(e.target.value)}
                className="mt-1"
              />
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setInterventionDialogOpen(false)}
            >
              Cancel
            </Button>
            <Button
              onClick={() => {
                if (!interventionStudentId) {
                  toast.error("Student ID required")
                  return
                }
                if (!interventionNotes || interventionNotes.length < 3) {
                  toast.error("Please enter descriptive notes")
                  return
                }
                interventionMutation.mutate({
                  student_id: interventionStudentId,
                  class_id: selectedClassId,
                  alert_id: interventionAlertId,
                  intervention_type: interventionType,
                  notes: interventionNotes,
                  action_taken: interventionAction || null,
                })
              }}
              disabled={interventionMutation.isPending}
            >
              Save Intervention
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
export default TeacherDashboardPage
