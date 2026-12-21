import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"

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
  isTransientAuthError,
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
      } catch (err) {
        if (isTransientAuthError(err)) {
          return null
        }
        clearSessionTokens()
        if (
          typeof window !== "undefined" &&
          window.location.pathname !== "/login"
        ) {
          window.location.href = "/login"
        }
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
    setSessionTokens(response.data.access_token, response.data.refresh_token)
    return response.data
  }

  const loginMutation = useMutation({
    mutationFn: login,
    onSuccess: (authData) => {
      queryClient.invalidateQueries({ queryKey: ["currentUser"] })
      const roles = Array.isArray(authData?.user?.roles)
        ? authData.user.roles.map((r) => String(r).trim().toUpperCase())
        : []
      const hasAdminRole = roles.includes("ADMIN")
      const hasTeacherRole = roles.includes("TEACHER")
      if (hasTeacherRole && !hasAdminRole) {
        navigate({ to: "/teacher" })
      } else {
        navigate({ to: "/" })
      }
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
