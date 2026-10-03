import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"

import {
  AuthService,
  type LoginRequest,
  type RegisterRequest,
  type UserResponse,
} from "@/client"
import { handleError } from "@/utils"
import useCustomToast from "./useCustomToast"

const isLoggedIn = () => {
  return localStorage.getItem("access_token") !== null
}

const useAuth = () => {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()

  const { data: user, isLoading: isUserLoading } = useQuery<
    UserResponse | null,
    Error
  >({
    queryKey: ["currentUser"],
    queryFn: async () => {
      try {
        const response = await AuthService.getMeApiV1AuthMeGet()
        return response.data
      } catch (_err) {
        localStorage.removeItem("access_token")
        return null
      }
    },
    enabled: isLoggedIn(),
  })

  const signUpMutation = useMutation({
    mutationFn: (data: RegisterRequest) =>
      AuthService.registerApiV1AuthRegisterPost({ body: data }),
    onSuccess: () => {
      navigate({ to: "/login" })
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["currentUser"] })
    },
  })

  const login = async (data: {
    email?: string
    username?: string
    password: string
  }) => {
    const email = data.email || data.username || ""
    const response = await AuthService.loginApiV1AuthLoginPost({
      body: {
        email,
        password: data.password,
      } as LoginRequest,
    })
    localStorage.setItem("access_token", response.data.access_token)
  }

  const loginMutation = useMutation({
    mutationFn: login,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["currentUser"] })
      navigate({ to: "/" })
    },
    onError: handleError.bind(showErrorToast),
  })

  const logout = () => {
    try {
      AuthService.logoutApiV1AuthLogoutPost().catch(() => {})
    } finally {
      localStorage.removeItem("access_token")
      queryClient.clear()
      navigate({ to: "/login" })
    }
  }

  return {
    signUpMutation,
    loginMutation,
    logout,
    user,
    isUserLoading,
  }
}

export { isLoggedIn }
export default useAuth
