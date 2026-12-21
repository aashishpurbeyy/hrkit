// Hand-written types for the endpoints the app uses so far.
// Run `npm run gen:api` (with the API running) to generate full types from FastAPI's OpenAPI schema.

import type { Role } from "./client";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export type EmployeeStatus = "active" | "on_leave" | "suspended" | "terminated";

export interface Employee {
  id: number;
  employee_number: string;
  first_name: string;
  last_name: string;
  full_name: string;
  email: string;
  job_title: string;
  employment_type: string;
  status: EmployeeStatus;
  hire_date: string;
  department_id: number | null;
  department: { id: number; name: string; code: string } | null;
}
