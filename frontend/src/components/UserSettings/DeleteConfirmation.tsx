import { ShieldAlert } from "lucide-react"

import {
  Alert,
  AlertDescription,
  AlertTitle,
} from "@/components/ui/alert"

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
        <AlertTitle>Account deletion not available</AlertTitle>
        <AlertDescription>
          Self-service account deletion is not currently supported. Please
          contact your administrator if you wish to remove your account.
        </AlertDescription>
      </Alert>
    </div>
  )
}

export default DeleteConfirmation
