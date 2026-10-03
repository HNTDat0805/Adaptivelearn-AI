import { useQuery } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import {
  BookOpen,
  GraduationCap,
  LayoutDashboard,
  Users,
} from "lucide-react"

import { CoursesService, HealthService, type CourseResponse } from "@/client"
import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import useAuth from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/admin")({
  component: Admin,
  beforeLoad: async () => {
    const token = localStorage.getItem("access_token")
    if (!token) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Admin Dashboard - AdaptiveLearn AI",
      },
    ],
  }),
})

function Admin() {
  const { user: currentUser } = useAuth()

  const isAdmin =
    (currentUser as any)?.is_superuser ||
    currentUser?.roles?.includes("admin")

  if (currentUser && !isAdmin) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[400px] gap-4">
        <LayoutDashboard className="h-12 w-12 text-muted-foreground" />
        <h1 className="text-2xl font-bold">Access Denied</h1>
        <p className="text-muted-foreground">
          You do not have permission to view this page.
        </p>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Admin Dashboard</h1>
        <p className="text-muted-foreground">
          System overview and administration
        </p>
      </div>

      <SystemOverview />
    </div>
  )
}

function SystemOverview() {
  const { data: health } = useQuery({
    queryKey: ["health"],
    queryFn: async () => {
      const res = await HealthService.getHealthApiV1HealthGet()
      return res.data
    },
    retry: false,
  })

  const { data: coursesData } = useQuery({
    queryKey: ["admin-courses"],
    queryFn: async () => {
      const res = await CoursesService.listCoursesApiV1CoursesGet({
        query: { page: 1, page_size: 100 },
      })
      return res.data
    },
  })

  const totalCourses = coursesData?.pagination?.total ?? 0
  const publishedCourses =
    coursesData?.items?.filter(
      (c: CourseResponse) => c.status === "PUBLISHED",
    ).length ?? 0

  const stats = [
    {
      title: "Total Courses",
      value: totalCourses,
      description: "All courses in the platform",
      icon: BookOpen,
    },
    {
      title: "Published Courses",
      value: publishedCourses,
      description: "Courses available to students",
      icon: GraduationCap,
    },
  ]

  return (
    <div className="flex flex-col gap-6">
      {/* Health Status */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">System Health</CardTitle>
          <CardDescription>API server status</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex items-center gap-2">
            <div
              className={`h-2.5 w-2.5 rounded-full ${
                health?.status === "healthy" ? "bg-green-500" : "bg-red-500"
              }`}
            />
            <span className="text-sm font-medium capitalize">
              {health?.status ?? "checking…"}
            </span>
            {health?.version && (
              <Badge variant="outline" className="ml-2 text-xs">
                v{health.version}
              </Badge>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Stats */}
      <div className="grid gap-4 md:grid-cols-2">
        {stats.map((stat) => (
          <Card key={stat.title}>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">
                {stat.title}
              </CardTitle>
              <stat.icon className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{stat.value}</div>
              <p className="text-xs text-muted-foreground mt-1">
                {stat.description}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Courses List */}
      {coursesData && coursesData.items.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">All Courses</CardTitle>
            <CardDescription>
              {totalCourses} course{totalCourses !== 1 ? "s" : ""} registered
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="divide-y">
              {coursesData.items.map((course: CourseResponse) => (
                <div
                  key={course.id}
                  className="flex items-center justify-between py-3"
                >
                  <div>
                    <p className="text-sm font-medium">{course.title}</p>
                    <p className="text-xs text-muted-foreground truncate max-w-sm">
                      {course.description || "No description"}
                    </p>
                  </div>
                  <Badge
                    variant={
                      course.status === "PUBLISHED"
                        ? "default"
                        : course.status === "DRAFT"
                          ? "secondary"
                          : "outline"
                    }
                  >
                    {course.status}
                  </Badge>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <Users className="h-4 w-4" />
            User Management
          </CardTitle>
          <CardDescription>
            Manage users via the backend admin interface
          </CardDescription>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">
            User CRUD operations are available through the FastAPI admin panel
            at{" "}
            <a
              href="/docs"
              target="_blank"
              rel="noopener noreferrer"
              className="text-primary underline underline-offset-4"
            >
              /docs
            </a>{" "}
            (Swagger UI) or via the REST API directly.
          </p>
        </CardContent>
      </Card>
    </div>
  )
}
