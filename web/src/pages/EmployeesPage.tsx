import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router";
import { ApiError, api, type Page } from "../api/client";
import type { Employee, EmployeeStatus } from "../api/types";

const PAGE_SIZE = 20;
const STATUSES: EmployeeStatus[] = ["active", "on_leave", "suspended", "terminated"];

const statusBadge: Record<EmployeeStatus, string> = {
  active: "bg-green-50 text-green-700 ring-green-600/20",
  on_leave: "bg-amber-50 text-amber-800 ring-amber-600/20",
  suspended: "bg-red-50 text-red-700 ring-red-600/20",
  terminated: "bg-slate-100 text-slate-600 ring-slate-500/20",
};

const control =
  "rounded-md border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20";
const pagerButton =
  "cursor-pointer rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50 disabled:cursor-default disabled:opacity-40";

export function EmployeesPage() {
  // Filters live in the URL, so a filtered list can be bookmarked or shared.
  const [params, setParams] = useSearchParams();
  const search = params.get("search") ?? "";
  const status = params.get("status") ?? "";
  const page = Math.max(0, Number(params.get("page") ?? 0));

  const query = new URLSearchParams({ skip: String(page * PAGE_SIZE), limit: String(PAGE_SIZE) });
  if (search) query.set("search", search);
  if (status) query.set("status", status);

  const employees = useQuery({
    queryKey: ["employees", search, status, page],
    queryFn: () => api<Page<Employee>>(`/employees?${query}`),
    placeholderData: keepPreviousData,
  });

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next, { replace: true });
  }

  const total = employees.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <section>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="mr-auto text-2xl font-semibold">Employees</h1>
        <input
          type="search"
          placeholder="Search name, email, number or job title"
          defaultValue={search}
          maxLength={100}
          onChange={(e) => update({ search: e.target.value.trim(), page: "" })}
          className={`${control} w-80`}
        />
        <select
          value={status}
          onChange={(e) => update({ status: e.target.value, page: "" })}
          className={`${control} capitalize`}
        >
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s.replace("_", " ")}
            </option>
          ))}
        </select>
      </div>

      {employees.isPending && <p className="text-slate-500">Loading…</p>}
      {employees.isError && (
        <p className="text-red-700" role="alert">
          {employees.error instanceof ApiError && employees.error.status === 403
            ? "Your role can't view employees."
            : employees.error.message}
        </p>
      )}

      {employees.data && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs tracking-wide text-slate-500 uppercase">
                <tr>
                  <th className="px-4 py-3 font-medium">Number</th>
                  <th className="px-4 py-3 font-medium">Name</th>
                  <th className="px-4 py-3 font-medium">Job title</th>
                  <th className="px-4 py-3 font-medium">Department</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Hired</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {employees.data.items.map((e) => (
                  <tr key={e.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-mono text-xs">{e.employee_number}</td>
                    <td className="px-4 py-3">
                      <div className="font-medium">{e.full_name}</div>
                      <div className="text-xs text-slate-500">{e.email}</div>
                    </td>
                    <td className="px-4 py-3">{e.job_title}</td>
                    <td className="px-4 py-3">{e.department?.name ?? <span className="text-slate-400">—</span>}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium capitalize ring-1 ring-inset ${statusBadge[e.status]}`}
                      >
                        {e.status.replace("_", " ")}
                      </span>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">{new Date(e.hire_date).toLocaleDateString("en-GB")}</td>
                  </tr>
                ))}
                {employees.data.items.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                      No employees match.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <div className="mt-4 flex items-center justify-end gap-4 text-sm">
            <button
              type="button"
              disabled={page === 0}
              onClick={() => update({ page: String(page - 1) })}
              className={pagerButton}
            >
              Previous
            </button>
            <span className="text-slate-500">
              Page {page + 1} of {pages} · {total} employees
            </span>
            <button
              type="button"
              disabled={page + 1 >= pages}
              onClick={() => update({ page: String(page + 1) })}
              className={pagerButton}
            >
              Next
            </button>
          </div>
        </>
      )}
    </section>
  );
}
