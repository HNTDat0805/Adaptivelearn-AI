import { Link } from "@tanstack/react-router"
import {
  ArrowRight,
  BookOpen,
  Building2,
  CheckCircle2,
  ClipboardCheck,
  Eye,
  GraduationCap,
  Layers,
  Menu,
  MessageSquare,
  MonitorSmartphone,
  Sparkles,
  TrendingUp,
  Users,
  Video,
  X,
} from "lucide-react"
import { useState } from "react"

import { Appearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { getDefaultHomeRoute } from "@/utils"

const NAV_LINKS = [
  { href: "#tong-quan", label: "Tổng quan" },
  { href: "#gia-tri", label: "Giá trị" },
  { href: "#giai-phap", label: "Giải pháp" },
  { href: "#trai-nghiem", label: "Trải nghiệm" },
  { href: "#attention-monitoring", label: "Hỗ trợ tập trung" },
]

const VALUE_PROPOSITIONS = [
  {
    icon: Layers,
    title: "Quản lý dạy và học trực tuyến tập trung",
    description:
      "Hợp nhất lớp học, bài giảng, bài tập và theo dõi học tập trên một không gian gọn gàng, dễ sử dụng.",
  },
  {
    icon: BookOpen,
    title: "Tổ chức lớp học và nội dung thuận tiện",
    description:
      "Sắp xếp bài học và tài liệu học tập mạch lạc, giúp giáo viên giảng dạy và học viên ôn tập thuận tiện trong mọi buổi học.",
  },
  {
    icon: ClipboardCheck,
    title: "Giao bài, kiểm tra và theo dõi kết quả",
    description:
      "Hỗ trợ giao bài tập, tổ chức bài kiểm tra trực tuyến và nắm bắt kết quả học tập rõ ràng, kịp thời.",
  },
  {
    icon: Eye,
    title: "Quan sát mức độ tham gia trong lớp học",
    description:
      "Hỗ trợ giáo viên nhận biết những gián đoạn trong quá trình học trực tuyến để chủ động đồng hành cùng học viên.",
  },
  {
    icon: MonitorSmartphone,
    title: "Trải nghiệm học tập thuận tiện và liền mạch",
    description:
      "Giao diện hiện đại, rõ ràng trên máy tính, máy tính bảng và điện thoại, giúp người dạy và người học tập trung trọn vẹn vào buổi học.",
  },
]

const CUSTOMER_SOLUTIONS = [
  {
    icon: Building2,
    title: "Nhà trường và đơn vị đào tạo",
    summary:
      "Hỗ trợ quản lý hoạt động đào tạo trực tuyến tập trung, chuẩn hóa việc tổ chức lớp học và nâng cao tính nhất quán trong giảng dạy.",
    highlights: [
      "Tập trung hóa hoạt động dạy và học trực tuyến trên một nền tảng",
      "Giữ sự đồng bộ về nội dung và trải nghiệm lớp học",
      "Dễ dàng triển khai cho nhiều chương trình và lớp học khác nhau",
    ],
  },
  {
    icon: Users,
    title: "Giáo viên",
    summary:
      "Giảm sự phân tán khi tổ chức lớp học, quản lý bài giảng, giao bài kiểm tra và theo dõi học viên trong suốt khóa học.",
    highlights: [
      "Quản lý lớp học, bài giảng và tài liệu tại cùng một nơi",
      "Giao bài tập, kiểm tra và nắm bắt kết quả nhanh chóng",
      "Chủ động quan sát và hỗ trợ học viên kịp thời",
    ],
  },
  {
    icon: GraduationCap,
    title: "Học viên",
    summary:
      "Dễ dàng tham gia lớp học trực tuyến, tiếp cận tài liệu, hoàn thành bài tập và theo dõi tiến độ học tập của bản thân.",
    highlights: [
      "Vào lớp học và xem bài giảng thuận tiện trên mọi thiết bị",
      "Thực hiện bài tập và bài kiểm tra với trải nghiệm rõ ràng",
      "Chủ động theo dõi kết quả và hành trình học tập cá nhân",
    ],
  },
]

const EXPERIENCE_HIGHLIGHTS = [
  {
    step: "01",
    icon: Video,
    title: "Tổ chức lớp học trực tuyến",
    description:
      "Không gian lớp học rõ ràng, sẵn sàng cho buổi dạy và học trực tiếp ngay trên trình duyệt.",
  },
  {
    step: "02",
    icon: BookOpen,
    title: "Tiếp cận bài giảng và tài liệu",
    description:
      "Nội dung bài học và tài liệu đi kèm được trình bày gọn gàng, dễ dàng xem lại khi cần.",
  },
  {
    step: "03",
    icon: MessageSquare,
    title: "Tương tác trong quá trình học",
    description:
      "Giáo viên và học viên kết nối, trao đổi và thảo luận thuận tiện xuyên suốt buổi học.",
  },
  {
    step: "04",
    icon: ClipboardCheck,
    title: "Thực hiện bài tập và kiểm tra",
    description:
      "Trải nghiệm làm bài tập và bài kiểm tra trực tuyến tập trung, trực quan và dễ theo dõi.",
  },
  {
    step: "05",
    icon: TrendingUp,
    title: "Theo dõi kết quả học tập",
    description:
      "Nắm bắt tiến độ và kết quả để giáo viên và học viên chủ động đồng hành trong suốt khóa học.",
  },
]

const ATTENTION_TRUST_POINTS = [
  "Chỉ đóng vai trò hỗ trợ giáo viên quan sát mức độ tham gia và nâng cao sự gắn kết trong lớp học trực tuyến.",
  "AI không tự xác định gian lận, không tự xử phạt và không tự đánh giá học viên.",
  "Giáo viên luôn là người chủ động xem xét, trao đổi và hỗ trợ người học theo ngữ cảnh thực tế.",
]

export function LandingPage() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const authenticated = isLoggedIn()
  const { user } = useAuth()
  const workspaceHref = getDefaultHomeRoute(user)

  return (
    <div className="min-h-screen flex flex-col bg-background text-foreground overflow-x-clip">
      <a
        href="#noi-dung-chinh"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-primary-foreground"
      >
        Chuyển tới nội dung chính
      </a>

      {/* Sticky Header */}
      <header className="sticky top-0 z-40 border-b border-border/80 bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/85">
        <div className="mx-auto flex h-16 max-w-[1280px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <Logo to="/" />

          <nav
            aria-label="Điều hướng trang giới thiệu"
            className="hidden lg:flex items-center gap-6"
          >
            {NAV_LINKS.map((link) => (
              <a
                key={link.href}
                href={link.href}
                className="text-sm font-medium text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-md px-1 py-0.5"
              >
                {link.label}
              </a>
            ))}
          </nav>

          <div className="flex items-center gap-2">
            <Appearance />

            {authenticated ? (
              <Button
                asChild
                size="sm"
                className="hidden sm:inline-flex gap-1.5"
              >
                <Link to={workspaceHref as never}>
                  Vào không gian làm việc
                  <ArrowRight className="size-3.5" aria-hidden="true" />
                </Link>
              </Button>
            ) : (
              <div className="hidden sm:flex items-center gap-2">
                <Button asChild variant="ghost" size="sm">
                  <Link to="/login">Đăng nhập</Link>
                </Button>
                <Button asChild size="sm" className="gap-1.5">
                  <Link to="/signup">
                    Bắt đầu trải nghiệm
                    <ArrowRight className="size-3.5" aria-hidden="true" />
                  </Link>
                </Button>
              </div>
            )}

            <Button
              type="button"
              variant="outline"
              size="icon"
              className="lg:hidden"
              aria-label={mobileMenuOpen ? "Đóng menu" : "Mở menu"}
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen((prev) => !prev)}
            >
              {mobileMenuOpen ? (
                <X className="size-4" aria-hidden="true" />
              ) : (
                <Menu className="size-4" aria-hidden="true" />
              )}
            </Button>
          </div>
        </div>

        {mobileMenuOpen && (
          <div className="border-t border-border bg-surface lg:hidden">
            <div className="mx-auto max-w-[1280px] space-y-1 px-4 py-3 sm:px-6">
              {NAV_LINKS.map((link) => (
                <a
                  key={link.href}
                  href={link.href}
                  onClick={() => setMobileMenuOpen(false)}
                  className="block rounded-lg px-3 py-2 text-sm font-medium text-foreground hover:bg-surface-secondary"
                >
                  {link.label}
                </a>
              ))}
              <div className="flex flex-col gap-2 pt-3 border-t border-border/75 sm:hidden">
                {authenticated ? (
                  <Button asChild size="sm" className="w-full justify-center">
                    <Link
                      to={workspaceHref as never}
                      onClick={() => setMobileMenuOpen(false)}
                    >
                      Vào không gian làm việc
                    </Link>
                  </Button>
                ) : (
                  <>
                    <Button
                      asChild
                      variant="outline"
                      size="sm"
                      className="w-full justify-center"
                    >
                      <Link
                        to="/login"
                        onClick={() => setMobileMenuOpen(false)}
                      >
                        Đăng nhập
                      </Link>
                    </Button>
                    <Button asChild size="sm" className="w-full justify-center">
                      <Link
                        to="/signup"
                        onClick={() => setMobileMenuOpen(false)}
                      >
                        Bắt đầu trải nghiệm
                      </Link>
                    </Button>
                  </>
                )}
              </div>
            </div>
          </div>
        )}
      </header>

      <main id="noi-dung-chinh" className="flex-1">
        {/* Hero Section */}
        <section
          id="tong-quan"
          className="border-b border-border/70 bg-background py-14 sm:py-20 lg:py-24"
        >
          <div className="mx-auto grid max-w-[1280px] items-center gap-10 px-4 sm:px-6 lg:grid-cols-12 lg:gap-12 lg:px-8">
            <div className="space-y-6 lg:col-span-7">
              <Badge
                variant="outline"
                className="border-primary/35 bg-primary-soft px-3 py-1 text-xs font-medium text-foreground"
              >
                Nền tảng dạy và học trực tuyến eduFocus
              </Badge>

              <h1 className="text-3xl font-semibold tracking-tight text-foreground sm:text-4xl lg:text-5xl lg:leading-[1.12]">
                AdaptiveLearn AI — Nền tảng học tập trực tuyến thông minh
              </h1>

              <p className="max-w-2xl text-base leading-relaxed text-muted-foreground sm:text-lg">
                Giải pháp giúp nhà trường, giáo viên và học viên kết nối trong
                một không gian học tập trực tuyến tập trung — từ tổ chức lớp
                học, chia sẻ bài giảng, giao bài kiểm tra cho đến hỗ trợ giáo
                viên quan sát mức độ tham gia của người học.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                {authenticated ? (
                  <Button asChild size="lg" className="gap-2">
                    <Link to={workspaceHref as never}>
                      Vào không gian làm việc
                      <ArrowRight className="size-4" aria-hidden="true" />
                    </Link>
                  </Button>
                ) : (
                  <Button asChild size="lg" className="gap-2">
                    <Link to="/signup">
                      Bắt đầu trải nghiệm
                      <ArrowRight className="size-4" aria-hidden="true" />
                    </Link>
                  </Button>
                )}

                <Button
                  asChild
                  variant="outline"
                  size="lg"
                  className="bg-surface"
                >
                  <a href="#gia-tri">Khám phá giá trị</a>
                </Button>

                {!authenticated && (
                  <Button asChild variant="ghost" size="lg">
                    <Link to="/login">Đăng nhập</Link>
                  </Button>
                )}
              </div>
            </div>

            {/* Online Learning Experience Illustration */}
            <div className="lg:col-span-5">
              <Card
                aria-label="Minh họa không gian học tập trực tuyến"
                className="border-border bg-surface p-5 sm:p-6 shadow-sm space-y-5"
              >
                <div className="flex items-center justify-between gap-3 border-b border-border/75 pb-3.5">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span
                      className="size-2 shrink-0 rounded-full bg-brand-amber"
                      aria-hidden="true"
                    />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-foreground">
                        Lớp học trực tuyến · eduFocus
                      </p>
                      <p className="text-xs text-muted-foreground">
                        Không gian dạy và học liền mạch
                      </p>
                    </div>
                  </div>
                  <Badge
                    variant="outline"
                    className="shrink-0 text-[11px] font-medium"
                  >
                    Đang diễn ra
                  </Badge>
                </div>

                <div className="grid gap-3">
                  {[
                    {
                      icon: BookOpen,
                      title: "Bài giảng & Tài liệu",
                      description:
                        "Sắp xếp nội dung rõ ràng để học viên dễ tiếp cận và ôn tập.",
                    },
                    {
                      icon: ClipboardCheck,
                      title: "Bài tập & Kiểm tra",
                      description:
                        "Giao bài thuận tiện, làm bài tập trung và theo dõi kết quả nhanh chóng.",
                    },
                    {
                      icon: Sparkles,
                      title: "Hỗ trợ tập trung",
                      description:
                        "Giúp giáo viên nhận biết gián đoạn và đồng hành kịp thời cùng học viên.",
                    },
                  ].map((item) => {
                    const Icon = item.icon
                    return (
                      <div
                        key={item.title}
                        className="flex items-start gap-3 rounded-lg border border-border/70 bg-background/70 p-3.5"
                      >
                        <div className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-md bg-primary-soft text-primary">
                          <Icon className="size-4" aria-hidden="true" />
                        </div>
                        <div className="min-w-0 space-y-0.5">
                          <p className="text-sm font-medium text-foreground">
                            {item.title}
                          </p>
                          <p className="text-xs leading-relaxed text-muted-foreground">
                            {item.description}
                          </p>
                        </div>
                      </div>
                    )
                  })}
                </div>

                <p className="rounded-md border border-primary/25 bg-primary-soft/60 px-3 py-2 text-xs text-foreground">
                  Tất cả hoạt động giảng dạy, học tập và tương tác được kết nối
                  gọn gàng trong một không gian duy nhất.
                </p>
              </Card>
            </div>
          </div>
        </section>

        {/* Giá trị nổi bật */}
        <section
          id="gia-tri"
          className="scroll-mt-20 border-b border-border/70 py-14 sm:py-20"
        >
          <div className="mx-auto max-w-[1280px] space-y-10 px-4 sm:px-6 lg:px-8">
            <div className="max-w-2xl space-y-2.5">
              <p className="text-xs font-semibold uppercase tracking-wide text-primary">
                Giá trị nổi bật
              </p>
              <h2 className="text-2xl font-semibold tracking-tight text-foreground sm:text-3xl">
                Đơn giản hóa việc dạy và học trực tuyến mỗi ngày
              </h2>
              <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
                AdaptiveLearn AI giúp giảm thao tác rời rạc giữa nhiều công cụ,
                để giáo viên và học viên tập trung hơn vào chất lượng buổi học.
              </p>
            </div>

            <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
              {VALUE_PROPOSITIONS.map((item) => {
                const Icon = item.icon
                return (
                  <Card
                    key={item.title}
                    className="flex flex-col gap-3 border-border bg-surface p-6"
                  >
                    <div className="flex size-10 items-center justify-center rounded-lg bg-primary-soft text-primary">
                      <Icon className="size-5" aria-hidden="true" />
                    </div>
                    <h3 className="text-base font-semibold leading-snug text-foreground">
                      {item.title}
                    </h3>
                    <p className="text-sm leading-relaxed text-muted-foreground">
                      {item.description}
                    </p>
                  </Card>
                )
              })}
            </div>
          </div>
        </section>

        {/* Giải pháp dành cho khách hàng */}
        <section
          id="giai-phap"
          className="scroll-mt-20 border-b border-border/70 bg-surface/50 py-14 sm:py-20"
        >
          <div className="mx-auto max-w-[1280px] space-y-10 px-4 sm:px-6 lg:px-8">
            <div className="max-w-2xl space-y-2.5">
              <p className="text-xs font-semibold uppercase tracking-wide text-primary">
                Giải pháp dành cho khách hàng
              </p>
              <h2 className="text-2xl font-semibold tracking-tight text-foreground sm:text-3xl">
                Phù hợp cho từng nhóm người dùng trong hoạt động đào tạo
              </h2>
              <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
                Mang lại giá trị thiết thực cho công tác tổ chức đào tạo, giảng
                dạy và học tập trực tuyến.
              </p>
            </div>

            <div className="grid gap-5 lg:grid-cols-3">
              {CUSTOMER_SOLUTIONS.map((item) => {
                const Icon = item.icon
                return (
                  <Card
                    key={item.title}
                    className="flex flex-col gap-4 border-border bg-surface p-6"
                  >
                    <div className="flex size-10 items-center justify-center rounded-lg bg-primary-soft text-primary">
                      <Icon className="size-5" aria-hidden="true" />
                    </div>

                    <div className="space-y-1.5">
                      <h3 className="text-lg font-semibold text-foreground">
                        {item.title}
                      </h3>
                      <p className="text-sm leading-relaxed text-muted-foreground">
                        {item.summary}
                      </p>
                    </div>

                    <ul className="space-y-2 pt-1 text-sm text-foreground/90">
                      {item.highlights.map((highlight) => (
                        <li
                          key={highlight}
                          className="flex items-start gap-2.5"
                        >
                          <CheckCircle2
                            className="mt-0.5 size-4 shrink-0 text-primary"
                            aria-hidden="true"
                          />
                          <span>{highlight}</span>
                        </li>
                      ))}
                    </ul>
                  </Card>
                )
              })}
            </div>
          </div>
        </section>

        {/* Trải nghiệm học tập trực tuyến */}
        <section
          id="trai-nghiem"
          className="scroll-mt-20 border-b border-border/70 py-14 sm:py-20"
        >
          <div className="mx-auto max-w-[1280px] space-y-10 px-4 sm:px-6 lg:px-8">
            <div className="max-w-2xl space-y-2.5">
              <p className="text-xs font-semibold uppercase tracking-wide text-primary">
                Trải nghiệm học tập trực tuyến
              </p>
              <h2 className="text-2xl font-semibold tracking-tight text-foreground sm:text-3xl">
                Một hành trình học tập trọn vẹn từ đầu đến cuối khóa
              </h2>
              <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
                Từ lúc mở lớp học đến khi theo dõi kết quả, mọi trải nghiệm đều
                được thiết kế rõ ràng và dễ nắm bắt.
              </p>
            </div>

            <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              {EXPERIENCE_HIGHLIGHTS.map((item) => {
                const Icon = item.icon
                return (
                  <li
                    key={item.step}
                    className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-semibold text-primary tabular-nums">
                        {item.step}
                      </span>
                      <Icon
                        className="size-4 text-muted-foreground"
                        aria-hidden="true"
                      />
                    </div>
                    <h3 className="text-sm font-semibold leading-snug text-foreground">
                      {item.title}
                    </h3>
                    <p className="text-xs leading-relaxed text-muted-foreground">
                      {item.description}
                    </p>
                  </li>
                )
              })}
            </ol>
          </div>
        </section>

        {/* Attention Monitoring (Commercial Benefit Framing) */}
        <section
          id="attention-monitoring"
          className="scroll-mt-20 border-b border-border/70 bg-surface/50 py-14 sm:py-20"
        >
          <div className="mx-auto max-w-[1280px] px-4 sm:px-6 lg:px-8">
            <Card className="border-primary/35 bg-surface p-6 sm:p-8 lg:p-10">
              <div className="grid gap-8 lg:grid-cols-12 lg:items-start">
                <div className="space-y-3 lg:col-span-5">
                  <Badge
                    variant="outline"
                    className="border-primary/40 bg-primary-soft text-foreground text-xs font-medium"
                  >
                    Attention Monitoring
                  </Badge>
                  <h2 className="text-2xl font-semibold tracking-tight text-foreground sm:text-3xl">
                    Hỗ trợ giáo viên quan sát mức độ tham gia trong lớp học
                  </h2>
                  <p className="text-sm leading-relaxed text-muted-foreground">
                    AI hỗ trợ giáo viên nhận biết những gián đoạn trong quá
                    trình học trực tuyến, từ đó chủ động quan sát và hỗ trợ học
                    viên kịp thời.
                  </p>
                </div>

                <ul className="space-y-3 lg:col-span-7">
                  {ATTENTION_TRUST_POINTS.map((point) => (
                    <li
                      key={point}
                      className="flex items-start gap-3 rounded-lg border border-border bg-background/70 p-3.5 text-sm text-foreground"
                    >
                      <CheckCircle2
                        className="mt-0.5 size-4 shrink-0 text-primary"
                        aria-hidden="true"
                      />
                      <span>{point}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </Card>
          </div>
        </section>

        {/* Final CTA */}
        <section className="py-14 sm:py-20">
          <div className="mx-auto max-w-[1280px] px-4 sm:px-6 lg:px-8">
            <div className="rounded-2xl border border-border bg-surface px-6 py-10 text-center sm:px-10 sm:py-14 space-y-5">
              <h2 className="mx-auto max-w-2xl text-2xl font-semibold tracking-tight text-foreground sm:text-3xl">
                Bắt đầu xây dựng lớp học trực tuyến gọn gàng cùng eduFocus
              </h2>
              <p className="mx-auto max-w-xl text-sm leading-relaxed text-muted-foreground sm:text-base">
                Đăng ký tài khoản để trải nghiệm ngay không gian dạy và học trực
                tuyến, hoặc đăng nhập để tiếp tục lớp học của bạn.
              </p>
              <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
                {authenticated ? (
                  <Button asChild size="lg" className="gap-2">
                    <Link to={workspaceHref as never}>
                      Vào không gian làm việc
                      <ArrowRight className="size-4" aria-hidden="true" />
                    </Link>
                  </Button>
                ) : (
                  <>
                    <Button asChild size="lg" className="gap-2">
                      <Link to="/signup">
                        Đăng ký ngay
                        <ArrowRight className="size-4" aria-hidden="true" />
                      </Link>
                    </Button>
                    <Button asChild variant="outline" size="lg">
                      <Link to="/login">Đăng nhập</Link>
                    </Button>
                  </>
                )}
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* Footer (no fabricated contact info) */}
      <footer className="border-t border-border/80 bg-surface/60">
        <div className="mx-auto max-w-[1280px] px-4 py-10 sm:px-6 lg:px-8">
          <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-3">
            <div className="space-y-3">
              <Logo to="/" />
              <p className="max-w-xs text-xs leading-relaxed text-muted-foreground">
                AdaptiveLearn AI (eduFocus) — Nền tảng học tập trực tuyến thông
                minh dành cho nhà trường, giáo viên và học viên.
              </p>
            </div>

            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-foreground">
                Khám phá
              </h3>
              <ul className="space-y-2 text-xs text-muted-foreground">
                {NAV_LINKS.map((link) => (
                  <li key={link.href}>
                    <a
                      href={link.href}
                      className="transition-colors hover:text-foreground"
                    >
                      {link.label}
                    </a>
                  </li>
                ))}
              </ul>
            </div>

            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-foreground">
                Bắt đầu
              </h3>
              <ul className="space-y-2 text-xs text-muted-foreground">
                {authenticated ? (
                  <li>
                    <Link
                      to={workspaceHref as never}
                      className="transition-colors hover:text-foreground"
                    >
                      Vào không gian làm việc
                    </Link>
                  </li>
                ) : (
                  <>
                    <li>
                      <Link
                        to="/signup"
                        className="transition-colors hover:text-foreground"
                      >
                        Đăng ký ngay
                      </Link>
                    </li>
                    <li>
                      <Link
                        to="/login"
                        className="transition-colors hover:text-foreground"
                      >
                        Đăng nhập
                      </Link>
                    </li>
                  </>
                )}
              </ul>
            </div>
          </div>

          <div className="mt-8 border-t border-border/75 pt-5 text-xs text-muted-foreground">
            AdaptiveLearn AI (eduFocus)
          </div>
        </div>
      </footer>
    </div>
  )
}
