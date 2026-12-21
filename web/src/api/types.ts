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
  /** The employee record with the same email (only in the admin users list). */
  employee_id?: number | null;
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

/** The full record from /employees/{id}: admins, HR managers and payroll officers only. */
export interface EmployeeRecord extends Employee {
  phone: string | null;
  date_of_birth: string;
  national_insurance_number: string | null;
  address: string | null;
  termination_date: string | null;
  dbs_status: "not_checked" | "pending" | "clear" | "record_found";
  right_to_work_status: "not_checked" | "unlimited" | "time_limited" | "no_right_to_work" | "expired";
  right_to_work_expiry: string | null;
}

export interface PayrollDetail {
  employee_id: number;
  annual_salary: string;
  tax_code: string;
  pension_rate: string;
  bank_account_name: string;
  bank_sort_code: string;
  bank_name: string | null;
  bank_account_number_masked: string;
  bank_verified: boolean;
}

export interface PayrollRecord {
  id: number;
  pay_date: string;
  net_pay: string;
  status: PayrollStatus;
}

/** A full payslip, as payroll roles see it in /payroll/records. */
export interface PayrollRecordFull extends PayrollRecord {
  employee: { id: number; employee_number: string; full_name: string };
  department: { id: number; name: string; code: string } | null;
  period_start: string;
  period_end: string;
  annual_salary: string;
  tax_code: string;
  gross_pay: string;
  income_tax: string;
  national_insurance: string;
  pension_contribution: string;
  payment_reference: string | null;
  failure_reason: string | null;
  paid_at: string | null;
}

export interface PayrollTotals {
  records: number;
  gross_pay: string;
  income_tax: string;
  national_insurance: string;
  pension_contribution: string;
  net_pay: string;
}

export interface PayrollRunResult {
  records_created: number;
  skipped: { employee_id: number; employee_name: string; reason: string }[];
}

/** A colleague as the staff directory shows them to every signed-in user. */
export interface DirectoryEntry {
  id: number;
  full_name: string;
  email: string;
  job_title: string;
  hire_date: string;
  department_id: number | null;
  department: { id: number; name: string; code: string } | null;
  /** Shared with everyone so colleagues know they're away; other statuses stay admin-only. */
  on_leave?: boolean;
}

export interface Department {
  id: number;
  name: string;
  code: string;
  description: string | null;
  location: string | null;
  headcount: number;
}

export type PayrollStatus = "draft" | "approved" | "paid" | "failed";

export interface PayrollSummary {
  period_start: string;
  period_end: string;
  totals: PayrollTotals;
  by_status: Partial<Record<PayrollStatus, number>>;
  by_department: (PayrollTotals & { department_id: number | null; department_name: string })[];
}

export interface RecruitmentSummary {
  open_jobs: number;
  total_applications: number;
  applications_by_status: Partial<Record<string, number>>;
  interviews_next_7_days: number;
}

export type InterviewType = "phone" | "video" | "in_person" | "technical" | "panel";

export interface Interview {
  id: number;
  application_id: number;
  job: { id: number; reference: string; title: string };
  candidate_name: string;
  interviewer_id: number | null;
  interviewer_name: string | null;
  interview_type: InterviewType;
  round: number;
  scheduled_at: string;
  ends_at: string;
  duration_minutes: number;
  location: string | null;
  status: "scheduled" | "completed" | "cancelled" | "no_show";
}

export type ApplicationStatus = "applied" | "screening" | "interview" | "offered" | "hired" | "rejected" | "withdrawn";

export interface JobPosting {
  id: number;
  reference: string;
  title: string;
  department: { id: number; name: string; code: string } | null;
  status: "draft" | "open" | "closed" | "filled";
  application_count: number;
}

export interface Application {
  id: number;
  job: { id: number; reference: string; title: string };
  first_name: string;
  last_name: string;
  full_name: string;
  email: string;
  phone: string | null;
  cv_url: string | null;
  cover_letter: string | null;
  source: string | null;
  status: ApplicationStatus;
  applied_at: string;
  notes: string | null;
  rejection_reason: string | null;
  employee_id: number | null;
  updated_at: string;
}
