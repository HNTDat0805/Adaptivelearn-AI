import { useMutation } from "@tanstack/react-query"
import { useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { PasswordInput } from "@/components/ui/password-input"
import useAuth from "@/hooks/useAuth"
import { AccountService } from "@/services/accountService"
import { getApiErrorMessage } from "@/utils"

const ChangePassword = () => {
  const { user: currentUser } = useAuth()
  const [currentPassword, setCurrentPassword] = useState("")
  const [newPassword, setNewPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")

  const changeMutation = useMutation({
    mutationFn: () =>
      AccountService.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      }),
    onSuccess: (res) => {
      setCurrentPassword("")
      setNewPassword("")
      setConfirmPassword("")
      toast.success(res.message || "Đổi mật khẩu thành công.")
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể đổi mật khẩu."))
    },
  })

  const sendResetLinkMutation = useMutation({
    mutationFn: (email: string) =>
      AccountService.requestPasswordRecovery(email),
    onSuccess: (res) => {
      toast.success(
        res.message ||
          "Nếu email tồn tại trong hệ thống, liên kết đặt lại mật khẩu đã được gửi.",
      )
    },
    onError: (err: unknown) => {
      toast.error(
        getApiErrorMessage(err, "Không thể gửi liên kết đặt lại mật khẩu."),
      )
    },
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!currentPassword) {
      toast.error("Vui lòng nhập mật khẩu hiện tại.")
      return
    }
    if (newPassword.length < 8) {
      toast.error("Mật khẩu mới phải có ít nhất 8 ký tự.")
      return
    }
    if (newPassword !== confirmPassword) {
      toast.error("Xác nhận mật khẩu mới không khớp.")
      return
    }
    if (newPassword === currentPassword) {
      toast.error("Mật khẩu mới phải khác mật khẩu hiện tại.")
      return
    }
    changeMutation.mutate()
  }

  return (
    <div className="max-w-md space-y-6">
      <div>
        <h3 className="text-lg font-semibold py-4">Đổi mật khẩu</h3>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="current-password">Mật khẩu hiện tại</Label>
            <PasswordInput
              id="current-password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="Nhập mật khẩu hiện tại"
              autoComplete="current-password"
              required
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="new-password">Mật khẩu mới</Label>
            <PasswordInput
              id="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Tối thiểu 8 ký tự"
              autoComplete="new-password"
              minLength={8}
              required
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="confirm-new-password">Xác nhận mật khẩu mới</Label>
            <PasswordInput
              id="confirm-new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Nhập lại mật khẩu mới"
              autoComplete="new-password"
              minLength={8}
              required
            />
          </div>
          <Button type="submit" disabled={changeMutation.isPending}>
            {changeMutation.isPending ? "Đang cập nhật..." : "Lưu mật khẩu mới"}
          </Button>
        </form>
      </div>

      {currentUser?.email && (
        <div className="border-t border-border pt-4 space-y-2">
          <p className="text-sm font-medium text-foreground">
            Quên mật khẩu hiện tại?
          </p>
          <p className="text-xs text-muted-foreground leading-relaxed">
            Gửi liên kết đặt lại mật khẩu tới email{" "}
            <span className="font-mono text-foreground">
              {currentUser.email}
            </span>
            .
          </p>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={sendResetLinkMutation.isPending}
            onClick={() => sendResetLinkMutation.mutate(currentUser.email)}
          >
            {sendResetLinkMutation.isPending
              ? "Đang gửi..."
              : "Gửi liên kết đặt lại qua email"}
          </Button>
        </div>
      )}
    </div>
  )
}

export default ChangePassword
