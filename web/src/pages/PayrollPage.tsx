import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { api, errorMessage, type Page } from "../api/client";
import type { Department, PayrollRecordFull, PayrollRunResult, PayrollStatus, PayrollSummary } from "../api/types";
import { useRole } from "../auth";
import { Modal, primaryButton, secondaryButton } from "../components/Modal";
import { Loading, Skeleton } from "../components/Skeleton";
import { formatDate } from "../people";
import { canAccess } from "../roles";
import { useTitle } from "../title";

const PAGE_SIZE = 50;
const gbp = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP" });
const gbpWhole = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP", maximumFractionDigits: 0 });
const monthName = new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });
const icon = "size-[18px] flex-none fill-none stroke-current stroke-2 [stroke-linecap:round] [stroke-linejoin:round]";

const STATUS: Record<PayrollStatus, { label: string; badge: string }> = {
  draft: { label: "Draft", badge: "bg-gray-100 text-gray-700" },
  approved: { label: "Approved", badge: "bg-brand-100 text-brand-700" },
  paid: { label: "Paid", badge: "bg-[#e7f6ec] text-[#166534]" },
  failed: { label: "Failed", badge: "bg-red-50 text-red-800" },
};

/** A pay period is a calendar month, written "YYYY-MM" in the URL. */
interface Period {
  key: string;
  start: string;
  end: string;
  label: string;
}

function periodOf(key: string): Period {
  const [y, m] = key.split("-").map(Number);
  const start = new Date(Date.UTC(y, m - 1, 1));
  const end = new Date(Date.UTC(y, m, 0));
  return { key, start: iso(start), end: iso(end), label: monthName.format(start) };
}

const iso = (d: Date) => d.toISOString().slice(0, 10);

/** This month and the eleven before it, newest first. */
function recentPeriods(): Period[] {
  const now = new Date();
  return Array.from({ length: 12 }, (_, i) => {
    const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - i, 1));
    return periodOf(`${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`);
  });
}

const money = (v: string | number) => gbp.format(Number(v));

/**
 * Pay for one month: totals, everyone's payslip, and a summary to export.
 * HR managers and payroll officers can view; payroll officers (and admins) can run, approve and pay.
 */
export function PayrollPage() {
  const role = useRole();
  const canProcess = !!role && canAccess(role, "processPayroll");
  const periods = recentPeriods();
  const [params, setParams] = useSearchParams();
  const period = periods.find((p) => p.key === params.get("period")) ?? periods[0];
  useTitle(period.label, "Payroll");
  const department = params.get("department") ?? "";
  const page = Math.max(0, Number(params.get("page") ?? 0));
  const [dialog, setDialog] = useState<"summary" | "run" | null>(null);

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next, { replace: true });
  }

  const summary = useQuery({
    queryKey: ["payroll", "summary", period.key],
    queryFn: () => api<PayrollSummary>(`/payroll/summary?period_start=${period.start}&period_end=${period.end}`),
  });
  const query = new URLSearchParams({ period_start: period.start, skip: String(page * PAGE_SIZE), limit: String(PAGE_SIZE) });
  if (department) query.set("department_id", department);
  const records = useQuery({
    queryKey: ["payroll", "records", period.key, department, page],
    queryFn: () => api<Page<PayrollRecordFull>>(`/payroll/records?${query}`),
    placeholderData: keepPreviousData,
  });
  const departments = useQuery({
    queryKey: ["departments", "options"],
    queryFn: () => api<Page<Department>>("/departments?limit=100"),
    staleTime: 5 * 60_000,
  });

  const t = summary.data?.totals;
  const s = summary.data?.by_status ?? {};
  const paid = s.paid ?? 0;
  const failed = s.failed ?? 0;
  const pending = (s.draft ?? 0) + (s.approved ?? 0);
  const deductions = t ? Number(t.income_tax) + Number(t.national_insurance) + Number(t.pension_contribution) : 0;
  const payDate = records.data?.items[0]?.pay_date;
  const empty = t?.records === 0;

  const rows = records.data?.items ?? [];
  const total = records.data?.total ?? 0;
  const colSpan = canProcess ? 10 : 9;

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="m-0 text-[28px] font-bold tracking-[-0.02em]">Payroll</h1>
          <p className="m-0 text-sm text-gray-600">Review salaries and pay, and generate summaries for each pay period.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-2 text-sm text-gray-700">
            Pay period
            <select
              value={period.key}
              onChange={(e) => update({ period: e.target.value, page: "" })}
              className="min-h-11 rounded-[10px] border border-gray-300 bg-white px-3 text-sm outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20"
            >
              {periods.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>
          {canProcess && (
            <button type="button" onClick={() => setDialog("run")} className={secondaryButton}>
              Run payroll
            </button>
          )}
          <button type="button" disabled={!t || empty} onClick={() => setDialog("summary")} className={`${primaryButton} px-4.5`}>
            <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              <path d="M14 2v6h6M8 13h8M8 17h5" />
            </svg>
            Generate payroll summary
          </button>
        </div>
      </div>

      {summary.isError && (
        <p role="alert" className="m-0 text-red-700">
          {errorMessage(summary.error)}
        </p>
      )}

      <div className="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-4">
        <Kpi label="Total gross pay" value={t && money(t.gross_pay)} note={t && `${t.records} ${t.records === 1 ? "payslip" : "payslips"}`} />
        <Kpi label="Deductions" value={t && money(deductions)} note={t && "Tax, NI and pension"} />
        <Kpi label="Total net pay" value={t && money(t.net_pay)} note={t && (payDate ? `Pay date ${formatDate(payDate)}` : empty ? "Payroll not run yet" : "\u00a0")} />
        <Kpi
          label="Payment status"
          value={
            t && (
              <>
                {paid} <span className="text-[15px] font-medium text-gray-600">of {t.records} paid</span>
              </>
            )
          }
          note={
            t &&
            (failed ? (
              <span className="font-semibold text-red-800">{failed} failed</span>
            ) : pending ? (
              <span className="font-semibold text-[#92400e]">{pending} awaiting approval or payment</span>
            ) : empty ? (
              "Nothing to pay yet"
            ) : (
              "All paid"
            ))
          }
        />
      </div>

      <section className="flex flex-col rounded-2xl border border-gray-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-gray-200 px-5 py-4.5">
          <h2 className="m-0 text-base font-bold">Salary information · {period.label}</h2>
          <div className="flex flex-wrap gap-2">
            <label className="flex items-center gap-2 text-sm text-gray-700">
              Department
              <select
                value={department}
                onChange={(e) => update({ department: e.target.value, page: "" })}
                className="min-h-10 rounded-[10px] border border-gray-300 bg-white px-2.5 text-sm outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20"
              >
                <option value="">All</option>
                {departments.data?.items.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
            </label>
            <ExportButton period={period} department={department} disabled={total === 0} />
          </div>
        </div>

        {records.isError && (
          <p role="alert" className="m-0 px-5 py-4 text-sm text-red-700">
            {errorMessage(records.error)}
          </p>
        )}

        <div className="overflow-x-auto">
          <table className="w-full min-w-[1040px] border-separate border-spacing-0 text-left tabular-nums">
            <thead>
              <tr className="[&>th]:border-b [&>th]:border-gray-200 [&>th]:bg-gray-50 [&>th]:px-3.5 [&>th]:py-3 [&>th]:text-xs [&>th]:font-semibold [&>th]:tracking-[.04em] [&>th]:text-gray-600 [&>th]:uppercase">
                <th scope="col">Person</th>
                <th scope="col">Department</th>
                <th scope="col" className="text-right">Annual salary</th>
                <th scope="col" className="text-right">Gross</th>
                <th scope="col" className="text-right">Income tax</th>
                <th scope="col" className="text-right">NI</th>
                <th scope="col" className="text-right">Pension</th>
                <th scope="col" className="text-right">Net pay</th>
                <th scope="col">Status</th>
                {canProcess && (
                  <th scope="col" className="text-right">
                    Action
                  </th>
                )}
              </tr>
            </thead>
            <tbody className="text-sm [&>tr:last-child>*]:border-b-0 [&>tr>*]:border-b [&>tr>*]:border-gray-200 [&>tr>*]:px-3.5 [&>tr>*]:py-3.5">
              {records.isPending && <SkeletonRows columns={colSpan} />}
              {rows.map((r) => (
                <tr key={r.id}>
                  <td>
                    <Link to={`/people/${r.employee.id}`} className="font-semibold text-ink no-underline hover:text-brand-700 hover:underline">
                      {r.employee.full_name}
                    </Link>
                  </td>
                  <td className="text-gray-600">{r.department?.name ?? "Unassigned"}</td>
                  <td className="text-right">{gbpWhole.format(Number(r.annual_salary))}</td>
                  <td className="text-right">{money(r.gross_pay)}</td>
                  <td className="text-right text-gray-600">{money(r.income_tax)}</td>
                  <td className="text-right text-gray-600">{money(r.national_insurance)}</td>
                  <td className="text-right text-gray-600">{money(r.pension_contribution)}</td>
                  <td className="text-right font-semibold">{money(r.net_pay)}</td>
                  <td>
                    <span
                      title={r.status === "failed" ? r.failure_reason ?? undefined : undefined}
                      className={`inline-block rounded-full px-2.5 py-[3px] text-xs font-semibold ${STATUS[r.status].badge}`}
                    >
                      {STATUS[r.status].label}
                    </span>
                  </td>
                  {canProcess && (
                    <td className="text-right">
                      <RecordAction record={r} />
                    </td>
                  )}
                </tr>
              ))}
              {records.data && rows.length === 0 && (
                <tr>
                  <td colSpan={colSpan} className="py-10 text-center text-gray-600">
                    {department
                      ? "No payslips for this department in this period."
                      : canProcess
                        ? `Payroll hasn’t been run for ${period.label}. Use “Run payroll” to create payslips.`
                        : `Payroll hasn’t been run for ${period.label} yet.`}
                  </td>
                </tr>
              )}
            </tbody>
            {rows.length > 0 && (
              <tfoot>
                <tr className="font-bold [&>td]:border-t [&>td]:border-gray-200 [&>td]:bg-gray-50 [&>td]:px-3.5 [&>td]:py-3.5 [&>td]:text-sm">
                  <td>Total ({rows.length} shown)</td>
                  <td />
                  <td className="text-right">{gbpWhole.format(sum(rows, "annual_salary"))}</td>
                  <td className="text-right">{money(sum(rows, "gross_pay"))}</td>
                  <td className="text-right">{money(sum(rows, "income_tax"))}</td>
                  <td className="text-right">{money(sum(rows, "national_insurance"))}</td>
                  <td className="text-right">{money(sum(rows, "pension_contribution"))}</td>
                  <td className="text-right">{money(sum(rows, "net_pay"))}</td>
                  <td colSpan={canProcess ? 2 : 1} />
                </tr>
              </tfoot>
            )}
          </table>
        </div>

        {total > PAGE_SIZE && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-gray-200 px-5 py-3.5 text-sm text-gray-600">
            <span>
              Showing {page * PAGE_SIZE + 1}–{Math.min(total, (page + 1) * PAGE_SIZE)} of {total}
            </span>
            <div className="flex gap-2">
              <button type="button" disabled={page === 0} onClick={() => update({ page: String(page - 1) })} className={secondaryButton}>
                Previous
              </button>
              <button
                type="button"
                disabled={(page + 1) * PAGE_SIZE >= total}
                onClick={() => update({ page: String(page + 1) })}
                className={secondaryButton}
              >
                Next
              </button>
            </div>
          </div>
        )}
      </section>

      {dialog === "summary" && summary.data && <SummaryDialog period={period} summary={summary.data} payDate={payDate} onClose={() => setDialog(null)} />}
      {dialog === "run" && <RunDialog period={period} onClose={() => setDialog(null)} />}
    </>
  );
}

type MoneyField = "annual_salary" | "gross_pay" | "income_tax" | "national_insurance" | "pension_contribution" | "net_pay";
const sum = (rows: PayrollRecordFull[], field: MoneyField) => rows.reduce((total, r) => total + Number(r[field]), 0);

function Kpi({ label, value, note }: { label: string; value: ReactNode | undefined; note: ReactNode | undefined }) {
  return (
    <div className="flex flex-col gap-1.5 rounded-2xl border border-gray-200 bg-white p-5">
      <span className="text-[13px] font-medium text-gray-600">{label}</span>
      <span className="text-[26px] font-bold tracking-[-0.02em] tabular-nums">
        {value ?? (
          <Loading label={`Loading ${label.toLowerCase()}…`}>
            <Skeleton className="my-1.5 h-7 w-36" />
          </Loading>
        )}
      </span>
      <span className="text-[13px] text-gray-600">{note ?? <Skeleton className="my-[3px] h-3 w-28" />}</span>
    </div>
  );
}

function SkeletonRows({ columns }: { columns: number }) {
  return (
    <>
      {Array.from({ length: 6 }, (_, i) => (
        <tr key={i} aria-hidden={i > 0 || undefined}>
          {Array.from({ length: columns }, (_, c) => (
            <td key={c}>
              {i === 0 && c === 0 ? (
                <Loading label="Loading payslips…">
                  <Skeleton className="h-3.5 w-32" />
                </Loading>
              ) : (
                <Skeleton className={`h-3.5 ${c === 0 ? (i % 2 ? "w-28" : "w-32") : c === 1 ? "w-24" : "ml-auto w-16"}`} />
              )}
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}

/** Approve a draft, or pay an approved (or failed) payslip. Payroll officers and admins only. */
function RecordAction({ record }: { record: PayrollRecordFull }) {
  const queryClient = useQueryClient();
  const step = record.status === "draft" ? "approve" : record.status === "approved" || record.status === "failed" ? "pay" : null;
  const act = useMutation({
    mutationFn: () => api<PayrollRecordFull>(`/payroll/records/${record.id}/${step}`, { method: "POST" }),
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["payroll"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      ]),
  });
  if (!step) return null;

  const label = step === "approve" ? "Approve" : record.status === "failed" ? "Retry payment" : "Pay";
  return (
    <span className="inline-flex flex-col items-end gap-1">
      <button
        type="button"
        disabled={act.isPending}
        onClick={() => act.mutate()}
        aria-label={`${label}: ${record.employee.full_name}`}
        className="min-h-9 cursor-pointer rounded-[10px] border border-gray-300 bg-white px-3 text-[13px] whitespace-nowrap hover:bg-gray-50 disabled:cursor-default disabled:opacity-60"
      >
        {act.isPending ? (step === "approve" ? "Approving…" : "Paying…") : label}
      </button>
      {act.isError && (
        <span role="alert" className="max-w-[220px] text-right text-xs text-red-700">
          {errorMessage(act.error)}
        </span>
      )}
    </span>
  );
}

/** Every payslip for the period (all pages), as a CSV file. */
async function fetchAll(period: Period, department: string): Promise<PayrollRecordFull[]> {
  const all: PayrollRecordFull[] = [];
  for (let skip = 0; ; skip += 100) {
    const q = new URLSearchParams({ period_start: period.start, skip: String(skip), limit: "100" });
    if (department) q.set("department_id", department);
    const page = await api<Page<PayrollRecordFull>>(`/payroll/records?${q}`);
    all.push(...page.items);
    if (all.length >= page.total || page.items.length === 0) return all;
  }
}

function downloadCsv(filename: string, rows: (string | number)[][]) {
  // Quote every cell and neutralise leading = + - @ so spreadsheets don't treat values as formulas.
  const cell = (v: string | number) => {
    const s = String(v);
    return `"${(/^[=+\-@]/.test(s) ? `'${s}` : s).replace(/"/g, '""')}"`;
  };
  const csv = rows.map((r) => r.map(cell).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  a.click();
  URL.revokeObjectURL(url);
}

function ExportButton({ period, department, disabled }: { period: Period; department: string; disabled: boolean }) {
  const exportCsv = useMutation({
    mutationFn: async () => {
      const rows = await fetchAll(period, department);
      downloadCsv(`payroll-${period.key}.csv`, [
        ["Employee", "Employee number", "Department", "Annual salary", "Tax code", "Gross", "Income tax", "NI", "Pension", "Net pay", "Pay date", "Status", "Payment reference"],
        ...rows.map((r) => [
          r.employee.full_name,
          r.employee.employee_number,
          r.department?.name ?? "Unassigned",
          r.annual_salary,
          r.tax_code,
          r.gross_pay,
          r.income_tax,
          r.national_insurance,
          r.pension_contribution,
          r.net_pay,
          r.pay_date,
          STATUS[r.status].label,
          r.payment_reference ?? "",
        ]),
      ]);
    },
  });
  return (
    <span className="inline-flex flex-col items-end gap-1">
      <button type="button" disabled={disabled || exportCsv.isPending} onClick={() => exportCsv.mutate()} className={`${secondaryButton} min-h-10 px-3.5`}>
        {exportCsv.isPending ? "Exporting…" : "Export CSV"}
      </button>
      {exportCsv.isError && (
        <span role="alert" className="text-xs text-red-700">
          {errorMessage(exportCsv.error)}
        </span>
      )}
    </span>
  );
}

function SummaryDialog({ period, summary, payDate, onClose }: { period: Period; summary: PayrollSummary; payDate?: string; onClose: () => void }) {
  const t = summary.totals;
  const gross = Number(t.gross_pay) || 1;
  const depts = [...summary.by_department].sort((a, b) => Number(b.gross_pay) - Number(a.gross_pay));
  const today = formatDate(new Date().toISOString().slice(0, 10));

  function exportSummary() {
    downloadCsv(`payroll-summary-${period.key}.csv`, [
      ["Department", "Payslips", "Gross", "Income tax", "NI", "Pension", "Net pay"],
      ...depts.map((d) => [d.department_name, d.records, d.gross_pay, d.income_tax, d.national_insurance, d.pension_contribution, d.net_pay]),
      ["Total", t.records, t.gross_pay, t.income_tax, t.national_insurance, t.pension_contribution, t.net_pay],
    ]);
  }

  return (
    <Modal
      title={`Payroll summary · ${period.label}`}
      description={`Generated ${today} · ${t.records} ${t.records === 1 ? "payslip" : "payslips"}${payDate ? ` · Pay date ${formatDate(payDate)}` : ""}`}
      onClose={onClose}
      width="w-[600px]"
    >
      <dl className="m-0 flex flex-col gap-2.5 text-sm tabular-nums">
        <Line label="Gross pay" value={money(t.gross_pay)} strong />
        <Line label="Income tax (PAYE)" value={`−${money(t.income_tax)}`} muted />
        <Line label="Employee National Insurance" value={`−${money(t.national_insurance)}`} muted />
        <Line label="Pension (employee)" value={`−${money(t.pension_contribution)}`} muted />
        <div className="flex justify-between border-t border-gray-200 pt-2.5 text-base font-bold">
          <dt>Net pay</dt>
          <dd className="m-0">{money(t.net_pay)}</dd>
        </div>
      </dl>

      {depts.length > 0 && (
        <div className="flex flex-col gap-2">
          <h3 className="m-0 text-[13px] font-semibold tracking-[.04em] text-gray-600 uppercase">Gross pay by department</h3>
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {depts.map((d) => {
              const share = Number(d.gross_pay) / gross;
              return (
                <li key={d.department_id ?? "none"} className="flex items-center gap-3 text-sm">
                  <span className="w-[130px] truncate">{d.department_name}</span>
                  <span className="h-2.5 flex-1 rounded-[5px] bg-gray-100" aria-hidden="true">
                    <span className="block h-2.5 rounded-[5px] bg-brand-600" style={{ width: `${Math.max(share * 100, 1)}%` }} />
                  </span>
                  <span className="w-[90px] text-right tabular-nums">
                    {gbpWhole.format(Number(d.gross_pay))}
                    <span className="sr-only"> ({Math.round(share * 100)}%)</span>
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
      )}

      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" autoFocus onClick={onClose} className={secondaryButton}>
          Close
        </button>
        <button type="button" onClick={exportSummary} className={primaryButton}>
          Export CSV
        </button>
      </div>
    </Modal>
  );
}

function Line({ label, value, strong, muted }: { label: string; value: string; strong?: boolean; muted?: boolean }) {
  return (
    <div className={`flex justify-between ${muted ? "text-gray-600" : ""}`}>
      <dt>{label}</dt>
      <dd className={`m-0 ${strong ? "font-semibold" : ""}`}>{value}</dd>
    </div>
  );
}

/** Create draft payslips for everyone payable in the period. Payroll officers and admins only. */
function RunDialog({ period, onClose }: { period: Period; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [payDate, setPayDate] = useState(period.end);
  const run = useMutation({
    mutationFn: () =>
      api<PayrollRunResult>("/payroll/runs", {
        method: "POST",
        body: JSON.stringify({ period_start: period.start, period_end: period.end, pay_date: payDate }),
      }),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["payroll"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      ]),
  });
  const result = run.data;

  return (
    <Modal
      title={`Run payroll · ${period.label}`}
      description="Creates a draft payslip for everyone with payroll details who doesn’t already have one for this month. Drafts must be approved, then paid."
      onClose={onClose}
      width="w-[520px]"
    >
      {!result ? (
        <>
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            Pay date
            <input
              type="date"
              value={payDate}
              onChange={(e) => setPayDate(e.target.value)}
              className="box-border min-h-11 w-full rounded-[10px] border border-gray-300 bg-white px-3 text-sm font-normal outline-none focus:outline-2 focus:-outline-offset-1 focus:outline-brand-600"
            />
          </label>
          {run.isError && (
            <p role="alert" className="m-0 text-sm text-red-700">
              {errorMessage(run.error)}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <button type="button" onClick={onClose} className={secondaryButton}>
              Cancel
            </button>
            <button type="button" disabled={run.isPending || !payDate} onClick={() => run.mutate()} className={primaryButton}>
              {run.isPending ? "Running…" : "Run payroll"}
            </button>
          </div>
        </>
      ) : (
        <>
          <p role="status" className="m-0 text-sm">
            {result.records_created
              ? `Created ${result.records_created} draft ${result.records_created === 1 ? "payslip" : "payslips"}.`
              : "No new payslips were needed."}
          </p>
          {result.skipped.length > 0 && (
            <div className="flex flex-col gap-2">
              <h3 className="m-0 text-[13px] font-semibold tracking-[.04em] text-gray-600 uppercase">
                Skipped ({result.skipped.length})
              </h3>
              <ul className="m-0 flex max-h-60 list-none flex-col overflow-y-auto rounded-[10px] border border-gray-200 p-0 text-sm">
                {result.skipped.map((s) => (
                  <li key={s.employee_id} className="flex justify-between gap-3 border-b border-gray-200 px-3.5 py-2.5 last:border-b-0">
                    <Link to={`/people/${s.employee_id}`} className="font-semibold text-ink no-underline hover:underline">
                      {s.employee_name}
                    </Link>
                    <span className="text-right text-gray-600">{s.reason}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="flex justify-end">
            <button type="button" autoFocus onClick={onClose} className={primaryButton}>
              Done
            </button>
          </div>
        </>
      )}
    </Modal>
  );
}
