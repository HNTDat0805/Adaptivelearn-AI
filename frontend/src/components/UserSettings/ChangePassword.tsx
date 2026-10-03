import { AlertTriangle } from "lucide-react"

import {
  Alert,
  AlertDescription,
  AlertTitle,
} from "@/components/ui/alert"

/**
 * ChangePassword — Password update is managed server-side via admin.
 * The backend does not expose a self-service change-password endpoint.
 */
const ChangePassword = () => {
  return (
    <div className="max-w-md">
      <h3 className="text-lg font-semibold py-4">Change Password</h3>
      <Alert>
        <AlertTriangle className="h-4 w-4" />
        <AlertTitle>Feature not available</AlertTitle>
        <AlertDescription>
          Password self-service is not currently enabled. Please contact your
          administrator to change your password.
        </AlertDescription>
      </Alert>
    </div>
  )
}

export default ChangePassword
