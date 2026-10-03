import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  Compass,
  FileCheck2,
  GraduationCap,
  PlayCircle,
  RefreshCw,
} from "lucide-react"

import { StudentService } from "@/client"
import { AdaptiveGuidance } from "@/components/Adaptive/AdaptiveGuidance"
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
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"
import useAuth from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/")({
  component: StudentDashboard,
  head: () => ({
    meta: [
      {
        title: "Student Dashboard - AdaptiveLearn AI",
      },
    ],
  }),
})

function StudentDashboard() {
  const { user } = useAuth()

  const {
    data: dashboard,
    isLoading,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["studentDashboard"],
    queryFn: async () => {
      const res =
        await StudentService.getStudentDashboardApiV1StudentDashboardGet()
      return res.data
    },
  })

  if (isLoading) {
    return (
      <div className="space-y-8 animate-pulse">
        <div className="space-y-2">
          <Skeleton className="h-8 w-64" />
          <Skeleton className="h-4 w-96" />
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
        </div>
        <Skeleton className="h-48 rounded-xl" />
        <div className="grid gap-6 md:grid-cols-2">
          <Skeleton className="h-72 rounded-xl" />
          <Skeleton className="h-72 rounded-xl" />
        </div>
      </div>
    )
  }

  if (isError || !dashboard) {
    return (
      <div className="flex flex-col items-center justify-center py-16 text-center space-y-4">
        <div className="rounded-full bg-destructive/10 p-4 text-destructive">
          <GraduationCap className="size-10" />
        </div>
        <h2 className="text-xl font-semibold">Unable to load dashboard</h2>
        <p className="text-sm text-muted-foreground max-w-md">
          There was an error connecting to your learning records. Please check
          your connection and try again.
        </p>
        <Button onClick={() => refetch()} variant="outline" className="gap-2">
          <RefreshCw className="size-4" />
          Retry
        </Button>
      </div>
    )
  }

  const total_enrolled_courses = dashboard?.enrolled_courses_count ?? 0
  const total_completed_lessons = dashboard?.completed_lessons_count ?? 0
  const total_submitted_assessments =
    dashboard?.completed_assessments_count ?? 0
  const courses = dashboard?.courses ?? []
  const recent_lessons = dashboard?.recent_lessons ?? []
  const recent_assessments = dashboard?.recent_assessments ?? []

  // Pick the best "Continue Learning" candidate
  const continueCandidate =
    courses.find(
      (c) => c.last_accessed_lesson_id && (c.progress_percentage ?? 0) < 100,
    ) ||
    courses.find((c) => (c.progress_percentage ?? 0) < 100) ||
    courses[0]

  return (
    <div className="space-y-8">
      {/* Header Greeting */}
      <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight">
            Welcome back,{" "}
            {user?.full_name || user?.email?.split("@")[0] || "Student"}!
          </h1>
          <p className="text-muted-foreground text-sm">
            Track your course progress, resume active lessons, and view
            assessment feedback.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Link to="/courses">
            <Button variant="outline" className="gap-2">
              <Compass className="size-4" />
              Explore Courses
            </Button>
          </Link>
        </div>
      </div>

      {/* Metrics Row */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Card className="border-border/60 bg-card/60 backdrop-blur-sm shadow-xs transition hover:border-primary/40">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Enrolled Courses
            </CardTitle>
            <BookOpen className="size-4 text-primary" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{total_enrolled_courses}</div>
            <p className="text-xs text-muted-foreground mt-1">
              Active cohorts and syllabi
            </p>
          </CardContent>
        </Card>

        <Card className="border-border/60 bg-card/60 backdrop-blur-sm shadow-xs transition hover:border-emerald-500/40">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Lessons Completed
            </CardTitle>
            <CheckCircle2 className="size-4 text-emerald-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{total_completed_lessons}</div>
            <p className="text-xs text-muted-foreground mt-1">
              Persisted learning milestones
            </p>
          </CardContent>
        </Card>

        <Card className="border-border/60 bg-card/60 backdrop-blur-sm shadow-xs transition hover:border-amber-500/40">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Assessments Completed
            </CardTitle>
            <Award className="size-4 text-amber-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {total_submitted_assessments}
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              Graded attempts & evaluations
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Hero Continue Learning Card */}
      {continueCandidate && (
        <Card className="relative overflow-hidden border-primary/20 bg-linear-to-r from-primary/10 via-primary/5 to-transparent backdrop-blur-sm shadow-sm">
          <div className="absolute right-0 top-0 -mt-4 -mr-4 h-32 w-32 rounded-full bg-primary/10 blur-2xl" />
          <CardHeader>
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-primary">
              <PlayCircle className="size-4" />
              <span>Continue Learning</span>
            </div>
            <CardTitle className="text-xl md:text-2xl">
              {continueCandidate.course_title}
            </CardTitle>
            <CardDescription className="line-clamp-2">
              Cohort:{" "}
              <span className="font-medium text-foreground">
                {continueCandidate.class_name}
              </span>
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Course Progress</span>
              <span className="font-semibold text-foreground">
                {continueCandidate.progress_percentage}% (
                {continueCandidate.completed_lessons}/
                {continueCandidate.total_lessons} lessons)
              </span>
            </div>
            <Progress
              value={continueCandidate.progress_percentage}
              className="h-2.5"
            />
          </CardContent>
          <CardFooter className="pt-1">
            {continueCandidate.last_accessed_lesson_id ? (
              <Link
                to="/courses/$courseId/lessons/$lessonId"
                params={{
                  courseId: continueCandidate.course_id,
                  lessonId: continueCandidate.last_accessed_lesson_id,
                }}
              >
                <Button className="gap-2 shadow-sm font-medium">
                  <PlayCircle className="size-4" />
                  Resume Lesson
                </Button>
              </Link>
            ) : (
              <Link
                to="/courses/$courseId"
                params={{
                  courseId: continueCandidate.course_id,
                }}
              >
                <Button className="gap-2 shadow-sm font-medium">
                  <PlayCircle className="size-4" />
                  Open Course
                </Button>
              </Link>
            )}
          </CardFooter>
        </Card>
      )}

      {/* AI Adaptive Guidance Section */}
      <AdaptiveGuidance />

      {/* Main Grid: Enrolled Courses & Learning History Activity */}
      <div className="grid gap-8 lg:grid-cols-3">
        {/* Left 2 Cols: My Enrolled Courses */}
        <div className="space-y-4 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-bold tracking-tight">
              My Active Courses
            </h2>
            <Link
              to="/courses"
              className="text-xs font-semibold text-primary hover:underline"
            >
              View all ({courses.length})
            </Link>
          </div>

          {courses.length === 0 ? (
            <Card className="border-dashed p-8 text-center">
              <CardContent className="space-y-3 pt-6">
                <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-secondary">
                  <BookOpen className="size-6 text-muted-foreground" />
                </div>
                <h3 className="text-base font-semibold">
                  No Courses Enrolled Yet
                </h3>
                <p className="text-xs text-muted-foreground max-w-sm mx-auto">
                  You are not yet enrolled in any classes. Browse available
                  courses to start your learning journey.
                </p>
                <div className="pt-2">
                  <Link to="/courses">
                    <Button size="sm">Browse Course Catalog</Button>
                  </Link>
                </div>
              </CardContent>
            </Card>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              {courses.map((course) => (
                <Card
                  key={course.course_id}
                  className="flex flex-col justify-between border-border/70 bg-card/60 backdrop-blur-xs transition hover:border-border hover:shadow-xs"
                >
                  <CardHeader className="pb-3">
                    <div className="flex items-center justify-between gap-2">
                      <Badge
                        variant="outline"
                        className="text-[11px] font-normal truncate max-w-[150px]"
                      >
                        {course.class_name}
                      </Badge>
                      <span className="text-xs font-semibold text-primary">
                        {course.progress_percentage}%
                      </span>
                    </div>
                    <CardTitle className="text-base font-bold line-clamp-1 mt-1">
                      {course.course_title}
                    </CardTitle>
                    {course.course_description && (
                      <CardDescription className="text-xs line-clamp-2">
                        {course.course_description}
                      </CardDescription>
                    )}
                  </CardHeader>
                  <CardContent className="space-y-3 pb-3">
                    <Progress
                      value={course.progress_percentage}
                      className="h-1.5"
                    />
                    <div className="flex justify-between text-[11px] text-muted-foreground">
                      <span>
                        {course.completed_lessons} of {course.total_lessons}{" "}
                        lessons
                      </span>
                      {course.progress_percentage === 100 ? (
                        <span className="text-emerald-500 font-medium flex items-center gap-1">
                          <CheckCircle2 className="size-3" /> Completed
                        </span>
                      ) : (
                        <span>In Progress</span>
                      )}
                    </div>
                  </CardContent>
                  <CardFooter className="pt-0">
                    <Link
                      to="/courses/$courseId"
                      params={{ courseId: course.course_id }}
                      className="w-full"
                    >
                      <Button variant="secondary" size="sm" className="w-full">
                        View Course
                      </Button>
                    </Link>
                  </CardFooter>
                </Card>
              ))}
            </div>
          )}
        </div>

        {/* Right 1 Col: Recent Learning Activity */}
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-bold tracking-tight">
              Recent Activity
            </h2>
            <Link
              to="/history"
              className="text-xs font-semibold text-primary hover:underline"
            >
              Full History
            </Link>
          </div>

          <div className="space-y-4">
            {/* Recent Lessons */}
            <Card className="border-border/70 bg-card/50">
              <CardHeader className="py-3 px-4 border-b border-border/40">
                <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                  <Clock className="size-3.5" />
                  Recent Lessons
                </CardTitle>
              </CardHeader>
              <CardContent className="p-3">
                {recent_lessons.length === 0 ? (
                  <p className="text-xs text-muted-foreground py-4 text-center">
                    No lesson activity recorded yet.
                  </p>
                ) : (
                  <div className="divide-y divide-border/30">
                    {recent_lessons.map((item) => (
                      <div
                        key={item.lesson_id}
                        className="py-2.5 first:pt-0 last:pb-0 flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0 flex-1">
                          <Link
                            to="/courses/$courseId/lessons/$lessonId"
                            params={{
                              courseId: item.course_id,
                              lessonId: item.lesson_id,
                            }}
                            className="text-xs font-medium hover:underline line-clamp-1 text-foreground"
                          >
                            {item.lesson_title}
                          </Link>
                          <p className="text-[11px] text-muted-foreground truncate">
                            {item.course_title}
                          </p>
                        </div>
                        {item.is_completed ? (
                          <Badge
                            variant="secondary"
                            className="text-[10px] text-emerald-500 bg-emerald-500/10 border-emerald-500/20"
                          >
                            Completed
                          </Badge>
                        ) : (
                          <Badge
                            variant="outline"
                            className="text-[10px] text-muted-foreground"
                          >
                            Incomplete
                          </Badge>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Recent Assessments */}
            <Card className="border-border/70 bg-card/50">
              <CardHeader className="py-3 px-4 border-b border-border/40">
                <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                  <FileCheck2 className="size-3.5" />
                  Assessment Results
                </CardTitle>
              </CardHeader>
              <CardContent className="p-3">
                {recent_assessments.length === 0 ? (
                  <p className="text-xs text-muted-foreground py-4 text-center">
                    No assessments submitted yet.
                  </p>
                ) : (
                  <div className="divide-y divide-border/30">
                    {recent_assessments.map((att) => (
                      <div
                        key={att.attempt_id}
                        className="py-2.5 first:pt-0 last:pb-0 flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0 flex-1">
                          <Link
                            to="/assessments/$assessmentId/result/$attemptId"
                            params={{
                              assessmentId: att.assessment_id,
                              attemptId: att.attempt_id,
                            }}
                            className="text-xs font-medium hover:underline line-clamp-1 text-foreground"
                          >
                            {att.assessment_title}
                          </Link>
                          <p className="text-[11px] text-muted-foreground">
                            Score:{" "}
                            <span className="font-semibold text-foreground">
                              {att.total_score}
                            </span>{" "}
                            ({att.percentage ?? 0}%)
                          </p>
                        </div>
                        <Badge
                          variant="secondary"
                          className={
                            att.passed
                              ? "text-[10px] text-emerald-500 bg-emerald-500/10 border-emerald-500/20"
                              : "text-[10px] text-amber-500 bg-amber-500/10 border-amber-500/20"
                          }
                        >
                          {att.passed ? "Passed" : "Graded"}
                        </Badge>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    </div>
  )
}
export default StudentDashboard
