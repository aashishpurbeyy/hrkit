import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import { ApiError, api, errorMessage, type Page } from "../api/client";
import type { Department, DirectoryEntry, Employee } from "../api/types";
import { useRole } from "../auth";
import { Modal, dangerButton, primaryButton, secondaryButton } from "../components/Modal";
import { Loading, Skeleton } from "../components/Skeleton";
import { ON_LEAVE_BADGE, STATUSES, formatDate } from "../people";
import { canAccess } from "../roles";
import { AssignPeople, assignPeople } from "./DepartmentFormPage";
import { useTitle } from "../title";

const PREVIEW = 10;
const icon = "size-[18px] flex-none fill-none stroke-current stroke-2 [stroke-linecap:round] [stroke-linejoin:round]";

/** A row in a department's people table: a full record for admins, a directory entry for everyone else. */
type Member = DirectoryEntry & Partial<Pick<Employee, "status">>;

/**
 * Every department and who's in it. Anyone signed in can look;
 * only admins can create, edit, delete or move people between departments.
 */
export function DepartmentsPage() {
  const role = useRole();
  const isAdmin = !!role && canAccess(role, "manageDepartments");
  const location = useLocation();
  const notice = (location.state as { notice?: string; tone?: "success" | "warning" } | null) ?? null;
  const [params, setParams] = useSearchParams();

  const departments = useQuery({
    queryKey: ["departments", "all"],
    queryFn: () => api<Page<Department>>("/departments?limit=100"),
    select: (page) => [...page.items].sort((a, b) => b.headcount - a.headcount || a.name.localeCompare(b.name)),
  });
  // Everyone not terminated; whoever isn't counted in a department is unassigned.
  const staff = useQuery({
    queryKey: ["employees", "directory", "count"],
    queryFn: () => api<Page<DirectoryEntry>>("/employees/directory?limit=1"),
  });

  const list = departments.data;
  const requested = Number(params.get("d"));
  const selected = list?.find((d) => d.id === requested) ?? list?.[0];
  useTitle(selected?.name, "Departments");
  const assigned = list?.reduce((sum, d) => sum + d.headcount, 0);
  const unassigned = staff.data && assigned !== undefined ? Math.max(0, staff.data.total - assigned) : undefined;

  function select(id: number) {
    setParams({ d: String(id) }, { replace: true });
  }

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="m-0 text-[28px] font-bold tracking-[-0.02em]">Departments</h1>
          <p className="m-0 text-sm text-gray-600">
            {list && assigned !== undefined ? (
              <>
                {list.length} {list.length === 1 ? "department" : "departments"} · {assigned} {assigned === 1 ? "person" : "people"} assigned
                {unassigned !== undefined && ` · ${unassigned} unassigned`}
              </>
            ) : departments.isError ? (
              "\u00a0"
            ) : (
              <Skeleton className="my-[3px] h-3.5 w-72 max-w-full" />
            )}
          </p>
        </div>
        {isAdmin && (
          <Link to="/departments/new" className={primaryButton + " px-4.5"}>
            <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
              <path d="M12 5v14M5 12h14" />
            </svg>
            Create department
          </Link>
        )}
      </div>

      {notice?.notice && (
        <p
          role="status"
          className={`m-0 rounded-[10px] border px-4 py-3 text-sm ${
            notice.tone === "warning" ? "border-amber-200 bg-amber-50 text-amber-900" : "border-green-200 bg-green-50 text-green-800"
          }`}
        >
          {notice.notice}
        </p>
      )}

      {departments.isError && (
        <p role="alert" className="m-0 text-red-700">
          {errorMessage(departments.error)}
        </p>
      )}

      <div className="grid grid-cols-[repeat(auto-fill,minmax(230px,1fr))] gap-4">
        {departments.isPending && (
          <Loading label="Loading departments…">
            <div className="contents">
              {Array.from({ length: 6 }, (_, i) => (
                <div key={i} className="flex flex-col gap-3 rounded-2xl border border-gray-200 bg-white p-[18px]">
                  <Skeleton className={`h-4 ${i % 2 ? "w-28" : "w-36"}`} />
                  <Skeleton className="h-3 w-24" />
                  <Skeleton className="h-6 w-20" />
                </div>
              ))}
            </div>
          </Loading>
        )}
        {list?.map((d) => {
          const active = d.id === selected?.id;
          return (
            <button
              key={d.id}
              type="button"
              aria-pressed={active}
              onClick={() => select(d.id)}
              className={`flex cursor-pointer flex-col gap-2.5 rounded-2xl bg-white text-left font-[inherit] text-ink outline-none focus-visible:ring-2 focus-visible:ring-brand-600 ${
                active ? "border-2 border-brand-600 p-[17px]" : "border border-gray-200 p-[18px] hover:border-brand-200]"
              }`}
            >
              <span className="text-base font-bold">{d.name}</span>
              <span className="text-[13px] text-gray-600">
                {d.code}
                {d.location && ` · ${d.location}`}
              </span>
              <span className="text-2xl font-bold">
                {d.headcount}{" "}
                <span className="text-[13px] font-medium text-gray-600">{d.headcount === 1 ? "person" : "people"}</span>
              </span>
            </button>
          );
        })}
        {list && list.length === 0 && (
          <p className="col-span-full m-0 text-sm text-gray-600">
            No departments yet.{isAdmin && " Create the first one to start grouping people."}
          </p>
        )}
      </div>

      {selected && <DepartmentDetail key={selected.id} department={selected} departments={list ?? []} isAdmin={isAdmin} />}
    </>
  );
}

function DepartmentDetail({
  department: d,
  departments,
  isAdmin,
}: {
  department: Department;
  departments: Department[];
  isAdmin: boolean;
}) {
  const [dialog, setDialog] = useState<"assign" | "delete" | null>(null);
  const [moving, setMoving] = useState<Member | null>(null);

  // Admins see statuses, so they read full records; everyone else reads the directory.
  const members = useQuery<Page<Member>>({
    queryKey: ["employees", isAdmin ? "records" : "directory", "department", d.id],
    queryFn: () =>
      api<Page<Member>>(
        isAdmin
          ? `/employees?department_id=${d.id}&limit=${PREVIEW + 5}`
          : `/employees/directory?department_id=${d.id}&limit=${PREVIEW}`,
      ),
    // Leavers stay linked to their old department but aren't part of it any more.
    select: (page) => ({ ...page, items: page.items.filter((m) => m.status !== "terminated").slice(0, PREVIEW) }),
  });

  return (
    <section aria-labelledby="department-title" className="flex flex-col rounded-2xl border border-gray-200 bg-white">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-gray-200 p-6">
        <div className="flex min-w-0 flex-col gap-1.5">
          <h2 id="department-title" className="m-0 text-xl font-bold">
            {d.name}
          </h2>
          {d.description && <p className="m-0 max-w-[560px] text-sm leading-normal text-gray-600">{d.description}</p>}
          <div className="mt-2 flex flex-wrap gap-6 text-sm">
            <span>
              <span className="text-gray-600">Code</span> <strong className="font-semibold">{d.code}</strong>
            </span>
            <span>
              <span className="text-gray-600">Location</span>{" "}
              <strong className="font-semibold">{d.location || "Not set"}</strong>
            </span>
            <span>
              <span className="text-gray-600">People</span> <strong className="font-semibold">{d.headcount}</strong>
            </span>
          </div>
        </div>
        {isAdmin && (
          <div className="flex flex-wrap gap-2">
            <Link to={`/departments/${d.id}/edit`} className={secondaryButton}>
              Edit department
            </Link>
            <button type="button" onClick={() => setDialog("delete")} className={`${secondaryButton} border-red-300 text-red-700 hover:bg-red-50`}>
              Delete
            </button>
            <button
              type="button"
              onClick={() => setDialog("assign")}
              className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-[10px] border-0 bg-ink px-4 text-sm font-semibold text-white hover:bg-[#2c2444]"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
                <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
                <circle cx="9" cy="7" r="4" />
                <path d="M19 8v6M22 11h-6" />
              </svg>
              Assign people
            </button>
          </div>
        )}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] border-separate border-spacing-0 text-left">
          <thead>
            <tr className="[&>th]:border-b [&>th]:border-gray-200 [&>th]:bg-gray-50 [&>th]:px-4 [&>th]:py-3 [&>th]:text-xs [&>th]:font-semibold [&>th]:tracking-[.04em] [&>th]:text-gray-600 [&>th]:uppercase">
              <th scope="col">Person</th>
              <th scope="col">Job title</th>
              <th scope="col">Start date</th>
              {isAdmin && <th scope="col">Status</th>}
              {isAdmin && (
                <th scope="col" className="text-right">
                  Action
                </th>
              )}
            </tr>
          </thead>
          <tbody className="text-sm [&>tr:last-child>*]:border-b-0 [&>tr>*]:border-b [&>tr>*]:border-gray-200 [&>tr>*]:px-4 [&>tr>*]:py-3">
            {members.isPending &&
              Array.from({ length: Math.min(Math.max(d.headcount, 1), 5) }, (_, i) => (
                <tr key={i} aria-hidden={i > 0 || undefined}>
                  <td>
                    {i === 0 ? (
                      <Loading label="Loading people…">
                        <Skeleton className="h-3.5 w-36" />
                      </Loading>
                    ) : (
                      <Skeleton className={`h-3.5 ${i % 2 ? "w-28" : "w-36"}`} />
                    )}
                  </td>
                  <td>
                    <Skeleton className="h-3.5 w-32" />
                  </td>
                  <td>
                    <Skeleton className="h-3.5 w-20" />
                  </td>
                  {isAdmin && (
                    <td>
                      <Skeleton className="h-5 w-16 rounded-full" />
                    </td>
                  )}
                  {isAdmin && (
                    <td>
                      <Skeleton className="ml-auto h-8 w-16 rounded-[10px]" />
                    </td>
                  )}
                </tr>
              ))}
            {members.data?.items.map((m) => (
              <tr key={m.id}>
                <td>
                  <span className="flex flex-wrap items-center gap-2">
                    <Link to={`/people/${m.id}`} className="font-semibold text-ink no-underline hover:text-brand-700 hover:underline">
                      {m.full_name}
                    </Link>
                    {!isAdmin && m.on_leave && <span className={ON_LEAVE_BADGE}>On leave</span>}
                  </span>
                </td>
                <td>{m.job_title}</td>
                <td className="whitespace-nowrap text-gray-600">{formatDate(m.hire_date)}</td>
                {isAdmin && (
                  <td>
                    {m.status && (
                      <span className={`inline-block rounded-full px-2.5 py-[3px] text-xs font-semibold whitespace-nowrap ${STATUSES[m.status].badge}`}>
                        {STATUSES[m.status].label}
                      </span>
                    )}
                  </td>
                )}
                {isAdmin && (
                  <td className="text-right">
                    <button
                      type="button"
                      onClick={() => setMoving(m)}
                      aria-label={`Move ${m.full_name}`}
                      className="min-h-9 cursor-pointer rounded-[10px] border border-gray-300 bg-white px-3 text-[13px] hover:bg-gray-50"
                    >
                      Move
                    </button>
                  </td>
                )}
              </tr>
            ))}
            {members.data && members.data.items.length === 0 && (
              <tr>
                <td colSpan={isAdmin ? 5 : 3} className="py-8 text-center text-gray-600">
                  No one is in this department yet.
                </td>
              </tr>
            )}
            {members.isError && (
              <tr>
                <td colSpan={isAdmin ? 5 : 3} role="alert" className="py-6 text-center text-red-700">
                  {errorMessage(members.error)}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {d.headcount > 0 && (
        <div className="border-t border-gray-200 px-6 py-3.5 text-sm text-gray-600">
          Showing {Math.min(d.headcount, members.data?.items.length ?? Math.min(d.headcount, PREVIEW))} of {d.headcount} ·{" "}
          <Link to={`/people?department=${d.id}`} className="font-semibold text-brand-700 no-underline hover:underline">
            View all in People
          </Link>
        </div>
      )}

      {dialog === "assign" && <AssignDialog department={d} onClose={() => setDialog(null)} />}
      {dialog === "delete" && <DeleteDialog department={d} onClose={() => setDialog(null)} />}
      {moving && <MoveDialog person={moving} from={d} departments={departments} onClose={() => setMoving(null)} />}
    </section>
  );
}

function useRefreshDepartments() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["departments"] }),
      queryClient.invalidateQueries({ queryKey: ["employees"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ]);
}

function AssignDialog({ department, onClose }: { department: Department; onClose: () => void }) {
  const [selected, setSelected] = useState<Map<number, Employee>>(new Map());
  const [failed, setFailed] = useState<string[]>([]);
  const refresh = useRefreshDepartments();
  const assign = useMutation({
    mutationFn: () => assignPeople(department.id, selected.values()),
    onSuccess: async (notMoved) => {
      await refresh();
      if (notMoved.length) setFailed(notMoved);
      else onClose();
    },
  });

  return (
    <Modal
      title={`Assign people to ${department.name}`}
      description="Anyone you tick moves into this department, out of any other."
      onClose={onClose}
      width="w-[560px]"
    >
      <AssignPeople selected={selected} setSelected={setSelected} excludeDepartmentId={department.id} bare />
      {failed.length > 0 && (
        <p role="alert" className="m-0 text-sm text-red-700">
          Couldn’t move: {failed.join(", ")}.
        </p>
      )}
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onClose} className={secondaryButton}>
          {failed.length ? "Close" : "Cancel"}
        </button>
        <button type="button" disabled={selected.size === 0 || assign.isPending} onClick={() => assign.mutate()} className={primaryButton}>
          {assign.isPending
            ? "Assigning…"
            : selected.size
              ? `Assign ${selected.size} ${selected.size === 1 ? "person" : "people"}`
              : "Assign"}
        </button>
      </div>
    </Modal>
  );
}

function MoveDialog({
  person,
  from,
  departments,
  onClose,
}: {
  person: Member;
  from: Department;
  departments: Department[];
  onClose: () => void;
}) {
  const others = departments.filter((d) => d.id !== from.id).sort((a, b) => a.name.localeCompare(b.name));
  const [target, setTarget] = useState(others[0] ? String(others[0].id) : "none");
  const refresh = useRefreshDepartments();
  const move = useMutation({
    mutationFn: () =>
      target === "none"
        ? api(`/departments/${from.id}/employees/${person.id}`, { method: "DELETE" })
        : api(`/departments/${target}/employees/${person.id}`, { method: "PUT" }),
    onSuccess: async () => {
      await refresh();
      onClose();
    },
  });

  return (
    <Modal title={`Move ${person.full_name}`} description={`They’re currently in ${from.name}.`} onClose={onClose}>
      <label className="flex flex-col gap-1.5 text-sm font-medium">
        Move to
        <select
          value={target}
          onChange={(e) => setTarget(e.target.value)}
          className="box-border min-h-11 w-full rounded-[10px] border border-gray-300 bg-white px-3 text-sm font-normal outline-none focus:outline-2 focus:-outline-offset-1 focus:outline-brand-600"
        >
          {others.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
          <option value="none">No department (unassigned)</option>
        </select>
      </label>
      {move.isError && (
        <p role="alert" className="m-0 text-sm text-red-700">
          {errorMessage(move.error)}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onClose} className={secondaryButton}>
          Cancel
        </button>
        <button type="button" disabled={move.isPending} onClick={() => move.mutate()} className={primaryButton}>
          {move.isPending ? "Moving…" : "Move"}
        </button>
      </div>
    </Modal>
  );
}

function DeleteDialog({ department, onClose }: { department: Department; onClose: () => void }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: () => api(`/departments/${department.id}`, { method: "DELETE" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["departments"] });
      onClose();
      navigate("/departments", { replace: true, state: { notice: `${department.name} was deleted.` } });
    },
  });
  // The API only deletes empty departments (no people and no job postings).
  const blocked = remove.error instanceof ApiError && remove.error.status === 409;

  return (
    <Modal
      title={`Delete ${department.name}?`}
      description={
        department.headcount > 0
          ? `${department.headcount} ${department.headcount === 1 ? "person is" : "people are"} still in this department. Move them out first, then delete it.`
          : "This permanently deletes the department. It can’t be undone."
      }
      onClose={onClose}
    >
      {remove.isError && (
        <p role="alert" className="m-0 text-sm text-red-700">
          {blocked ? remove.error.message : errorMessage(remove.error)}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <button type="button" autoFocus onClick={onClose} className={secondaryButton}>
          Cancel
        </button>
        <button
          type="button"
          disabled={department.headcount > 0 || remove.isPending}
          onClick={() => remove.mutate()}
          className={dangerButton}
        >
          {remove.isPending ? "Deleting…" : "Delete department"}
        </button>
      </div>
    </Modal>
  );
}
