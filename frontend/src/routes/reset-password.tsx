import {
  createFileRoute,
  Link as RouterLink,
  redirect,
} from "@tanstack/react-router"
import { ShieldAlert } from "lucide-react"
import { z } from "zod"

import { AuthLayout } from "@/components/Common/AuthLayout"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { isLoggedIn } from "@/hooks/useAuth"

z.config({ jitless: true })

const searchSchema = z.object({
  token: z.string().catch(""),
})

export const Route = createFileRoute("/reset-password")({
  component: ResetPassword,
  validateSearch: searchSchema,
  beforeLoad: async ({ search }) => {
    if (isLoggedIn()) {
      throw redirect({ to: "/" })
    }
    if (!search.token) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Đặt lại mật khẩu - AdaptiveLearn AI",
      },
    ],
  }),
})

function ResetPassword() {
  return (
    <AuthLayout>
      <div className="flex flex-col gap-6">
        <div className="flex flex-col items-center gap-2 text-center">
          <h1 className="text-2xl font-bold">Đặt lại mật khẩu</h1>
          <p className="text-sm text-muted-foreground">
            Không hỗ trợ đặt lại mật khẩu qua liên kết
          </p>
        </div>

        <Alert variant="destructive">
          <ShieldAlert className="h-4 w-4" />
          <AlertTitle>Chức năng đặt lại mật khẩu chưa khả dụng</AlertTitle>
          <AlertDescription>
            Tính năng tự đặt lại mật khẩu hiện chưa được kích hoạt. Vui lòng
            liên hệ quản trị viên để được hỗ trợ đặt lại mật khẩu.
          </AlertDescription>
        </Alert>

        <div className="text-center text-sm">
          <RouterLink to="/login" className="underline underline-offset-4">
            Quay lại đăng nhập
          </RouterLink>
        </div>
      </div>
    </AuthLayout>
  )
}
