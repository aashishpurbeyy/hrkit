import type { Role } from "./api/client";

/** The parts of the app a role can open. Admins can open everything (the API lets them too). */
export type Area =
  | "dashboard"
  | "people"
  | "records"
  | "profiles"
  | "departments"
  | "manageDepartments"
  | "payroll"
  | "processPayroll"
  | "hireCandidates"
  | "recruitment"
  | "users"
  | "branding";

const EVERYONE: Role[] = ["hr_manager", "payroll_officer", "recruiter", "employee"];

// Mirrors the API's role checks, so people only see links that work for them.
const ACCESS: Record<Area, Role[]> = {
  dashboard: EVERYONE,
  departments: EVERYONE,
  // Creating departments and moving people between them.
  manageDepartments: [],
  // The people directory and profiles. Full records, and adding, editing or removing people, are admin only.
  people: EVERYONE,
  // Full HR records (status, headcount figures), as the API's /employees list allows.
  records: ["hr_manager", "payroll_officer"],
  profiles: [],
  payroll: ["hr_manager", "payroll_officer"],
  // Running payroll, approving and paying payslips: the API's own rule.
  processPayroll: ["payroll_officer"],
  // Turning a candidate with an offer into an employee: the API's own rule.
  hireCandidates: ["hr_manager"],
  recruitment: ["hr_manager", "recruiter"],
  users: [],
  branding: [],
};

export function canAccess(role: Role, area: Area): boolean {
  return role === "admin" || ACCESS[area].includes(role);
}

export const ROLE_LABELS: Record<Role, string> = {
  admin: "Admin",
  hr_manager: "HR manager",
  payroll_officer: "Payroll officer",
  recruiter: "Recruiter",
  employee: "Employee",
};
