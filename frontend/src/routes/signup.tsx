import { zodResolver } from "@hookform/resolvers/zod"
import {
  createFileRoute,
  Link as RouterLink,
  redirect,
} from "@tanstack/react-router"
import { Lock, Mail, User } from "lucide-react"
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

z.config({ jitless: true })

const formSchema = z
  .object({
    email: z.email({ message: "Địa chỉ email không hợp lệ" }),
    full_name: z.string().min(1, { message: "Vui lòng nhập họ và tên" }),
    password: z
      .string()
      .min(1, { message: "Vui lòng nhập mật khẩu" })
      .min(8, { message: "Mật khẩu phải có ít nhất 8 ký tự" }),
    confirm_password: z
      .string()
      .min(1, { message: "Vui lòng xác nhận mật khẩu" }),
  })
  .refine((data) => data.password === data.confirm_password, {
    message: "Mật khẩu xác nhận không khớp",
    path: ["confirm_password"],
  })

type FormData = z.infer<typeof formSchema>

export const Route = createFileRoute("/signup")({
  component: SignUp,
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
        title: "Đăng ký - AdaptiveLearn AI",
      },
    ],
  }),
})

export function SignUp() {
  const { signUpMutation } = useAuth()
  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      email: "",
      full_name: "",
      password: "",
      confirm_password: "",
    },
  })

  const onSubmit = (data: FormData) => {
    if (signUpMutation.isPending) return

    // exclude confirm_password from submission data
    const { confirm_password: _confirm_password, ...submitData } = data
    signUpMutation.mutate(submitData)
  }

  return (
    <AuthLayout>
      <Form {...form}>
        <form
          onSubmit={form.handleSubmit(onSubmit)}
          className="flex flex-col gap-6"
        >
          <div className="space-y-1.5 text-center">
            <h1 className="text-2xl font-bold tracking-tight text-brand-navy dark:text-foreground">
              Tạo tài khoản mới
            </h1>
            <p className="text-sm text-muted-foreground leading-relaxed">
              Đăng ký để tham gia lớp học, khóa học và bài kiểm tra trực tuyến.
            </p>
          </div>

          <div className="grid gap-4">
            <FormField
              control={form.control}
              name="full_name"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Họ và tên</FormLabel>
                  <div className="relative">
                    <User
                      className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 size-4 text-muted-foreground"
                      aria-hidden="true"
                    />
                    <FormControl>
                      <Input
                        data-testid="full-name-input"
                        placeholder="Nguyễn Văn A"
                        type="text"
                        autoComplete="name"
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
              name="email"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Email</FormLabel>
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
                  <FormLabel>Mật khẩu</FormLabel>
                  <FormControl>
                    <PasswordInput
                      data-testid="password-input"
                      placeholder="Mật khẩu"
                      autoComplete="new-password"
                      startIcon={<Lock className="size-4" aria-hidden="true" />}
                      className="h-12 rounded-xl border-border-strong bg-surface text-sm transition-colors focus-visible:border-primary focus-visible:ring-primary/20"
                      {...field}
                    />
                  </FormControl>
                  <FormMessage className="text-xs font-medium" />
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="confirm_password"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Xác nhận mật khẩu</FormLabel>
                  <FormControl>
                    <PasswordInput
                      data-testid="confirm-password-input"
                      placeholder="Nhập lại mật khẩu"
                      autoComplete="new-password"
                      startIcon={<Lock className="size-4" aria-hidden="true" />}
                      className="h-12 rounded-xl border-border-strong bg-surface text-sm transition-colors focus-visible:border-primary focus-visible:ring-primary/20"
                      {...field}
                    />
                  </FormControl>
                  <FormMessage className="text-xs font-medium" />
                </FormItem>
              )}
            />

            <LoadingButton
              type="submit"
              className="mt-1 h-12 w-full rounded-xl text-[15px] font-semibold shadow-xs"
              loading={signUpMutation.isPending}
            >
              Đăng ký
            </LoadingButton>
          </div>

          <div className="border-t border-border/70 pt-4 text-center text-sm text-muted-foreground">
            Đã có tài khoản?{" "}
            <RouterLink
              to="/login"
              className="font-semibold text-primary hover:text-primary-hover underline-offset-4 hover:underline"
            >
              Đăng nhập
            </RouterLink>
          </div>
        </form>
      </Form>
    </AuthLayout>
  )
}
