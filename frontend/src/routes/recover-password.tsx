import { useMutation } from "@tanstack/react-query"
import {
  createFileRoute,
  Link as RouterLink,
  redirect,
} from "@tanstack/react-router"
import { MailCheck } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { AuthLayout } from "@/components/Common/AuthLayout"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { isLoggedIn } from "@/hooks/useAuth"
import { AccountService } from "@/services/accountService"
import { getApiErrorMessage } from "@/utils"

export const Route = createFileRoute("/recover-password")({
  component: RecoverPassword,
  beforeLoad: async () => {
    if (isLoggedIn()) {
      throw redirect({ to: "/user/dashboard" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Khôi phục mật khẩu - eduFocus",
      },
    ],
  }),
})

export function RecoverPassword() {
  const [email, setEmail] = useState("")
  const [submittedMessage, setSubmittedMessage] = useState<string | null>(null)

  const recoveryMutation = useMutation({
    mutationFn: () => AccountService.requestPasswordRecovery(email.trim()),
    onSuccess: (res) => {
      setSubmittedMessage(
        res.message ||
          "Nếu email tồn tại trong hệ thống, liên kết đặt lại mật khẩu đã được gửi tới hộp thư của bạn.",
      )
      toast.success("Đã gửi yêu cầu khôi phục mật khẩu.")
    },
    onError: (err: unknown) => {
      toast.error(
        getApiErrorMessage(err, "Không thể gửi yêu cầu khôi phục mật khẩu."),
      )
    },
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!email.trim()) {
      toast.error("Vui lòng nhập email tài khoản của bạn.")
      return
    }
    recoveryMutation.mutate()
  }

  return (
    <AuthLayout>
      <div className="flex flex-col gap-6">
        <div className="flex flex-col items-start gap-1.5 text-left">
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">
            Khôi phục mật khẩu
          </h1>
          <p className="text-sm text-muted-foreground">
            Nhập email tài khoản để nhận liên kết đặt lại mật khẩu
          </p>
        </div>

        {submittedMessage ? (
          <div
            role="status"
            className="flex items-start gap-3 border-y border-border/75 py-4 text-left text-sm"
          >
            <MailCheck
              className="mt-0.5 size-4 shrink-0 text-primary"
              aria-hidden="true"
            />
            <div className="space-y-1">
              <p className="font-semibold text-foreground">
                Kiểm tra hộp thư của bạn
              </p>
              <p className="text-muted-foreground leading-relaxed">
                {submittedMessage}
              </p>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <div className="space-y-1.5">
              <Label htmlFor="recovery-email">Email</Label>
              <Input
                id="recovery-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="user@example.com"
                autoComplete="email"
                required
              />
            </div>
            <Button type="submit" disabled={recoveryMutation.isPending}>
              {recoveryMutation.isPending
                ? "Đang gửi..."
                : "Gửi liên kết đặt lại"}
            </Button>
          </form>
        )}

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
