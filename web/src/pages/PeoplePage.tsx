import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { ApiError, api, errorMessage, type Page } from "../api/client";
import type { Department, DirectoryEntry, Employee } from "../api/types";
import { useRole } from "../auth";
import { initials } from "../components/Layout";
import { RemovePersonDialog } from "../components/RemovePersonDialog";
import { Loading, Skeleton } from "../components/Skeleton";
import { ON_LEAVE_BADGE, STATUSES, avatarColour, formatDate } from "../people";
import { canAccess } from "../roles";
import { useTitle } from "../title";

const PAGE_SIZE = 20;


const control =
  "min-h-11 rounded-[10px] border border-gray-300 bg-white px-3 text-sm outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20";
const iconButton =
  "inline-flex size-11 cursor-pointer items-center justify-center rounded-[10px] border-0 bg-transparent text-gray-600 no-underline hover:bg-gray-100 hover:text-ink";
const icon = "size-[18px] flex-none fill-none stroke-current stroke-2 [stroke-linecap:round] [stroke-linejoin:round]";

export function PeoplePage() {
  const role = useRole();
  const isAdmin = !!role && canAccess(role, "profiles");

  // Filters live in the URL, so a filtered list can be bookmarked or shared.
  const [params, setParams] = useSearchParams();
  useTitle(params.get("search") ? `Search “${params.get("search")}”` : null, "People");
  const search = params.get("search") ?? "";
  const department = params.get("department") ?? "";
  const status = isAdmin ? (params.get("status") ?? "") : "";
  const page = Math.max(0, Number(params.get("page") ?? 0));

  const query = new URLSearchParams({ skip: String(page * PAGE_SIZE), limit: String(PAGE_SIZE) });
  if (search) query.set("search", search);
  if (department) query.set("department_id", department);
  if (status) query.set("status", status);

  // Admins get full records (with status); everyone else gets the staff directory,
  // which leaves out leavers and anything personal.
  const people = useQuery<Page<Person>>({
    queryKey: ["employees", isAdmin ? "records" : "directory", search, department, status, page],
    queryFn: () => api<Page<Person>>(`/employees${isAdmin ? "" : "/directory"}?${query}`),
    enabled: !!role,
    placeholderData: keepPreviousData,
  });
  const departments = useQuery({
    queryKey: ["departments", "options"],
    queryFn: () => api<Page<Department>>("/departments?limit=100"),
    staleTime: 5 * 60_000,
  });

  const [removing, setRemoving] = useState<Person | null>(null);

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next, { replace: true });
  }

  const total = people.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const first = total === 0 ? 0 : page * PAGE_SIZE + 1;
  const last = Math.min(total, (page + 1) * PAGE_SIZE);

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="m-0 text-[28px] font-bold tracking-[-0.02em]">People</h1>
          <p className="m-0 text-sm text-gray-600">
            {isAdmin ? "Create, view, update and remove people’s records." : "Everyone who works at your company."}
          </p>
        </div>
        {isAdmin && (
          <Link
            to="/people/new"
            className="inline-flex min-h-11 items-center gap-2 rounded-[10px] bg-brand-600 px-4.5 text-sm font-semibold text-white no-underline hover:bg-brand-800"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
              <path d="M12 5v14M5 12h14" />
            </svg>
            Add person
          </Link>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <label className="flex min-h-11 flex-[1_1_280px] items-center gap-2 rounded-[10px] border border-gray-300 bg-white px-3.5 text-gray-500 focus-within:border-brand-600 focus-within:ring-2 focus-within:ring-brand-600/20">
          <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
            <circle cx="11" cy="11" r="8" />
            <path d="m21 21-4.3-4.3" />
          </svg>
          <span className="sr-only">Search people</span>
          <input
            type="search"
            placeholder="Search by name, email or job title"
            defaultValue={search}
            maxLength={100}
            onChange={(e) => update({ search: e.target.value.trim(), page: "" })}
            className="min-w-0 flex-1 border-0 bg-transparent text-sm text-ink outline-none"
          />
        </label>
        <label className="flex items-center gap-2 text-sm text-gray-700">
          Department
          <select
            value={department}
            onChange={(e) => update({ department: e.target.value, page: "" })}
            className={control}
          >
            <option value="">All departments</option>
            {departments.data?.items.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </label>
        {isAdmin && (
          <label className="flex items-center gap-2 text-sm text-gray-700">
            Status
            <select value={status} onChange={(e) => update({ status: e.target.value, page: "" })} className={control}>
              <option value="">All</option>
              {Object.entries(STATUSES).map(([value, { label }]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>

      {people.isError && (
        <p role="alert" className="m-0 text-red-700">
          {people.error instanceof ApiError && people.error.status === 403
            ? "You don’t have access to this list."
            : errorMessage(people.error)}
        </p>
      )}

      <div className="overflow-x-auto rounded-2xl border border-gray-200 bg-white">
        <table className="w-full min-w-[720px] border-separate border-spacing-0 text-left">
          <thead>
            <tr className="[&>th]:border-b [&>th]:border-gray-200 [&>th]:bg-gray-50 [&>th]:px-4 [&>th]:py-3 [&>th]:text-xs [&>th]:font-semibold [&>th]:tracking-[.04em] [&>th]:text-gray-600 [&>th]:uppercase">
              <th scope="col" className={isAdmin ? "w-[30%]" : "w-[36%]"}>
                Person
              </th>
              <th scope="col" className={isAdmin ? "w-[15%]" : "w-[18%]"}>
                Department
              </th>
              <th scope="col" className={isAdmin ? "w-[19%]" : "w-[22%]"}>
                Job title
              </th>
              {isAdmin && (
                <th scope="col" className="w-[12%]">
                  Status
                </th>
              )}
              <th scope="col" className="w-[12%]">
                Start date
              </th>
              {isAdmin && (
                <th scope="col" className="w-[12%] text-right">
                  Actions
                </th>
              )}
            </tr>
          </thead>
          <tbody className="text-sm [&>tr:last-child>*]:border-b-0 [&>tr>*]:border-b [&>tr>*]:border-gray-200 [&>tr>*]:px-4 [&>tr>*]:py-2">
            {people.isPending && <SkeletonRows admin={isAdmin} />}
            {people.data?.items.map((person) => (
              <tr key={person.id} className="hover:[&>*]:bg-[#fafbfc]">
                <th scope="row" className="font-normal">
                  <div className="flex items-center gap-3 py-1">
                    <span
                      aria-hidden="true"
                      className={`flex size-9 flex-none items-center justify-center rounded-full text-[13px] font-semibold ${avatarColour(person.id)}`}
                    >
                      {initials(person.full_name)}
                    </span>
                    <span className="min-w-0">
                      <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                        <Link
                          to={`/people/${person.id}`}
                          className="text-sm font-semibold text-ink no-underline hover:text-brand-700 hover:underline"
                        >
                          {person.full_name}
                        </Link>
                        {/* Admins see every status in its own column; everyone else sees only "On leave". */}
                        {!isAdmin && person.on_leave && <span className={ON_LEAVE_BADGE}>On leave</span>}
                      </span>
                      <span className="block truncate text-[13px] text-gray-600">{person.email}</span>
                    </span>
                  </div>
                </th>
                <td>{person.department?.name ?? <span className="text-gray-500">No department</span>}</td>
                <td>{person.job_title}</td>
                {isAdmin && person.status && (
                  <td>
                    <span
                      className={`inline-block rounded-full px-2.5 py-[3px] text-xs font-semibold whitespace-nowrap ${STATUSES[person.status].badge}`}
                    >
                      {STATUSES[person.status].label}
                    </span>
                  </td>
                )}
                <td className="whitespace-nowrap text-gray-600">{formatDate(person.hire_date)}</td>
                {isAdmin && (
                  <td className="text-right">
                    <div className="inline-flex">
                      <Link to={`/people/${person.id}`} aria-label={`View ${person.full_name}`} className={iconButton}>
                        <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
                          <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" />
                          <circle cx="12" cy="12" r="3" />
                        </svg>
                      </Link>
                      <Link
                        to={`/people/${person.id}/edit`}
                        aria-label={`Edit ${person.full_name}`}
                        className={iconButton}
                      >
                        <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
                          <path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z" />
                        </svg>
                      </Link>
                      <button
                        type="button"
                        aria-label={`Remove ${person.full_name}`}
                        onClick={() => setRemoving(person)}
                        className={`${iconButton} hover:bg-red-50 hover:text-red-700`}
                      >
                        <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
                          <path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                        </svg>
                      </button>
                    </div>
                  </td>
                )}
              </tr>
            ))}
            {people.data && people.data.items.length === 0 && (
              <tr>
                <td colSpan={isAdmin ? 6 : 4} className="py-10 text-center text-gray-600">
                  {search || department || status ? "No one matches these filters." : "No people yet."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {people.data && total > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-gray-600">
          <span>
            Showing {first}–{last} of {total} {total === 1 ? "person" : "people"}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page === 0}
              onClick={() => update({ page: String(page - 1) })}
              className="min-h-10 cursor-pointer rounded-[10px] border border-gray-300 bg-white px-3.5 text-gray-700 hover:bg-gray-50 disabled:cursor-default disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page + 1 >= pages}
              onClick={() => update({ page: String(page + 1) })}
              className="min-h-10 cursor-pointer rounded-[10px] border border-gray-300 bg-white px-3.5 text-gray-700 hover:bg-gray-50 disabled:cursor-default disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}

      {removing && <RemovePersonDialog person={removing} onClose={() => setRemoving(null)} />}
    </>
  );
}

/** A row of the list: a full record for admins, a directory entry for everyone else. */
type Person = DirectoryEntry & Partial<Pick<Employee, "status">>;

function SkeletonRows({ admin }: { admin: boolean }) {
  return (
    <>
      {Array.from({ length: 8 }, (_, i) => (
        <tr key={i} aria-hidden={i > 0 ? true : undefined}>
          <td>
            {i === 0 ? (
              <Loading label="Loading people…">
                <PersonSkeleton wide />
              </Loading>
            ) : (
              <PersonSkeleton wide={i % 2 === 0} />
            )}
          </td>
          <td>
            <Skeleton className="h-3.5 w-24" />
          </td>
          <td>
            <Skeleton className={`h-3.5 ${i % 3 ? "w-32" : "w-40"}`} />
          </td>
          {admin && (
            <td>
              <Skeleton className="h-5 w-16 rounded-full" />
            </td>
          )}
          <td>
            <Skeleton className="h-3.5 w-20" />
          </td>
          {admin && (
            <td>
              <Skeleton className="ml-auto h-6 w-24" />
            </td>
          )}
        </tr>
      ))}
    </>
  );
}

function PersonSkeleton({ wide }: { wide: boolean }) {
  return (
    <div className="flex items-center gap-3 py-1">
      <Skeleton className="size-9 rounded-full" />
      <span className="flex flex-col gap-2">
        <Skeleton className={`h-3.5 ${wide ? "w-36" : "w-28"}`} />
        <Skeleton className="h-3 w-48" />
      </span>
    </div>
  );
}
