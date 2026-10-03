import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  GraduationCap,
  Layers,
  Search,
} from "lucide-react"
import { useState } from "react"

import {
  type CourseResponse,
  CoursesService,
  type StudentEnrolledCourseItem,
  StudentService,
} from "@/client"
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
import { Input } from "@/components/ui/input"
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

export const Route = createFileRoute("/_layout/courses")({
  component: CoursesPage,
  head: () => ({
    meta: [
      {
        title: "Courses & Classes - AdaptiveLearn AI",
      },
    ],
  }),
})

function CoursesPage() {
  const [searchTerm, setSearchTerm] = useState("")

  // 1. Fetch Enrolled Courses
  const { data: enrolledData, isLoading: isLoadingEnrolled } = useQuery({
    queryKey: ["studentCourses"],
    queryFn: async () => {
      const res =
        await StudentService.listStudentCoursesApiV1StudentCoursesGet()
      return res.data
    },
  })

  // 2. Fetch All Available Courses
  const { data: catalogData, isLoading: isLoadingCatalog } = useQuery({
    queryKey: ["courseCatalog"],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { status: "PUBLISHED" },
      })
      return res.data
    },
  })

  const enrolledCourses: StudentEnrolledCourseItem[] = Array.isArray(
    enrolledData,
  )
    ? enrolledData
    : []
  const catalogCourses: CourseResponse[] = catalogData?.items || []

  // Check enrollment map
  const enrolledCourseIds = new Set(
    enrolledCourses.map((c: StudentEnrolledCourseItem) => c.course_id),
  )

  // Filtered lists
  const filteredEnrolled = enrolledCourses.filter(
    (c: StudentEnrolledCourseItem) =>
      c.course_title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      c.class_name.toLowerCase().includes(searchTerm.toLowerCase()),
  )

  const filteredCatalog = catalogCourses.filter(
    (c: CourseResponse) =>
      c.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      c.description?.toLowerCase().includes(searchTerm.toLowerCase()),
  )

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight">
            Courses & Classes
          </h1>
          <p className="text-sm text-muted-foreground">
            Explore enrolled cohorts, track syllabus completion, or discover new
            learning paths.
          </p>
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="absolute left-2.5 top-2.5 size-4 text-muted-foreground" />
          <Input
            placeholder="Search courses..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="pl-9 bg-card/60"
          />
        </div>
      </div>

      {/* Tabs */}
      <Tabs defaultValue="enrolled" className="space-y-6">
        <TabsList className="bg-secondary/60 p-1">
          <TabsTrigger value="enrolled" className="gap-2">
            <BookOpen className="size-4" />
            My Enrolled Courses ({enrolledCourses.length})
          </TabsTrigger>
          <TabsTrigger value="catalog" className="gap-2">
            <Layers className="size-4" />
            Course Catalog ({catalogCourses.length})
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
            <Card className="border-dashed p-10 text-center">
              <CardContent className="space-y-3 pt-6">
                <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-secondary">
                  <GraduationCap className="size-6 text-muted-foreground" />
                </div>
                <h3 className="text-lg font-semibold">
                  No Enrolled Courses Found
                </h3>
                <p className="text-sm text-muted-foreground max-w-md mx-auto">
                  {searchTerm
                    ? "No enrolled courses match your search criteria."
                    : "You are not enrolled in any courses yet. Browse the catalog to join a class cohort."}
                </p>
              </CardContent>
            </Card>
          ) : (
            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {filteredEnrolled.map((course: StudentEnrolledCourseItem) => (
                <Card
                  key={course.course_id}
                  className="flex flex-col justify-between border-border/70 bg-card/70 backdrop-blur-sm transition-all hover:border-primary/50 hover:shadow-md"
                >
                  <CardHeader>
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <Badge
                        variant="secondary"
                        className="text-xs truncate max-w-[170px]"
                      >
                        Cohort: {course.class_name}
                      </Badge>
                      <span className="text-xs font-bold text-primary">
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
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>Completion</span>
                      <span className="font-semibold text-foreground">
                        {course.completed_lessons} / {course.total_lessons}{" "}
                        lessons
                      </span>
                    </div>
                    <Progress
                      value={course.progress_percentage}
                      className="h-2"
                    />
                  </CardContent>

                  <CardFooter className="pt-2 flex gap-2">
                    <Link
                      to="/courses/$courseId"
                      params={{ courseId: course.course_id }}
                      className="w-full"
                    >
                      <Button className="w-full gap-2 font-medium">
                        Enter Course
                        <ArrowRight className="size-4" />
                      </Button>
                    </Link>
                  </CardFooter>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>

        {/* Tab 2: Catalog Courses */}
        <TabsContent value="catalog" className="space-y-6">
          {isLoadingCatalog ? (
            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {[1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-64 rounded-xl" />
              ))}
            </div>
          ) : filteredCatalog.length === 0 ? (
            <Card className="border-dashed p-10 text-center">
              <CardContent className="space-y-3 pt-6">
                <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-secondary">
                  <BookOpen className="size-6 text-muted-foreground" />
                </div>
                <h3 className="text-lg font-semibold">No Courses in Catalog</h3>
                <p className="text-sm text-muted-foreground max-w-md mx-auto">
                  {searchTerm
                    ? "No catalog courses match your search criteria."
                    : "No published courses are currently available."}
                </p>
              </CardContent>
            </Card>
          ) : (
            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {filteredCatalog.map((course: CourseResponse) => {
                const isEnrolled = enrolledCourseIds.has(course.id)

                return (
                  <Card
                    key={course.id}
                    className="flex flex-col justify-between border-border/70 bg-card/70 backdrop-blur-sm transition-all hover:border-border hover:shadow-xs"
                  >
                    <CardHeader>
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <Badge variant="outline" className="text-xs">
                          {course.slug || "Course"}
                        </Badge>
                        {isEnrolled && (
                          <Badge
                            variant="secondary"
                            className="text-[11px] text-emerald-500 bg-emerald-500/10 border-emerald-500/20 flex items-center gap-1"
                          >
                            <CheckCircle2 className="size-3" /> Enrolled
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
                        <span>Status: {course.status}</span>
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
                            ? "Go to Course"
                            : "View Syllabus & Cohorts"}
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
    </div>
  )
}
export default CoursesPage
