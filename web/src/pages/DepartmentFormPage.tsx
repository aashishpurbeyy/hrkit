import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { ApiError, api, errorMessage, fieldErrors, type FieldErrors, type Page } from "../api/client";
import type { Department, Employee } from "../api/types";
import { Loading, Skeleton } from "../components/Skeleton";
import { useTitle } from "../title";

interface Form {
  name: string;
  code: string;
  location: string;
  description: string;
}

const EMPTY: Form = { name: "", code: "", location: "", description: "" };

function validate(f: Form): FieldErrors {
  const e: FieldErrors = {};
  if (f.name.trim().length < 2) e.name = "Enter a department name";
  if (!/^[A-Za-z0-9]{2,10}$/.test(f.code.trim())) e.code = "Use 2–10 letters or numbers, e.g. DATA";
  if (f.location.trim().length > 100) e.location = "Keep the location under 100 characters";
  if (f.description.trim().length > 2000) e.description = "Keep the description under 2,000 characters";
  return e;
}

/** Create a department (`/departments/new`) or edit one (`/departments/:id/edit`), optionally moving people in. Admins only. */
export function DepartmentFormPage() {
  const params = useParams();
  const id = params.id ? Number(params.id) : null;
  const editing = id !== null;
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const existing = useQuery({
    queryKey: ["departments", id],
    queryFn: () => api<Department>(`/departments/${id}`),
    enabled: editing,
  });
  useTitle(editing ? (existing.data ? `Edit ${existing.data.name}` : "Edit department") : "New department", "Departments");
  const [form, setForm] = useState<Form | null>(editing ? null : EMPTY);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [banner, setBanner] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  // Kept by id so choices survive changing the search.
  const [selected, setSelected] = useState<Map<number, Employee>>(new Map());

  useEffect(() => {
    if (editing && !form && existing.data) {
      const d = existing.data;
      setForm({ name: d.name, code: d.code, location: d.location ?? "", description: d.description ?? "" });
    }
  }, [editing, form, existing.data]);

  function set(key: keyof Form, value: string) {
    setForm((f) => (f ? { ...f, [key]: value } : f));
    setErrors((e) => {
      if (!e[key]) return e;
      const { [key]: _, ...rest } = e;
      return rest;
    });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (saving || !form) return;
    const problems = validate(form);
    setErrors(problems);
    if (Object.keys(problems).length) {
      setBanner("Some details need fixing.");
      focusField(Object.keys(problems)[0]);
      return;
    }

    setSaving(true);
    setBanner(null);
    let department: Department;
    try {
      department = await api<Department>(editing ? `/departments/${id}` : "/departments", {
        method: editing ? "PATCH" : "POST",
        body: JSON.stringify({
          name: form.name.trim(),
          code: form.code.trim().toUpperCase(),
          location: form.location.trim() || null,
          description: form.description.trim() || null,
        }),
      });
    } catch (err) {
      setSaving(false);
      const fields = fieldErrors(err);
      // A clash on name or code comes back as a conflict naming the field.
      if (err instanceof ApiError && err.status === 409) {
        const details = err.details as Record<string, unknown> | undefined;
        if (details && "code" in details) fields.code = err.message;
        else if (details && "name" in details) fields.name = err.message;
      }
      setErrors(fields);
      setBanner(errorMessage(err));
      if (Object.keys(fields).length) focusField(Object.keys(fields)[0]);
      return;
    }

    const failed = await assignPeople(department.id, selected.values());

    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["departments"] }),
      queryClient.invalidateQueries({ queryKey: ["employees"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ]);
    const moved = selected.size - failed.length;
    navigate(`/departments?d=${department.id}`, {
      state: {
        notice:
          `${department.name} was ${editing ? "updated" : "created"}` +
          (moved ? ` with ${moved} ${moved === 1 ? "person" : "people"}.` : ".") +
          (failed.length ? ` Couldn’t move: ${failed.join(", ")}.` : ""),
        tone: failed.length ? "warning" : "success",
      },
    });
  }

  return (
    <form noValidate onSubmit={submit} className="flex max-w-[920px] flex-col gap-6">
      <nav aria-label="Breadcrumb" className="flex gap-2 text-sm text-gray-600">
        <Link to="/departments" className="text-brand-700 no-underline hover:text-brand-800 hover:underline">
          Departments
        </Link>
        <span aria-hidden="true">/</span>
        {editing ? (
          <>
            <Link to={`/departments?d=${id}`} className="text-brand-700 no-underline hover:text-brand-800 hover:underline">
              {existing.data?.name ?? <Skeleton className="inline-block h-3.5 w-24 align-middle" />}
            </Link>
            <span aria-hidden="true">/</span>
            <span aria-current="page">Edit</span>
          </>
        ) : (
          <span aria-current="page">New department</span>
        )}
      </nav>

      <div className="flex flex-col gap-1">
        <h1 className="m-0 text-[28px] font-bold tracking-[-0.02em]">{editing ? "Edit department" : "Create department"}</h1>
        <p className="m-0 text-sm text-gray-600">
          Fields marked * are required. You can assign more people after the department is created.
        </p>
      </div>

      {banner && (
        <p role="alert" className="m-0 rounded-[10px] border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {banner}
        </p>
      )}

      {editing && existing.isError && (
        <p role="alert" className="m-0 text-sm text-red-700">
          {existing.error instanceof ApiError && existing.error.status === 404 ? "This department no longer exists." : errorMessage(existing.error)}
        </p>
      )}

      {!form ? (
        !existing.isError && (
          <Loading label="Loading the department…">
            <section className="flex flex-col gap-5 rounded-2xl border border-gray-200 bg-white p-6">
              <Skeleton className="h-4 w-40" />
              <div className="grid grid-cols-[repeat(auto-fit,minmax(240px,1fr))] gap-x-5 gap-y-4">
                {[0, 1, 2].map((i) => (
                  <span key={i} className="flex flex-col gap-2">
                    <Skeleton className="h-3.5 w-24" />
                    <Skeleton className="h-11 w-full rounded-[10px]" />
                  </span>
                ))}
              </div>
            </section>
          </Loading>
        )
      ) : (
      <>
      <Section title="Department details">
        <Field label="Department name" required name="name" errors={errors}>
          <input {...inputProps("name", form, errors, set)} placeholder="e.g. Data & Analytics" />
        </Field>
        <Field
          label="Department code"
          required
          name="code"
          errors={errors}
          hint="A short code used in reports and payroll summaries, e.g. DATA."
        >
          <input {...inputProps("code", form, errors, set)} placeholder="DATA" maxLength={10} autoComplete="off" />
        </Field>
        <Field label="Location" name="location" errors={errors}>
          <input {...inputProps("location", form, errors, set)} placeholder="e.g. Leeds office" />
        </Field>
        <Field label="Description" name="description" errors={errors} wide>
          <textarea
            {...inputProps("description", form, errors, set)}
            rows={3}
            placeholder="What does this team do?"
            className={`${control(!!errors.description)} py-2.5`}
          />
        </Field>
      </Section>

      <AssignPeople selected={selected} setSelected={setSelected} excludeDepartmentId={id} />

      <div className="flex flex-wrap justify-end gap-3 pb-2">
        <Link
          to={editing ? `/departments?d=${id}` : "/departments"}
          className="inline-flex min-h-11 items-center rounded-[10px] border border-gray-300 bg-white px-4.5 text-sm font-medium text-ink no-underline hover:bg-gray-50"
        >
          Cancel
        </Link>
        <button
          type="submit"
          disabled={saving}
          className="inline-flex min-h-11 cursor-pointer items-center rounded-[10px] border-0 bg-brand-600 px-4.5 text-sm font-semibold text-white hover:bg-brand-800 disabled:cursor-default disabled:opacity-60"
        >
          {saving ? "Saving…" : editing ? "Save changes" : "Create department"}
        </button>
      </div>
      </>
      )}
    </form>
  );
}

/** Move people into a department one by one; returns the names of anyone who couldn't be moved. */
export async function assignPeople(departmentId: number, people: Iterable<Employee>): Promise<string[]> {
  const failed: string[] = [];
  for (const person of people) {
    try {
      await api(`/departments/${departmentId}/employees/${person.id}`, { method: "PUT" });
    } catch {
      failed.push(person.full_name);
    }
  }
  return failed;
}

/** Search current staff and tick the people to move into the department. Its own members are left out. */
export function AssignPeople({
  selected,
  setSelected,
  excludeDepartmentId = null,
  bare = false,
}: {
  selected: Map<number, Employee>;
  setSelected: (next: Map<number, Employee>) => void;
  excludeDepartmentId?: number | null;
  /** Without the card and heading, for use inside a dialog. */
  bare?: boolean;
}) {
  const [search, setSearch] = useState("");
  const query = new URLSearchParams({ limit: "50" });
  if (search.trim()) query.set("search", search.trim());

  const people = useQuery({
    queryKey: ["employees", "assign", search.trim()],
    queryFn: () => api<Page<Employee>>(`/employees?${query}`),
    placeholderData: keepPreviousData,
    // Leavers can't be moved, so leave them out.
    select: (page) => ({
      ...page,
      items: page.items.filter((p) => p.status !== "terminated" && p.department_id !== excludeDepartmentId),
    }),
  });

  function toggle(person: Employee) {
    const next = new Map(selected);
    if (next.has(person.id)) next.delete(person.id);
    else next.set(person.id, person);
    setSelected(next);
  }

  const movingFromElsewhere = [...selected.values()].some((p) => p.department);

  const Wrapper = bare ? "div" : "section";
  return (
    <Wrapper
      aria-labelledby={bare ? undefined : "assign-title"}
      className={`flex flex-col gap-4 ${bare ? "" : "rounded-2xl border border-gray-200 bg-white p-6"}`}
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        {!bare && (
          <div className="flex flex-col gap-1">
            <h2 id="assign-title" className="m-0 text-base font-bold">
              Assign people <span className="font-normal text-gray-600">(optional)</span>
            </h2>
            <p className="m-0 text-[13px] text-gray-600">Anyone you tick moves into this department when you save.</p>
          </div>
        )}
        <label className={bare ? "flex-1" : "flex-[0_1_260px]"}>
          <span className="sr-only">Search people</span>
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search people"
            maxLength={100}
            className={control(false)}
          />
        </label>
      </div>

      <div className="max-h-[364px] overflow-y-auto rounded-[10px] border border-gray-200">
        {people.isPending ? (
          <Loading label="Loading people…">
            {Array.from({ length: 5 }, (_, i) => (
              <div key={i} className="flex min-h-13 items-center gap-3 border-b border-gray-200 px-3.5 last:border-b-0">
                <Skeleton className="size-[18px] rounded" />
                <Skeleton className={`h-3.5 ${i % 2 ? "w-40" : "w-56"}`} />
                <Skeleton className="ml-auto h-3 w-20" />
              </div>
            ))}
          </Loading>
        ) : people.isError ? (
          <p role="alert" className="m-0 px-3.5 py-4 text-sm text-red-700">
            {errorMessage(people.error)}
          </p>
        ) : people.data.items.length === 0 ? (
          <p className="m-0 px-3.5 py-4 text-sm text-gray-600">{search ? "No one matches that search." : "No people yet."}</p>
        ) : (
          people.data.items.map((person) => (
            <label
              key={person.id}
              className="flex min-h-13 cursor-pointer items-center gap-3 border-b border-gray-200 px-3.5 text-sm last:border-b-0 hover:bg-[#fafbfc]"
            >
              <input
                type="checkbox"
                checked={selected.has(person.id)}
                onChange={() => toggle(person)}
                className="size-[18px] accent-brand-600"
              />
              <span className="min-w-0 flex-1">
                <strong className="font-semibold">{person.full_name}</strong> · {person.job_title}
              </span>
              <span className="text-[13px] whitespace-nowrap text-gray-600">{person.department?.name ?? "Unassigned"}</span>
            </label>
          ))
        )}
      </div>

      <p aria-live="polite" className="m-0 text-sm text-gray-600">
        {selected.size === 0
          ? people.data && people.data.total > people.data.items.length
            ? "Showing the first 50 people. Search to find others."
            : "No one selected."
          : `${selected.size} selected` + (movingFromElsewhere ? " · people in other departments will be moved out of them." : ".")}
      </p>
    </Wrapper>
  );
}

const control = (invalid: boolean) =>
  `box-border min-h-11 w-full rounded-[10px] border bg-white px-3 text-sm font-normal text-ink outline-none focus:outline-2 focus:-outline-offset-1 focus:outline-brand-600 ${
    invalid ? "border-red-700" : "border-gray-300"
  }`;

function inputProps(name: keyof Form, form: Form, errors: FieldErrors, set: (key: keyof Form, value: string) => void) {
  const invalid = !!errors[name];
  return {
    id: `field-${name}`,
    name,
    value: form[name],
    onChange: (e: { target: { value: string } }) => set(name, e.target.value),
    "aria-invalid": invalid || undefined,
    "aria-describedby": invalid ? `field-${name}-error` : `field-${name}-hint`,
    className: control(invalid),
  };
}

function focusField(name: string) {
  requestAnimationFrame(() => document.getElementById(`field-${name}`)?.focus());
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-labelledby="details-title" className="flex flex-col gap-5 rounded-2xl border border-gray-200 bg-white p-6">
      <h2 id="details-title" className="m-0 text-base font-bold">
        {title}
      </h2>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(240px,1fr))] gap-x-5 gap-y-4">{children}</div>
    </section>
  );
}

function Field({
  label,
  name,
  errors,
  required,
  hint,
  wide,
  children,
}: {
  label: string;
  name: keyof Form;
  errors: FieldErrors;
  required?: boolean;
  hint?: string;
  wide?: boolean;
  children: ReactNode;
}) {
  const error = errors[name];
  return (
    <div className={`flex flex-col gap-1.5 text-sm font-medium text-ink ${wide ? "col-span-full" : ""}`}>
      <label htmlFor={`field-${name}`}>
        {label}
        {required && <span aria-hidden="true"> *</span>}
      </label>
      {children}
      {error ? (
        <span id={`field-${name}-error`} className="text-[13px] font-normal text-red-700">
          {error}
        </span>
      ) : (
        hint && (
          <span id={`field-${name}-hint`} className="text-[13px] font-normal text-gray-600">
            {hint}
          </span>
        )
      )}
    </div>
  );
}

/** The edit route: a fresh form per department. */
export function EditDepartmentPage() {
  const { id } = useParams();
  return <DepartmentFormPage key={id} />;
}
