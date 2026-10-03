import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  AlertCircle,
  Award,
  Calendar,
  Clock,
  ExternalLink,
  Flame,
  GraduationCap,
  Target,
  TrendingUp,
} from "lucide-react"
import { useState } from "react"

import {
  type AssessmentAccuracyItem,
  type AssessmentResponseTimeItem,
  type CourseMasteryItem,
  type DailyActivityItem,
  type ScoreTrendItem,
  StudentService,
} from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

export const Route = createFileRoute("/_layout/analytics")({
  component: StudentAnalyticsPage,
  head: () => ({
    meta: [
      {
        title: "Learning Analytics - AdaptiveLearn AI",
      },
    ],
  }),
})

type TimeRangeOption = "all" | "7d" | "30d" | "90d"

function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) {
    return "Unavailable"
  }
  const totalSecs = Math.round(seconds)
  if (totalSecs < 60) {
    return `${totalSecs}s`
  }
  const mins = Math.floor(totalSecs / 60)
  const remainingSecs = totalSecs % 60
  if (remainingSecs === 0) {
    return `${mins}m`
  }
  return `${mins}m ${remainingSecs}s`
}

function getMasteryBadge(level: string) {
  switch (level.toUpperCase()) {
    case "MASTERED":
      return (
        <Badge className="bg-emerald-500/10 text-emerald-600 border-emerald-500/20">
          Mastered
        </Badge>
      )
    case "PROFICIENT":
      return (
        <Badge className="bg-blue-500/10 text-blue-600 border-blue-500/20">
          Proficient
        </Badge>
      )
    case "COMPETENT":
      return (
        <Badge className="bg-indigo-500/10 text-indigo-600 border-indigo-500/20">
          Competent
        </Badge>
      )
    case "BEGINNER":
      return (
        <Badge className="bg-amber-500/10 text-amber-600 border-amber-500/20">
          Beginner
        </Badge>
      )
    default:
      return (
        <Badge variant="outline" className="text-muted-foreground">
          Not Started
        </Badge>
      )
  }
}

function StudentAnalyticsPage() {
  const [timeRange, setTimeRange] = useState<TimeRangeOption>("all")

  const { data: analytics, isLoading } = useQuery({
    queryKey: ["studentAnalytics", timeRange],
    queryFn: async () => {
      const res =
        await StudentService.getStudentAnalyticsApiV1StudentAnalyticsGet({
          query: { time_range: timeRange },
        })
      return res.data
    },
  })

  if (isLoading) {
    return (
      <div className="space-y-6 max-w-6xl mx-auto p-4 md:p-6 animate-pulse">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-2">
            <Skeleton className="h-8 w-60" />
            <Skeleton className="h-4 w-96" />
          </div>
          <Skeleton className="h-10 w-64 rounded-lg" />
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-5 gap-4">
          {["sk1", "sk2", "sk3", "sk4", "sk5"].map((skKey) => (
            <Skeleton key={skKey} className="h-32 rounded-xl" />
          ))}
        </div>
        <Skeleton className="h-96 w-full rounded-xl" />
      </div>
    )
  }

  if (!analytics) {
    return (
      <div className="max-w-4xl mx-auto p-12 text-center space-y-4">
        <AlertCircle className="w-12 h-12 text-muted-foreground mx-auto" />
        <h3 className="text-lg font-semibold">No analytics data available</h3>
        <p className="text-sm text-muted-foreground">
          Complete courses, lessons, and assessments to generate detailed
          learning analytics.
        </p>
      </div>
    )
  }

  const { score, accuracy, response_time, mastery, engagement } = analytics

  const scoreTrendList: ScoreTrendItem[] = score.score_trend ?? []
  const accuracyByAssList: AssessmentAccuracyItem[] =
    accuracy.accuracy_by_assessment ?? []
  const responseTimeByAssList: AssessmentResponseTimeItem[] =
    response_time.response_time_by_assessment ?? []
  const courseBreakdownList: CourseMasteryItem[] =
    mastery.course_breakdown ?? []
  const dailyActivityList: DailyActivityItem[] =
    engagement.daily_activity_trend ?? []

  const hasScoreData = score.total_assessments_taken > 0
  const hasAccuracyData = accuracy.total_questions_evaluated > 0
  const hasResponseTimeData =
    response_time.average_response_time_seconds !== null &&
    response_time.average_response_time_seconds !== undefined
  const hasMasteryData = courseBreakdownList.length > 0
  const hasEngagementData =
    engagement.total_lessons_accessed > 0 ||
    engagement.total_assessment_attempts > 0

  return (
    <div className="space-y-8 max-w-6xl mx-auto p-4 md:p-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-2 border-b">
        <div>
          <h1 className="text-2xl md:text-3xl font-bold tracking-tight">
            Learning Analytics
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Data-driven insights into your performance, speed, curriculum
            mastery, and engagement.
          </p>
        </div>

        {/* Time range selector */}
        <div className="flex items-center gap-1 bg-muted p-1 rounded-lg self-start md:self-auto">
          {(
            [
              { label: "All Time", value: "all" },
              { label: "7 Days", value: "7d" },
              { label: "30 Days", value: "30d" },
              { label: "90 Days", value: "90d" },
            ] as const
          ).map((opt) => (
            <Button
              key={opt.value}
              variant={timeRange === opt.value ? "default" : "ghost"}
              size="sm"
              className="text-xs h-8 px-3"
              onClick={() => setTimeRange(opt.value)}
            >
              {opt.label}
            </Button>
          ))}
        </div>
      </div>

      {/* Top Level Metric Dimension Cards (5 Dimensions) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {/* 1. Score Metric */}
        <Card className="shadow-xs hover:border-primary/40 transition-colors">
          <CardHeader className="p-4 pb-2 flex flex-row items-center justify-between space-y-0">
            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
              Avg Score
            </span>
            <div className="p-1.5 rounded-md bg-blue-500/10 text-blue-600">
              <TrendingUp className="w-4 h-4" />
            </div>
          </CardHeader>
          <CardContent className="p-4 pt-1">
            <div className="text-2xl font-bold">
              {score.average_score !== null && score.average_score !== undefined
                ? `${score.average_score}%`
                : "N/A"}
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              {score.total_assessments_taken > 0
                ? `${score.pass_rate ?? 0}% pass rate (${score.assessments_passed}/${score.total_assessments_taken})`
                : "No assessments graded"}
            </p>
          </CardContent>
        </Card>

        {/* 2. Accuracy Metric */}
        <Card className="shadow-xs hover:border-primary/40 transition-colors">
          <CardHeader className="p-4 pb-2 flex flex-row items-center justify-between space-y-0">
            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
              Accuracy
            </span>
            <div className="p-1.5 rounded-md bg-emerald-500/10 text-emerald-600">
              <Target className="w-4 h-4" />
            </div>
          </CardHeader>
          <CardContent className="p-4 pt-1">
            <div className="text-2xl font-bold">
              {accuracy.overall_accuracy !== null &&
              accuracy.overall_accuracy !== undefined
                ? `${accuracy.overall_accuracy}%`
                : "N/A"}
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              {accuracy.total_questions_evaluated > 0
                ? `${accuracy.total_correct_answers} correct / ${accuracy.total_questions_evaluated} evaluated`
                : "No answers evaluated"}
            </p>
          </CardContent>
        </Card>

        {/* 3. Response Time Metric */}
        <Card className="shadow-xs hover:border-primary/40 transition-colors">
          <CardHeader className="p-4 pb-2 flex flex-row items-center justify-between space-y-0">
            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
              Avg Duration
            </span>
            <div className="p-1.5 rounded-md bg-purple-500/10 text-purple-600">
              <Clock className="w-4 h-4" />
            </div>
          </CardHeader>
          <CardContent className="p-4 pt-1">
            <div className="text-2xl font-bold">
              {formatDuration(response_time.average_response_time_seconds)}
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              {response_time.median_response_time_seconds !== null &&
              response_time.median_response_time_seconds !== undefined
                ? `Median: ${formatDuration(response_time.median_response_time_seconds)}`
                : "Duration unavailable"}
            </p>
          </CardContent>
        </Card>

        {/* 4. Mastery Metric */}
        <Card className="shadow-xs hover:border-primary/40 transition-colors">
          <CardHeader className="p-4 pb-2 flex flex-row items-center justify-between space-y-0">
            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
              Mastery
            </span>
            <div className="p-1.5 rounded-md bg-indigo-500/10 text-indigo-600">
              <GraduationCap className="w-4 h-4" />
            </div>
          </CardHeader>
          <CardContent className="p-4 pt-1">
            <div className="text-2xl font-bold">
              {mastery.average_mastery_percentage !== null &&
              mastery.average_mastery_percentage !== undefined
                ? `${mastery.average_mastery_percentage}%`
                : "N/A"}
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              {courseBreakdownList.length > 0
                ? `${courseBreakdownList.length} course${courseBreakdownList.length > 1 ? "s" : ""} enrolled`
                : "Insufficient data"}
            </p>
          </CardContent>
        </Card>

        {/* 5. Engagement Metric */}
        <Card className="shadow-xs hover:border-primary/40 transition-colors">
          <CardHeader className="p-4 pb-2 flex flex-row items-center justify-between space-y-0">
            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
              Streak & Active
            </span>
            <div className="p-1.5 rounded-md bg-orange-500/10 text-orange-600">
              <Flame className="w-4 h-4" />
            </div>
          </CardHeader>
          <CardContent className="p-4 pt-1">
            <div className="text-2xl font-bold flex items-center gap-1.5">
              <span>{engagement.current_streak_days}</span>
              <span className="text-xs font-normal text-muted-foreground">
                days streak
              </span>
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              {engagement.active_learning_days_count} active learning days
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Main Tabs for Detailed Analytics Views */}
      <Tabs defaultValue="overview" className="space-y-6">
        <TabsList className="grid grid-cols-2 md:grid-cols-4 w-full md:w-auto h-auto p-1 bg-muted/60">
          <TabsTrigger value="overview" className="text-xs md:text-sm py-2">
            Score & Performance
          </TabsTrigger>
          <TabsTrigger
            value="accuracy-speed"
            className="text-xs md:text-sm py-2"
          >
            Accuracy & Speed
          </TabsTrigger>
          <TabsTrigger value="mastery" className="text-xs md:text-sm py-2">
            Curriculum Mastery
          </TabsTrigger>
          <TabsTrigger value="engagement" className="text-xs md:text-sm py-2">
            Activity & Engagement
          </TabsTrigger>
        </TabsList>

        {/* TAB 1: Score & Performance */}
        <TabsContent value="overview" className="space-y-6">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Score Trend Visualizer */}
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <TrendingUp className="w-5 h-5 text-primary" />
                  Score Progression
                </CardTitle>
                <CardDescription>
                  Chronological progression of your graded assessment scores.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {!hasScoreData ? (
                  <div className="py-12 text-center space-y-2">
                    <p className="text-muted-foreground text-sm">
                      No assessment data recorded yet.
                    </p>
                    <p className="text-xs text-muted-foreground">
                      Complete quizzes and assignments to track your score
                      progression.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    <div className="p-4 rounded-xl border bg-muted/20 space-y-3">
                      <div className="flex items-center justify-between text-xs text-muted-foreground">
                        <span>Assessment History</span>
                        <span>Score %</span>
                      </div>
                      <div className="space-y-2">
                        {scoreTrendList
                          .slice(-8)
                          .map((item: ScoreTrendItem) => (
                            <div
                              key={`${item.assessment_id}-${item.graded_at}`}
                              className="flex items-center gap-3 text-sm py-1 border-b border-border/40 last:border-0"
                            >
                              <span className="text-xs text-muted-foreground w-20 shrink-0">
                                {item.graded_at
                                  ? new Date(
                                      item.graded_at,
                                    ).toLocaleDateString()
                                  : "-"}
                              </span>
                              <span className="font-medium truncate flex-1 text-xs md:text-sm">
                                {item.assessment_title}
                              </span>
                              <div className="w-24 md:w-36">
                                <Progress
                                  value={item.score_percentage}
                                  className="h-2"
                                  indicatorClassName={
                                    item.passed
                                      ? "bg-emerald-500"
                                      : "bg-rose-500"
                                  }
                                />
                              </div>
                              <span
                                className={`text-xs font-semibold w-12 text-right ${
                                  item.passed
                                    ? "text-emerald-600"
                                    : "text-rose-600"
                                }`}
                              >
                                {item.score_percentage}%
                              </span>
                            </div>
                          ))}
                      </div>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Score Summary Metrics */}
            <Card>
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <Award className="w-5 h-5 text-amber-500" />
                  Performance Summary
                </CardTitle>
                <CardDescription>Aggregate assessment results.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="p-3 rounded-lg border bg-muted/20 flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">
                    Total Evaluated
                  </span>
                  <span className="font-semibold text-sm">
                    {score.total_assessments_taken}
                  </span>
                </div>
                <div className="p-3 rounded-lg border bg-muted/20 flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">
                    Passed Assessments
                  </span>
                  <span className="font-semibold text-sm text-emerald-600">
                    {score.assessments_passed}
                  </span>
                </div>
                <div className="p-3 rounded-lg border bg-muted/20 flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">
                    Overall Pass Rate
                  </span>
                  <span className="font-semibold text-sm">
                    {score.pass_rate !== null && score.pass_rate !== undefined
                      ? `${score.pass_rate}%`
                      : "N/A"}
                  </span>
                </div>
                <div className="p-3 rounded-lg border bg-muted/20 flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">
                    Average Score
                  </span>
                  <span className="font-semibold text-sm">
                    {score.average_score !== null &&
                    score.average_score !== undefined
                      ? `${score.average_score}%`
                      : "N/A"}
                  </span>
                </div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* TAB 2: Accuracy & Speed */}
        <TabsContent value="accuracy-speed" className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Accuracy Breakdown Card */}
            <Card>
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <Target className="w-5 h-5 text-emerald-600" />
                  Question Response Accuracy
                </CardTitle>
                <CardDescription>
                  Ratio of correct vs evaluated questions across submitted
                  attempts.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                {!hasAccuracyData ? (
                  <div className="py-12 text-center text-muted-foreground text-sm">
                    No evaluated answers yet.
                  </div>
                ) : (
                  <>
                    <div className="space-y-2">
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">
                          Overall Accuracy
                        </span>
                        <span className="font-bold text-emerald-600">
                          {accuracy.overall_accuracy}%
                        </span>
                      </div>
                      <Progress
                        value={accuracy.overall_accuracy ?? 0}
                        className="h-3"
                        indicatorClassName="bg-emerald-500"
                      />
                    </div>

                    <div className="grid grid-cols-3 gap-3 text-center">
                      <div className="p-3 rounded-lg border bg-muted/20">
                        <div className="text-lg font-bold text-foreground">
                          {accuracy.total_questions_evaluated}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Total Evaluated
                        </div>
                      </div>
                      <div className="p-3 rounded-lg border bg-emerald-500/10">
                        <div className="text-lg font-bold text-emerald-600">
                          {accuracy.total_correct_answers}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Correct
                        </div>
                      </div>
                      <div className="p-3 rounded-lg border bg-rose-500/10">
                        <div className="text-lg font-bold text-rose-600">
                          {accuracy.total_incorrect_answers}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Incorrect
                        </div>
                      </div>
                    </div>

                    {accuracyByAssList.length > 0 && (
                      <div className="space-y-3 pt-2">
                        <h4 className="text-xs font-semibold uppercase text-muted-foreground tracking-wider">
                          Breakdown by Assessment
                        </h4>
                        <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                          {accuracyByAssList.map(
                            (item: AssessmentAccuracyItem) => (
                              <div
                                key={`${item.assessment_id}-${item.graded_at}`}
                                className="p-3 rounded-lg border bg-card flex items-center justify-between text-sm"
                              >
                                <div className="truncate mr-2">
                                  <p className="font-medium truncate">
                                    {item.assessment_title}
                                  </p>
                                  <p className="text-xs text-muted-foreground">
                                    {item.correct_count} correct of{" "}
                                    {item.correct_count + item.incorrect_count}{" "}
                                    evaluated
                                  </p>
                                </div>
                                <Badge
                                  variant={
                                    (item.accuracy_percentage ?? 0) >= 70
                                      ? "default"
                                      : "secondary"
                                  }
                                >
                                  {item.accuracy_percentage}%
                                </Badge>
                              </div>
                            ),
                          )}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </CardContent>
            </Card>

            {/* Response Time Breakdown Card */}
            <Card>
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <Clock className="w-5 h-5 text-purple-600" />
                  Attempt Response Time
                </CardTitle>
                <CardDescription>
                  Time elapsed from attempt start to final submission timestamp.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                {!hasResponseTimeData ? (
                  <div className="py-12 text-center text-muted-foreground text-sm">
                    Response time unavailable. No completed timed attempts
                    found.
                  </div>
                ) : (
                  <>
                    <div className="grid grid-cols-2 gap-3 text-center">
                      <div className="p-3 rounded-lg border bg-muted/20">
                        <div className="text-lg font-bold">
                          {formatDuration(
                            response_time.fastest_response_time_seconds,
                          )}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Fastest Attempt
                        </div>
                      </div>
                      <div className="p-3 rounded-lg border bg-muted/20">
                        <div className="text-lg font-bold">
                          {formatDuration(
                            response_time.slowest_response_time_seconds,
                          )}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Slowest Attempt
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3 text-center">
                      <div className="p-3 rounded-lg border bg-purple-500/10">
                        <div className="text-lg font-bold text-purple-600">
                          {formatDuration(
                            response_time.average_response_time_seconds,
                          )}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Mean Duration
                        </div>
                      </div>
                      <div className="p-3 rounded-lg border bg-purple-500/10">
                        <div className="text-lg font-bold text-purple-600">
                          {formatDuration(
                            response_time.median_response_time_seconds,
                          )}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Median Duration
                        </div>
                      </div>
                    </div>

                    {responseTimeByAssList.length > 0 && (
                      <div className="space-y-3 pt-2">
                        <h4 className="text-xs font-semibold uppercase text-muted-foreground tracking-wider">
                          Recent Attempt Durations
                        </h4>
                        <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                          {responseTimeByAssList.map(
                            (item: AssessmentResponseTimeItem) => (
                              <div
                                key={`${item.assessment_id}-${item.submitted_at}`}
                                className="p-3 rounded-lg border bg-card flex items-center justify-between text-sm"
                              >
                                <div className="truncate mr-2">
                                  <p className="font-medium truncate">
                                    {item.assessment_title}
                                  </p>
                                  <p className="text-xs text-muted-foreground">
                                    {item.submitted_at
                                      ? new Date(
                                          item.submitted_at,
                                        ).toLocaleString()
                                      : "Completed"}
                                  </p>
                                </div>
                                <span className="font-mono text-xs font-semibold px-2.5 py-1 rounded-md bg-muted">
                                  {formatDuration(item.duration_seconds)}
                                </span>
                              </div>
                            ),
                          )}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* TAB 3: Curriculum Mastery */}
        <TabsContent value="mastery" className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-lg flex items-center gap-2">
                <GraduationCap className="w-5 h-5 text-indigo-600" />
                Course Mastery Overview
              </CardTitle>
              <CardDescription>
                Mastery combines lesson completion rate (50%) with assessment
                pass rate (50%) across your enrolled curriculum.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {!hasMasteryData ? (
                <div className="py-12 text-center space-y-2">
                  <p className="text-muted-foreground text-sm">
                    Insufficient data for mastery.
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Enroll in courses and begin completing lessons to track
                    curriculum mastery.
                  </p>
                </div>
              ) : (
                <div className="space-y-4">
                  {courseBreakdownList.map((item: CourseMasteryItem) => (
                    <div
                      key={item.course_id}
                      className="p-4 md:p-5 rounded-xl border bg-card hover:border-primary/30 transition-all space-y-4"
                    >
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                        <div className="space-y-1">
                          <div className="flex items-center gap-2">
                            <h3 className="font-semibold text-base">
                              {item.course_title}
                            </h3>
                            {getMasteryBadge(item.mastery_level)}
                          </div>
                          <p className="text-xs text-muted-foreground">
                            {item.completed_lessons} of {item.total_lessons}{" "}
                            lessons completed • {item.passed_assessments} of{" "}
                            {item.total_assessments} assessments passed
                          </p>
                        </div>
                        <div className="text-right">
                          <span className="text-xl font-bold text-primary">
                            {item.mastery_percentage}%
                          </span>
                          <span className="text-xs text-muted-foreground block">
                            Mastery Score
                          </span>
                        </div>
                      </div>

                      {/* Dual Progress Bars: Lessons and Assessments */}
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-border/50 text-xs">
                        <div className="space-y-1.5">
                          <div className="flex justify-between text-muted-foreground">
                            <span>Syllabus Completion</span>
                            <span className="font-semibold text-foreground">
                              {item.lesson_completion_rate}%
                            </span>
                          </div>
                          <Progress
                            value={item.lesson_completion_rate}
                            className="h-2"
                          />
                        </div>
                        <div className="space-y-1.5">
                          <div className="flex justify-between text-muted-foreground">
                            <span>Assessment Pass Rate</span>
                            <span className="font-semibold text-foreground">
                              {item.assessment_pass_rate ?? 0}%
                            </span>
                          </div>
                          <Progress
                            value={item.assessment_pass_rate ?? 0}
                            className="h-2"
                            indicatorClassName="bg-indigo-500"
                          />
                        </div>
                      </div>

                      <div className="flex justify-end pt-1">
                        <Button
                          variant="ghost"
                          size="sm"
                          asChild
                          className="text-xs gap-1"
                        >
                          <Link
                            to="/courses/$courseId"
                            params={{ courseId: item.course_id }}
                          >
                            Go to Course <ExternalLink className="w-3 h-3" />
                          </Link>
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* TAB 4: Activity & Engagement */}
        <TabsContent value="engagement" className="space-y-6">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Daily Activity Frequency Chart */}
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <Calendar className="w-5 h-5 text-primary" />
                  14-Day Activity Frequency
                </CardTitle>
                <CardDescription>
                  Daily interactions combining accessed lessons and assessment
                  attempts.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {!hasEngagementData ? (
                  <div className="py-12 text-center text-muted-foreground text-sm">
                    No learning activity yet.
                  </div>
                ) : (
                  <div className="space-y-6">
                    {/* CSS/SVG Bar Chart */}
                    <div className="h-44 flex items-end gap-1.5 md:gap-2 pt-6 pb-2 px-2 border-b">
                      {dailyActivityList.map((day: DailyActivityItem) => {
                        const maxVal = Math.max(
                          ...dailyActivityList.map(
                            (d: DailyActivityItem) => d.total_interactions,
                          ),
                          1,
                        )
                        const heightPct = Math.round(
                          (day.total_interactions / maxVal) * 100,
                        )
                        const dateLabel = day.date.slice(5) // MM-DD

                        return (
                          <div
                            key={day.date}
                            className="flex-1 flex flex-col items-center gap-1 group relative h-full justify-end"
                          >
                            {/* Hover tooltip */}
                            <div className="absolute -top-10 hidden group-hover:flex flex-col items-center bg-popover text-popover-foreground text-[10px] px-2 py-1 rounded shadow-md z-10 whitespace-nowrap border">
                              <span className="font-semibold">{day.date}</span>
                              <span>{day.total_interactions} interactions</span>
                            </div>

                            <div
                              style={{ height: `${Math.max(heightPct, 6)}%` }}
                              className={`w-full max-w-[28px] rounded-t-sm transition-all duration-300 ${
                                day.total_interactions > 0
                                  ? "bg-primary hover:bg-primary/80"
                                  : "bg-muted hover:bg-muted/80"
                              }`}
                            />
                            <span className="text-[10px] text-muted-foreground font-mono truncate w-full text-center">
                              {dateLabel}
                            </span>
                          </div>
                        )
                      })}
                    </div>

                    <div className="flex items-center justify-between text-xs text-muted-foreground px-2">
                      <div className="flex items-center gap-2">
                        <div className="w-3 h-3 rounded-xs bg-primary" />
                        <span>Active Study Day</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <div className="w-3 h-3 rounded-xs bg-muted" />
                        <span>No Activity Recorded</span>
                      </div>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Engagement Metrics Summary */}
            <Card>
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <Flame className="w-5 h-5 text-orange-500" />
                  Study Discipline
                </CardTitle>
                <CardDescription>
                  Activity rhythm and continuity.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="p-3.5 rounded-lg border bg-orange-500/10 flex items-center justify-between">
                  <div>
                    <div className="text-xs text-muted-foreground">
                      Current Streak
                    </div>
                    <div className="text-xl font-bold text-orange-600">
                      {engagement.current_streak_days} Days
                    </div>
                  </div>
                  <Flame className="w-7 h-7 text-orange-500" />
                </div>

                <div className="p-3 rounded-lg border bg-muted/20 flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">
                    Active Days Total
                  </span>
                  <span className="font-semibold">
                    {engagement.active_learning_days_count}
                  </span>
                </div>

                <div className="p-3 rounded-lg border bg-muted/20 flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">
                    Recent Interactions (7d)
                  </span>
                  <span className="font-semibold">
                    {engagement.recent_activity_count_7d}
                  </span>
                </div>

                <div className="p-3 rounded-lg border bg-muted/20 flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">
                    Recent Interactions (30d)
                  </span>
                  <span className="font-semibold">
                    {engagement.recent_activity_count_30d}
                  </span>
                </div>

                <div className="p-3 rounded-lg border bg-muted/20 flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">
                    Completed Lessons
                  </span>
                  <span className="font-semibold text-emerald-600">
                    {engagement.total_lessons_completed}
                  </span>
                </div>

                <div className="p-3 rounded-lg border bg-muted/20 flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">
                    Assessment Attempts
                  </span>
                  <span className="font-semibold text-blue-600">
                    {engagement.total_assessment_attempts}
                  </span>
                </div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  )
}
export default StudentAnalyticsPage
