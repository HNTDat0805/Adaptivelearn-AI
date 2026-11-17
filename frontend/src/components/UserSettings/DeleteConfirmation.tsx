import { ShieldAlert } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"

/**
 * DeleteConfirmation — Self-service account deletion is not supported.
 * The backend does not expose a DELETE /users/me endpoint.
 * Account removal must be performed by an administrator.
 */
const DeleteConfirmation = () => {
  return (
    <div className="max-w-md mt-3">
      <Alert variant="destructive">
        <ShieldAlert className="h-4 w-4" />
        <AlertTitle>Không thể tự xóa tài khoản</AlertTitle>
        <AlertDescription>
          Chức năng tự xóa tài khoản hiện chưa được hỗ trợ. Vui lòng liên hệ
          quản trị viên nếu bạn muốn gỡ bỏ tài khoản.
        </AlertDescription>
      </Alert>
    </div>
  )
}

export default DeleteConfirmation
