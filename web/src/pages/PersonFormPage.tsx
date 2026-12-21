import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { ApiError, api, errorMessage, fieldErrors, type FieldErrors, type Page } from "../api/client";
import type { Department, EmployeeRecord, EmployeeStatus, PayrollDetail } from "../api/types";
import { Loading, Skeleton } from "../components/Skeleton";
import { STATUSES } from "../people";
import { useTitle } from "../title";

const EMPLOYMENT_TYPES = [
  ["full_time", "Full-time"],
  ["part_time", "Part-time"],
  ["contract", "Contract"],
  ["temporary", "Temporary"],
  ["intern", "Intern"],
] as const;

interface Form {
  first_name: string;
  last_name: string;
  date_of_birth: string;
  phone: string;
  email: string;
  national_insurance_number: string;
  address: string;
  job_title: string;
  department_id: string;
  employment_type: string;
  hire_date: string;
  status: EmployeeStatus;
  annual_salary: string;
  tax_code: string;
  pension_rate: string;
  bank_account_name: string;
  bank_sort_code: string;
  bank_account_number: string;
}

const PAYROLL_FIELDS = [
  "annual_salary",
  "tax_code",
  "pension_rate",
  "bank_account_name",
  "bank_sort_code",
  "bank_account_number",
] as const;

const today = () => new Date().toISOString().slice(0, 10);

const EMPTY: Form = {
  first_name: "",
  last_name: "",
  date_of_birth: "",
  phone: "",
  email: "",
  national_insurance_number: "",
  address: "",
  job_title: "",
  department_id: "",
  employment_type: "full_time",
  hire_date: today(),
  status: "active",
  annual_salary: "",
  tax_code: "1257L",
  pension_rate: "5",
  bank_account_name: "",
  bank_sort_code: "",
  bank_account_number: "",
};

function fromRecord(r: EmployeeRecord, payroll: PayrollDetail | null): Form {
  return {
    first_name: r.first_name,
    last_name: r.last_name,
    date_of_birth: r.date_of_birth,
    phone: r.phone ?? "",
    email: r.email,
    national_insurance_number: r.national_insurance_number ?? "",
    address: r.address ?? "",
    job_title: r.job_title,
    department_id: r.department_id ? String(r.department_id) : "",
    employment_type: r.employment_type,
    hire_date: r.hire_date,
    status: r.status,
    annual_salary: payroll ? String(Number(payroll.annual_salary)) : "",
    tax_code: payroll?.tax_code ?? "1257L",
    pension_rate: payroll ? String(Number(payroll.pension_rate)) : "5",
    bank_account_name: payroll?.bank_account_name ?? "",
    bank_sort_code: payroll?.bank_sort_code ?? "",
    // The API never sends the full account number back, so it has to be typed again to change payroll.
    bank_account_number: "",
  };
}

/** The same checks the API makes, so most mistakes show up before saving. */
function validate(f: Form, payrollChanged: boolean): FieldErrors {
  const e: FieldErrors = {};
  if (!f.first_name.trim()) e.first_name = "Enter a first name";
  if (!f.last_name.trim()) e.last_name = "Enter a last name";
  if (!f.email.trim()) e.email = "Enter a work email";
  else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(f.email.trim())) e.email = "Enter a full email address, e.g. name@company.co.uk";
  if (!f.date_of_birth) e.date_of_birth = "Enter a date of birth";
  else {
    const age = ageOn(f.date_of_birth);
    if (age < 16 || age > 100) e.date_of_birth = "They must be between 16 and 100 years old";
  }
  if (f.phone.trim() && !/^\+?[0-9 ()-]{7,30}$/.test(f.phone.trim())) e.phone = "Enter a phone number, e.g. +44 7700 900000";
  if (f.national_insurance_number.trim() && !/^[A-CEGHJ-PR-TW-Z]{2}\d{6}[A-D]$/.test(normaliseNi(f.national_insurance_number)))
    e.national_insurance_number = "Enter a valid National Insurance number, e.g. AB 12 34 56 C (ends in A, B, C or D)";
  if (f.job_title.trim().length < 2) e.job_title = "Enter a job title";
  if (!f.hire_date) e.hire_date = "Enter a start date";

  if (payrollChanged) {
    const salary = Number(f.annual_salary.replace(/[£,\s]/g, ""));
    if (!f.annual_salary.trim() || !(salary > 0) || salary > 10_000_000) e.annual_salary = "Enter an annual salary";
    if (!/^(\d{1,4}[LMNT]|BR|0T)$/.test(f.tax_code.trim().toUpperCase())) e.tax_code = "Enter a tax code, e.g. 1257L, BR or 0T";
    const pension = Number(f.pension_rate);
    if (f.pension_rate.trim() === "" || !(pension >= 0 && pension <= 100)) e.pension_rate = "Enter a percentage from 0 to 100";
    if (f.bank_account_name.trim().length < 2) e.bank_account_name = "Enter the name on the account";
    if (!/^\d{6}$/.test(f.bank_sort_code.replace(/[-\s]/g, ""))) e.bank_sort_code = "Enter a 6-digit sort code";
    if (!/^\d{8}$/.test(f.bank_account_number.replace(/\s/g, ""))) e.bank_account_number = "Enter the 8-digit account number";
  }
  return e;
}

function ageOn(dob: string): number {
  const birth = new Date(`${dob}T00:00:00Z`);
  const now = new Date();
  let age = now.getUTCFullYear() - birth.getUTCFullYear();
  if (now.getUTCMonth() < birth.getUTCMonth() || (now.getUTCMonth() === birth.getUTCMonth() && now.getUTCDate() < birth.getUTCDate())) age--;
  return age;
}

const normaliseNi = (v: string) => v.replace(/\s/g, "").toUpperCase();
const blankToNull = (v: string) => (v.trim() ? v.trim() : null);

/** Add a person (`/people/new`) or edit one (`/people/:id/edit`). Admins only. */
export function PersonFormPage() {
  const params = useParams();
  const id = params.id ? Number(params.id) : null;
  const editing = id !== null;
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();

  const record = useQuery({
    queryKey: ["employees", "record", id],
    queryFn: () => api<EmployeeRecord>(`/employees/${id}`),
    enabled: editing,
  });
  useTitle(editing ? (record.data ? `Edit ${record.data.full_name}` : "Edit person") : "Add person", "People");
  const payroll = useQuery({
    queryKey: ["payroll", "details", id],
    queryFn: () =>
      api<PayrollDetail>(`/payroll/employees/${id}/details`).catch((err) => {
        if (err instanceof ApiError && err.status === 404) return null;
        throw err;
      }),
    enabled: editing,
  });
  const departments = useQuery({
    queryKey: ["departments", "options"],
    queryFn: () => api<Page<Department>>("/departments?limit=100"),
    staleTime: 5 * 60_000,
  });

  const [form, setForm] = useState<Form | null>(editing ? null : EMPTY);
  const [original, setOriginal] = useState<Form>(EMPTY);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [banner, setBanner] = useState<string | null>((location.state as { notice?: string } | null)?.notice ?? null);
  const [saving, setSaving] = useState(false);

  // Fill the form once the record (and payroll, which may not exist) have loaded.
  useEffect(() => {
    if (editing && !form && record.data && payroll.isSuccess) {
      const filled = fromRecord(record.data, payroll.data);
      setForm(filled);
      setOriginal(filled);
    }
  }, [editing, form, record.data, payroll.isSuccess, payroll.data]);

  if (editing && record.error instanceof ApiError && record.error.status === 404) {
    return (
      <div className="flex flex-col items-start gap-3">
        <h1 className="m-0 text-[28px] font-bold tracking-[-0.02em]">Person not found</h1>
        <Link to="/people" className="text-sm font-semibold text-brand-700 no-underline hover:underline">
          Back to People
        </Link>
      </div>
    );
  }

  const hasPayroll = editing && !!payroll.data;
  const payrollTouched = !!form && PAYROLL_FIELDS.some((k) => form[k] !== original[k]);
  // Payroll is optional. New people get it only if something was entered; existing payroll is saved only when changed.
  const payrollChanged =
    !!form && (editing ? payrollTouched : PAYROLL_FIELDS.some((k) => k !== "tax_code" && k !== "pension_rate" && form[k].trim() !== ""));
  const terminated = editing && original.status === "terminated";

  function set<K extends keyof Form>(key: K, value: Form[K]) {
    setForm((f) => (f ? { ...f, [key]: value } : f));
    setErrors((e) => {
      if (!e[key]) return e;
      const { [key]: _, ...rest } = e;
      return rest;
    });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!form || saving) return;
    const problems = validate(form, payrollChanged && !terminated);
    setErrors(problems);
    if (Object.keys(problems).length) {
      setBanner("Some details need fixing.");
      focusFirstError(problems);
      return;
    }

    setSaving(true);
    setBanner(null);
    const person = {
      first_name: form.first_name.trim(),
      last_name: form.last_name.trim(),
      email: form.email.trim(),
      date_of_birth: form.date_of_birth,
      phone: blankToNull(form.phone),
      national_insurance_number: form.national_insurance_number.trim() ? normaliseNi(form.national_insurance_number) : null,
      address: blankToNull(form.address),
      job_title: form.job_title.trim(),
      department_id: form.department_id ? Number(form.department_id) : null,
      employment_type: form.employment_type,
      hire_date: form.hire_date,
      status: form.status,
    };

    let savedId = id;
    try {
      const saved = await api<EmployeeRecord>(editing ? `/employees/${id}` : "/employees", {
        method: editing ? "PATCH" : "POST",
        body: JSON.stringify(person),
      });
      savedId = saved.id;
    } catch (err) {
      fail(err);
      return;
    }

    if (payrollChanged && !terminated) {
      try {
        await api<PayrollDetail>(`/payroll/employees/${savedId}/details`, {
          method: "PUT",
          body: JSON.stringify({
            annual_salary: form.annual_salary.replace(/[£,\s]/g, ""),
            tax_code: form.tax_code.trim().toUpperCase(),
            pension_rate: form.pension_rate.trim(),
            bank_account_name: form.bank_account_name.trim(),
            bank_sort_code: form.bank_sort_code.trim(),
            bank_account_number: form.bank_account_number.replace(/\s/g, ""),
          }),
        });
      } catch (err) {
        await refresh(savedId);
        if (!editing) {
          // The person exists now; carry on on their edit page so the payroll fix doesn't create them twice.
          navigate(`/people/${savedId}/edit`, {
            replace: true,
            state: { notice: `${person.first_name} was added, but their payroll details weren’t saved: ${errorMessage(err)}` },
          });
          return;
        }
        fail(err, "Their details were saved, but payroll wasn’t: ");
        return;
      }
    }

    await refresh(savedId);
    navigate(`/people/${savedId}`, { replace: editing });
  }

  async function refresh(personId: number | null) {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["employees"] }),
      queryClient.invalidateQueries({ queryKey: ["payroll", "details", personId] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ]);
  }

  function fail(err: unknown, prefix = "") {
    setSaving(false);
    const fields = fieldErrors(err);
    const conflict = err instanceof ApiError && err.status === 409 ? conflictField(err) : null;
    if (conflict) fields[conflict] = err instanceof ApiError ? err.message : "";
    setErrors(fields);
    setBanner(prefix + errorMessage(err));
    if (Object.keys(fields).length) focusFirstError(fields);
    else window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const title = editing ? "Edit details" : "Add person";
  const name = record.data?.full_name;

  return (
    <form noValidate onSubmit={submit} className="flex max-w-[920px] flex-col gap-6">
      <nav aria-label="Breadcrumb" className="flex flex-wrap gap-2 text-sm text-gray-600">
        <Link to="/people" className="text-brand-700 no-underline hover:text-brand-800 hover:underline">
          People
        </Link>
        <span aria-hidden="true">/</span>
        {editing ? (
          <>
            <Link to={`/people/${id}`} className="text-brand-700 no-underline hover:text-brand-800 hover:underline">
              {name ?? <Skeleton className="inline-block h-3.5 w-24 align-middle" />}
            </Link>
            <span aria-hidden="true">/</span>
            <span aria-current="page">Edit</span>
          </>
        ) : (
          <span aria-current="page">New person</span>
        )}
      </nav>

      <div className="flex flex-col gap-1">
        <h1 className="m-0 text-[28px] font-bold tracking-[-0.02em]">{title}</h1>
        <p className="m-0 text-sm text-gray-600">Fields marked * are required.</p>
      </div>

      {banner && (
        <p role="alert" className="m-0 rounded-[10px] border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {banner}
        </p>
      )}
      {(record.isError || payroll.isError) && !(record.error instanceof ApiError && record.error.status === 404) && (
        <p role="alert" className="m-0 text-sm text-red-700">
          {errorMessage(record.error ?? payroll.error)}
        </p>
      )}

      {!form ? (
        <Loading label="Loading their details…">
          {[6, 6, 6].map((n, i) => (
            <section key={i} className="mb-6 flex flex-col gap-5 rounded-2xl border border-gray-200 bg-white p-6">
              <Skeleton className="h-4 w-40" />
              <div className="grid grid-cols-[repeat(auto-fit,minmax(240px,1fr))] gap-x-5 gap-y-4">
                {Array.from({ length: n }, (_, j) => (
                  <span key={j} className="flex flex-col gap-2">
                    <Skeleton className="h-3.5 w-24" />
                    <Skeleton className="h-11 w-full rounded-[10px]" />
                  </span>
                ))}
              </div>
            </section>
          ))}
        </Loading>
      ) : (
        <>
          <Section title="Personal information">
            <Text label="First name" required name="first_name" form={form} errors={errors} set={set} autoComplete="off" />
            <Text label="Last name" required name="last_name" form={form} errors={errors} set={set} autoComplete="off" />
            <Text label="Date of birth" required name="date_of_birth" type="date" form={form} errors={errors} set={set} max={today()} />
            <Text label="Phone" name="phone" type="tel" placeholder="+44 7700 900000" form={form} errors={errors} set={set} />
            <Text label="Work email" required name="email" type="email" form={form} errors={errors} set={set} autoComplete="off" />
            <Text
              label="National Insurance number"
              name="national_insurance_number"
              placeholder="AB 12 34 56 C"
              form={form}
              errors={errors}
              set={set}
            />
            <Text label="Home address" name="address" placeholder="Street, town, postcode" wide form={form} errors={errors} set={set} />
          </Section>

          <Section title="Job details">
            <Text label="Job title" required name="job_title" form={form} errors={errors} set={set} />
            <Choice
              label="Department"
              name="department_id"
              form={form}
              errors={errors}
              set={set}
              options={[["", "No department"], ...(departments.data?.items.map((d) => [String(d.id), d.name] as const) ?? [])]}
            />
            <Choice label="Employment type" required name="employment_type" form={form} errors={errors} set={set} options={EMPLOYMENT_TYPES} />
            <Text label="Start date" required name="hire_date" type="date" form={form} errors={errors} set={set} />
            <Choice
              label="Status"
              name="status"
              form={form}
              errors={errors}
              set={set}
              options={Object.entries(STATUSES).map(([value, { label }]) => [value, label] as const)}
              hint={form.status === "terminated" && original.status !== "terminated" ? "Their leaving date will be set to today." : undefined}
            />
          </Section>

          <Section
            title="Payroll details"
            description={
              terminated
                ? "Payroll can’t be changed for someone who has left."
                : hasPayroll
                  ? "Only saved if you change something here. To change payroll, enter the full account number again."
                  : "Optional. Fill in to set up their pay now, or add it later."
            }
          >
            <Text label="Annual salary (£)" required={payrollChanged} name="annual_salary" inputMode="decimal" placeholder="48000" form={form} errors={errors} set={set} disabled={terminated} />
            <Text label="Tax code" required={payrollChanged} name="tax_code" form={form} errors={errors} set={set} disabled={terminated} />
            <Text label="Pension contribution (%)" required={payrollChanged} name="pension_rate" inputMode="decimal" form={form} errors={errors} set={set} disabled={terminated} />
            <Text label="Name on account" required={payrollChanged} name="bank_account_name" form={form} errors={errors} set={set} autoComplete="off" disabled={terminated} />
            <Text label="Sort code" required={payrollChanged} name="bank_sort_code" inputMode="numeric" placeholder="00-00-00" form={form} errors={errors} set={set} autoComplete="off" disabled={terminated} />
            <Text
              label="Account number"
              required={payrollChanged}
              name="bank_account_number"
              inputMode="numeric"
              placeholder={hasPayroll ? `Ends ${payroll.data!.bank_account_number_masked.slice(-4)}` : "8 digits"}
              form={form}
              errors={errors}
              set={set}
              autoComplete="off"
              disabled={terminated}
            />
          </Section>

          <div className="flex flex-wrap justify-end gap-3 pb-2">
            <Link
              to={editing ? `/people/${id}` : "/people"}
              className="inline-flex min-h-11 items-center rounded-[10px] border border-gray-300 bg-white px-4.5 text-sm font-medium text-ink no-underline hover:bg-gray-50"
            >
              Cancel
            </Link>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex min-h-11 cursor-pointer items-center rounded-[10px] border-0 bg-brand-600 px-4.5 text-sm font-semibold text-white hover:bg-brand-800 disabled:cursor-default disabled:opacity-60"
            >
              {saving ? "Saving…" : editing ? "Save changes" : "Add person"}
            </button>
          </div>
        </>
      )}
    </form>
  );
}

function conflictField(err: ApiError): string | null {
  const details = err.details as Record<string, unknown> | undefined;
  if (details && "email" in details) return "email";
  if (details && "national_insurance_number" in details) return "national_insurance_number";
  return null;
}

function focusFirstError(errors: FieldErrors) {
  const first = Object.keys(errors)[0];
  requestAnimationFrame(() => document.getElementById(`field-${first}`)?.focus());
}

function Section({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  const id = `section-${title.toLowerCase().replace(/\W+/g, "-")}`;
  return (
    <section aria-labelledby={id} className="flex flex-col gap-5 rounded-2xl border border-gray-200 bg-white p-6">
      <div className="flex flex-col gap-1">
        <h2 id={id} className="m-0 text-base font-bold">
          {title}
        </h2>
        {description && <p className="m-0 text-[13px] text-gray-600">{description}</p>}
      </div>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(240px,1fr))] gap-x-5 gap-y-4">{children}</div>
    </section>
  );
}

interface FieldProps<K extends keyof Form> {
  label: string;
  name: K;
  form: Form;
  errors: FieldErrors;
  set: (key: K, value: Form[K]) => void;
  required?: boolean;
  wide?: boolean;
  disabled?: boolean;
  hint?: string;
}

const control = (invalid: boolean) =>
  `box-border min-h-11 w-full rounded-[10px] border bg-white px-3 text-sm font-normal text-ink outline-none focus:outline-2 focus:-outline-offset-1 focus:outline-brand-600 disabled:bg-gray-50 disabled:text-gray-500 ${
    invalid ? "border-red-700" : "border-gray-300"
  }`;

function Wrapper({ label, name, errors, required, wide, hint, children }: Omit<FieldProps<keyof Form>, "form" | "set"> & { children: ReactNode }) {
  const error = errors[name];
  return (
    <div className={`flex flex-col gap-1.5 text-sm font-medium text-ink ${wide ? "col-span-full" : ""}`}>
      <label htmlFor={`field-${name}`}>
        {label}
        {required && <span aria-hidden="true"> *</span>}
      </label>
      {children}
      {error && (
        <span id={`field-${name}-error`} className="text-[13px] font-normal text-red-700">
          {error}
        </span>
      )}
      {!error && hint && <span className="text-[13px] font-normal text-gray-600">{hint}</span>}
    </div>
  );
}

function Text<K extends keyof Form>(
  props: FieldProps<K> & {
    type?: string;
    placeholder?: string;
    inputMode?: "decimal" | "numeric";
    autoComplete?: string;
    max?: string;
  },
) {
  const { name, form, errors, set, required, disabled, type = "text", placeholder, inputMode, autoComplete, max } = props;
  const invalid = !!errors[name];
  return (
    <Wrapper {...props}>
      <input
        id={`field-${name}`}
        name={name}
        type={type}
        value={form[name] as string}
        onChange={(e) => set(name, e.target.value as Form[K])}
        required={required}
        disabled={disabled}
        placeholder={placeholder}
        inputMode={inputMode}
        autoComplete={autoComplete}
        max={max}
        aria-invalid={invalid || undefined}
        aria-describedby={invalid ? `field-${name}-error` : undefined}
        className={control(invalid)}
      />
    </Wrapper>
  );
}

function Choice<K extends keyof Form>(props: FieldProps<K> & { options: readonly (readonly [string, string])[] }) {
  const { name, form, errors, set, required, disabled, options } = props;
  const invalid = !!errors[name];
  return (
    <Wrapper {...props}>
      <select
        id={`field-${name}`}
        name={name}
        value={form[name] as string}
        onChange={(e) => set(name, e.target.value as Form[K])}
        required={required}
        disabled={disabled}
        aria-invalid={invalid || undefined}
        aria-describedby={invalid ? `field-${name}-error` : undefined}
        className={control(invalid)}
      >
        {options.map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
    </Wrapper>
  );
}

/** The edit route: a fresh form per person, so moving between people never keeps the last one's entries. */
export function EditPersonPage() {
  const { id } = useParams();
  return <PersonFormPage key={id} />;
}
