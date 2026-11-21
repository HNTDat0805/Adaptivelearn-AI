import { expect, test } from "@playwright/test"

import {
  ALLOWED_SYSTEM_ROLES,
  getUserPermissions,
  getUserRoles,
  hasAllPermissions,
  hasAnyPermission,
  hasAnyRole,
  hasPermission,
  hasRole,
  hasValidRole,
  isAdmin,
  isUser,
  isValidSystemRole,
  normalizeRole,
  SystemPermission,
  SystemRole,
  type UserWithRoles,
} from "../src/utils/roles"

test.describe("Frontend RBAC Role Matching Utilities (2-Role ADMIN / USER)", () => {
  const standardUser: UserWithRoles = {
    id: "00000000-0000-0000-0000-000000000001",
    email: "user@adaptivelearn.ai",
    roles: ["USER"],
  }

  const adminUser: UserWithRoles = {
    id: "00000000-0000-0000-0000-000000000003",
    email: "admin@adaptivelearn.ai",
    roles: ["ADMIN"],
  }

  const multiRoleUser: UserWithRoles = {
    id: "00000000-0000-0000-0000-000000000004",
    email: "dean@adaptivelearn.ai",
    roles: ["USER", "ADMIN"],
  }

  const legacyRoleUser: UserWithRoles = {
    id: "00000000-0000-0000-0000-000000000005",
    email: "legacy@adaptivelearn.ai",
    roles: ["STUDENT", "TEACHER"],
  }

  test("SystemRole defines strictly USER and ADMIN", () => {
    expect(Object.keys(SystemRole).sort()).toEqual(["ADMIN", "USER"])
    expect(Object.values(SystemRole).sort()).toEqual(["ADMIN", "USER"])
    expect([...ALLOWED_SYSTEM_ROLES].sort()).toEqual(["ADMIN", "USER"])
  })

  test("normalizeRole trims and converts to uppercase safely", () => {
    expect(normalizeRole("user")).toBe("USER")
    expect(normalizeRole("  Admin  ")).toBe("ADMIN")
    expect(normalizeRole("")).toBe("")
    expect(normalizeRole(null)).toBe("")
    expect(normalizeRole(undefined)).toBe("")
    expect(normalizeRole(12345)).toBe("")
    expect(normalizeRole({})).toBe("")
  })

  test("isValidSystemRole validates only USER and ADMIN and rejects legacy roles", () => {
    expect(isValidSystemRole("USER")).toBe(true)
    expect(isValidSystemRole("ADMIN")).toBe(true)
    expect(isValidSystemRole("user")).toBe(true)
    expect(isValidSystemRole("admin")).toBe(true)

    // Legacy and alias roles must be rejected
    expect(isValidSystemRole("STUDENT")).toBe(false)
    expect(isValidSystemRole("TEACHER")).toBe(false)
    expect(isValidSystemRole("SUPER_ADMIN")).toBe(false)
    expect(isValidSystemRole("INSTRUCTOR")).toBe(false)
    expect(isValidSystemRole("LEARNER")).toBe(false)
    expect(isValidSystemRole("GUEST")).toBe(false)
    expect(isValidSystemRole("")).toBe(false)
    expect(isValidSystemRole(null)).toBe(false)
  })

  test("getUserRoles extracts valid roles and filters out legacy/unknown roles", () => {
    expect(getUserRoles(standardUser)).toEqual(["USER"])
    expect(getUserRoles(adminUser)).toEqual(["ADMIN"])
    expect(getUserRoles(multiRoleUser)).toEqual(["USER", "ADMIN"])
    expect(getUserRoles(legacyRoleUser)).toEqual([])
    expect(
      getUserRoles({
        roles: ["user", "STUDENT", "TEACHER", "SUPER_ADMIN", "  admin "],
      }),
    ).toEqual(["USER", "ADMIN"])
    expect(getUserRoles({ roles: [] })).toEqual([])
    expect(getUserRoles({ roles: null })).toEqual([])
    expect(getUserRoles(null)).toEqual([])
    expect(getUserRoles(undefined)).toEqual([])
  })

  test("USER role matching works accurately and denies ADMIN", () => {
    expect(isUser(standardUser)).toBe(true)
    expect(isAdmin(standardUser)).toBe(false)
    expect(hasValidRole(standardUser)).toBe(true)
    expect(hasRole(standardUser, SystemRole.USER)).toBe(true)
    expect(hasRole(standardUser, "user")).toBe(true)
    expect(hasRole(standardUser, SystemRole.ADMIN)).toBe(false)
  })

  test("ADMIN role matching works accurately", () => {
    expect(isAdmin(adminUser)).toBe(true)
    expect(isUser(adminUser)).toBe(false)
    expect(hasValidRole(adminUser)).toBe(true)
    expect(hasRole(adminUser, SystemRole.ADMIN)).toBe(true)
    expect(hasRole(adminUser, "admin")).toBe(true)
    expect(hasRole(adminUser, SystemRole.USER)).toBe(false)
  })

  test("Multi-role user (USER + ADMIN) matches both roles", () => {
    expect(isUser(multiRoleUser)).toBe(true)
    expect(isAdmin(multiRoleUser)).toBe(true)
    expect(hasValidRole(multiRoleUser)).toBe(true)
    expect(hasAnyRole(multiRoleUser, [SystemRole.USER])).toBe(true)
    expect(hasAnyRole(multiRoleUser, [SystemRole.ADMIN])).toBe(true)
  })

  test("Legacy roles (STUDENT, TEACHER) fail closed on all checks", () => {
    expect(isUser(legacyRoleUser)).toBe(false)
    expect(isAdmin(legacyRoleUser)).toBe(false)
    expect(hasValidRole(legacyRoleUser)).toBe(false)
    expect(hasRole(legacyRoleUser, "STUDENT")).toBe(false)
    expect(hasRole(legacyRoleUser, "TEACHER")).toBe(false)
    expect(hasAnyRole(legacyRoleUser, ["STUDENT", "TEACHER"])).toBe(false)
  })

  test("Missing, empty, or malformed user objects fail closed (return false)", () => {
    expect(isUser(null)).toBe(false)
    expect(isAdmin(undefined)).toBe(false)
    expect(hasValidRole(null)).toBe(false)
    expect(hasRole(null, SystemRole.USER)).toBe(false)
    expect(hasRole(undefined, SystemRole.ADMIN)).toBe(false)
    expect(hasRole({}, SystemRole.USER)).toBe(false)
    expect(hasRole({ roles: [] }, SystemRole.USER)).toBe(false)
    expect(hasRole({ roles: null }, SystemRole.USER)).toBe(false)
    expect(hasAnyRole(null, [SystemRole.USER, SystemRole.ADMIN])).toBe(false)
    expect(hasAnyRole(standardUser, [])).toBe(false)
  })

  test("Unknown or invalid target roles fail closed (return false)", () => {
    expect(hasRole(adminUser, "SUPER_ADMIN")).toBe(false)
    expect(hasRole(adminUser, "STUDENT")).toBe(false)
    expect(hasRole(adminUser, "TEACHER")).toBe(false)
    expect(hasRole(adminUser, "")).toBe(false)
    expect(hasAnyRole(adminUser, ["SUPER_ADMIN", "GUEST"])).toBe(false)
  })

  test("Permission checks distinguish between USER permissions and ADMIN scope", () => {
    const learnerOnlyUser: UserWithRoles = {
      id: "00000000-0000-0000-0000-000000000010",
      email: "learner@adaptivelearn.ai",
      roles: ["USER"],
      permissions: ["profile:read", "course:read", "assessment:submit"],
    }

    const authorUser: UserWithRoles = {
      id: "00000000-0000-0000-0000-000000000011",
      email: "author@adaptivelearn.ai",
      roles: ["USER"],
      permissions: [
        "profile:read",
        "course:read",
        "course:create",
        "student:read",
      ],
    }

    expect(hasPermission(learnerOnlyUser, SystemPermission.COURSE_READ)).toBe(
      true,
    )
    expect(hasPermission(learnerOnlyUser, SystemPermission.COURSE_CREATE)).toBe(
      false,
    )
    expect(hasPermission(learnerOnlyUser, SystemPermission.SYSTEM_ADMIN)).toBe(
      false,
    )

    expect(hasPermission(authorUser, SystemPermission.COURSE_CREATE)).toBe(true)
    expect(
      hasAnyPermission(authorUser, [
        SystemPermission.STUDENT_READ,
        SystemPermission.ASSESSMENT_GRADE,
      ]),
    ).toBe(true)
    expect(
      hasAllPermissions(authorUser, [
        SystemPermission.COURSE_READ,
        SystemPermission.COURSE_CREATE,
      ]),
    ).toBe(true)
    expect(
      hasAllPermissions(authorUser, [
        SystemPermission.COURSE_CREATE,
        SystemPermission.SYSTEM_ADMIN,
      ]),
    ).toBe(false)

    // ADMIN automatically possesses all permissions
    expect(hasPermission(adminUser, SystemPermission.SYSTEM_ADMIN)).toBe(true)
    expect(hasPermission(adminUser, SystemPermission.COURSE_CREATE)).toBe(true)
    expect(getUserPermissions(adminUser)).toContain(
      SystemPermission.SYSTEM_ADMIN,
    )
  })
})
