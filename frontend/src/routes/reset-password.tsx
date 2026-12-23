import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Link as RouterLink,
  redirect,
  useNavigate,
} from "@tanstack/react-router"
import { useState } from "react"
import { toast } from "sonner"
import { z } from "zod"

import { AuthLayout } from "@/components/Common/AuthLayout"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { PasswordInput } from "@/components/ui/password-input"
import { AccountService } from "@/services/accountService"
import { clearSessionTokens } from "@/services/authSession"
import { getApiErrorMessage } from "@/utils"

z.config({ jitless: true })

const searchSchema = z.object({
  token: z.string().catch(""),
})

export const Route = createFileRoute("/reset-password")({
  component: ResetPassword,
  validateSearch: searchSchema,
  beforeLoad: async ({ search }) => {
    if (!search.token) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Đặt lại mật khẩu - eduFocus",
      },
    ],
  }),
})

function ResetPassword() {
  const { token } = Route.useSearch()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [newPassword, setNewPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")

  const resetMutation = useMutation({
    mutationFn: () =>
      AccountService.resetPassword({
        token,
        new_password: newPassword,
      }),
    onSuccess: (res) => {
      clearSessionTokens()
      queryClient.clear()
      toast.success(res.message || "Đặt lại mật khẩu thành công.")
      navigate({ to: "/login" })
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể đặt lại mật khẩu."))
    },
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (newPassword.length < 8) {
      toast.error("Mật khẩu mới phải có ít nhất 8 ký tự.")
      return
    }
    if (newPassword !== confirmPassword) {
      toast.error("Xác nhận mật khẩu mới không khớp.")
      return
    }
    resetMutation.mutate()
  }

  return (
    <AuthLayout>
      <div className="flex flex-col gap-6">
        <div className="flex flex-col items-center gap-2 text-center">
          <h1 className="text-2xl font-bold">Đặt lại mật khẩu</h1>
          <p className="text-sm text-muted-foreground">
            Nhập mật khẩu mới cho tài khoản của bạn
          </p>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div className="space-y-1.5">
            <Label htmlFor="reset-new-password">Mật khẩu mới</Label>
            <PasswordInput
              id="reset-new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Tối thiểu 8 ký tự"
              autoComplete="new-password"
              minLength={8}
              required
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="reset-confirm-password">
              Xác nhận mật khẩu mới
            </Label>
            <PasswordInput
              id="reset-confirm-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Nhập lại mật khẩu mới"
              autoComplete="new-password"
              minLength={8}
              required
            />
          </div>
          <Button type="submit" disabled={resetMutation.isPending}>
            {resetMutation.isPending ? "Đang lưu..." : "Đặt lại mật khẩu"}
          </Button>
        </form>

        <div className="text-center text-sm">
          <RouterLink to="/login" className="underline underline-offset-4">
            Quay lại đăng nhập
          </RouterLink>
        </div>
      </div>
    </AuthLayout>
  )
}
