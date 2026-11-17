import {
  Brain,
  CheckCircle2,
  GraduationCap,
  Lock,
  Sparkles,
} from "lucide-react"

import { Appearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import { AiBadge } from "@/components/DesignSystem/AdaptivePrimitives"
import { Footer } from "./Footer"

interface AuthLayoutProps {
  children: React.ReactNode
}

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="grid min-h-svh lg:grid-cols-2 bg-background">
      {/* Left Column: Deep Teal Brand Identity Panel */}
      <div className="relative hidden lg:flex flex-col justify-between bg-brand-deep-teal p-12 text-sidebar-foreground border-r border-sidebar-border">
        <div className="flex items-center justify-between">
          <Logo variant="full" tone="sidebar" asLink={true} />
          <AiBadge
            label="Trí tuệ Thích ứng"
            className="bg-brand-mint/15 border-brand-mint/30 text-brand-mint"
          />
        </div>

        <div className="my-auto max-w-md space-y-8">
          <div className="space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-brand-amber/30 bg-brand-amber/12 px-3 py-1 text-xs font-medium text-brand-amber">
              <GraduationCap className="size-3.5" aria-hidden="true" />
              <span>Giáo dục Trực tuyến Lấy người học làm trung tâm</span>
            </div>
            <h2 className="text-3xl font-bold tracking-tight text-white sm:text-[34px] leading-tight">
              Làm chủ tri thức cá nhân hóa với AI minh bạch.
            </h2>
            <p className="text-sm text-sidebar-foreground/80 leading-relaxed">
              AdaptiveLearn AI kết hợp lộ trình học tập có cấu trúc với nhịp độ
              thích ứng, chẩn đoán mức độ thành thạo kiến thức và giám sát quan
              sát bảo vệ quyền riêng tư.
            </p>
          </div>

          <div className="space-y-3.5">
            <div className="flex items-start gap-3.5 rounded-xl border border-sidebar-border bg-sidebar-accent/70 p-4">
              <div className="rounded-lg bg-brand-mint/15 p-2 text-brand-mint shrink-0">
                <Brain className="size-5" aria-hidden="true" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-white">
                  Thành thạo Kiến thức &amp; Gợi ý Cá nhân hóa
                </h3>
                <p className="text-xs text-sidebar-foreground/75 mt-1 leading-relaxed">
                  Điều chỉnh độ khó theo thời gian thực và đề xuất lộ trình ôn
                  tập phù hợp với tốc độ tiếp thu của bạn.
                </p>
              </div>
            </div>

            <div className="flex items-start gap-3.5 rounded-xl border border-sidebar-border bg-sidebar-accent/70 p-4">
              <div className="rounded-lg bg-brand-amber/15 p-2 text-brand-amber shrink-0">
                <Lock className="size-5" aria-hidden="true" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-white">
                  Giám sát Quan sát Bảo vệ Quyền riêng tư
                </h3>
                <p className="text-xs text-sidebar-foreground/75 mt-1 leading-relaxed">
                  Chỉ xử lý tín hiệu phi sinh trắc học về trạng thái camera và
                  cửa sổ học tập, tuyệt đối không lưu video thô trên máy chủ.
                </p>
              </div>
            </div>

            <div className="flex items-start gap-3.5 rounded-xl border border-sidebar-border bg-sidebar-accent/70 p-4">
              <div className="rounded-lg bg-ai-accent/25 p-2 text-brand-mint shrink-0">
                <Sparkles className="size-5" aria-hidden="true" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-white">
                  Kiến trúc Phân quyền Hai vai trò Gọn gàng
                </h3>
                <p className="text-xs text-sidebar-foreground/75 mt-1 leading-relaxed">
                  Không gian học tập USER và cổng quản trị ADMIN được kiểm soát
                  chặt chẽ bởi chính sách phân quyền máy chủ.
                </p>
              </div>
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between border-t border-sidebar-border pt-6 text-xs text-sidebar-foreground/70">
          <div className="flex items-center gap-2">
            <CheckCircle2
              className="size-4 text-brand-mint"
              aria-hidden="true"
            />
            <span>Nền tảng Kiểm chứng Toàn diện</span>
          </div>
          <span className="font-mono">RBAC USER &amp; ADMIN</span>
        </div>
      </div>

      {/* Right Column: Clean Warm Mist Workspace with Crisp White Form Card */}
      <div className="flex flex-col justify-between p-6 md:p-10 bg-background">
        <div className="flex justify-between items-center">
          <div className="lg:hidden">
            <Logo variant="full" tone="default" asLink={true} />
          </div>
          <div className="ml-auto">
            <Appearance />
          </div>
        </div>

        <div className="flex flex-1 items-center justify-center py-8">
          <div className="w-full max-w-sm rounded-2xl border border-border bg-card p-6 sm:p-8 shadow-xs">
            {children}
          </div>
        </div>

        <Footer />
      </div>
    </div>
  )
}
