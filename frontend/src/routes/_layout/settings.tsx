import { createFileRoute } from "@tanstack/react-router"

import ChangePassword from "@/components/UserSettings/ChangePassword"
import DeleteAccount from "@/components/UserSettings/DeleteAccount"
import UserInformation from "@/components/UserSettings/UserInformation"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useAuth from "@/hooks/useAuth"

const tabsConfig = [
  { value: "my-profile", title: "Hồ sơ của tôi", component: UserInformation },
  { value: "password", title: "Mật khẩu", component: ChangePassword },
  { value: "danger-zone", title: "Tài khoản", component: DeleteAccount },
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
  const { user: currentUser } = useAuth()

  if (!currentUser) {
    return null
  }

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Cài đặt Tài khoản</h1>
        <p className="text-muted-foreground">
          Quản lý thông tin hồ sơ và tùy chọn bảo mật cá nhân
        </p>
      </div>

      <Tabs defaultValue="my-profile">
        <TabsList className="flex flex-wrap h-auto justify-start">
          {tabsConfig.map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value}>
              {tab.title}
            </TabsTrigger>
          ))}
        </TabsList>
        {tabsConfig.map((tab) => (
          <TabsContent key={tab.value} value={tab.value}>
            <tab.component />
          </TabsContent>
        ))}
      </Tabs>
    </div>
  )
}

export default UserSettings
