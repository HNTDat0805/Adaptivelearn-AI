import { AlertTriangle } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"

/**
 * ChangePassword — Password update is managed server-side via admin.
 * The backend does not expose a self-service change-password endpoint.
 */
const ChangePassword = () => {
  return (
    <div className="max-w-md">
      <h3 className="text-lg font-semibold py-4">Đổi mật khẩu</h3>
      <Alert>
        <AlertTriangle className="h-4 w-4" />
        <AlertTitle>Tính năng chưa khả dụng</AlertTitle>
        <AlertDescription>
          Chức năng tự đổi mật khẩu hiện chưa được kích hoạt. Vui lòng liên hệ
          quản trị viên để được hỗ trợ đổi mật khẩu.
        </AlertDescription>
      </Alert>
    </div>
  )
}

export default ChangePassword
