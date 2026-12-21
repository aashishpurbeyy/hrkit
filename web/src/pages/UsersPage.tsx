import { keepPreviousData, useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { api, errorMessage, fieldErrors, type FieldErrors, type Page, type Role } from "../api/client";
import type { Employee, User } from "../api/types";
import { useMe } from "../auth";
import { initials } from "../components/Layout";
import { Modal, primaryButton, secondaryButton } from "../components/Modal";
import { Loading, Skeleton } from "../components/Skeleton";
import { avatarColour, formatDate } from "../people";
import { ROLE_LABELS } from "../roles";
import { useTitle } from "../title";

const PAGE_SIZE = 50;
const ROLES: Role[] = ["admin", "hr_manager", "payroll_officer", "recruiter", "employee"];
const icon = "size-[18px] flex-none fill-none stroke-current stroke-2 [stroke-linecap:round] [stroke-linejoin:round]";
const input =
  "box-border min-h-11 w-full rounded-[10px] border border-gray-300 bg-white px-3 text-sm font-normal outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20 aria-invalid:border-red-600 disabled:bg-gray-50 disabled:text-gray-500";
const rowButton = "min-h-9 cursor-pointer rounded-[10px] border border-gray-300 bg-white px-3 text-[13px] hover:bg-gray-50 disabled:cursor-default disabled:opacity-60";

const ROLE_INFO: Record<Role, { summary: string; badge: string }> = {
  admin: { summary: "Everything, including people, users and settings", badge: "bg-ink text-white font-bold" },
  hr_manager: { summary: "HR records, payroll figures and hiring", badge: "bg-brand-100 text-brand-700" },
  payroll_officer: { summary: "Pay details, payroll runs and payments", badge: "bg-[#e0f2f1] text-[#115e59]" },
  recruiter: { summary: "Applications, pipeline and interviews", badge: "bg-[#ffedd5] text-[#9a3412]" },
  employee: { summary: "The directory, departments and their own profile", badge: "bg-gray-100 text-gray-700" },
};

/** What each role can do in this app (the UI's rules, which are at least as strict as the API's). */
type Level = "Full" | "Edit" | "View" | "Own" | null;
const PERMISSIONS: { module: string; levels: Record<Role, Level> }[] = [
  { module: "People", levels: { admin: "Full", hr_manager: "View", payroll_officer: "View", recruiter: "View", employee: "View" } },
  { module: "Departments", levels: { admin: "Full", hr_manager: "View", payroll_officer: "View", recruiter: "View", employee: "View" } },
  { module: "Payroll", levels: { admin: "Full", hr_manager: "View", payroll_officer: "Full", recruiter: null, employee: "Own" } },
  { module: "Recruitment", levels: { admin: "Full", hr_manager: "Full", payroll_officer: null, recruiter: "Edit", employee: null } },
  { module: "Users & roles", levels: { admin: "Full", hr_manager: null, payroll_officer: null, recruiter: null, employee: null } },
];
const LEVEL_STYLE: Record<Exclude<Level, null>, string> = {
  Full: "font-semibold text-[#166534]",
  Edit: "",
  View: "",
  Own: "font-semibold text-brand-700",
};

const relative = new Intl.RelativeTimeFormat("en-GB", { numeric: "auto" });
function lastActive(iso: string | null): string {
  if (!iso) return "Never";
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60_000);
  if (minutes < 1) return "Just now";
  if (minutes < 60) return relative.format(-minutes, "minute");
  if (minutes < 24 * 60) return relative.format(-Math.round(minutes / 60), "hour");
  const days = Math.round(minutes / (24 * 60));
  return days < 7 ? relative.format(-days, "day") : formatDate(iso);
}

/** A random password for the admin to pass on: 14 characters, without look-alikes such as 0/O and 1/l. */
function generatePassword(): string {
  const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789";
  const bytes = crypto.getRandomValues(new Uint32Array(14));
  return Array.from(bytes, (b) => alphabet[b % alphabet.length]).join("");
}

function useInvalidate() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: ["users"] });
}

/** Who can sign in, and with which role. Admins only. */
export function UsersPage() {
  const me = useMe();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "roles" ? "roles" : "users";
  useTitle(tab === "roles" ? "Roles & permissions" : null, "Users & roles");
  const role = (ROLES as string[]).includes(params.get("role") ?? "") ? (params.get("role") as Role) : "";
  const status = params.get("status") === "active" || params.get("status") === "suspended" ? params.get("status")! : "";
  const page = Math.max(0, Number(params.get("page") ?? 0));
  const [dialog, setDialog] = useState<{ kind: "add" } | { kind: "edit"; user: User } | null>(null);

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next, { replace: true });
  }

  // Counts for the status chips (all, active, suspended) and the role cards.
  const counts = useQueries({
    queries: [
      ["all", ""],
      ["active", "&is_active=true"],
      ["suspended", "&is_active=false"],
      ...ROLES.map((r) => [r, `&role=${r}`]),
    ].map(([key, filter]) => ({
      queryKey: ["users", "count", key],
      queryFn: () => api<Page<User>>(`/users?limit=1${filter}`),
      select: (p: Page<User>) => p.total,
    })),
  });
  const [all, active, suspended] = counts.map((q) => q.data);
  const byRole = Object.fromEntries(ROLES.map((r, i) => [r, counts[3 + i].data])) as Record<Role, number | undefined>;

  const query = new URLSearchParams({ skip: String(page * PAGE_SIZE), limit: String(PAGE_SIZE) });
  if (role) query.set("role", role);
  if (status) query.set("is_active", String(status === "active"));
  const users = useQuery({
    queryKey: ["users", "list", role, status, page],
    queryFn: () => api<Page<User>>(`/users?${query}`),
    placeholderData: keepPreviousData,
    enabled: tab === "users",
  });
  const total = users.data?.total ?? 0;

  const tabClass = (on: boolean) =>
    `min-h-10 cursor-pointer rounded-[9px] border-0 px-4 text-sm ${on ? "bg-white font-bold text-ink shadow-[0_1px_2px_rgba(0,0,0,0.06)]" : "bg-transparent font-medium text-gray-600 hover:text-ink"}`;
  const chip = (on: boolean) =>
    `min-h-9 cursor-pointer rounded-full border-0 px-3 text-sm ${on ? "bg-brand-50 font-semibold text-brand-700" : "bg-gray-100 text-gray-700 hover:bg-gray-200"}`;

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="m-0 text-[28px] font-bold tracking-[-0.02em]">Users &amp; roles</h1>
          <p className="m-0 text-sm text-gray-600">Control who can sign in to hrkit and what each person can see and change.</p>
        </div>
        <button type="button" onClick={() => setDialog({ kind: "add" })} className={`${primaryButton} px-4.5`}>
          <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
            <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
            <circle cx="9" cy="7" r="4" />
            <path d="M19 8v6M22 11h-6" />
          </svg>
          Add user
        </button>
      </div>

      <div role="tablist" aria-label="Users and roles" className="flex gap-1 self-start rounded-xl bg-[#efedf6] p-1">
        <button type="button" role="tab" aria-selected={tab === "users"} onClick={() => update({ tab: "" })} className={tabClass(tab === "users")}>
          Users{all !== undefined ? ` · ${all}` : ""}
        </button>
        <button type="button" role="tab" aria-selected={tab === "roles"} onClick={() => update({ tab: "roles" })} className={tabClass(tab === "roles")}>
          Roles &amp; permissions
        </button>
      </div>

      {tab === "users" ? (
        <section className="flex flex-col rounded-2xl border border-gray-200 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-gray-200 px-5 py-4">
            <div role="group" aria-label="Status" className="flex flex-wrap gap-2">
              {(
                [
                  ["", "All", all],
                  ["active", "Active", active],
                  ["suspended", "Suspended", suspended],
                ] as const
              ).map(([value, label, count]) => (
                <button key={label} type="button" aria-pressed={status === value} onClick={() => update({ status: value, page: "" })} className={chip(status === value)}>
                  {label} {count ?? ""}
                </button>
              ))}
            </div>
            <label className="flex items-center gap-2 text-sm text-gray-700">
              Role
              <select
                value={role}
                onChange={(e) => update({ role: e.target.value, page: "" })}
                className="min-h-10 rounded-[10px] border border-gray-300 bg-white px-2.5 text-sm outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20"
              >
                <option value="">All roles</option>
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {ROLE_LABELS[r]}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {users.isError && (
            <p role="alert" className="m-0 px-5 py-4 text-sm text-red-700">
              {errorMessage(users.error)}
            </p>
          )}

          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] border-separate border-spacing-0 text-left">
              <thead>
                <tr className="[&>th]:border-b [&>th]:border-gray-200 [&>th]:bg-gray-50 [&>th]:px-4 [&>th]:py-3 [&>th]:text-xs [&>th]:font-semibold [&>th]:tracking-[.04em] [&>th]:text-gray-600 [&>th]:uppercase">
                  <th scope="col" className="w-[32%]">User</th>
                  <th scope="col" className="w-[15%]">Role</th>
                  <th scope="col" className="w-[15%]">Employee record</th>
                  <th scope="col" className="w-[14%]">Last active</th>
                  <th scope="col" className="w-[11%]">Status</th>
                  <th scope="col" className="w-[13%] text-right">Action</th>
                </tr>
              </thead>
              <tbody className="text-sm [&>tr:last-child>*]:border-b-0 [&>tr>*]:border-b [&>tr>*]:border-gray-200 [&>tr>*]:px-4 [&>tr>*]:py-3">
                {users.isPending &&
                  Array.from({ length: 6 }, (_, i) => (
                    <tr key={i} aria-hidden={i > 0 || undefined}>
                      <td>
                        <div className="flex items-center gap-3">
                          <Skeleton className="size-9 flex-none rounded-full" />
                          <div className="flex flex-col gap-1.5">
                            {i === 0 ? (
                              <Loading label="Loading users…">
                                <Skeleton className="h-3.5 w-32" />
                              </Loading>
                            ) : (
                              <Skeleton className="h-3.5 w-28" />
                            )}
                            <Skeleton className="h-3 w-44" />
                          </div>
                        </div>
                      </td>
                      {["w-20", "w-20", "w-20", "w-14"].map((w, c) => (
                        <td key={c}>
                          <Skeleton className={`h-3.5 ${w}`} />
                        </td>
                      ))}
                      <td>
                        <Skeleton className="ml-auto h-3.5 w-14" />
                      </td>
                    </tr>
                  ))}
                {users.data?.items.map((u) => (
                  <UserRow key={u.id} user={u} isMe={u.id === me.data?.id} onEdit={() => setDialog({ kind: "edit", user: u })} />
                ))}
                {users.data && users.data.items.length === 0 && (
                  <tr>
                    <td colSpan={6} className="py-10 text-center text-gray-600">
                      No users match these filters.
                    </td>
                  </tr>
                )}
              </tbody>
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
                <button type="button" disabled={(page + 1) * PAGE_SIZE >= total} onClick={() => update({ page: String(page + 1) })} className={secondaryButton}>
                  Next
                </button>
              </div>
            </div>
          )}
        </section>
      ) : (
        <RolesTab counts={byRole} />
      )}

      {dialog?.kind === "add" && <AddUserDialog onClose={() => setDialog(null)} />}
      {dialog?.kind === "edit" && <EditUserDialog key={dialog.user.id} user={dialog.user} isMe={dialog.user.id === me.data?.id} onClose={() => setDialog(null)} />}
    </>
  );
}

function Avatar({ user, size = "size-9 text-[13px]" }: { user: User; size?: string }) {
  return (
    <span aria-hidden="true" className={`flex flex-none items-center justify-center rounded-full font-bold ${size} ${avatarColour(user.id)}`}>
      {initials(user.full_name)}
    </span>
  );
}

function RoleBadge({ role }: { role: Role }) {
  return <span className={`inline-block rounded-full px-2.5 py-[3px] text-xs font-semibold whitespace-nowrap ${ROLE_INFO[role].badge}`}>{ROLE_LABELS[role]}</span>;
}

function UserRow({ user: u, isMe, onEdit }: { user: User; isMe: boolean; onEdit: () => void }) {
  const invalidate = useInvalidate();
  const reactivate = useMutation({
    mutationFn: () => api(`/users/${u.id}`, { method: "PATCH", body: JSON.stringify({ is_active: true }) }),
    onSuccess: invalidate,
  });

  return (
    <tr>
      <td>
        <div className="flex items-center gap-3">
          <Avatar user={u} />
          <div className="min-w-0">
            <div className="font-semibold">
              {u.full_name} {isMe && <span className="text-xs font-medium text-gray-600">(you)</span>}
            </div>
            <div className="truncate text-[13px] text-gray-600">{u.email}</div>
          </div>
        </div>
      </td>
      <td>
        <RoleBadge role={u.role} />
      </td>
      <td>
        {u.employee_id ? (
          <Link to={`/people/${u.employee_id}`} className="text-brand-700 no-underline hover:underline">
            View profile
          </Link>
        ) : (
          <span className="text-gray-600">None</span>
        )}
      </td>
      <td className="text-gray-600">{lastActive(u.last_login_at)}</td>
      <td>
        <span
          className={`inline-block rounded-full px-2.5 py-[3px] text-xs font-semibold ${u.is_active ? "bg-[#e7f6ec] text-[#166534]" : "bg-[#fdecec] text-[#991b1b]"}`}
        >
          {u.is_active ? "Active" : "Suspended"}
        </span>
      </td>
      <td className="text-right">
        <span className="inline-flex flex-col items-end gap-1">
          {u.is_active ? (
            <button type="button" onClick={onEdit} aria-label={`Edit ${u.full_name}`} className={rowButton}>
              Edit
            </button>
          ) : (
            <span className="inline-flex gap-2">
              <button type="button" onClick={onEdit} aria-label={`Edit ${u.full_name}`} className={rowButton}>
                Edit
              </button>
              <button type="button" disabled={reactivate.isPending} onClick={() => reactivate.mutate()} aria-label={`Reactivate ${u.full_name}`} className={rowButton}>
                {reactivate.isPending ? "Reactivating…" : "Reactivate"}
              </button>
            </span>
          )}
          {reactivate.isError && (
            <span role="alert" className="text-xs text-red-700">
              {errorMessage(reactivate.error)}
            </span>
          )}
        </span>
      </td>
    </tr>
  );
}

function RolesTab({ counts }: { counts: Record<Role, number | undefined> }) {
  return (
    <>
      <div className="grid grid-cols-[repeat(auto-fill,minmax(180px,1fr))] gap-3">
        {ROLES.map((r) => (
          <div key={r} className="flex flex-col gap-1.5 rounded-2xl border border-gray-200 bg-white p-4">
            <strong className="text-[15px]">{ROLE_LABELS[r]}</strong>
            <span className="text-[13px] leading-[1.45] text-gray-600">{ROLE_INFO[r].summary}</span>
            <span className="text-[13px] font-semibold text-brand-700">
              {counts[r] === undefined ? <Skeleton className="my-0.5 h-3 w-14" /> : `${counts[r]} ${counts[r] === 1 ? "user" : "users"}`}
            </span>
          </div>
        ))}
      </div>

      <section className="flex flex-col rounded-2xl border border-gray-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-gray-200 px-5 py-4">
          <h2 className="m-0 text-base font-bold">Permissions by module</h2>
          <span className="text-[13px] text-gray-600">Full = add, edit, delete · Edit = everything but hiring · View · Own = own record only</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] border-separate border-spacing-0 text-left">
            <thead>
              <tr className="[&>th]:border-b [&>th]:border-gray-200 [&>th]:bg-gray-50 [&>th]:px-4 [&>th]:py-3 [&>th]:text-xs [&>th]:font-semibold [&>th]:tracking-[.04em] [&>th]:text-gray-600 [&>th]:uppercase">
                <th scope="col" className="w-[22%]">Module</th>
                {ROLES.map((r) => (
                  <th key={r} scope="col">
                    {ROLE_LABELS[r]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="text-sm [&>tr:last-child>*]:border-b-0 [&>tr>*]:border-b [&>tr>*]:border-gray-200 [&>tr>*]:px-4 [&>tr>*]:py-3">
              {PERMISSIONS.map(({ module, levels }) => (
                <tr key={module}>
                  <th scope="row" className="font-semibold">
                    {module}
                  </th>
                  {ROLES.map((r) => {
                    const level = levels[r];
                    return (
                      <td key={r} className={level ? LEVEL_STYLE[level] : "text-gray-400"}>
                        {level ?? <span aria-label="No access">—</span>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

function Field({ label, error, hint, children }: { label: string; error?: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5 text-sm font-medium">
      {label}
      {children}
      {hint && !error && <span className="text-[13px] font-normal text-gray-600">{hint}</span>}
      {error && <span className="text-[13px] font-normal text-red-700">{error}</span>}
    </label>
  );
}

function PasswordInput({ value, onChange, error, placeholder }: { value: string; onChange: (v: string) => void; error?: string; placeholder?: string }) {
  const [shown, setShown] = useState(false);
  return (
    <span className="flex gap-2">
      <input
        type={shown ? "text" : "password"}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={!!error}
        autoComplete="new-password"
        placeholder={placeholder}
        className={`${input} flex-1 font-mono`}
      />
      <button type="button" onClick={() => setShown(!shown)} className={`${secondaryButton} px-3`}>
        {shown ? "Hide" : "Show"}
      </button>
      <button
        type="button"
        onClick={() => {
          onChange(generatePassword());
          setShown(true);
        }}
        className={`${secondaryButton} px-3`}
      >
        Generate
      </button>
    </span>
  );
}

const emailOk = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.trim());

function AddUserDialog({ onClose }: { onClose: () => void }) {
  const invalidate = useInvalidate();
  // People without an account yet, to link the new account to (accounts and records match by email).
  const employees = useQuery({ queryKey: ["employees", "records", "for-users"], queryFn: () => api<Page<Employee>>("/employees?limit=100") });
  const accounts = useQuery({ queryKey: ["users", "emails"], queryFn: () => api<Page<User>>("/users?limit=100") });
  const taken = new Set(accounts.data?.items.map((u) => u.email.toLowerCase()));
  const linkable = (employees.data?.items ?? []).filter((e) => e.status !== "terminated" && !taken.has(e.email.toLowerCase()));

  const [form, setForm] = useState({ employee: "", full_name: "", email: "", role: "employee" as Role, password: "" });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [created, setCreated] = useState<User | null>(null);

  function pickEmployee(id: string) {
    const e = linkable.find((p) => String(p.id) === id);
    setForm({ ...form, employee: id, full_name: e ? e.full_name : form.full_name, email: e ? e.email : form.email });
  }

  const save = useMutation({
    mutationFn: () =>
      api<User>("/users", {
        method: "POST",
        body: JSON.stringify({ full_name: form.full_name.trim(), email: form.email.trim(), role: form.role, password: form.password }),
      }),
    onSuccess: async (user) => {
      await invalidate();
      setCreated(user);
    },
    onError: (err) => {
      const fields = fieldErrors(err);
      setErrors(Object.keys(fields).length ? fields : /already exists/i.test(errorMessage(err)) ? { email: "A user with this email already exists" } : {});
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    const found: FieldErrors = {};
    if (!form.full_name.trim()) found.full_name = "Enter their name";
    if (!emailOk(form.email)) found.email = "Enter a valid email address";
    if (form.password.length < 8) found.password = "Use at least 8 characters";
    setErrors(found);
    if (!Object.keys(found).length) save.mutate();
  }

  if (created)
    return (
      <Modal closeButton title={`${created.full_name} can now sign in`} description={`${created.email} · ${ROLE_LABELS[created.role]}`} onClose={onClose}>
        <p className="m-0 text-sm">
          Pass on their temporary password securely, for example in person or by phone, not in the same email as their sign-in address.
        </p>
        <div className="flex justify-end">
          <button type="button" autoFocus onClick={onClose} className={primaryButton}>
            Done
          </button>
        </div>
      </Modal>
    );

  return (
    <Modal closeButton title="Add a user" description="Creates an account they can sign in with straight away, using the password you set." onClose={onClose} width="w-[520px]">
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <Field label="Link to employee record" hint="Fills in their name and email. Accounts match records by email.">
          <select value={form.employee} onChange={(e) => pickEmployee(e.target.value)} className={input}>
            <option value="">Not an employee (e.g. an external recruiter)</option>
            {linkable.map((e) => (
              <option key={e.id} value={e.id}>
                {e.full_name} · {e.job_title}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Full name *" error={errors.full_name}>
          <input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} aria-invalid={!!errors.full_name} autoComplete="off" className={input} />
        </Field>
        <Field label="Work email *" error={errors.email}>
          <input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} aria-invalid={!!errors.email} autoComplete="off" placeholder="name@company.com" className={input} />
        </Field>
        <Field label="Role *">
          <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })} className={input}>
            {[...ROLES].reverse().map((r) => (
              <option key={r} value={r}>
                {ROLE_LABELS[r]} — {ROLE_INFO[r].summary.toLowerCase()}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Temporary password *" error={errors.password}>
          <PasswordInput value={form.password} onChange={(password) => setForm({ ...form, password })} error={errors.password} placeholder="At least 8 characters" />
        </Field>
        {save.isError && !Object.keys(errors).length && (
          <p role="alert" className="m-0 text-sm text-red-700">
            {errorMessage(save.error)}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className={secondaryButton}>
            Cancel
          </button>
          <button type="submit" disabled={save.isPending} className={primaryButton}>
            {save.isPending ? "Adding…" : "Add user"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function EditUserDialog({ user, isMe, onClose }: { user: User; isMe: boolean; onClose: () => void }) {
  const invalidate = useInvalidate();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ full_name: user.full_name, role: user.role, password: "" });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [confirmSuspend, setConfirmSuspend] = useState(false);

  const save = useMutation({
    mutationFn: () => {
      const body: Record<string, unknown> = {};
      if (form.full_name.trim() !== user.full_name) body.full_name = form.full_name.trim();
      if (form.role !== user.role) body.role = form.role;
      if (form.password) body.password = form.password;
      return api<User>(`/users/${user.id}`, { method: "PATCH", body: JSON.stringify(body) });
    },
    onSuccess: async () => {
      await Promise.all([invalidate(), isMe && queryClient.invalidateQueries({ queryKey: ["me"] })]);
      onClose();
    },
    onError: (err) => setErrors(fieldErrors(err)),
  });
  const setActive = useMutation({
    mutationFn: (is_active: boolean) => api<User>(`/users/${user.id}`, { method: "PATCH", body: JSON.stringify({ is_active }) }),
    onSuccess: async () => {
      await invalidate();
      onClose();
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    const found: FieldErrors = {};
    if (!form.full_name.trim()) found.full_name = "Enter their name";
    if (form.password && form.password.length < 8) found.password = "Use at least 8 characters";
    setErrors(found);
    if (!Object.keys(found).length) save.mutate();
  }

  const changed = form.full_name.trim() !== user.full_name || form.role !== user.role || !!form.password;
  const error = save.error ?? setActive.error;

  return (
    <Modal closeButton title="Edit user" onClose={onClose} drawer width="w-[440px]">
      <form noValidate onSubmit={submit} className="flex flex-1 flex-col gap-[18px]">
        <div className="flex items-center gap-3">
          <Avatar user={user} size="size-12 text-base" />
          <div className="min-w-0">
            <div className="font-bold">
              {user.full_name} {isMe && <span className="text-xs font-medium text-gray-600">(you)</span>}
            </div>
            <div className="truncate text-[13px] text-gray-600">{user.email}</div>
          </div>
        </div>
        <Field label="Full name" error={errors.full_name}>
          <input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} aria-invalid={!!errors.full_name} className={input} />
        </Field>
        <Field label="Role" hint={isMe ? "You can’t change your own role. Ask another admin." : undefined}>
          <select value={form.role} disabled={isMe} onChange={(e) => setForm({ ...form, role: e.target.value as Role })} className={input}>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {ROLE_LABELS[r]}
              </option>
            ))}
          </select>
        </Field>
        <Field label="New password" error={errors.password} hint="Leave blank to keep their current password.">
          <PasswordInput value={form.password} onChange={(password) => setForm({ ...form, password })} error={errors.password} />
        </Field>

        {!isMe &&
          (user.is_active ? (
            confirmSuspend ? (
              <div className="flex flex-col gap-3 rounded-xl bg-red-50 p-3.5 text-sm text-red-900">
                <span>Suspend {user.full_name}? They’ll be signed out and can’t sign in until reactivated.</span>
                <span className="flex gap-2">
                  <button type="button" onClick={() => setConfirmSuspend(false)} className={secondaryButton}>
                    Keep access
                  </button>
                  <button
                    type="button"
                    disabled={setActive.isPending}
                    onClick={() => setActive.mutate(false)}
                    className="inline-flex min-h-11 cursor-pointer items-center rounded-[10px] border-0 bg-red-700 px-4 text-sm font-semibold text-white hover:bg-red-800 disabled:opacity-60"
                  >
                    {setActive.isPending ? "Suspending…" : "Suspend access"}
                  </button>
                </span>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmSuspend(true)}
                className="min-h-11 cursor-pointer rounded-[10px] border border-red-300 bg-white text-sm font-semibold text-red-700 hover:bg-red-50"
              >
                Suspend access
              </button>
            )
          ) : (
            <button type="button" disabled={setActive.isPending} onClick={() => setActive.mutate(true)} className={`${secondaryButton} justify-center font-semibold`}>
              {setActive.isPending ? "Reactivating…" : "Reactivate access"}
            </button>
          ))}

        {error && !Object.keys(errors).length && (
          <p role="alert" className="m-0 text-sm text-red-700">
            {errorMessage(error)}
          </p>
        )}
        <div className="mt-auto flex justify-end gap-2">
          <button type="button" onClick={onClose} className={secondaryButton}>
            Cancel
          </button>
          <button type="submit" disabled={!changed || save.isPending} className={primaryButton}>
            {save.isPending ? "Saving…" : "Save changes"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
