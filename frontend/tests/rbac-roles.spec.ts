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
  isStudent,
  isTeacher,
  isUser,
  isValidSystemRole,
  normalizeRole,
  SystemPermission,
  SystemRole,
  type UserWithRoles,
} from "../src/utils/roles"

test.describe("Frontend RBAC Role Matching Utilities (STUDENT / TEACHER / ADMIN)", () => {
  const studentUser: UserWithRoles = {
    id: "00000000-0000-0000-0000-000000000001",
    email: "student@adaptivelearn.ai",
    roles: ["STUDENT"],
  }

  const teacherUser: UserWithRoles = {
    id: "00000000-0000-0000-0000-000000000002",
    email: "teacher@adaptivelearn.ai",
    roles: ["TEACHER"],
  }

  const adminUser: UserWithRoles = {
    id: "00000000-0000-0000-0000-000000000003",
    email: "admin@adaptivelearn.ai",
    roles: ["ADMIN"],
  }

  const multiRoleUser: UserWithRoles = {
    id: "00000000-0000-0000-0000-000000000004",
    email: "dean@adaptivelearn.ai",
    roles: ["TEACHER", "ADMIN"],
  }

  const legacyRoleUser: UserWithRoles = {
    id: "00000000-0000-0000-0000-000000000005",
    email: "legacy@adaptivelearn.ai",
    roles: ["USER", "GUEST"],
  }

  test("SystemRole defines STUDENT, TEACHER, ADMIN (and USER alias) and ALLOWED_SYSTEM_ROLES restricts to active roles", () => {
    expect(Object.keys(SystemRole).sort()).toEqual([
      "ADMIN",
      "STUDENT",
      "TEACHER",
      "USER",
    ])
    expect([...ALLOWED_SYSTEM_ROLES].sort()).toEqual([
      "ADMIN",
      "STUDENT",
      "TEACHER",
    ])
  })

  test("normalizeRole trims and converts to uppercase safely", () => {
    expect(normalizeRole("student")).toBe("STUDENT")
    expect(normalizeRole("  teacher  ")).toBe("TEACHER")
    expect(normalizeRole("  Admin  ")).toBe("ADMIN")
    expect(normalizeRole("")).toBe("")
    expect(normalizeRole(null)).toBe("")
    expect(normalizeRole(undefined)).toBe("")
    expect(normalizeRole(12345)).toBe("")
    expect(normalizeRole({})).toBe("")
  })

  test("isValidSystemRole validates STUDENT, TEACHER, and ADMIN and rejects unknown/legacy roles", () => {
    expect(isValidSystemRole("STUDENT")).toBe(true)
    expect(isValidSystemRole("TEACHER")).toBe(true)
    expect(isValidSystemRole("ADMIN")).toBe(true)
    expect(isValidSystemRole("student")).toBe(true)
    expect(isValidSystemRole("teacher")).toBe(true)
    expect(isValidSystemRole("admin")).toBe(true)

    // Unknown and legacy roles must be rejected
    expect(isValidSystemRole("USER")).toBe(false)
    expect(isValidSystemRole("SUPER_ADMIN")).toBe(false)
    expect(isValidSystemRole("INSTRUCTOR")).toBe(false)
    expect(isValidSystemRole("LEARNER")).toBe(false)
    expect(isValidSystemRole("GUEST")).toBe(false)
    expect(isValidSystemRole("")).toBe(false)
    expect(isValidSystemRole(null)).toBe(false)
  })

  test("getUserRoles extracts valid roles and filters out unknown/legacy roles", () => {
    expect(getUserRoles(studentUser)).toEqual(["STUDENT"])
    expect(getUserRoles(teacherUser)).toEqual(["TEACHER"])
    expect(getUserRoles(adminUser)).toEqual(["ADMIN"])
    expect(getUserRoles(multiRoleUser)).toEqual(["TEACHER", "ADMIN"])
    expect(getUserRoles(legacyRoleUser)).toEqual([])
    expect(
      getUserRoles({
        roles: ["student", "USER", "teacher", "SUPER_ADMIN", "  admin "],
      }),
    ).toEqual(["STUDENT", "TEACHER", "ADMIN"])
    expect(getUserRoles({ roles: [] })).toEqual([])
    expect(getUserRoles({ roles: null })).toEqual([])
    expect(getUserRoles(null)).toEqual([])
    expect(getUserRoles(undefined)).toEqual([])
  })

  test("STUDENT and TEACHER role matching work accurately and remain distinct", () => {
    expect(isStudent(studentUser)).toBe(true)
    expect(isTeacher(studentUser)).toBe(false)
    expect(isUser(studentUser)).toBe(true)
    expect(isAdmin(studentUser)).toBe(false)
    expect(hasValidRole(studentUser)).toBe(true)
    expect(hasRole(studentUser, SystemRole.STUDENT)).toBe(true)
    expect(hasRole(studentUser, SystemRole.TEACHER)).toBe(false)
    expect(hasRole(studentUser, SystemRole.ADMIN)).toBe(false)

    expect(isTeacher(teacherUser)).toBe(true)
    expect(isStudent(teacherUser)).toBe(false)
    expect(isUser(teacherUser)).toBe(true)
    expect(isAdmin(teacherUser)).toBe(false)
    expect(hasValidRole(teacherUser)).toBe(true)
    expect(hasRole(teacherUser, SystemRole.TEACHER)).toBe(true)
    expect(hasRole(teacherUser, SystemRole.STUDENT)).toBe(false)
    expect(hasRole(teacherUser, SystemRole.ADMIN)).toBe(false)
  })

  test("ADMIN role matching works accurately", () => {
    expect(isAdmin(adminUser)).toBe(true)
    expect(isUser(adminUser)).toBe(false)
    expect(isStudent(adminUser)).toBe(false)
    expect(isTeacher(adminUser)).toBe(false)
    expect(hasValidRole(adminUser)).toBe(true)
    expect(hasRole(adminUser, SystemRole.ADMIN)).toBe(true)
    expect(hasRole(adminUser, "admin")).toBe(true)
    expect(hasRole(adminUser, SystemRole.STUDENT)).toBe(false)
    expect(hasRole(adminUser, SystemRole.TEACHER)).toBe(false)
  })

  test("Multi-role user (TEACHER + ADMIN) matches both roles", () => {
    expect(isTeacher(multiRoleUser)).toBe(true)
    expect(isAdmin(multiRoleUser)).toBe(true)
    expect(hasValidRole(multiRoleUser)).toBe(true)
    expect(hasAnyRole(multiRoleUser, [SystemRole.TEACHER])).toBe(true)
    expect(hasAnyRole(multiRoleUser, [SystemRole.ADMIN])).toBe(true)
  })

  test("Legacy USER or unknown roles fail closed on all checks", () => {
    expect(isUser(legacyRoleUser)).toBe(false)
    expect(isStudent(legacyRoleUser)).toBe(false)
    expect(isTeacher(legacyRoleUser)).toBe(false)
    expect(isAdmin(legacyRoleUser)).toBe(false)
    expect(hasValidRole(legacyRoleUser)).toBe(false)
    expect(hasRole(legacyRoleUser, "USER")).toBe(false)
    expect(hasRole(legacyRoleUser, "GUEST")).toBe(false)
    expect(hasAnyRole(legacyRoleUser, ["USER", "GUEST"])).toBe(false)
  })

  test("Missing, empty, or malformed user objects fail closed (return false)", () => {
    expect(isUser(null)).toBe(false)
    expect(isAdmin(undefined)).toBe(false)
    expect(hasValidRole(null)).toBe(false)
    expect(hasRole(null, SystemRole.STUDENT)).toBe(false)
    expect(hasRole(undefined, SystemRole.ADMIN)).toBe(false)
    expect(hasRole({}, SystemRole.STUDENT)).toBe(false)
    expect(hasRole({ roles: [] }, SystemRole.TEACHER)).toBe(false)
    expect(hasRole({ roles: null }, SystemRole.STUDENT)).toBe(false)
    expect(hasAnyRole(null, [SystemRole.STUDENT, SystemRole.TEACHER])).toBe(
      false,
    )
    expect(hasAnyRole(studentUser, [])).toBe(false)
  })

  test("Unknown or invalid target roles fail closed (return false)", () => {
    expect(hasRole(adminUser, "SUPER_ADMIN")).toBe(false)
    expect(hasRole(adminUser, "USER")).toBe(false)
    expect(hasRole(adminUser, "GUEST")).toBe(false)
    expect(hasRole(adminUser, "")).toBe(false)
    expect(hasAnyRole(adminUser, ["SUPER_ADMIN", "GUEST"])).toBe(false)
  })

  test("Permission checks distinguish between STUDENT, TEACHER, and ADMIN scope", () => {
    const learnerOnlyUser: UserWithRoles = {
      id: "00000000-0000-0000-0000-000000000010",
      email: "learner@adaptivelearn.ai",
      roles: ["STUDENT"],
      permissions: ["profile:read", "course:read", "assessment:submit"],
    }

    const authorUser: UserWithRoles = {
      id: "00000000-0000-0000-0000-000000000011",
      email: "author@adaptivelearn.ai",
      roles: ["TEACHER"],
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
