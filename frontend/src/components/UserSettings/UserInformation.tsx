import { useQuery } from "@tanstack/react-query"

import { AuthService, type UserResponse } from "@/client"
import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import useAuth from "@/hooks/useAuth"
import { normalizeRole, SystemRole } from "@/utils"

const UserInformation = () => {
  const { user: currentUser } = useAuth()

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

  if (!userDetail) return null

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
        <CardContent className="flex flex-col gap-3">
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
          <div className="flex items-center gap-2">
            <span className="text-sm text-muted-foreground w-24">Vai trò</span>
            <div className="flex gap-1 flex-wrap">
              {(userDetail.roles ?? []).length > 0 ? (
                userDetail.roles!.map((role) => {
                  const normalized = normalizeRole(role)
                  const variant =
                    normalized === SystemRole.ADMIN ? "destructive" : "outline"
                  return (
                    <Badge key={role} variant={variant}>
                      {normalized || role}
                    </Badge>
                  )
                })
              ) : (
                <Badge variant="outline">{SystemRole.USER}</Badge>
              )}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-sm text-muted-foreground w-24">Mã ID</span>
            <span className="text-sm font-mono text-muted-foreground truncate max-w-[200px]">
              {userDetail.id}
            </span>
          </div>
        </CardContent>
      </Card>
      <p className="text-xs text-muted-foreground mt-3">
        Để cập nhật thông tin hồ sơ, vui lòng liên hệ quản trị viên.
      </p>
    </div>
  )
}

export default UserInformation
