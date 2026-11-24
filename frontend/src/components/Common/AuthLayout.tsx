import { Appearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import { Footer } from "./Footer"

interface AuthLayoutProps {
  children: React.ReactNode
}

const BRAND_POINTS = [
  "Tổ chức lớp học trực tuyến ổn định với điều phối micro, camera và trò chuyện.",
  "Quản lý khóa học, học phần và bài kiểm tra trực quan cho giảng viên và học viên.",
  "AI theo dõi mức độ chú ý chạy nền, bảo vệ quyền riêng tư và không tự động kết luận gian lận.",
]

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="grid min-h-svh lg:grid-cols-2 bg-background">
      {/* Brand panel in Deep Navy (#172554) */}
      <div className="relative hidden lg:flex flex-col justify-between bg-brand-navy p-12 text-white">
        <Logo variant="full" tone="inverted" asLink={true} />

        <div className="my-auto max-w-md space-y-6">
          <h2 className="text-3xl font-bold tracking-tight leading-tight">
            Dạy học tập trung, kết nối liền mạch.
          </h2>
          <ul className="space-y-3 text-sm text-white/80 leading-relaxed">
            {BRAND_POINTS.map((point) => (
              <li key={point} className="flex gap-3">
                <span
                  className="mt-2 size-1.5 shrink-0 rounded-full bg-brand-sky"
                  aria-hidden="true"
                />
                <span>{point}</span>
              </li>
            ))}
          </ul>
        </div>

        <p className="text-xs text-white/60">AdaptiveLearn AI</p>
      </div>

      {/* Form column */}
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
          <div className="w-full max-w-sm rounded-2xl border border-border bg-card p-6 sm:p-8">
            {children}
          </div>
        </div>

        <Footer />
      </div>
    </div>
  )
}
