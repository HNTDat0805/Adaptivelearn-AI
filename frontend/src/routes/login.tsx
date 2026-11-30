import { zodResolver } from "@hookform/resolvers/zod"
import {
  createFileRoute,
  Link as RouterLink,
  redirect,
} from "@tanstack/react-router"
import { AlertCircle, Lock, Mail } from "lucide-react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { AuthLayout } from "@/components/Common/AuthLayout"
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import { PasswordInput } from "@/components/ui/password-input"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { extractErrorMessage } from "@/utils"

z.config({ jitless: true })

const formSchema = z.object({
  username: z.string().email({ message: "Địa chỉ email không hợp lệ" }),
  password: z
    .string()
    .min(1, { message: "Vui lòng nhập mật khẩu" })
    .min(6, { message: "Mật khẩu phải có ít nhất 6 ký tự" }),
})

type FormData = z.infer<typeof formSchema>

export const Route = createFileRoute("/login")({
  component: Login,
  beforeLoad: async () => {
    if (isLoggedIn()) {
      throw redirect({
        to: "/",
      })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Đăng nhập - AdaptiveLearn AI",
      },
    ],
  }),
})

function Login() {
  const { loginMutation } = useAuth()
  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      username: "",
      password: "",
    },
  })

  const getInlineLoginError = (err: Error): string => {
    const raw = extractErrorMessage(err)
    if (raw === "Invalid email or password") {
      return "Email hoặc mật khẩu không đúng. Vui lòng kiểm tra lại."
    }
    return raw
  }

  const onSubmit = (data: FormData) => {
    if (loginMutation.isPending) return
    loginMutation.mutate(data)
  }

  return (
    <AuthLayout>
      <Form {...form}>
        <form
          onSubmit={form.handleSubmit(onSubmit)}
          onChange={() => {
            if (loginMutation.isError) {
              loginMutation.reset()
            }
          }}
          className="flex flex-col gap-6"
          noValidate
        >
          <div className="space-y-1.5 text-center">
            <h1 className="text-2xl font-bold tracking-tight text-brand-navy dark:text-foreground">
              Chào mừng trở lại!
            </h1>
            <p className="text-sm text-muted-foreground leading-relaxed">
              Đăng nhập để tiếp tục hành trình học tập của bạn.
            </p>
          </div>

          <div className="grid gap-4">
            <FormField
              control={form.control}
              name="username"
              render={({ field }) => (
                <FormItem>
                  <FormLabel className="text-sm font-medium text-foreground">
                    Email
                  </FormLabel>
                  <div className="relative">
                    <Mail
                      className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 size-4 text-muted-foreground"
                      aria-hidden="true"
                    />
                    <FormControl>
                      <Input
                        data-testid="email-input"
                        placeholder="user@example.com"
                        type="email"
                        autoComplete="email"
                        className="h-12 rounded-xl border-border-strong bg-surface pl-10 text-sm transition-colors focus-visible:border-primary focus-visible:ring-primary/20"
                        {...field}
                      />
                    </FormControl>
                  </div>
                  <FormMessage className="text-xs font-medium" />
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="password"
              render={({ field }) => (
                <FormItem>
                  <div className="flex items-center justify-between gap-2">
                    <FormLabel className="text-sm font-medium text-foreground">
                      Mật khẩu
                    </FormLabel>
                    <RouterLink
                      to="/recover-password"
                      className="text-xs sm:text-sm font-medium text-primary hover:text-primary-hover underline-offset-4 hover:underline rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      Quên mật khẩu?
                    </RouterLink>
                  </div>
                  <FormControl>
                    <PasswordInput
                      data-testid="password-input"
                      placeholder="Nhập mật khẩu"
                      autoComplete="current-password"
                      startIcon={<Lock className="size-4" aria-hidden="true" />}
                      className="h-12 rounded-xl border-border-strong bg-surface text-sm transition-colors focus-visible:border-primary focus-visible:ring-primary/20"
                      {...field}
                    />
                  </FormControl>
                  <FormMessage className="text-xs font-medium" />
                </FormItem>
              )}
            />

            {loginMutation.isError && loginMutation.error && (
              <div
                role="alert"
                data-testid="login-error-alert"
                className="flex items-start gap-2.5 rounded-xl border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-xs font-medium text-destructive"
              >
                <AlertCircle
                  className="mt-0.5 size-4 shrink-0"
                  aria-hidden="true"
                />
                <span>{getInlineLoginError(loginMutation.error)}</span>
              </div>
            )}

            <LoadingButton
              type="submit"
              loading={loginMutation.isPending}
              className="mt-1 h-12 w-full rounded-xl text-[15px] font-semibold shadow-xs"
            >
              Đăng nhập
            </LoadingButton>
          </div>

          <div className="border-t border-border/70 pt-4 text-center text-sm text-muted-foreground">
            Chưa có tài khoản?{" "}
            <RouterLink
              to="/signup"
              className="font-semibold text-primary hover:text-primary-hover underline-offset-4 hover:underline rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Đăng ký ngay
            </RouterLink>
          </div>
        </form>
      </Form>
    </AuthLayout>
  )
}
