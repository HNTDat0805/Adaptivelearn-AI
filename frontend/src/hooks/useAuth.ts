import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import axios from "axios"

import {
  AuthService,
  type LoginRequest,
  type RegisterRequest,
  type UserResponse,
} from "@/client"
import { client } from "@/client/client.gen"
import {
  clearSessionTokens,
  getRefreshToken,
  hasActiveSession,
  setSessionTokens,
} from "@/services/authSession"
import {
  hasAllPermissions as checkHasAllPermissions,
  hasAnyPermission as checkHasAnyPermission,
  hasAnyRole as checkHasAnyRole,
  hasPermission as checkHasPermission,
  hasRole as checkHasRole,
  hasValidRole as checkHasValidRole,
  isAdmin as checkIsAdmin,
  isStudent as checkIsStudent,
  isTeacher as checkIsTeacher,
  isUser as checkIsUser,
  getDefaultHomeRoute,
  getUserPermissions,
  handleError,
  type PermissionInput,
  type RoleInput,
  SystemPermission,
} from "@/utils"
import useCustomToast from "./useCustomToast"

const isLoggedIn = () => {
  return hasActiveSession()
}

function getHttpStatus(err: unknown): number | undefined {
  if (axios.isAxiosError(err)) {
    return err.response?.status
  }
  if (typeof err === "object" && err !== null) {
    const maybe = err as { response?: { status?: number }; status?: number }
    return maybe.response?.status ?? maybe.status
  }
  return undefined
}

const useAuth = () => {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()

  const {
    data: user,
    isLoading: isUserLoading,
    isError: isUserError,
    refetch: refetchUser,
  } = useQuery<UserResponse | null, Error>({
    queryKey: ["currentUser"],
    queryFn: async () => {
      try {
        const response = await AuthService.getMeApiV1AuthMeGet()
        return response.data
      } catch (err) {
        // Only terminate session on definitive 401 authentication failure.
        // Transient network / 5xx errors must NOT force-logout the user.
        if (getHttpStatus(err) === 401) {
          clearSessionTokens()
          if (
            typeof window !== "undefined" &&
            window.location.pathname !== "/login"
          ) {
            window.location.href = "/login"
          }
          return null
        }
        throw err instanceof Error ? err : new Error("Failed to verify session")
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
    setSessionTokens(response.data.access_token, response.data.refresh_token)
    return response.data
  }

  const loginMutation = useMutation({
    mutationFn: login,
    onSuccess: (authData) => {
      queryClient.invalidateQueries({ queryKey: ["currentUser"] })
      navigate({ to: getDefaultHomeRoute(authData?.user) as never })
    },
    onError: handleError.bind(showErrorToast),
  })

  const logout = async () => {
    const refreshToken = getRefreshToken()
    try {
      await client.instance
        .post(
          "/api/v1/auth/logout",
          refreshToken ? { refresh_token: refreshToken } : undefined,
        )
        .catch(() => {})
    } finally {
      clearSessionTokens()
      queryClient.clear()
      navigate({ to: "/login" })
    }
  }

  const isStudent = checkIsStudent(user)
  const isTeacher = checkIsTeacher(user)
  const isUser = checkIsUser(user)
  const isAdmin = checkIsAdmin(user)
  const hasValidRole = checkHasValidRole(user)
  const hasRole = (role: RoleInput) => checkHasRole(user, role)
  const hasAnyRole = (roles: ReadonlyArray<RoleInput>) =>
    checkHasAnyRole(user, roles)

  const permissions = getUserPermissions(user)
  const hasPermission = (permission: PermissionInput) =>
    checkHasPermission(user, permission)
  const hasAnyPermission = (perms: ReadonlyArray<PermissionInput>) =>
    checkHasAnyPermission(user, perms)
  const hasAllPermissions = (perms: ReadonlyArray<PermissionInput>) =>
    checkHasAllPermissions(user, perms)

  const canTeach = isTeacher || isAdmin
  const canCreateCourse =
    canTeach && hasPermission(SystemPermission.COURSE_CREATE)
  const canManageAssessments =
    canTeach &&
    hasAnyPermission([
      SystemPermission.ASSESSMENT_CREATE,
      SystemPermission.ASSESSMENT_UPDATE,
      SystemPermission.ASSESSMENT_GRADE,
    ])
  const canViewClassIntelligence =
    canTeach &&
    hasAnyPermission([
      SystemPermission.STUDENT_READ,
      SystemPermission.ASSESSMENT_GRADE,
    ])

  return {
    signUpMutation,
    loginMutation,
    logout,
    user,
    isUserLoading,
    isUserError,
    refetchUser,
    isStudent,
    isTeacher,
    isUser,
    isAdmin,
    hasValidRole,
    hasRole,
    hasAnyRole,
    permissions,
    hasPermission,
    hasAnyPermission,
    hasAllPermissions,
    canCreateCourse,
    canManageAssessments,
    canViewClassIntelligence,
  }
}

export { isLoggedIn }
export default useAuth
