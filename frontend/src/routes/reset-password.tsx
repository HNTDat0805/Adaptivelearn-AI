import {
  createFileRoute,
  Link as RouterLink,
  redirect,
} from "@tanstack/react-router"
import { z } from "zod"
import { ShieldAlert } from "lucide-react"

import { AuthLayout } from "@/components/Common/AuthLayout"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { isLoggedIn } from "@/hooks/useAuth"

const searchSchema = z.object({
  token: z.string().catch(""),
})

export const Route = createFileRoute("/reset-password")({
  component: ResetPassword,
  validateSearch: searchSchema,
  beforeLoad: async ({ search }) => {
    if (isLoggedIn()) {
      throw redirect({ to: "/" })
    }
    if (!search.token) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Reset Password - AdaptiveLearn AI",
      },
    ],
  }),
})

function ResetPassword() {
  return (
    <AuthLayout>
      <div className="flex flex-col gap-6">
        <div className="flex flex-col items-center gap-2 text-center">
          <h1 className="text-2xl font-bold">Reset Password</h1>
          <p className="text-sm text-muted-foreground">
            Password reset via link is not supported
          </p>
        </div>

        <Alert variant="destructive">
          <ShieldAlert className="h-4 w-4" />
          <AlertTitle>Password reset not available</AlertTitle>
          <AlertDescription>
            Token-based password reset is not enabled for this platform. Please
            contact your administrator to reset your password.
          </AlertDescription>
        </Alert>

        <div className="text-center text-sm">
          <RouterLink to="/login" className="underline underline-offset-4">
            Back to login
          </RouterLink>
        </div>
      </div>
    </AuthLayout>
  )
}
