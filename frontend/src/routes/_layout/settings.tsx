import { createFileRoute } from "@tanstack/react-router"
import { CheckCircle2, KeyRound, ShieldCheck, UserCheck } from "lucide-react"

import ChangePassword from "@/components/UserSettings/ChangePassword"
import DeleteAccount from "@/components/UserSettings/DeleteAccount"
import UserInformation from "@/components/UserSettings/UserInformation"
import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useAuth from "@/hooks/useAuth"
import { normalizeRole, SystemRole } from "@/utils"

function SessionAndPermissionsInfo() {
  const { user: currentUser, permissions, isAdmin } = useAuth()
  if (!currentUser) return null

  return (
    <Card className="mt-4">
      <CardHeader>
        <CardTitle className="text-base flex items-center gap-2">
          <KeyRound className="size-4 text-primary" />
          Phiên đăng nhập &amp; Phân quyền
        </CardTitle>
        <CardDescription className="text-xs">
          Vai trò đang kích hoạt và các quyền được hệ thống cấp trong phiên hiện
          tại
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4 text-xs">
        <div className="grid sm:grid-cols-3 gap-4">
          <div className="rounded-lg border p-3 space-y-1">
            <span className="text-muted-foreground">Vai trò hệ thống</span>
            <div className="flex flex-wrap gap-1.5 pt-1">
              {(currentUser.roles ?? []).map((role) => (
                <Badge
                  key={role}
                  variant={
                    normalizeRole(role) === SystemRole.ADMIN
                      ? "destructive"
                      : "outline"
                  }
                  className="gap-1 font-mono text-xs"
                >
                  {normalizeRole(role) === SystemRole.ADMIN ? (
                    <ShieldCheck className="size-3" />
                  ) : (
                    <UserCheck className="size-3 text-primary" />
                  )}
                  {role}
                </Badge>
              ))}
            </div>
          </div>

          <div className="rounded-lg border p-3 space-y-1">
            <span className="text-muted-foreground">Trạng thái phiên</span>
            <div className="flex items-center gap-1.5 pt-1 font-semibold text-success">
              <CheckCircle2 className="size-4" aria-hidden="true" />
              <span>Phiên xác thực đang hoạt động</span>
            </div>
          </div>

          <div className="rounded-lg border p-3 space-y-1">
            <span className="text-muted-foreground">Ngày tạo tài khoản</span>
            <div className="pt-1 font-mono text-foreground">
              {new Date(currentUser.created_at).toLocaleDateString()}
            </div>
          </div>
        </div>

        <div className="rounded-lg border p-3 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-foreground">
              Quyền hệ thống được cấp ({permissions.length})
            </span>
            {isAdmin && (
              <Badge variant="secondary" className="text-[10px] font-mono">
                Toàn quyền quản trị
              </Badge>
            )}
          </div>
          {permissions.length === 0 ? (
            <p className="text-muted-foreground">
              Quyền truy cập người dùng tiêu chuẩn.
            </p>
          ) : (
            <div className="flex flex-wrap gap-1.5 pt-1">
              {permissions.map((perm) => (
                <Badge
                  key={perm}
                  variant="secondary"
                  className="font-mono text-[10px]"
                >
                  {perm}
                </Badge>
              ))}
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  )
}

const tabsConfig = [
  { value: "my-profile", title: "Hồ sơ của tôi", component: UserInformation },
  {
    value: "session",
    title: "Phiên & Phân quyền",
    component: SessionAndPermissionsInfo,
  },
  { value: "password", title: "Mật khẩu", component: ChangePassword },
  { value: "danger-zone", title: "Vùng nguy hiểm", component: DeleteAccount },
]

export const Route = createFileRoute("/_layout/settings")({
  component: UserSettings,
  head: () => ({
    meta: [
      {
        title: "Hồ sơ & Cài đặt - AdaptiveLearn AI",
      },
    ],
  }),
})

export function UserSettings() {
  const { user: currentUser, isAdmin } = useAuth()
  const finalTabs = isAdmin ? tabsConfig.slice(0, 4) : tabsConfig

  if (!currentUser) {
    return null
  }

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Cài đặt Tài khoản</h1>
        <p className="text-muted-foreground">
          Quản lý thông tin tài khoản, chi tiết phiên đăng nhập và tùy chọn cá
          nhân
        </p>
      </div>

      <Tabs defaultValue="my-profile">
        <TabsList className="flex flex-wrap h-auto justify-start">
          {finalTabs.map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value}>
              {tab.title}
            </TabsTrigger>
          ))}
        </TabsList>
        {finalTabs.map((tab) => (
          <TabsContent key={tab.value} value={tab.value}>
            <tab.component />
          </TabsContent>
        ))}
      </Tabs>
    </div>
  )
}

export default UserSettings
