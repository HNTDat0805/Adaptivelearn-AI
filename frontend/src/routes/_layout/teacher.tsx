import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, redirect } from "@tanstack/react-router"
import {
  AlertTriangle,
  Bell,
  BookOpen,
  CheckCircle,
  ExternalLink,
  Eye,
  FileCheck2,
  GraduationCap,
  History,
  Layers,
  Loader2,
  Plus,
  Radio,
  Search,
  ShieldAlert,
  Sparkles,
  TrendingUp,
  Users,
  Video,
} from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"

import {
  AssessmentsService,
  type CourseResponse,
  CoursesService,
  type QuestionResponse,
  QuestionsService,
} from "@/client"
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
  const { user: currentUser, isUserLoading, isTeacherOrAdmin } = useAuth()
  const queryClient = useQueryClient()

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

  // Course & Curriculum State
  const [newCourseDialogOpen, setNewCourseDialogOpen] = useState(false)
  const [newCourseTitle, setNewCourseTitle] = useState("")
  const [newCourseDesc, setNewCourseDesc] = useState("")

  // Question Bank State
  const [newQuestionDialogOpen, setNewQuestionDialogOpen] = useState(false)
  const [newQuestionText, setNewQuestionText] = useState("")
  const [newQuestionDifficulty, setNewQuestionDifficulty] = useState("MEDIUM")
  const [newQuestionType, setNewQuestionType] = useState("SINGLE_CHOICE")
  const [opt1, setOpt1] = useState("")
  const [opt2, setOpt2] = useState("")
  const [opt3, setOpt3] = useState("")
  const [opt4, setOpt4] = useState("")
  const [correctOpt, setCorrectOpt] = useState(1)
  const [questionDifficultyFilter, setQuestionDifficultyFilter] =
    useState("ALL")

  // Assessment Creation State
  const [newAssessmentDialogOpen, setNewAssessmentDialogOpen] = useState(false)
  const [newAssessmentTitle, setNewAssessmentTitle] = useState("")
  const [newAssessmentType, setNewAssessmentType] = useState("QUIZ")
  const [newAssessmentMinutes, setNewAssessmentMinutes] = useState("30")
  const [newAssessmentPassingScore, setNewAssessmentPassingScore] =
    useState("60")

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

  // Selected class & course helpers
  const selectedClass = classes.find((c) => c.id === selectedClassId)
  const currentCourseId = selectedClass?.course_id || ""

  // 8. Fetch Teacher Courses
  const { data: teacherCoursesData, refetch: refetchCourses } = useQuery({
    queryKey: ["teacherCoursesList"],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { page: 1, page_size: 50 },
      })
      return res.data
    },
    enabled: !!isTeacherOrAdmin,
  })

  // 9. Fetch Question Bank for Current Course
  const { data: questionsData, refetch: refetchQuestions } = useQuery({
    queryKey: ["teacherCourseQuestions", currentCourseId],
    queryFn: async () => {
      if (!currentCourseId) return null
      const res =
        await QuestionsService.listCourseQuestionsApiV1QuestionsCourseCourseIdGet(
          {
            path: { course_id: currentCourseId },
          },
        )
      return res.data
    },
    enabled: !!currentCourseId && activeTab === "assessments",
  })

  // 10. Fetch Assessments for Current Class Cohort
  const { data: classAssessmentsData, refetch: refetchAssessments } = useQuery({
    queryKey: ["teacherClassAssessments", selectedClassId],
    queryFn: async () => {
      if (!selectedClassId) return null
      const res = await AssessmentsService.listAssessmentsApiV1AssessmentsGet({
        query: { class_id: selectedClassId, page: 1, page_size: 50 },
      })
      return res.data
    },
    enabled: !!selectedClassId && activeTab === "assessments",
  })

  // Mutations for Course, Question, and Assessment Creation
  const createCourseMutation = useMutation({
    mutationFn: async () => {
      return await CoursesService.createCourseApiV1CoursesPost({
        body: {
          title: newCourseTitle,
          description: newCourseDesc || null,
        },
      })
    },
    onSuccess: () => {
      toast.success("New course curriculum created")
      setNewCourseDialogOpen(false)
      setNewCourseTitle("")
      setNewCourseDesc("")
      refetchCourses()
    },
    onError: () => {
      toast.error("Failed to create course")
    },
  })

  const createQuestionMutation = useMutation({
    mutationFn: async () => {
      if (!currentCourseId) throw new Error("No course linked")
      return await QuestionsService.createQuestionApiV1QuestionsPost({
        body: {
          course_id: currentCourseId,
          question_text: newQuestionText,
          difficulty: newQuestionDifficulty as any,
          question_type: newQuestionType as any,
          points: 1.0,
          options: [
            { option_text: opt1, position: 1, is_correct: correctOpt === 1 },
            { option_text: opt2, position: 2, is_correct: correctOpt === 2 },
            ...(opt3
              ? [
                  {
                    option_text: opt3,
                    position: 3,
                    is_correct: correctOpt === 3,
                  },
                ]
              : []),
            ...(opt4
              ? [
                  {
                    option_text: opt4,
                    position: 4,
                    is_correct: correctOpt === 4,
                  },
                ]
              : []),
          ],
        },
      })
    },
    onSuccess: () => {
      toast.success("Question created in Question Bank")
      setNewQuestionDialogOpen(false)
      setNewQuestionText("")
      setOpt1("")
      setOpt2("")
      setOpt3("")
      setOpt4("")
      refetchQuestions()
    },
    onError: () => {
      toast.error("Failed to add question to bank")
    },
  })

  const createAssessmentMutation = useMutation({
    mutationFn: async () => {
      if (!currentCourseId) throw new Error("No course linked")
      return await AssessmentsService.createAssessmentApiV1AssessmentsPost({
        body: {
          course_id: currentCourseId,
          class_id: selectedClassId || null,
          title: newAssessmentTitle,
          assessment_type: newAssessmentType as any,
          time_limit_minutes: newAssessmentMinutes
            ? Number(newAssessmentMinutes)
            : null,
          passing_score_percentage: Number(newAssessmentPassingScore) || 60,
          max_attempts: 1,
        },
      })
    },
    onSuccess: () => {
      toast.success("Assessment published to class cohort")
      setNewAssessmentDialogOpen(false)
      setNewAssessmentTitle("")
      refetchAssessments()
    },
    onError: () => {
      toast.error("Failed to create assessment")
    },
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

  if (isUserLoading) {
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

  if (!currentUser || !isTeacherOrAdmin) {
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
        <div className="overflow-x-auto pb-1">
          <TabsList className="grid grid-cols-4 sm:grid-cols-7 w-full min-w-[720px]">
            <TabsTrigger value="overview" className="gap-1.5 text-xs">
              <Bell className="size-3.5" /> Overview &amp; Alerts
            </TabsTrigger>
            <TabsTrigger value="roster" className="gap-1.5 text-xs">
              <Users className="size-3.5" /> Student Roster
            </TabsTrigger>
            <TabsTrigger value="courses" className="gap-1.5 text-xs">
              <BookOpen className="size-3.5" /> Courses &amp; Content
            </TabsTrigger>
            <TabsTrigger value="assessments" className="gap-1.5 text-xs">
              <Sparkles className="size-3.5" /> Question Bank
            </TabsTrigger>
            <TabsTrigger value="analytics" className="gap-1.5 text-xs">
              <TrendingUp className="size-3.5" /> Analytics
            </TabsTrigger>
            <TabsTrigger value="monitoring" className="gap-1.5 text-xs">
              <Video className="size-3.5" /> Live Proctoring
            </TabsTrigger>
            <TabsTrigger value="interventions" className="gap-1.5 text-xs">
              <History className="size-3.5" /> Interventions
            </TabsTrigger>
          </TabsList>
        </div>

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

        {/* ============================================================== */}
        {/* TAB 5: COURSE & CURRICULUM MANAGEMENT                          */}
        {/* ============================================================== */}
        <TabsContent value="courses" className="flex flex-col gap-6 mt-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold flex items-center gap-2">
                <BookOpen className="size-5 text-primary" /> Course &amp;
                Content Management
              </h2>
              <p className="text-sm text-muted-foreground">
                Manage curricula, attach modules and multimedia lessons, and
                publish to class cohorts.
              </p>
            </div>
            <Button
              onClick={() => setNewCourseDialogOpen(true)}
              className="gap-1.5 text-xs"
            >
              <Plus className="size-4" /> Create Course Draft
            </Button>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {teacherCoursesData?.items?.map((c: CourseResponse) => (
              <Card
                key={c.id}
                className="flex flex-col justify-between border-border/70 bg-card/60"
              >
                <CardHeader className="pb-3">
                  <div className="flex items-center justify-between gap-2">
                    <Badge
                      variant={
                        c.status === "PUBLISHED" ? "default" : "secondary"
                      }
                      className="text-[10px]"
                    >
                      {c.status}
                    </Badge>
                    <span className="text-xs text-muted-foreground font-mono">
                      {new Date(c.created_at).toLocaleDateString()}
                    </span>
                  </div>
                  <CardTitle className="text-base font-bold line-clamp-1 mt-1">
                    {c.title}
                  </CardTitle>
                  <CardDescription className="text-xs line-clamp-2">
                    {c.description || "No description provided"}
                  </CardDescription>
                </CardHeader>
                <CardFooter className="pt-0 flex gap-2">
                  <Link
                    to="/courses/$courseId"
                    params={{ courseId: c.id }}
                    className="w-full"
                  >
                    <Button
                      variant="outline"
                      size="sm"
                      className="w-full text-xs gap-1"
                    >
                      Manage Syllabus <ExternalLink className="size-3" />
                    </Button>
                  </Link>
                </CardFooter>
              </Card>
            ))}
          </div>
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 6: QUESTION BANK & ASSESSMENTS                             */}
        {/* ============================================================== */}
        <TabsContent value="assessments" className="flex flex-col gap-6 mt-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold flex items-center gap-2">
                <Sparkles className="size-5 text-primary" /> Question Bank &amp;
                Assessments
              </h2>
              <p className="text-sm text-muted-foreground">
                Author calibrated items, configure timed quizzes, and manage
                assessment attempts.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setNewQuestionDialogOpen(true)}
                disabled={!currentCourseId}
                className="gap-1.5 text-xs"
              >
                <Plus className="size-3.5" /> New Question
              </Button>
              <Button
                size="sm"
                onClick={() => setNewAssessmentDialogOpen(true)}
                disabled={!currentCourseId}
                className="gap-1.5 text-xs"
              >
                <Plus className="size-3.5" /> Publish Assessment
              </Button>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            {/* Question Bank Items */}
            <Card>
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-base font-semibold flex items-center gap-2">
                    <Layers className="size-4 text-primary" /> Course Question
                    Bank
                  </CardTitle>
                  <Select
                    value={questionDifficultyFilter}
                    onValueChange={setQuestionDifficultyFilter}
                  >
                    <SelectTrigger className="w-[120px] h-8 text-xs">
                      <SelectValue placeholder="Difficulty" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="ALL">All Levels</SelectItem>
                      <SelectItem value="EASY">Easy</SelectItem>
                      <SelectItem value="MEDIUM">Medium</SelectItem>
                      <SelectItem value="HARD">Hard</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <CardDescription className="text-xs">
                  Calibrated items available for dynamic adaptive quiz
                  generation
                </CardDescription>
              </CardHeader>
              <CardContent className="p-0">
                <div className="divide-y divide-border/40 max-h-[400px] overflow-y-auto">
                  {questionsData?.items && questionsData.items.length > 0 ? (
                    questionsData.items
                      .filter(
                        (q: QuestionResponse) =>
                          questionDifficultyFilter === "ALL" ||
                          q.difficulty === questionDifficultyFilter,
                      )
                      .map((q: QuestionResponse) => (
                        <div key={q.id} className="p-3 text-xs space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium text-foreground line-clamp-1">
                              {q.question_text}
                            </span>
                            <Badge
                              variant={
                                q.difficulty === "HARD"
                                  ? "destructive"
                                  : q.difficulty === "MEDIUM"
                                    ? "secondary"
                                    : "outline"
                              }
                              className="text-[10px]"
                            >
                              {q.difficulty}
                            </Badge>
                          </div>
                          <div className="flex items-center justify-between text-muted-foreground text-[11px]">
                            <span>Type: {q.question_type}</span>
                            <span>
                              {q.options?.length || 0} Choices • {q.points} pt
                            </span>
                          </div>
                        </div>
                      ))
                  ) : (
                    <div className="p-8 text-center text-xs text-muted-foreground">
                      No question bank items found for this course. Click "New
                      Question" to create one.
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>

            {/* Class Published Assessments */}
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-base font-semibold flex items-center gap-2">
                  <FileCheck2 className="size-4 text-emerald-500" /> Active
                  Assessments &amp; Exams
                </CardTitle>
                <CardDescription className="text-xs">
                  Assignments and proctored examinations assigned to{" "}
                  {selectedClass?.name || "current cohort"}
                </CardDescription>
              </CardHeader>
              <CardContent className="p-0">
                <div className="divide-y divide-border/40 max-h-[400px] overflow-y-auto">
                  {classAssessmentsData?.items &&
                  classAssessmentsData.items.length > 0 ? (
                    classAssessmentsData.items.map((a) => (
                      <div key={a.id} className="p-3 text-xs space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-foreground">
                            {a.title}
                          </span>
                          <Badge variant="outline" className="text-[10px]">
                            {a.assessment_type}
                          </Badge>
                        </div>
                        <div className="flex items-center justify-between text-muted-foreground text-[11px]">
                          <span>
                            Duration:{" "}
                            {a.time_limit_minutes
                              ? `${a.time_limit_minutes}m`
                              : "Untimed"}
                          </span>
                          <span>Passing: {a.passing_score_percentage}%</span>
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className="p-8 text-center text-xs text-muted-foreground">
                      No assessments created for this class yet. Click "Publish
                      Assessment" to assign a quiz or exam.
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 7: LIVE OBSERVATIONAL EXAM PROCTORING                       */}
        {/* ============================================================== */}
        <TabsContent value="monitoring" className="flex flex-col gap-6 mt-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold flex items-center gap-2">
                <Video className="size-5 text-primary" /> Live Observational
                Proctoring
              </h2>
              <p className="text-sm text-muted-foreground">
                Real-time observational telemetry and focus state monitoring for
                exams in progress.
              </p>
            </div>
            <Badge
              variant={wsStatus === "connected" ? "default" : "secondary"}
              className="flex items-center gap-1.5 py-1 px-3 text-xs"
            >
              <Radio
                className={`size-3.5 ${
                  wsStatus === "connected"
                    ? "text-emerald-400 animate-pulse"
                    : "text-amber-400"
                }`}
              />
              {wsStatus === "connected" ? "WebSocket Active" : "Polling Stream"}
            </Badge>
          </div>

          {/* Ethics Banner */}
          <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-800 dark:text-amber-300 space-y-1.5">
            <div className="font-bold flex items-center gap-1.5 text-sm">
              <ShieldAlert className="size-4" /> Observational Telemetry
              Governance Invariant
            </div>
            <p className="text-[11px] leading-relaxed">
              Observation Signal ≠ Cheating Verdict. Under Phase 09 and Phase 10
              Governance, proctoring telemetry (camera state, face presence,
              gaze orientation) provides purely evidentiary telemetry for
              teacher review. The system strictly prohibits automated
              accusations, penalties, or failing grades.
            </p>
          </div>

          {/* Active Sessions Grid */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {liveSessions.length > 0 ? (
              liveSessions.map((session) => (
                <Card
                  key={session.session_id}
                  className="p-4 space-y-3 border-border/80"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h4 className="font-semibold text-sm text-foreground">
                        {session.student_name}
                      </h4>
                      <p className="text-xs text-muted-foreground">
                        Exam: {session.assessment_title}
                      </p>
                    </div>
                    <Badge
                      variant={
                        session.attention_status === "REVIEW_SUGGESTED"
                          ? "destructive"
                          : "outline"
                      }
                      className="text-[10px]"
                    >
                      {session.attention_status === "REVIEW_SUGGESTED"
                        ? "Review Suggested"
                        : "Normal Stream"}
                    </Badge>
                  </div>

                  <div className="rounded bg-muted/60 p-2.5 space-y-1.5 text-xs">
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">
                        Camera Status:
                      </span>
                      <span className="font-mono font-medium text-foreground">
                        {session.camera_state.replace("camera_", "")}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">
                        Recent Signal Anomalies:
                      </span>
                      <span className="font-mono font-bold text-foreground">
                        {session.recent_anomalies_count}
                      </span>
                    </div>
                    {session.latest_signal_type && (
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">
                          Latest Marker:
                        </span>
                        <span className="font-mono text-primary text-[11px]">
                          {session.latest_signal_type}
                        </span>
                      </div>
                    )}
                  </div>

                  <Button
                    variant="outline"
                    size="sm"
                    className="w-full text-xs"
                    onClick={() => handleOpenStudentDetail(session.student_id)}
                  >
                    <Eye className="size-3.5 mr-1.5" /> Inspect Learner
                    Telemetry
                  </Button>
                </Card>
              ))
            ) : (
              <Card className="col-span-full p-8 text-center text-muted-foreground space-y-2">
                <Video className="size-8 mx-auto text-muted-foreground/60" />
                <p className="text-sm font-medium">No Proctored Exams Active</p>
                <p className="text-xs text-muted-foreground">
                  When students start taking timed proctored examinations, live
                  camera and observational telemetry streams will appear here in
                  real-time.
                </p>
              </Card>
            )}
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

      {/* ============================================================== */}
      {/* CREATE COURSE DIALOG                                           */}
      {/* ============================================================== */}
      <Dialog open={newCourseDialogOpen} onOpenChange={setNewCourseDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <BookOpen className="size-5 text-primary" /> Create Course Draft
            </DialogTitle>
            <DialogDescription>
              Create a new course curriculum syllabus.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-3 text-xs">
            <div className="space-y-1.5">
              <Label htmlFor="courseTitle">Course Title</Label>
              <Input
                id="courseTitle"
                placeholder="e.g. Advanced Calculus & Differential Equations"
                value={newCourseTitle}
                onChange={(e) => setNewCourseTitle(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="courseDesc">
                Description / Syllabus Overview
              </Label>
              <Input
                id="courseDesc"
                placeholder="Outline course learning objectives..."
                value={newCourseDesc}
                onChange={(e) => setNewCourseDesc(e.target.value)}
              />
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setNewCourseDialogOpen(false)}
            >
              Cancel
            </Button>
            <Button
              onClick={() => {
                if (!newCourseTitle.trim()) {
                  toast.error("Please enter a course title")
                  return
                }
                createCourseMutation.mutate()
              }}
              disabled={createCourseMutation.isPending}
            >
              Create Course
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ============================================================== */}
      {/* CREATE QUESTION BANK ITEM DIALOG                               */}
      {/* ============================================================== */}
      <Dialog
        open={newQuestionDialogOpen}
        onOpenChange={setNewQuestionDialogOpen}
      >
        <DialogContent className="sm:max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Sparkles className="size-5 text-primary" /> Add Item to Question
              Bank
            </DialogTitle>
            <DialogDescription>
              Author a calibrated assessment question item with multiple
              choices.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 py-3 text-xs">
            <div className="space-y-1.5">
              <Label htmlFor="qText">Question Prompt / Stem</Label>
              <Input
                id="qText"
                placeholder="What is the derivative of sin(x) with respect to x?"
                value={newQuestionText}
                onChange={(e) => setNewQuestionText(e.target.value)}
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Difficulty Tier</Label>
                <Select
                  value={newQuestionDifficulty}
                  onValueChange={setNewQuestionDifficulty}
                >
                  <SelectTrigger className="h-8 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="EASY">Easy</SelectItem>
                    <SelectItem value="MEDIUM">Medium</SelectItem>
                    <SelectItem value="HARD">Hard</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-1.5">
                <Label>Question Type</Label>
                <Select
                  value={newQuestionType}
                  onValueChange={setNewQuestionType}
                >
                  <SelectTrigger className="h-8 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="SINGLE_CHOICE">Single Choice</SelectItem>
                    <SelectItem value="MULTIPLE_CHOICE">
                      Multiple Choice
                    </SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className="space-y-2 pt-2 border-t">
              <Label className="font-semibold text-foreground">
                Answer Options
              </Label>
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <Input
                    placeholder="Option 1 (e.g. cos(x))"
                    value={opt1}
                    onChange={(e) => setOpt1(e.target.value)}
                    className="text-xs"
                  />
                  <Button
                    type="button"
                    variant={correctOpt === 1 ? "default" : "outline"}
                    size="sm"
                    onClick={() => setCorrectOpt(1)}
                    className="text-xs shrink-0"
                  >
                    {correctOpt === 1 ? "Correct" : "Mark Correct"}
                  </Button>
                </div>
                <div className="flex items-center gap-2">
                  <Input
                    placeholder="Option 2 (e.g. -cos(x))"
                    value={opt2}
                    onChange={(e) => setOpt2(e.target.value)}
                    className="text-xs"
                  />
                  <Button
                    type="button"
                    variant={correctOpt === 2 ? "default" : "outline"}
                    size="sm"
                    onClick={() => setCorrectOpt(2)}
                    className="text-xs shrink-0"
                  >
                    {correctOpt === 2 ? "Correct" : "Mark Correct"}
                  </Button>
                </div>
                <div className="flex items-center gap-2">
                  <Input
                    placeholder="Option 3 (optional)"
                    value={opt3}
                    onChange={(e) => setOpt3(e.target.value)}
                    className="text-xs"
                  />
                  <Button
                    type="button"
                    variant={correctOpt === 3 ? "default" : "outline"}
                    size="sm"
                    onClick={() => setCorrectOpt(3)}
                    className="text-xs shrink-0"
                  >
                    {correctOpt === 3 ? "Correct" : "Mark Correct"}
                  </Button>
                </div>
                <div className="flex items-center gap-2">
                  <Input
                    placeholder="Option 4 (optional)"
                    value={opt4}
                    onChange={(e) => setOpt4(e.target.value)}
                    className="text-xs"
                  />
                  <Button
                    type="button"
                    variant={correctOpt === 4 ? "default" : "outline"}
                    size="sm"
                    onClick={() => setCorrectOpt(4)}
                    className="text-xs shrink-0"
                  >
                    {correctOpt === 4 ? "Correct" : "Mark Correct"}
                  </Button>
                </div>
              </div>
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setNewQuestionDialogOpen(false)}
            >
              Cancel
            </Button>
            <Button
              onClick={() => {
                if (!newQuestionText.trim() || !opt1.trim() || !opt2.trim()) {
                  toast.error(
                    "Please enter question stem and at least 2 choices",
                  )
                  return
                }
                createQuestionMutation.mutate()
              }}
              disabled={createQuestionMutation.isPending}
            >
              Save Question Item
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ============================================================== */}
      {/* PUBLISH ASSESSMENT DIALOG                                      */}
      {/* ============================================================== */}
      <Dialog
        open={newAssessmentDialogOpen}
        onOpenChange={setNewAssessmentDialogOpen}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <FileCheck2 className="size-5 text-primary" /> Publish Assessment
            </DialogTitle>
            <DialogDescription>
              Assign a quiz or examination to{" "}
              {selectedClass?.name || "current cohort"}.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 py-3 text-xs">
            <div className="space-y-1.5">
              <Label htmlFor="assTitle">Assessment Title</Label>
              <Input
                id="assTitle"
                placeholder="e.g. Midterm Comprehensive Quiz"
                value={newAssessmentTitle}
                onChange={(e) => setNewAssessmentTitle(e.target.value)}
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Type</Label>
                <Select
                  value={newAssessmentType}
                  onValueChange={setNewAssessmentType}
                >
                  <SelectTrigger className="h-8 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="QUIZ">Quiz</SelectItem>
                    <SelectItem value="ASSIGNMENT">Assignment</SelectItem>
                    <SelectItem value="EXAM">Proctored Exam</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="assDuration">Time Limit (mins)</Label>
                <Input
                  id="assDuration"
                  type="number"
                  placeholder="30"
                  value={newAssessmentMinutes}
                  onChange={(e) => setNewAssessmentMinutes(e.target.value)}
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="assPassing">Passing Score (%)</Label>
              <Input
                id="assPassing"
                type="number"
                placeholder="60"
                value={newAssessmentPassingScore}
                onChange={(e) => setNewAssessmentPassingScore(e.target.value)}
              />
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setNewAssessmentDialogOpen(false)}
            >
              Cancel
            </Button>
            <Button
              onClick={() => {
                if (!newAssessmentTitle.trim()) {
                  toast.error("Please enter an assessment title")
                  return
                }
                createAssessmentMutation.mutate()
              }}
              disabled={createAssessmentMutation.isPending}
            >
              Publish to Cohort
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
export default TeacherDashboardPage
