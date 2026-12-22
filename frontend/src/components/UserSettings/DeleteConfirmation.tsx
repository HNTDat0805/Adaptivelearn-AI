import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { PasswordInput } from "@/components/ui/password-input"
import { AccountService } from "@/services/accountService"
import { clearSessionTokens } from "@/services/authSession"
import { getApiErrorMessage } from "@/utils"

const DeleteConfirmation = () => {
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState("")
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  const deleteMutation = useMutation({
    mutationFn: () => AccountService.deleteAccount(password),
    onSuccess: () => {
      setOpen(false)
      setPassword("")
      clearSessionTokens()
      queryClient.clear()
      toast.success("Tài khoản của bạn đã được xóa vĩnh viễn.")
      navigate({ to: "/login" })
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể xóa tài khoản."))
    },
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!password) {
      toast.error("Vui lòng nhập mật khẩu để xác nhận.")
      return
    }
    deleteMutation.mutate()
  }

  return (
    <div className="mt-4">
      <Dialog
        open={open}
        onOpenChange={(next) => {
          setOpen(next)
          if (!next) setPassword("")
        }}
      >
        <DialogTrigger asChild>
          <Button variant="destructive" size="sm">
            Xóa tài khoản
          </Button>
        </DialogTrigger>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Xác nhận xóa tài khoản</DialogTitle>
            <DialogDescription>
              Hành động này không thể hoàn tác. Tài khoản và dữ liệu học tập cá
              nhân của bạn sẽ bị xóa vĩnh viễn. Nếu bạn đang sở hữu khóa học
              hoặc lớp học, hãy chuyển giao hoặc xóa chúng trước.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="delete-account-password">
                Nhập mật khẩu hiện tại để xác nhận
              </Label>
              <PasswordInput
                id="delete-account-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Mật khẩu hiện tại"
                autoComplete="current-password"
                required
              />
            </div>
            <DialogFooter className="gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setOpen(false)}
                disabled={deleteMutation.isPending}
              >
                Hủy
              </Button>
              <Button
                type="submit"
                variant="destructive"
                disabled={deleteMutation.isPending || !password}
              >
                {deleteMutation.isPending ? "Đang xóa..." : "Xác nhận xóa"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export default DeleteConfirmation
