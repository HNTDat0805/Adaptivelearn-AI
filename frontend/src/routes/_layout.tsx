import {
  createFileRoute,
  Outlet,
  redirect,
  useRouterState,
} from "@tanstack/react-router"
import { BookOpen, GraduationCap, ShieldCheck, Sparkles } from "lucide-react"

import { Footer } from "@/components/Common/Footer"
import AppSidebar from "@/components/Sidebar/AppSidebar"
import { Badge } from "@/components/ui/badge"
import { Separator } from "@/components/ui/separator"
import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({
        to: "/login",
      })
    }
  },
})

function getPageMetadata(pathname: string): {
  title: string
  subtitle: string
  icon: typeof BookOpen
} {
  if (pathname === "/") {
    return {
      title: "Student Dashboard",
      subtitle: "Personalized learning overview",
      icon: Sparkles,
    }
  }
  if (pathname.startsWith("/courses")) {
    return {
      title: "Courses & Curricula",
      subtitle: "Syllabi, modules & lesson streams",
      icon: BookOpen,
    }
  }
  if (pathname.startsWith("/assessments")) {
    return {
      title: "Assessments & Exams",
      subtitle: "Timed attempts & observational evaluation",
      icon: Sparkles,
    }
  }
  if (pathname.startsWith("/history")) {
    return {
      title: "Learning History",
      subtitle: "Completed milestones & submissions",
      icon: BookOpen,
    }
  }
  if (pathname.startsWith("/analytics")) {
    return {
      title: "Learning Analytics",
      subtitle: "Multi-dimensional progress & accuracy",
      icon: Sparkles,
    }
  }
  if (pathname.startsWith("/teacher")) {
    return {
      title: "Teacher Intelligence Hub",
      subtitle: "Real-time telemetry & class mastery",
      icon: GraduationCap,
    }
  }
  if (pathname.startsWith("/admin")) {
    return {
      title: "Administrator Suite",
      subtitle: "System health, oversight & governance",
      icon: ShieldCheck,
    }
  }
  if (pathname.startsWith("/settings")) {
    return {
      title: "Account Settings",
      subtitle: "Security & profile management",
      icon: Sparkles,
    }
  }
  return {
    title: "AdaptiveLearn AI",
    subtitle: "Intelligent adaptive learning platform",
    icon: Sparkles,
  }
}

function Layout() {
  const routerState = useRouterState()
  const { user, isStudent, isTeacher, isAdmin } = useAuth()
  const pathname = routerState.location.pathname
  const pageMeta = getPageMetadata(pathname)
  const PageIcon = pageMeta.icon

  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset>
        <header className="sticky top-0 z-10 flex h-16 shrink-0 items-center justify-between border-b bg-background/95 backdrop-blur-sm px-4 md:px-6">
          <div className="flex items-center gap-3">
            <SidebarTrigger className="-ml-1 text-muted-foreground hover:text-foreground transition" />
            <Separator orientation="vertical" className="h-5" />
            <div className="flex items-center gap-2.5">
              <div className="hidden sm:flex size-7 items-center justify-center rounded-md bg-primary/10 text-primary">
                <PageIcon className="size-4" />
              </div>
              <div className="flex flex-col">
                <span className="text-sm font-semibold leading-tight text-foreground">
                  {pageMeta.title}
                </span>
                <span className="hidden sm:inline text-[11px] text-muted-foreground leading-tight">
                  {pageMeta.subtitle}
                </span>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {isAdmin ? (
              <Badge
                variant="destructive"
                className="gap-1 font-semibold text-xs shadow-xs"
              >
                <ShieldCheck className="size-3" /> Administrator
              </Badge>
            ) : isTeacher ? (
              <Badge
                variant="secondary"
                className="gap-1 font-semibold text-xs bg-indigo-500/10 text-indigo-700 dark:text-indigo-300 border-indigo-500/20 shadow-xs"
              >
                <GraduationCap className="size-3" /> Teacher
              </Badge>
            ) : isStudent ? (
              <Badge
                variant="outline"
                className="gap-1 font-medium text-xs text-muted-foreground border-border/80"
              >
                <BookOpen className="size-3 text-primary" /> Student
              </Badge>
            ) : null}

            {user?.email && (
              <span className="hidden md:inline text-xs text-muted-foreground font-mono">
                {user.email}
              </span>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 md:p-6 lg:p-8">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
        <Footer />
      </SidebarInset>
    </SidebarProvider>
  )
}
