import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { api, errorMessage, type Page } from "../api/client";
import type { Department, Employee, Interview, PayrollSummary, RecruitmentSummary } from "../api/types";
import { useMe, useRole } from "../auth";
import { Loading, Skeleton } from "../components/Skeleton";
import { canAccess } from "../roles";
import { useTitle } from "../title";

const gbp = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP", maximumFractionDigits: 0 });
const dayFormat = new Intl.DateTimeFormat("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
const interviewFormat = new Intl.DateTimeFormat("en-GB", {
  weekday: "short",
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});
const monthFormat = new Intl.DateTimeFormat("en-GB", { month: "long" });

function isoDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function greeting(now: Date): string {
  const hour = now.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

export function DashboardPage() {
  useTitle("Dashboard");
  const me = useMe();
  const role = useRole();
  const can = (area: Parameters<typeof canAccess>[1]) => !!role && canAccess(role, area);

  const now = new Date();
  const monthStart = isoDate(new Date(now.getFullYear(), now.getMonth(), 1));
  const monthEnd = isoDate(new Date(now.getFullYear(), now.getMonth() + 1, 0));

  // Each card only asks for data the signed-in role is allowed to read.
  const employees = useQuery({
    queryKey: ["dashboard", "headcount"],
    queryFn: async () => {
      const [all, active, onLeave] = await Promise.all([
        api<Page<Employee>>("/employees?limit=1"),
        api<Page<Employee>>("/employees?limit=1&status=active"),
        api<Page<Employee>>("/employees?limit=1&status=on_leave"),
      ]);
      return { total: all.total, active: active.total, onLeave: onLeave.total };
    },
    enabled: can("records"),
  });
  const departments = useQuery({
    queryKey: ["dashboard", "departments"],
    queryFn: () => api<Page<Department>>("/departments?limit=100"),
    enabled: can("departments"),
  });
  const payroll = useQuery({
    queryKey: ["dashboard", "payroll", monthStart],
    queryFn: () => api<PayrollSummary>(`/payroll/summary?period_start=${monthStart}&period_end=${monthEnd}`),
    enabled: can("payroll"),
  });
  const recruitment = useQuery({
    queryKey: ["dashboard", "recruitment"],
    queryFn: () => api<RecruitmentSummary>("/recruitment/summary"),
    enabled: can("recruitment"),
  });
  const interviews = useQuery({
    queryKey: ["dashboard", "interviews"],
    queryFn: () =>
      api<Page<Interview>>(
        `/recruitment/interviews?status=scheduled&limit=5&date_from=${encodeURIComponent(new Date().toISOString())}`,
      ),
    enabled: can("recruitment"),
  });

  const month = monthFormat.format(now);

  return (
    <>
      <div className="flex flex-col gap-1">
        <h1 className="m-0 text-[28px] font-bold tracking-[-0.02em]">
          {greeting(now)},{" "}
          {me.data ? (
            me.data.full_name.split(" ")[0]
          ) : (
            <Skeleton className="inline-block h-7 w-28 align-middle" />
          )}
        </h1>
        <p className="m-0 text-sm text-gray-600">{dayFormat.format(now)}</p>
      </div>

      <div className="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-4">
        {can("records") && (
          <Kpi label="Headcount" query={employees} to="/people">
            {(d) => ({
              value: d.total,
              note: `${d.active} active${d.onLeave ? ` · ${d.onLeave} on leave` : ""}`,
            })}
          </Kpi>
        )}
        {can("departments") && (
          <Kpi label="Departments" query={departments} to="/departments">
            {(d) => ({
              value: d.total,
              note: `${d.items.reduce((sum, dep) => sum + dep.headcount, 0)} people in departments`,
            })}
          </Kpi>
        )}
        {can("payroll") && (
          <Kpi label={`${month} payroll`} query={payroll} to="/payroll">
            {(d) => {
              const drafts = d.by_status.draft ?? 0;
              const failed = d.by_status.failed ?? 0;
              return {
                value: d.totals.records ? gbp.format(Number(d.totals.net_pay)) : "Not run",
                note: d.totals.records
                  ? `${d.totals.records} payslips${drafts ? ` · ${drafts} to approve` : ""}${failed ? ` · ${failed} failed` : ""}`
                  : `No payroll records for ${month} yet`,
                tone: failed ? "bad" : drafts || !d.totals.records ? "warn" : undefined,
              };
            }}
          </Kpi>
        )}
        {can("recruitment") && (
          <Kpi label="Open roles" query={recruitment} to="/recruitment">
            {(d) => ({
              value: d.open_jobs,
              note: `${d.total_applications} applications · ${d.interviews_next_7_days} interviews this week`,
            })}
          </Kpi>
        )}
      </div>

      <div className="flex flex-wrap items-start gap-6">
        {can("departments") && (
          <Card title="Departments" link={{ to: "/departments", label: "View all" }} className="flex-[1_1_520px]">
            {departments.isPending && <ListSkeleton rows={5} trailing />}
            {departments.isError && <CardNote error>{errorMessage(departments.error)}</CardNote>}
            {departments.data && departments.data.items.length === 0 && <CardNote>No departments yet.</CardNote>}
            {departments.data && departments.data.items.length > 0 && (
              <ul className="m-0 list-none p-0">
                {[...departments.data.items]
                  .sort((a, b) => b.headcount - a.headcount)
                  .slice(0, 8)
                  .map((dep) => (
                    <li key={dep.id} className="flex items-center gap-3 border-t border-gray-200 px-6 py-3.5">
                      <span className="flex min-w-0 flex-1 flex-col">
                        <span className="truncate text-sm font-semibold">{dep.name}</span>
                        <span className="text-[13px] text-gray-600">
                          {dep.code}
                          {dep.location ? ` · ${dep.location}` : ""}
                        </span>
                      </span>
                      <span className="text-sm font-semibold whitespace-nowrap">
                        {dep.headcount} {dep.headcount === 1 ? "person" : "people"}
                      </span>
                    </li>
                  ))}
              </ul>
            )}
          </Card>
        )}

        {can("recruitment") && (
          <Card
            title="Upcoming interviews"
            link={{ to: "/recruitment", label: "Recruitment" }}
            className="flex-[1_1_380px]"
          >
            {interviews.isPending && <ListSkeleton rows={4} />}
            {interviews.isError && <CardNote error>{errorMessage(interviews.error)}</CardNote>}
            {interviews.data && interviews.data.items.length === 0 && <CardNote>No interviews scheduled.</CardNote>}
            {interviews.data && interviews.data.items.length > 0 && (
              <ul className="m-0 list-none p-0">
                {interviews.data.items.map((iv) => (
                  <li key={iv.id} className="flex flex-col gap-1 border-t border-gray-200 px-6 py-3.5">
                    <span className="text-sm font-semibold">
                      {iv.candidate_name} <span className="font-normal text-gray-600">· round {iv.round}</span>
                    </span>
                    <span className="text-[13px] text-gray-600">
                      {interviewFormat.format(new Date(iv.scheduled_at))} · {iv.duration_minutes} min ·{" "}
                      <span className="capitalize">{iv.interview_type.replace("_", " ")}</span>
                      {iv.interviewer_name ? ` with ${iv.interviewer_name}` : ""}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        )}

        {!can("recruitment") && can("payroll") && payroll.data && payroll.data.totals.records > 0 && (
          <Card title={`${month} payroll by status`} link={{ to: "/payroll", label: "Payroll" }} className="flex-[1_1_380px]">
            <ul className="m-0 list-none p-0">
              {(["draft", "approved", "paid", "failed"] as const).map((status) => (
                <li key={status} className="flex justify-between border-t border-gray-200 px-6 py-3.5 text-sm">
                  <span className="capitalize">{status}</span>
                  <span className="font-semibold">{payroll.data.by_status[status] ?? 0}</span>
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
    </>
  );
}

/* ---------- Building blocks ---------- */

interface KpiValue {
  value: ReactNode;
  note: string;
  tone?: "warn" | "bad";
}

function Kpi<T>({
  label,
  query,
  to,
  children,
}: {
  label: string;
  query: { data?: T; isError: boolean };
  to: string;
  children: (data: T) => KpiValue;
}) {
  const shown = query.data !== undefined ? children(query.data) : null;
  const noteTone =
    shown?.tone === "bad" ? "font-semibold text-red-700" : shown?.tone === "warn" ? "font-semibold text-amber-800" : "text-gray-600";

  return (
    <Link
      to={to}
      className="flex flex-col gap-1.5 rounded-2xl border border-gray-200 bg-white p-5 text-ink no-underline hover:border-gray-300"
    >
      <span className="text-[13px] font-medium text-gray-600">{label}</span>
      <span className="text-[26px] font-bold tracking-[-0.02em]">
        {shown ? shown.value : query.isError ? "—" : <Skeleton className="my-1.5 h-6 w-20" />}
      </span>
      {shown || query.isError ? (
        <span className={`text-[13px] ${noteTone}`}>{shown ? shown.note : "Couldn’t load"}</span>
      ) : (
        <Skeleton className="my-[3px] h-3 w-36 max-w-full" />
      )}
    </Link>
  );
}

function Card({
  title,
  link,
  className = "",
  children,
}: {
  title: string;
  link?: { to: string; label: string };
  className?: string;
  children: ReactNode;
}) {
  return (
    <section className={`box-border flex min-w-0 flex-col rounded-2xl border border-gray-200 bg-white ${className}`}>
      <div className="flex items-center justify-between gap-3 px-6 py-4.5">
        <h2 className="m-0 text-base font-bold">{title}</h2>
        {link && (
          <Link to={link.to} className="text-sm font-semibold text-brand-700 no-underline hover:text-brand-800">
            {link.label}
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}

function CardNote({ children, error = false }: { children: ReactNode; error?: boolean }) {
  return (
    <p className={`m-0 border-t border-gray-200 px-6 py-4 text-sm ${error ? "text-red-700" : "text-gray-600"}`}>{children}</p>
  );
}

/** Rows shaped like the card lists: a title line, a detail line and, optionally, a value on the right. */
function ListSkeleton({ rows, trailing = false }: { rows: number; trailing?: boolean }) {
  return (
    <Loading>
      <ul className="m-0 list-none p-0">
        {Array.from({ length: rows }, (_, i) => (
          <li key={i} className="flex items-center gap-3 border-t border-gray-200 px-6 py-3.5">
            <span className="flex flex-1 flex-col gap-2">
              <Skeleton className={`h-3.5 ${i % 2 ? "w-32" : "w-44"} max-w-full`} />
              <Skeleton className="h-3 w-56 max-w-full" />
            </span>
            {trailing && <Skeleton className="h-3.5 w-16" />}
          </li>
        ))}
      </ul>
    </Loading>
  );
}
