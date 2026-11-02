/**
 * Role-Based Access Control (RBAC) frontend utility.
 * Authoritative role definitions match backend SystemRole.
 */

export const SystemRole = {
  STUDENT: "STUDENT",
  TEACHER: "TEACHER",
  ADMIN: "ADMIN",
} as const

export type SystemRoleType = (typeof SystemRole)[keyof typeof SystemRole]

export type RoleInput = SystemRoleType | string

/**
 * Minimal user interface required for role checks.
 * Compatible with UserResponse from @/client and useAuth user state.
 */
export interface UserWithRoles {
  roles?: Array<string> | null
  [key: string]: unknown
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
 * Validates whether a normalized string matches a known SystemRole.
 */
export function isValidSystemRole(role: unknown): role is SystemRoleType {
  const normalized = normalizeRole(role)
  return Object.values(SystemRole).includes(normalized as SystemRoleType)
}

/**
 * Safely extracts normalized system roles from a user object.
 * Filters out unknown, empty, or invalid roles.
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
 *
 * @param user - User object containing a roles array, or null/undefined
 * @param role - Target role to check (e.g. "TEACHER", "teacher", SystemRole.TEACHER)
 * @returns boolean - True if user possesses the role, false otherwise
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
 *
 * @param user - User object containing a roles array, or null/undefined
 * @param roles - Array of target roles to match against
 * @returns boolean - True if user possesses at least one valid role, false otherwise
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
 * Convenience helper: checks if user has ADMIN role.
 */
export function isAdmin(user: UserWithRoles | null | undefined): boolean {
  return hasRole(user, SystemRole.ADMIN)
}

/**
 * Convenience helper: checks if user is TEACHER or ADMIN.
 * Used for educator-scoped features and routes where administrators
 * possess supervisory educator permissions.
 */
export function isTeacherOrAdmin(
  user: UserWithRoles | null | undefined,
): boolean {
  return hasAnyRole(user, [SystemRole.TEACHER, SystemRole.ADMIN])
}
