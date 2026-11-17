import {
  createFileRoute,
  Link as RouterLink,
  redirect,
} from "@tanstack/react-router"
import { MailCheck } from "lucide-react"

import { AuthLayout } from "@/components/Common/AuthLayout"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { isLoggedIn } from "@/hooks/useAuth"

export const Route = createFileRoute("/recover-password")({
  component: RecoverPassword,
  beforeLoad: async () => {
    if (isLoggedIn()) {
      throw redirect({ to: "/" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Khôi phục mật khẩu - AdaptiveLearn AI",
      },
    ],
  }),
})

export function RecoverPassword() {
  return (
    <AuthLayout>
      <div className="flex flex-col gap-6">
        <div className="flex flex-col items-center gap-2 text-center">
          <h1 className="text-2xl font-bold">Khôi phục mật khẩu</h1>
          <p className="text-sm text-muted-foreground">
            Vui lòng liên hệ quản trị viên để đặt lại mật khẩu của bạn
          </p>
        </div>

        <Alert>
          <MailCheck className="h-4 w-4" />
          <AlertTitle>Chức năng tự khôi phục chưa khả dụng</AlertTitle>
          <AlertDescription>
            Tính năng khôi phục mật khẩu tự động hiện chưa được bật trên hệ
            thống. Vui lòng liên hệ quản trị viên để được hỗ trợ đặt lại mật
            khẩu.
          </AlertDescription>
        </Alert>

        <div className="text-center text-sm">
          Đã nhớ mật khẩu?{" "}
          <RouterLink to="/login" className="underline underline-offset-4">
            Đăng nhập
          </RouterLink>
        </div>
      </div>
    </AuthLayout>
  )
}
