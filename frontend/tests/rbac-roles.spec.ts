import { expect, test } from "@playwright/test"
import {
  getUserRoles,
  hasAnyRole,
  hasRole,
  isAdmin,
  isStudent,
  isTeacher,
  isTeacherOrAdmin,
  isValidSystemRole,
  normalizeRole,
  SystemRole,
  type UserWithRoles,
} from "../src/utils/roles"

test.describe("RBAC-01: Centralized Role Utility", () => {
  test("1. Uppercase STUDENT role recognition", () => {
    const studentUser: UserWithRoles = { roles: ["STUDENT"] }
    expect(hasRole(studentUser, SystemRole.STUDENT)).toBe(true)
    expect(hasRole(studentUser, "STUDENT")).toBe(true)
    expect(isStudent(studentUser)).toBe(true)
    expect(getUserRoles(studentUser)).toEqual(["STUDENT"])
  })

  test("2. Uppercase TEACHER role recognition", () => {
    const teacherUser: UserWithRoles = { roles: ["TEACHER"] }
    expect(hasRole(teacherUser, SystemRole.TEACHER)).toBe(true)
    expect(hasRole(teacherUser, "TEACHER")).toBe(true)
    expect(isTeacher(teacherUser)).toBe(true)
    expect(getUserRoles(teacherUser)).toEqual(["TEACHER"])
  })

  test("3. Uppercase ADMIN role recognition", () => {
    const adminUser: UserWithRoles = { roles: ["ADMIN"] }
    expect(hasRole(adminUser, SystemRole.ADMIN)).toBe(true)
    expect(hasRole(adminUser, "ADMIN")).toBe(true)
    expect(isAdmin(adminUser)).toBe(true)
    expect(getUserRoles(adminUser)).toEqual(["ADMIN"])
  })

  test("4. Case normalization behavior (handles lowercase, mixed-case, whitespace)", () => {
    // Backend uppercase, frontend checks lowercase
    const backendAdmin: UserWithRoles = { roles: ["ADMIN"] }
    expect(hasRole(backendAdmin, "admin")).toBe(true)
    expect(hasRole(backendAdmin, "Admin")).toBe(true)
    expect(hasRole(backendAdmin, "  admin  ")).toBe(true)

    // Legacy/lowercase in payload, normalized check
    const lowercaseTeacher: UserWithRoles = { roles: ["teacher"] }
    expect(hasRole(lowercaseTeacher, "TEACHER")).toBe(true)
    expect(hasRole(lowercaseTeacher, "teacher")).toBe(true)
    expect(isTeacher(lowercaseTeacher)).toBe(true)

    const mixedStudent: UserWithRoles = { roles: ["StUdEnT"] }
    expect(hasRole(mixedStudent, "student")).toBe(true)
    expect(hasRole(mixedStudent, "STUDENT")).toBe(true)
    expect(isStudent(mixedStudent)).toBe(true)

    // normalizeRole helper
    expect(normalizeRole("admin")).toBe("ADMIN")
    expect(normalizeRole("TEACHER")).toBe("TEACHER")
    expect(normalizeRole("  student  ")).toBe("STUDENT")
    expect(normalizeRole(null)).toBe("")
    expect(normalizeRole(undefined)).toBe("")
    expect(normalizeRole(123)).toBe("")
  })

  test("5. Missing user behavior (null or undefined fails closed)", () => {
    expect(hasRole(null, "ADMIN")).toBe(false)
    expect(hasRole(undefined, "STUDENT")).toBe(false)
    expect(hasAnyRole(null, ["TEACHER", "ADMIN"])).toBe(false)
    expect(hasAnyRole(undefined, ["ADMIN"])).toBe(false)
    expect(isStudent(null)).toBe(false)
    expect(isTeacher(null)).toBe(false)
    expect(isAdmin(null)).toBe(false)
    expect(isTeacherOrAdmin(null)).toBe(false)
    expect(getUserRoles(null)).toEqual([])
    expect(getUserRoles(undefined)).toEqual([])
  })

  test("6. Missing roles behavior (empty array, null, undefined fails closed)", () => {
    const userWithoutRoles: UserWithRoles = {}
    const userNullRoles: UserWithRoles = { roles: null }
    const userEmptyRoles: UserWithRoles = { roles: [] }

    expect(hasRole(userWithoutRoles, "STUDENT")).toBe(false)
    expect(hasRole(userNullRoles, "TEACHER")).toBe(false)
    expect(hasRole(userEmptyRoles, "ADMIN")).toBe(false)

    expect(hasAnyRole(userEmptyRoles, ["STUDENT", "ADMIN"])).toBe(false)
    expect(isStudent(userEmptyRoles)).toBe(false)
    expect(isTeacher(userEmptyRoles)).toBe(false)
    expect(isAdmin(userEmptyRoles)).toBe(false)
    expect(isTeacherOrAdmin(userEmptyRoles)).toBe(false)
    expect(getUserRoles(userEmptyRoles)).toEqual([])
  })

  test("7. Unknown role behavior (invalid or arbitrary roles fail closed)", () => {
    expect(isValidSystemRole("SUPERUSER")).toBe(false)
    expect(isValidSystemRole("GUEST")).toBe(false)
    expect(isValidSystemRole("")).toBe(false)
    expect(isValidSystemRole(null)).toBe(false)

    const unknownUser: UserWithRoles = { roles: ["GUEST", "AUDITOR"] }
    expect(hasRole(unknownUser, "GUEST")).toBe(false)
    expect(hasRole(unknownUser, "ADMIN")).toBe(false)
    expect(isStudent(unknownUser)).toBe(false)
    expect(isTeacher(unknownUser)).toBe(false)
    expect(isAdmin(unknownUser)).toBe(false)
    expect(getUserRoles(unknownUser)).toEqual([])

    // Unknown roles filtered out when mixed with valid role
    const mixedUser: UserWithRoles = { roles: ["GUEST", "ADMIN"] }
    expect(getUserRoles(mixedUser)).toEqual(["ADMIN"])
    expect(isAdmin(mixedUser)).toBe(true)
    expect(isTeacher(mixedUser)).toBe(false)
  })

  test("8. TEACHER cannot satisfy an ADMIN-only check", () => {
    const teacherUser: UserWithRoles = { roles: ["TEACHER"] }
    expect(isAdmin(teacherUser)).toBe(false)
    expect(hasRole(teacherUser, SystemRole.ADMIN)).toBe(false)
    expect(hasRole(teacherUser, "admin")).toBe(false)
    expect(hasRole(teacherUser, "ADMIN")).toBe(false)
  })

  test("9. STUDENT cannot satisfy a TEACHER or ADMIN check", () => {
    const studentUser: UserWithRoles = { roles: ["STUDENT"] }
    expect(isTeacher(studentUser)).toBe(false)
    expect(isAdmin(studentUser)).toBe(false)
    expect(isTeacherOrAdmin(studentUser)).toBe(false)
    expect(hasRole(studentUser, "TEACHER")).toBe(false)
    expect(hasRole(studentUser, "ADMIN")).toBe(false)
    expect(hasAnyRole(studentUser, ["TEACHER", "ADMIN"])).toBe(false)
  })
})

test.describe("RBAC-01: Route Guard Logic", () => {
  // Simulates route guard access decision logic
  const canAccessRoute = (
    user: UserWithRoles | null | undefined,
    route: "/teacher" | "/admin",
  ): boolean => {
    if (!user) return false
    if (route === "/admin") {
      return isAdmin(user)
    }
    if (route === "/teacher") {
      return isTeacherOrAdmin(user)
    }
    return false
  }

  test("1. STUDENT is denied access to /teacher", () => {
    const student: UserWithRoles = { roles: ["STUDENT"] }
    expect(canAccessRoute(student, "/teacher")).toBe(false)
  })

  test("2. TEACHER can access /teacher", () => {
    const teacher: UserWithRoles = { roles: ["TEACHER"] }
    expect(canAccessRoute(teacher, "/teacher")).toBe(true)
  })

  test("3. ADMIN can access /teacher (supervisory access allowed by policy)", () => {
    const admin: UserWithRoles = { roles: ["ADMIN"] }
    expect(canAccessRoute(admin, "/teacher")).toBe(true)
  })

  test("4. STUDENT is denied access to /admin", () => {
    const student: UserWithRoles = { roles: ["STUDENT"] }
    expect(canAccessRoute(student, "/admin")).toBe(false)
  })

  test("5. TEACHER is denied access to /admin", () => {
    const teacher: UserWithRoles = { roles: ["TEACHER"] }
    expect(canAccessRoute(teacher, "/admin")).toBe(false)
  })

  test("6. ADMIN can access /admin", () => {
    const admin: UserWithRoles = { roles: ["ADMIN"] }
    expect(canAccessRoute(admin, "/admin")).toBe(true)
  })

  test("7. Unauthenticated users (null/undefined) are denied access to both routes", () => {
    expect(canAccessRoute(null, "/teacher")).toBe(false)
    expect(canAccessRoute(null, "/admin")).toBe(false)
    expect(canAccessRoute(undefined, "/teacher")).toBe(false)
    expect(canAccessRoute(undefined, "/admin")).toBe(false)
  })
})

test.describe("RBAC-01: Navigation and UI Semantics", () => {
  // Simulates AppSidebar items generation
  const computeSidebarItems = (user: UserWithRoles | null | undefined) => {
    const baseItems = [
      { title: "Dashboard", path: "/" },
      { title: "My Courses", path: "/courses" },
      { title: "Learning History", path: "/history" },
      { title: "Analytics", path: "/analytics" },
    ]

    return [
      ...baseItems,
      ...(isTeacherOrAdmin(user)
        ? [{ title: "Teacher Hub", path: "/teacher" }]
        : []),
      ...(isAdmin(user) ? [{ title: "Admin", path: "/admin" }] : []),
    ]
  }

  test("1. Teacher navigation appears for TEACHER (and Admin does NOT appear)", () => {
    const teacher: UserWithRoles = { roles: ["TEACHER"] }
    const items = computeSidebarItems(teacher)
    const titles = items.map((i) => i.title)

    expect(titles).toContain("Teacher Hub")
    expect(titles).not.toContain("Admin")
  })

  test("2. Admin and Teacher navigation appears for ADMIN", () => {
    const admin: UserWithRoles = { roles: ["ADMIN"] }
    const items = computeSidebarItems(admin)
    const titles = items.map((i) => i.title)

    expect(titles).toContain("Teacher Hub")
    expect(titles).toContain("Admin")
  })

  test("3. Restricted navigation does not appear for STUDENT", () => {
    const student: UserWithRoles = { roles: ["STUDENT"] }
    const items = computeSidebarItems(student)
    const titles = items.map((i) => i.title)

    expect(titles).not.toContain("Teacher Hub")
    expect(titles).not.toContain("Admin")
    expect(titles).toEqual([
      "Dashboard",
      "My Courses",
      "Learning History",
      "Analytics",
    ])
  })

  test("4. Role labels render correctly in uppercase format", () => {
    const roles = ["student", "TEACHER", "  admin  "]
    const normalized = roles.map(normalizeRole)

    expect(normalized).toEqual(["STUDENT", "TEACHER", "ADMIN"])

    // Badge styling determination
    const getBadgeVariant = (role: string) => {
      const norm = normalizeRole(role)
      return norm === SystemRole.ADMIN
        ? "destructive"
        : norm === SystemRole.TEACHER
          ? "secondary"
          : "outline"
    }

    expect(getBadgeVariant("ADMIN")).toBe("destructive")
    expect(getBadgeVariant("admin")).toBe("destructive")
    expect(getBadgeVariant("TEACHER")).toBe("secondary")
    expect(getBadgeVariant("teacher")).toBe("secondary")
    expect(getBadgeVariant("STUDENT")).toBe("outline")
    expect(getBadgeVariant("student")).toBe("outline")
  })
})
