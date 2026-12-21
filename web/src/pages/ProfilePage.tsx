import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { ApiError, api, errorMessage, type Page } from "../api/client";
import type { DirectoryEntry, EmployeeRecord, PayrollDetail, PayrollRecord } from "../api/types";
import { useRole } from "../auth";
import { initials } from "../components/Layout";
import { RemovePersonDialog } from "../components/RemovePersonDialog";
import { Loading, Skeleton } from "../components/Skeleton";
import { ON_LEAVE_BADGE, STATUSES, avatarColour, formatDate } from "../people";
import { canAccess } from "../roles";
import { useTitle } from "../title";

const gbp = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP" });
const icon = "size-[18px] flex-none fill-none stroke-current stroke-2 [stroke-linecap:round] [stroke-linejoin:round]";

const EMPLOYMENT_TYPES: Record<string, string> = {
  full_time: "Full-time",
  part_time: "Part-time",
  contract: "Contract",
  temporary: "Temporary",
  intern: "Intern",
};
const DBS: Record<EmployeeRecord["dbs_status"], string> = {
  not_checked: "Not checked",
  pending: "Pending",
  clear: "Clear",
  record_found: "Record found",
};
const RIGHT_TO_WORK: Record<EmployeeRecord["right_to_work_status"], string> = {
  not_checked: "Not checked",
  unlimited: "Unlimited",
  time_limited: "Time-limited",
  no_right_to_work: "No right to work",
  expired: "Expired",
};

/**
 * Anyone signed in can open a colleague's profile and see their work details.
 * Admins also see the full record (personal details, checks, payroll) and can edit or remove it.
 */
export function ProfilePage() {
  const id = Number(useParams().id);
  const role = useRole();
  const isAdmin = !!role && canAccess(role, "profiles");
  const navigate = useNavigate();
  const [removing, setRemoving] = useState(false);

  // Your own record (shared with the header link). On your own profile you see everything about yourself.
  const mine = useQuery({
    queryKey: ["employees", "me"],
    queryFn: () => api<EmployeeRecord>("/employees/me"),
    retry: false,
    staleTime: 5 * 60_000,
  });
  const isSelf = mine.data?.id === id;
  const seeAll = isAdmin || isSelf;

  // Admins read the full record; others get the directory entry (no personal details),
  // except on their own profile, where their own full record is used.
  const person = useQuery<DirectoryEntry & Partial<EmployeeRecord>>({
    queryKey: ["employees", isAdmin ? "record" : "directory", id],
    queryFn: () => api(isAdmin ? `/employees/${id}` : `/employees/directory/${id}`),
    enabled: !!role && Number.isInteger(id) && (isAdmin || (!mine.isPending && !isSelf)),
  });

  const usingOwn = isSelf && !isAdmin;
  useTitle(isSelf ? "My profile" : (usingOwn ? mine.data : person.data)?.full_name, "People");
  if (!Number.isInteger(id) || (!usingOwn && person.error instanceof ApiError && person.error.status === 404)) {
    return <NotFound />;
  }

  const p: (DirectoryEntry & Partial<EmployeeRecord>) | undefined = usingOwn ? mine.data : person.data;

  return (
    <>
      <nav aria-label="Breadcrumb" className="flex gap-2 text-sm text-gray-600">
        <Link to="/people" className="text-brand-700 no-underline hover:text-brand-800 hover:underline">
          People
        </Link>
        <span aria-hidden="true">/</span>
        <span aria-current="page">{p ? p.full_name : <Skeleton className="inline-block h-3.5 w-28 align-middle" />}</span>
      </nav>

      {!usingOwn && person.isError && (
        <p role="alert" className="m-0 text-red-700">
          {errorMessage(person.error)}
        </p>
      )}

      <section className="flex flex-wrap items-center gap-5 rounded-2xl border border-gray-200 bg-white p-6">
        {p ? (
          <span
            aria-hidden="true"
            className={`flex size-[72px] flex-none items-center justify-center rounded-full text-2xl font-bold ${avatarColour(p.id)}`}
          >
            {initials(p.full_name)}
          </span>
        ) : (
          <Skeleton className="size-[72px] rounded-full" />
        )}
        <div className="flex min-w-0 flex-[1_1_280px] flex-col gap-1.5">
          <h1 className="m-0 text-[26px] font-bold tracking-[-0.02em]">
            {p ? p.full_name : <Skeleton className="my-1 h-7 w-56 max-w-full" />}
          </h1>
          {p ? (
            <div className="flex flex-wrap items-center gap-2 text-sm text-gray-600">
              <span>{p.job_title}</span>
              {p.department && (
                <>
                  <span aria-hidden="true">·</span>
                  <span>{p.department.name}</span>
                </>
              )}
              {isAdmin && p.status && (
                <span
                  className={`inline-block rounded-full px-2.5 py-[3px] text-xs font-semibold ${STATUSES[p.status].badge}`}
                >
                  {STATUSES[p.status].label}
                </span>
              )}
              {/* Status is admin-only, even on your own profile; "On leave" is shown to everyone. */}
              {!isAdmin && (p.on_leave || (isSelf && p.status === "on_leave")) && <span className={ON_LEAVE_BADGE}>On leave</span>}
            </div>
          ) : (
            <Skeleton className="h-3.5 w-64 max-w-full" />
          )}
        </div>
        {isAdmin && p && (
          <div className="flex gap-2">
            <Link
              to={`/people/${p.id}/edit`}
              className="inline-flex min-h-11 items-center gap-2 rounded-[10px] border border-gray-300 bg-white px-4 text-sm font-semibold text-ink no-underline hover:bg-gray-50"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
                <path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z" />
              </svg>
              Edit details
            </Link>
            <button
              type="button"
              onClick={() => setRemoving(true)}
              className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-[10px] border border-red-300 bg-white px-4 text-sm font-semibold text-red-700 hover:bg-red-50"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
                <path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
              </svg>
              Remove
            </button>
          </div>
        )}
      </section>

      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(380px,100%),1fr))] gap-6">
        {seeAll ? (
          <>
            <RecordCards p={p} />
            <PayrollCard id={id} own={usingOwn} />
          </>
        ) : (
          <Card title="Work details">
            <Field label="Work email" value={p && <a href={`mailto:${p.email}`}>{p.email}</a>} />
            <Field label="Department" value={p && (p.department?.name ?? "No department")} />
            <Field label="Job title" value={p?.job_title} />
            <Field label="Start date" value={p && formatDate(p.hire_date)} />
          </Card>
        )}
      </div>

      {removing && p && (
        <RemovePersonDialog
          person={p}
          onClose={() => setRemoving(false)}
          onRemoved={() => navigate("/people", { replace: true })}
        />
      )}
    </>
  );
}

/** Personal and employment details from the full record. Shown to admins, and to people on their own profile. */
export function RecordCards({ p }: { p: (DirectoryEntry & Partial<EmployeeRecord>) | undefined }) {
  return (
    <>
    <Card title="Personal details">
      <Field label="Full name" value={p?.full_name} />
      <Field label="Date of birth" value={p?.date_of_birth && formatDate(p.date_of_birth)} />
      <Field label="Work email" value={p?.email} />
      <Field label="Phone" value={p && (p.phone || "Not given")} />
      <Field label="National Insurance number" value={p && (p.national_insurance_number || "Not given")} />
      <Field label="Home address" value={p && (p.address || "Not given")} wide />
    </Card>
    <Card title="Employment">
      <Field label="Department" value={p && (p.department?.name ?? "No department")} />
      <Field label="Job title" value={p?.job_title} />
      <Field label="Employment type" value={p?.employment_type && (EMPLOYMENT_TYPES[p.employment_type] ?? p.employment_type)} />
      <Field label="Start date" value={p && formatDate(p.hire_date)} />
      {p?.termination_date && <Field label="Left on" value={formatDate(p.termination_date)} />}
      <Field label="DBS check" value={p?.dbs_status && DBS[p.dbs_status]} />
      <Field
        label="Right to work"
        value={
          p?.right_to_work_status &&
          RIGHT_TO_WORK[p.right_to_work_status] +
            (p.right_to_work_expiry ? ` · until ${formatDate(p.right_to_work_expiry)}` : "")
        }
      />
    </Card>
    </>
  );
}

/** Salary and bank details, plus the latest payslip: for admins, and for people viewing their own profile. */
function PayrollCard({ id, own = false }: { id: number; own?: boolean }) {
  // People reading their own pay use the "me" endpoints, which any role may call for themselves.
  const details = useQuery({
    queryKey: ["payroll", "details", own ? "me" : id],
    queryFn: () => api<PayrollDetail>(own ? "/payroll/me/details" : `/payroll/employees/${id}/details`),
    retry: false,
  });
  const latest = useQuery({
    queryKey: ["payroll", "records", own ? "me" : id, "latest"],
    queryFn: () => api<Page<PayrollRecord>>(own ? "/payroll/me/records?limit=1" : `/payroll/records?employee_id=${id}&limit=1`),
    select: (page) => page.items[0] ?? null,
  });

  const missing = details.error instanceof ApiError && details.error.status === 404;
  const d = details.data;

  return (
    <Card
      title="Payroll"
      action={
        // The payroll pages are for payroll roles; on your own profile this card is the whole view.
        !own && (
          <Link to="/payroll" className="text-sm font-semibold text-brand-700 no-underline hover:underline">
            View payroll
          </Link>
        )
      }
    >
      {missing ? (
        <p className="col-span-full m-0 text-sm text-gray-600">No payroll details set up yet.</p>
      ) : details.isError ? (
        <p role="alert" className="col-span-full m-0 text-sm text-red-700">
          Couldn’t load payroll details.
        </p>
      ) : (
        <>
          <Field
            label="Annual salary"
            value={d && <span className="text-xl font-bold">{gbp.format(Number(d.annual_salary))}</span>}
          />
          <Field label="Tax code" value={d?.tax_code} />
          <Field label="Pension" value={d && `${Number(d.pension_rate)}% of salary`} />
          <Field
            label="Bank account"
            value={
              d &&
              `${d.bank_name ? `${d.bank_name} · ` : ""}ending ${d.bank_account_number_masked.slice(-4)}${d.bank_verified ? "" : " · not verified"}`
            }
          />
          <Field
            label="Last net pay"
            value={
              latest.isError
                ? "Couldn’t load"
                : latest.data === null
                  ? "No payslips yet"
                  : latest.data && `${gbp.format(Number(latest.data.net_pay))} · ${formatDate(latest.data.pay_date)}`
            }
          />
        </>
      )}
    </Card>
  );
}

export function Card({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-4 rounded-2xl border border-gray-200 bg-white p-6">
      <div className="flex items-center justify-between gap-3">
        <h2 className="m-0 text-base font-bold">{title}</h2>
        {action}
      </div>
      <dl className="m-0 grid grid-cols-2 gap-x-6 gap-y-4 max-sm:grid-cols-1">{children}</dl>
    </section>
  );
}

/** One label and value. With no value yet it shows a skeleton, so the card keeps its shape while loading. */
export function Field({ label, value, wide = false }: { label: string; value: ReactNode | undefined; wide?: boolean }) {
  return (
    <div className={`min-w-0 ${wide ? "col-span-full" : ""}`}>
      <dt className="mb-1 text-xs font-semibold tracking-[.04em] text-gray-600 uppercase">{label}</dt>
      <dd className="m-0 text-sm break-words text-ink">
        {value === undefined || value === "" ? (
          <Loading label={`Loading ${label.toLowerCase()}…`}>
            <Skeleton className="h-3.5 w-32 max-w-full" />
          </Loading>
        ) : (
          value
        )}
      </dd>
    </div>
  );
}

function NotFound() {
  useTitle("Person not found", "People");
  return (
    <div className="flex flex-col items-start gap-3">
      <h1 className="m-0 text-[28px] font-bold tracking-[-0.02em]">Person not found</h1>
      <p className="m-0 text-sm text-gray-600">They may have left the company, or the link is wrong.</p>
      <Link to="/people" className="text-sm font-semibold text-brand-700 no-underline hover:underline">
        Back to People
      </Link>
    </div>
  );
}
