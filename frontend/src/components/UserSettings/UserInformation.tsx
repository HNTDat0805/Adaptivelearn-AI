import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useState } from "react"
import { toast } from "sonner"

import { AuthService, type UserResponse } from "@/client"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import useAuth from "@/hooks/useAuth"
import { AccountService } from "@/services/accountService"
import { getApiErrorMessage } from "@/utils"

const UserInformation = () => {
  const { user: currentUser } = useAuth()
  const queryClient = useQueryClient()

  const { data: userDetail } = useQuery<UserResponse | null>({
    queryKey: ["currentUser"],
    queryFn: async () => {
      try {
        const response = await AuthService.getMeApiV1AuthMeGet()
        return response.data
      } catch {
        return null
      }
    },
    initialData: currentUser ?? undefined,
  })

  const [fullName, setFullName] = useState(userDetail?.full_name ?? "")
  const [email, setEmail] = useState(userDetail?.email ?? "")
  const [isEditing, setIsEditing] = useState(false)

  useEffect(() => {
    if (userDetail && !isEditing) {
      setFullName(userDetail.full_name ?? "")
      setEmail(userDetail.email ?? "")
    }
  }, [userDetail, isEditing])

  const updateMutation = useMutation({
    mutationFn: () =>
      AccountService.updateProfile({
        full_name: fullName.trim() || null,
        email: email.trim(),
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["currentUser"], updated)
      queryClient.invalidateQueries({ queryKey: ["currentUser"] })
      setIsEditing(false)
      toast.success("Đã cập nhật thông tin hồ sơ.")
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể cập nhật thông tin hồ sơ."))
    },
  })

  if (!userDetail) return null

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!email.trim()) {
      toast.error("Vui lòng nhập email hợp lệ.")
      return
    }
    updateMutation.mutate()
  }

  const handleCancel = () => {
    setFullName(userDetail.full_name ?? "")
    setEmail(userDetail.email ?? "")
    setIsEditing(false)
  }

  return (
    <div className="max-w-md">
      <h3 className="text-lg font-semibold py-4">Thông tin tài khoản</h3>
      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            {userDetail.full_name || "Chưa cập nhật tên"}
          </CardTitle>
          <CardDescription>{userDetail.email}</CardDescription>
        </CardHeader>
        <CardContent>
          {isEditing ? (
            <form onSubmit={handleSubmit} className="flex flex-col gap-4">
              <div className="space-y-1.5">
                <Label htmlFor="profile-full-name" className="text-sm">
                  Họ và tên
                </Label>
                <Input
                  id="profile-full-name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Nhập họ và tên"
                  maxLength={255}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="profile-email" className="text-sm">
                  Email
                </Label>
                <Input
                  id="profile-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="user@example.com"
                />
              </div>
              <div className="flex items-center gap-2 pt-1">
                <Button
                  type="submit"
                  size="sm"
                  disabled={updateMutation.isPending}
                >
                  {updateMutation.isPending ? "Đang lưu..." : "Lưu thay đổi"}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={handleCancel}
                  disabled={updateMutation.isPending}
                >
                  Hủy
                </Button>
              </div>
            </form>
          ) : (
            <div className="flex flex-col gap-3">
              <div className="flex items-center gap-2">
                <span className="text-sm text-muted-foreground w-24">
                  Họ và tên
                </span>
                <span className="text-sm font-medium">
                  {userDetail.full_name || "—"}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-sm text-muted-foreground w-24">Email</span>
                <span className="text-sm font-medium">{userDetail.email}</span>
              </div>
              <div className="pt-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setIsEditing(true)}
                >
                  Chỉnh sửa thông tin
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

export default UserInformation
