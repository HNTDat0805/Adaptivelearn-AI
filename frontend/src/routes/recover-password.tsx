import {
  createFileRoute,
  Link as RouterLink,
  redirect,
} from "@tanstack/react-router"
import { MailCheck } from "lucide-react"

import { AuthLayout } from "@/components/Common/AuthLayout"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { isLoggedIn } from "@/hooks/useAuth"

export const Route = createFileRoute("/recover-password")({
  component: RecoverPassword,
  beforeLoad: async () => {
    if (isLoggedIn()) {
      throw redirect({ to: "/" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Recover Password - AdaptiveLearn AI",
      },
    ],
  }),
})

function RecoverPassword() {
  return (
    <AuthLayout>
      <div className="flex flex-col gap-6">
        <div className="flex flex-col items-center gap-2 text-center">
          <h1 className="text-2xl font-bold">Password Recovery</h1>
          <p className="text-sm text-muted-foreground">
            Contact your administrator to reset your password
          </p>
        </div>

        <Alert>
          <MailCheck className="h-4 w-4" />
          <AlertTitle>Self-service recovery not available</AlertTitle>
          <AlertDescription>
            Automated password recovery is not enabled for this platform.
            Please contact your administrator to have your password reset.
          </AlertDescription>
        </Alert>

        <div className="text-center text-sm">
          Remember your password?{" "}
          <RouterLink to="/login" className="underline underline-offset-4">
            Log in
          </RouterLink>
        </div>
      </div>
    </AuthLayout>
  )
}
