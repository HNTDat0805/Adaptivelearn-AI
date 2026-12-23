/**
 * Role-Based Access Control (RBAC) and Permission frontend utility.
 * Authoritative role definitions match backend SystemRole (STUDENT, TEACHER, ADMIN).
 * Authoritative permission definitions match backend SystemPermission.
 */

export const SystemRole = {
  STUDENT: "STUDENT",
  TEACHER: "TEACHER",
  ADMIN: "ADMIN",
  USER: "USER",
} as const

export type SystemRoleType = (typeof SystemRole)[keyof typeof SystemRole]

export const ALLOWED_SYSTEM_ROLES: readonly SystemRoleType[] = [
  SystemRole.STUDENT,
  SystemRole.TEACHER,
  SystemRole.ADMIN,
]

export type RoleInput = SystemRoleType | string

export const SystemPermission = {
  // Profile
  PROFILE_READ: "profile:read",
  PROFILE_UPDATE: "profile:update",

  // Course management
  COURSE_READ: "course:read",
  COURSE_CREATE: "course:create",
  COURSE_UPDATE: "course:update",
  COURSE_DELETE: "course:delete",

  // Lesson management
  LESSON_READ: "lesson:read",
  LESSON_CREATE: "lesson:create",
  LESSON_UPDATE: "lesson:update",
  LESSON_DELETE: "lesson:delete",

  // Assessment management
  ASSESSMENT_READ: "assessment:read",
  ASSESSMENT_SUBMIT: "assessment:submit",
  ASSESSMENT_CREATE: "assessment:create",
  ASSESSMENT_UPDATE: "assessment:update",
  ASSESSMENT_GRADE: "assessment:grade",

  // Analytics & Educator view
  STUDENT_READ: "student:read",
  ANALYTICS_READ: "analytics:read",
  ANALYTICS_EXPORT: "analytics:export",

  // Administration
  USER_READ: "user:read",
  USER_MANAGE: "user:manage",
  SYSTEM_ADMIN: "system:admin",
} as const

export type SystemPermissionType =
  (typeof SystemPermission)[keyof typeof SystemPermission]

export type PermissionInput = SystemPermissionType | string

/**
 * Minimal user interface required for role and permission checks.
 * Compatible with UserResponse from @/client and useAuth user state.
 */
export interface UserWithRoles {
  id?: string
  email?: string
  roles?: ReadonlyArray<string> | null
  permissions?: ReadonlyArray<string> | null
}

/**
 * Normalizes a role string to uppercase trimmed format.
 * Returns empty string if input is null, undefined, or not a string.
 */
export function normalizeRole(role: unknown): string {
  if (typeof role !== "string") {
    return ""
  }
  return role.trim().toUpperCase()
}

/**
 * Validates whether a normalized string matches a known SystemRole (USER or ADMIN).
 */
export function isValidSystemRole(role: unknown): role is SystemRoleType {
  const normalized = normalizeRole(role)
  return ALLOWED_SYSTEM_ROLES.includes(normalized as SystemRoleType)
}

/**
 * Safely extracts normalized system roles from a user object.
 * Filters out unknown, empty, or legacy roles.
 */
export function getUserRoles(
  user: UserWithRoles | null | undefined,
): SystemRoleType[] {
  if (!user || !Array.isArray(user.roles)) {
    return []
  }
  return user.roles.map(normalizeRole).filter(isValidSystemRole)
}

/**
 * Checks if a user has a specific role (case-insensitive, fail-closed).
 */
export function hasRole(
  user: UserWithRoles | null | undefined,
  role: RoleInput,
): boolean {
  if (!user || !Array.isArray(user.roles) || user.roles.length === 0) {
    return false
  }
  const normalizedTarget = normalizeRole(role)
  if (!normalizedTarget || !isValidSystemRole(normalizedTarget)) {
    return false
  }
  return user.roles.some((r) => normalizeRole(r) === normalizedTarget)
}

/**
 * Checks if a user has at least one of the specified roles (OR logic).
 */
export function hasAnyRole(
  user: UserWithRoles | null | undefined,
  roles: ReadonlyArray<RoleInput>,
): boolean {
  if (!user || !Array.isArray(user.roles) || user.roles.length === 0) {
    return false
  }
  if (!Array.isArray(roles) || roles.length === 0) {
    return false
  }

  const validTargets = new Set(
    roles.map(normalizeRole).filter(isValidSystemRole),
  )

  if (validTargets.size === 0) {
    return false
  }

  return user.roles.some((r) =>
    validTargets.has(normalizeRole(r) as SystemRoleType),
  )
}

/**
 * Convenience helper: checks if user has STUDENT role.
 */
export function isStudent(user: UserWithRoles | null | undefined): boolean {
  return hasRole(user, SystemRole.STUDENT)
}

/**
 * Convenience helper: checks if user has TEACHER role.
 */
export function isTeacher(user: UserWithRoles | null | undefined): boolean {
  return hasRole(user, SystemRole.TEACHER)
}

/**
 * Convenience helper: checks if user holds a non-admin account role (STUDENT or TEACHER).
 */
export function isUser(user: UserWithRoles | null | undefined): boolean {
  return hasAnyRole(user, [SystemRole.STUDENT, SystemRole.TEACHER])
}

/**
 * Convenience helper: checks if user has ADMIN role.
 */
export function isAdmin(user: UserWithRoles | null | undefined): boolean {
  return hasRole(user, SystemRole.ADMIN)
}

/**
 * Convenience helper: checks if user has any valid system role (STUDENT, TEACHER, or ADMIN).
 */
export function hasValidRole(user: UserWithRoles | null | undefined): boolean {
  return hasAnyRole(user, [
    SystemRole.STUDENT,
    SystemRole.TEACHER,
    SystemRole.ADMIN,
  ])
}

/**
 * Normalizes a permission string to lowercase trimmed format.
 */
export function normalizePermission(permission: unknown): string {
  if (typeof permission !== "string") {
    return ""
  }
  return permission.trim().toLowerCase()
}

/**
 * Safely extracts backend-granted permissions from a user object.
 * ADMIN users automatically possess all system permissions.
 */
export function getUserPermissions(
  user: UserWithRoles | null | undefined,
): string[] {
  if (!user) {
    return []
  }
  if (isAdmin(user)) {
    return Object.values(SystemPermission)
  }
  if (!Array.isArray(user.permissions)) {
    return []
  }
  return Array.from(
    new Set(user.permissions.map(normalizePermission).filter(Boolean)),
  )
}

/**
 * Checks if a user possesses a specific backend permission (or is ADMIN).
 */
export function hasPermission(
  user: UserWithRoles | null | undefined,
  permission: PermissionInput,
): boolean {
  if (!user) {
    return false
  }
  const normalizedTarget = normalizePermission(permission)
  if (!normalizedTarget) {
    return false
  }
  if (isAdmin(user)) {
    return true
  }
  if (!Array.isArray(user.permissions) || user.permissions.length === 0) {
    return false
  }
  return user.permissions.some(
    (p) => normalizePermission(p) === normalizedTarget,
  )
}

/**
 * Checks if a user possesses at least one of the specified permissions (or is ADMIN).
 */
export function hasAnyPermission(
  user: UserWithRoles | null | undefined,
  permissions: ReadonlyArray<PermissionInput>,
): boolean {
  if (!user || !Array.isArray(permissions) || permissions.length === 0) {
    return false
  }
  const targets = permissions.map(normalizePermission).filter(Boolean)
  if (targets.length === 0) {
    return false
  }
  if (isAdmin(user)) {
    return true
  }
  const userPermSet = new Set(getUserPermissions(user))
  return targets.some((t) => userPermSet.has(t))
}

/**
 * Checks if a user possesses ALL specified permissions (or is ADMIN).
 */
export function hasAllPermissions(
  user: UserWithRoles | null | undefined,
  permissions: ReadonlyArray<PermissionInput>,
): boolean {
  if (!user || !Array.isArray(permissions) || permissions.length === 0) {
    return false
  }
  const targets = permissions.map(normalizePermission).filter(Boolean)
  if (targets.length === 0) {
    return false
  }
  if (isAdmin(user)) {
    return true
  }
  const userPermSet = new Set(getUserPermissions(user))
  return targets.every((t) => userPermSet.has(t))
}

/**
 * Single authoritative default home route for an authenticated user based on role.
 * - ADMIN -> /admin/dashboard
 * - Pure TEACHER (without STUDENT) -> /teacher
 * - STUDENT or dual-role TEACHER+STUDENT -> /user/dashboard
 */
export function getDefaultHomeRoute(
  user: UserWithRoles | null | undefined,
): "/admin/dashboard" | "/teacher" | "/user/dashboard" {
  if (isAdmin(user)) {
    return "/admin/dashboard"
  }
  if (isTeacher(user) && !isStudent(user)) {
    return "/teacher"
  }
  return "/user/dashboard"
}
