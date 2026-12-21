import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { api, errorMessage, fieldErrors, type FieldErrors, type Page } from "../api/client";
import type { Application, ApplicationStatus, EmployeeRecord, Interview, InterviewType, JobPosting } from "../api/types";
import { useRole } from "../auth";
import { Modal, dangerButton, primaryButton, secondaryButton } from "../components/Modal";
import { Loading, Skeleton } from "../components/Skeleton";
import { canAccess } from "../roles";
import { useTitle } from "../title";

const icon = "size-[18px] flex-none fill-none stroke-current stroke-2 [stroke-linecap:round] [stroke-linejoin:round]";
const input =
  "box-border min-h-11 w-full rounded-[10px] border border-gray-300 bg-white px-3 text-sm font-normal outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20 aria-invalid:border-red-600";

/** The board's columns, in hiring order. */
const STAGES: { status: ApplicationStatus; label: string }[] = [
  { status: "applied", label: "Applied" },
  { status: "screening", label: "Screening" },
  { status: "interview", label: "Interview" },
  { status: "offered", label: "Offer" },
  { status: "hired", label: "Hired" },
];

/** Where an application can go next (mirrors the API's rules). */
const NEXT: Partial<Record<ApplicationStatus, ApplicationStatus>> = {
  applied: "screening",
  screening: "interview",
  interview: "offered",
};
const OPEN_STATUSES: ApplicationStatus[] = ["applied", "screening", "interview", "offered"];
const INTERVIEWABLE: ApplicationStatus[] = ["screening", "interview"];

const TYPES: Record<InterviewType, { label: string; badge: string }> = {
  video: { label: "Video", badge: "bg-brand-100 text-brand-700" },
  phone: { label: "Phone", badge: "bg-gray-100 text-gray-700" },
  in_person: { label: "On-site", badge: "bg-[#e0f2f1] text-[#115e59]" },
  technical: { label: "Technical", badge: "bg-[#e0f2fe] text-[#075985]" },
  panel: { label: "Panel", badge: "bg-[#fef3c7] text-[#92400e]" },
};

const SOURCES = ["Careers page", "LinkedIn", "Referral", "Agency"];

const dayMonth = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });
const weekday = new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short" });
const clock = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" });
const when = (iso: string) => `${dayMonth.format(new Date(iso))}, ${clock.format(new Date(iso))}`;

/** Monday 00:00 of this week, and the Monday after, in the viewer's time zone. */
function thisWeek(): [Date, Date] {
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  start.setDate(start.getDate() - ((start.getDay() + 6) % 7));
  const end = new Date(start);
  end.setDate(end.getDate() + 7);
  return [start, end];
}

function useInvalidate() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["recruitment"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ]);
}

type Dialog =
  | { kind: "record" }
  | { kind: "schedule"; application?: Application; interview?: Interview }
  | { kind: "application"; application: Application };

/**
 * The hiring pipeline: candidates by stage, this week's interviews, and forms to record applications
 * and book interviews. Recruiters, HR managers and admins only; hiring itself is for HR managers and admins.
 */
export function RecruitmentPage() {
  const role = useRole();
  const canHire = !!role && canAccess(role, "hireCandidates");
  const [params, setParams] = useSearchParams();
  const jobId = params.get("job") ?? "";
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [week] = useState(thisWeek);
  const [now] = useState(() => new Date().toISOString());

  const jobs = useQuery({
    queryKey: ["recruitment", "jobs", "open"],
    queryFn: () => api<Page<JobPosting>>("/recruitment/jobs?status=open&limit=100"),
  });
  const jobFilter = jobId ? `&job_id=${jobId}` : "";
  useTitle(jobs.data?.items.find((j) => String(j.id) === jobId)?.title, "Recruitment");
  const stages = useQueries({
    queries: [...STAGES.map((s) => s.status), "rejected" as const].map((status) => ({
      queryKey: ["recruitment", "applications", status, jobId],
      queryFn: () => api<Page<Application>>(`/recruitment/applications?status=${status}&limit=100${jobFilter}`),
    })),
  });
  const upcoming = useQuery({
    queryKey: ["recruitment", "interviews", "upcoming"],
    queryFn: () =>
      api<Page<Interview>>(`/recruitment/interviews?status=scheduled&limit=100&date_from=${encodeURIComponent(now)}`),
  });
  const weekly = useQuery({
    queryKey: ["recruitment", "interviews", "week", week[0].toISOString()],
    queryFn: () =>
      api<Page<Interview>>(
        `/recruitment/interviews?limit=100&date_from=${encodeURIComponent(week[0].toISOString())}&date_to=${encodeURIComponent(week[1].toISOString())}`,
      ),
  });

  // Each candidate's next booked interview, for their card.
  const nextInterview = new Map<number, Interview>();
  for (const i of upcoming.data?.items ?? []) if (!nextInterview.has(i.application_id)) nextInterview.set(i.application_id, i);

  const loaded = stages.every((q) => q.data);
  const active = loaded ? stages.slice(0, 4).reduce((n, q) => n + (q.data?.total ?? 0), 0) : null;
  const monthStart = new Date();
  monthStart.setDate(1);
  monthStart.setHours(0, 0, 0, 0);
  const rejectedThisMonth = stages[5].data?.items.filter((a) => new Date(a.updated_at) >= monthStart).length ?? 0;
  const interviewable = stages.slice(1, 3).flatMap((q) => q.data?.items ?? []);
  const stageError = stages.find((q) => q.isError)?.error;
  const weekRows = (weekly.data?.items ?? []).filter((i) => i.status !== "cancelled");

  function setJob(value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set("job", value);
    else next.delete("job");
    setParams(next, { replace: true });
  }

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="m-0 text-[28px] font-bold tracking-[-0.02em]">Recruitment</h1>
          <p className="m-0 text-sm text-gray-600">Record applications, track each candidate’s status and manage interviews.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => setDialog({ kind: "schedule" })} className={`${secondaryButton} font-semibold`}>
            <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
              <rect x="3" y="4" width="18" height="18" rx="2" />
              <path d="M16 2v4M8 2v4M3 10h18" />
            </svg>
            Schedule interview
          </button>
          <button type="button" onClick={() => setDialog({ kind: "record" })} className={`${primaryButton} px-4.5`}>
            <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
              <path d="M12 5v14M5 12h14" />
            </svg>
            Record application
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-sm text-gray-700">
          Job opening
          <select
            value={jobId}
            onChange={(e) => setJob(e.target.value)}
            className="min-h-11 rounded-[10px] border border-gray-300 bg-white px-3 text-sm outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20"
          >
            <option value="">All openings{jobs.data ? ` (${jobs.data.total})` : ""}</option>
            {jobs.data?.items.map((j) => (
              <option key={j.id} value={j.id}>
                {j.title}
                {j.department ? ` · ${j.department.name}` : ""}
              </option>
            ))}
          </select>
        </label>
        <span className="text-sm text-gray-600">
          {active === null ? (
            <Skeleton className="inline-block h-3.5 w-56 align-middle" />
          ) : (
            `${active} active ${active === 1 ? "candidate" : "candidates"} · ${rejectedThisMonth} rejected this month`
          )}
        </span>
      </div>

      {stageError && (
        <p role="alert" className="m-0 text-red-700">
          {errorMessage(stageError)}
        </p>
      )}

      <section aria-label="Recruitment pipeline" className="flex gap-3 overflow-x-auto pb-1">
        {STAGES.map((stage, index) => {
          const q = stages[index];
          return (
            <div key={stage.status} className="flex min-w-[210px] flex-[1_0_210px] flex-col gap-2.5 rounded-2xl bg-[#efedf6] p-3">
              <h2 className="m-0 flex justify-between text-[13px] font-bold">
                {stage.label} <span className="text-gray-600">{q.data?.total ?? ""}</span>
              </h2>
              <ul className="m-0 flex max-h-[440px] list-none flex-col gap-2.5 overflow-y-auto p-0">
                {q.isPending &&
                  [0, 1].map((i) => (
                    <li key={i} className="flex flex-col gap-2 rounded-[14px] border border-gray-200 bg-white p-3.5">
                      {i === 0 ? (
                        <Loading label={`Loading ${stage.label.toLowerCase()}…`}>
                          <Skeleton className="h-3.5 w-28" />
                        </Loading>
                      ) : (
                        <Skeleton className="h-3.5 w-24" />
                      )}
                      <Skeleton className="h-3 w-32" />
                    </li>
                  ))}
                {q.data?.items.map((a) => (
                  <li key={a.id}>
                    <CandidateCard application={a} interview={nextInterview.get(a.id)} onOpen={() => setDialog({ kind: "application", application: a })} />
                  </li>
                ))}
                {q.data && q.data.items.length === 0 && <li className="px-1 py-2 text-[13px] text-gray-600">No candidates</li>}
                {q.data && q.data.total > q.data.items.length && (
                  <li className="px-1 text-[13px] text-gray-600">+ {q.data.total - q.data.items.length} more</li>
                )}
              </ul>
            </div>
          );
        })}
      </section>

      <section className="flex flex-col rounded-2xl border border-gray-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-gray-200 px-5 py-4.5">
          <h2 className="m-0 text-base font-bold">Interview schedule · this week</h2>
        </div>
        {weekly.isError && (
          <p role="alert" className="m-0 px-5 py-4 text-sm text-red-700">
            {errorMessage(weekly.error)}
          </p>
        )}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] border-separate border-spacing-0 text-left">
            <thead>
              <tr className="[&>th]:border-b [&>th]:border-gray-200 [&>th]:bg-gray-50 [&>th]:px-4 [&>th]:py-3 [&>th]:text-xs [&>th]:font-semibold [&>th]:tracking-[.04em] [&>th]:text-gray-600 [&>th]:uppercase">
                <th scope="col" className="w-[16%]">Date &amp; time</th>
                <th scope="col" className="w-[18%]">Candidate</th>
                <th scope="col" className="w-[18%]">Role</th>
                <th scope="col" className="w-[12%]">Format</th>
                <th scope="col" className="w-[20%]">Interviewer</th>
                <th scope="col" className="w-[16%] text-right">Action</th>
              </tr>
            </thead>
            <tbody className="text-sm [&>tr:last-child>*]:border-b-0 [&>tr>*]:border-b [&>tr>*]:border-gray-200 [&>tr>*]:px-4 [&>tr>*]:py-3">
              {weekly.isPending &&
                [0, 1, 2].map((i) => (
                  <tr key={i} aria-hidden={i > 0 || undefined}>
                    {Array.from({ length: 6 }, (_, c) => (
                      <td key={c}>
                        {i === 0 && c === 0 ? (
                          <Loading label="Loading interviews…">
                            <Skeleton className="h-3.5 w-24" />
                          </Loading>
                        ) : (
                          <Skeleton className={`h-3.5 ${c === 5 ? "ml-auto w-20" : "w-24"}`} />
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              {weekRows.map((i) => (
                <tr key={i.id}>
                  <td>
                    <div className="font-semibold">{weekday.format(new Date(i.scheduled_at))}</div>
                    <div className="text-[13px] text-gray-600">
                      {clock.format(new Date(i.scheduled_at))}–{clock.format(new Date(i.ends_at))}
                      {i.round > 1 ? ` · Round ${i.round}` : ""}
                    </div>
                  </td>
                  <td className="font-semibold">{i.candidate_name}</td>
                  <td>{i.job.title}</td>
                  <td>
                    <span className={`inline-block rounded-full px-2.5 py-[3px] text-xs font-semibold ${TYPES[i.interview_type].badge}`}>
                      {TYPES[i.interview_type].label}
                    </span>
                  </td>
                  <td className="text-gray-600">{i.interviewer_name ?? "Not assigned"}</td>
                  <td className="text-right">
                    {i.status === "scheduled" ? (
                      <button
                        type="button"
                        onClick={() => setDialog({ kind: "schedule", interview: i })}
                        aria-label={`Reschedule ${i.candidate_name}`}
                        className="min-h-9 cursor-pointer rounded-[10px] border border-gray-300 bg-white px-3 text-[13px] hover:bg-gray-50"
                      >
                        Reschedule
                      </button>
                    ) : (
                      <span className="text-[13px] text-gray-600">{i.status === "completed" ? "Completed" : "No-show"}</span>
                    )}
                  </td>
                </tr>
              ))}
              {weekly.data && weekRows.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-gray-600">
                    No interviews this week.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {dialog?.kind === "record" && <RecordDialog jobs={jobs.data?.items ?? []} defaultJob={jobId} onClose={() => setDialog(null)} />}
      {dialog?.kind === "schedule" && (
        <ScheduleDialog
          candidates={interviewable}
          application={dialog.application}
          interview={dialog.interview}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.kind === "application" && (
        <ApplicationDialog
          application={dialog.application}
          interview={nextInterview.get(dialog.application.id)}
          canHire={canHire}
          onSchedule={() => setDialog({ kind: "schedule", application: dialog.application })}
          onClose={() => setDialog(null)}
        />
      )}
    </>
  );
}

function CandidateCard({ application: a, interview, onOpen }: { application: Application; interview?: Interview; onOpen: () => void }) {
  let detail: ReactNode = `Applied ${dayMonth.format(new Date(a.applied_at))}`;
  if (a.status === "screening" && a.source) detail = `Source: ${a.source}`;
  if (a.status === "interview")
    detail = interview ? (
      <span className="font-semibold text-brand-700">
        {TYPES[interview.interview_type].label} · {when(interview.scheduled_at)}
      </span>
    ) : (
      "No interview booked"
    );
  if (a.status === "offered") detail = <span className="font-semibold text-[#92400e]">Offer made · awaiting reply</span>;
  if (a.status === "hired")
    detail = (
      <span className="font-semibold text-[#166534]">
        Hired {dayMonth.format(new Date(a.updated_at))}
        {a.employee_id && (
          <>
            {" · "}
            <Link to={`/people/${a.employee_id}`} className="text-brand-700 hover:text-brand-800">
              View record
            </Link>
          </>
        )}
      </span>
    );

  return (
    <div className={`flex flex-col gap-1 rounded-[14px] border bg-white p-3.5 text-[13px] text-gray-600 ${interview ? "border-brand-200" : "border-gray-200"}`}>
      <button
        type="button"
        onClick={onOpen}
        className="cursor-pointer self-start border-0 bg-transparent p-0 text-left text-sm font-semibold text-ink hover:text-brand-700 hover:underline"
      >
        {a.full_name}
      </button>
      <span>{a.job.title}</span>
      <span>{detail}</span>
    </div>
  );
}

function Field({ label, error, children, className = "" }: { label: string; error?: string; children: ReactNode; className?: string }) {
  return (
    <label className={`flex flex-col gap-1.5 text-sm font-medium ${className}`}>
      {label}
      {children}
      {error && <span className="text-[13px] font-normal text-red-700">{error}</span>}
    </label>
  );
}

/** Field errors from the API, with a duplicate application pinned to the email field. */
function errorsFrom(err: unknown): FieldErrors {
  const fields = fieldErrors(err);
  if (!Object.keys(fields).length && /already applied/i.test(errorMessage(err))) return { email: errorMessage(err) };
  return fields;
}

function RecordDialog({ jobs, defaultJob, onClose }: { jobs: JobPosting[]; defaultJob: string; onClose: () => void }) {
  const invalidate = useInvalidate();
  const [form, setForm] = useState({
    first_name: "",
    last_name: "",
    email: "",
    phone: "",
    job: defaultJob || (jobs[0] ? String(jobs[0].id) : ""),
    source: SOURCES[0],
    cv_url: "",
    status: "applied" as "applied" | "screening",
  });
  const [errors, setErrors] = useState<FieldErrors>({});
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });

  const save = useMutation({
    mutationFn: async () => {
      const created = await api<Application>(`/recruitment/jobs/${form.job}/applications`, {
        method: "POST",
        body: JSON.stringify({
          first_name: form.first_name.trim(),
          last_name: form.last_name.trim(),
          email: form.email.trim(),
          phone: form.phone.trim() || null,
          cv_url: form.cv_url.trim() || null,
          source: form.source,
        }),
      });
      if (form.status === "screening")
        await api(`/recruitment/applications/${created.id}/status`, { method: "PATCH", body: JSON.stringify({ status: "screening" }) });
    },
    onSuccess: async () => {
      await invalidate();
      onClose();
    },
    onError: (err) => setErrors(errorsFrom(err)),
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    const found: FieldErrors = {};
    if (!form.first_name.trim()) found.first_name = "Enter the candidate’s first name";
    if (!form.last_name.trim()) found.last_name = "Enter the candidate’s last name";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) found.email = "Enter a valid email address";
    if (form.phone.trim() && !/^\+?[0-9 ()-]{7,30}$/.test(form.phone.trim())) found.phone = "Enter a valid phone number";
    if (form.cv_url.trim() && !/^https?:\/\/\S+$/.test(form.cv_url.trim())) found.cv_url = "Enter a link starting with https://";
    if (!form.job) found.job = "Choose a job opening";
    setErrors(found);
    if (!Object.keys(found).length) save.mutate();
  }

  return (
    <Modal closeButton title="Record job application" onClose={onClose} drawer width="w-[460px]">
      {jobs.length === 0 ? (
        <>
          <p className="m-0 text-sm text-gray-600">There are no open job openings to apply for yet.</p>
          <div className="flex justify-end">
            <button type="button" autoFocus onClick={onClose} className={secondaryButton}>
              Close
            </button>
          </div>
        </>
      ) : (
        <form noValidate onSubmit={submit} className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-4">
            <Field label="First name *" error={errors.first_name}>
              <input autoFocus value={form.first_name} onChange={set("first_name")} aria-invalid={!!errors.first_name} autoComplete="off" className={input} />
            </Field>
            <Field label="Last name *" error={errors.last_name}>
              <input value={form.last_name} onChange={set("last_name")} aria-invalid={!!errors.last_name} autoComplete="off" className={input} />
            </Field>
          </div>
          <Field label="Email *" error={errors.email}>
            <input type="email" value={form.email} onChange={set("email")} aria-invalid={!!errors.email} placeholder="name@example.com" autoComplete="off" className={input} />
          </Field>
          <Field label="Phone" error={errors.phone}>
            <input type="tel" value={form.phone} onChange={set("phone")} aria-invalid={!!errors.phone} placeholder="+44 7700 900000" autoComplete="off" className={input} />
          </Field>
          <Field label="Job opening *" error={errors.job}>
            <select value={form.job} onChange={set("job")} aria-invalid={!!errors.job} className={input}>
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.title}
                  {j.department ? ` · ${j.department.name}` : ""}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Source">
            <select value={form.source} onChange={set("source")} className={input}>
              {SOURCES.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </Field>
          <Field label="CV / résumé link" error={errors.cv_url}>
            <input type="url" value={form.cv_url} onChange={set("cv_url")} aria-invalid={!!errors.cv_url} placeholder="https://" className={input} />
          </Field>
          <Field label="Initial status">
            <select value={form.status} onChange={set("status")} className={input}>
              <option value="applied">Applied</option>
              <option value="screening">Screening</option>
            </select>
          </Field>
          {save.isError && !Object.keys(errors).length && (
            <p role="alert" className="m-0 text-sm text-red-700">
              {errorMessage(save.error)}
            </p>
          )}
          <div className="mt-2 flex justify-end gap-2">
            <button type="button" onClick={onClose} className={secondaryButton}>
              Cancel
            </button>
            <button type="submit" disabled={save.isPending} className={primaryButton}>
              {save.isPending ? "Saving…" : "Save application"}
            </button>
          </div>
        </form>
      )}
    </Modal>
  );
}

const pad = (n: number) => String(n).padStart(2, "0");
const localDate = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const localTime = (d: Date) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;

/** Book a new interview, or reschedule (or cancel) an existing one. */
function ScheduleDialog({
  candidates,
  application,
  interview,
  onClose,
}: {
  candidates: Application[];
  application?: Application;
  interview?: Interview;
  onClose: () => void;
}) {
  const invalidate = useInvalidate();
  const interviewers = useQuery({
    queryKey: ["recruitment", "interviewers"],
    queryFn: () => api<{ id: number; full_name: string }[]>("/recruitment/interviewers"),
    staleTime: 5 * 60_000,
  });
  const start = interview ? new Date(interview.scheduled_at) : (() => {
    const d = new Date();
    d.setDate(d.getDate() + 1);
    d.setHours(10, 0, 0, 0);
    return d;
  })();
  const [form, setForm] = useState({
    application: String(interview?.application_id ?? application?.id ?? candidates[0]?.id ?? ""),
    date: localDate(start),
    time: localTime(start),
    duration: String(interview?.duration_minutes ?? 60),
    type: interview?.interview_type ?? ("video" as InterviewType),
    interviewer: String(interview?.interviewer_id ?? ""),
    location: interview?.location ?? "",
  });
  const [errors, setErrors] = useState<FieldErrors>({});
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });

  const body = () => ({
    scheduled_at: new Date(`${form.date}T${form.time}`).toISOString(),
    duration_minutes: Number(form.duration),
    interview_type: form.type,
    interviewer_id: form.interviewer ? Number(form.interviewer) : null,
    location: form.location.trim() || null,
  });
  const save = useMutation({
    mutationFn: () =>
      interview
        ? api(`/recruitment/interviews/${interview.id}`, { method: "PATCH", body: JSON.stringify(body()) })
        : api(`/recruitment/applications/${form.application}/interviews`, { method: "POST", body: JSON.stringify(body()) }),
    onSuccess: async () => {
      await invalidate();
      onClose();
    },
    onError: (err) => setErrors(fieldErrors(err)),
  });
  const cancel = useMutation({
    mutationFn: () => api(`/recruitment/interviews/${interview!.id}`, { method: "PATCH", body: JSON.stringify({ status: "cancelled" }) }),
    onSuccess: async () => {
      await invalidate();
      onClose();
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    const found: FieldErrors = {};
    if (!form.application) found.application = "Choose a candidate";
    if (!form.date) found.date = "Choose a date";
    if (!form.time) found.time = "Choose a time";
    else if (form.date && new Date(`${form.date}T${form.time}`) < new Date()) found.date = "Choose a time in the future";
    setErrors(found);
    if (!Object.keys(found).length) save.mutate();
  }

  const noCandidates = !interview && candidates.length === 0;
  const error = save.error ?? cancel.error;

  return (
    <Modal
      closeButton
      title={interview ? `Reschedule interview · ${interview.candidate_name}` : "Schedule interview"}
      description={noCandidates ? undefined : interview ? interview.job.title : "Candidates in screening or interview can be booked."}
      onClose={onClose}
      width="w-[540px]"
    >
      {noCandidates ? (
        <>
          <p className="m-0 text-sm text-gray-600">No candidates are in screening or interview yet. Move an application to screening first.</p>
          <div className="flex justify-end">
            <button type="button" autoFocus onClick={onClose} className={secondaryButton}>
              Close
            </button>
          </div>
        </>
      ) : (
        <form noValidate onSubmit={submit} className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-x-4 gap-y-3.5">
            {!interview && (
              <Field label="Candidate *" error={errors.application} className="col-span-2">
                <select autoFocus value={form.application} onChange={set("application")} aria-invalid={!!errors.application} className={input}>
                  {candidates.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.full_name} · {c.job.title}
                    </option>
                  ))}
                </select>
              </Field>
            )}
            <Field label="Date *" error={errors.date ?? errors.scheduled_at}>
              <input type="date" value={form.date} onChange={set("date")} aria-invalid={!!(errors.date ?? errors.scheduled_at)} className={input} />
            </Field>
            <Field label="Time *" error={errors.time}>
              <input type="time" value={form.time} onChange={set("time")} aria-invalid={!!errors.time} className={input} />
            </Field>
            <Field label="Duration">
              <select value={form.duration} onChange={set("duration")} className={input}>
                {[30, 45, 60, 90, 120].map((m) => (
                  <option key={m} value={m}>
                    {m} minutes
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Format">
              <select value={form.type} onChange={set("type")} className={input}>
                {(Object.keys(TYPES) as InterviewType[]).map((t) => (
                  <option key={t} value={t}>
                    {t === "video" ? "Video call" : TYPES[t].label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Interviewer" error={errors.interviewer_id} className="col-span-2">
              <select value={form.interviewer} onChange={set("interviewer")} aria-invalid={!!errors.interviewer_id} className={input}>
                <option value="">Not assigned</option>
                {interviewers.data?.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Room or video link" error={errors.location} className="col-span-2">
              <input value={form.location} onChange={set("location")} aria-invalid={!!errors.location} className={input} />
            </Field>
          </div>
          {error && !Object.keys(errors).length && (
            <p role="alert" className="m-0 text-sm text-red-700">
              {errorMessage(error)}
            </p>
          )}
          <div className="flex flex-wrap justify-end gap-2">
            {interview && (
              <button type="button" disabled={cancel.isPending} onClick={() => cancel.mutate()} className={`${secondaryButton} mr-auto text-red-700`}>
                {cancel.isPending ? "Cancelling…" : "Cancel interview"}
              </button>
            )}
            <button type="button" onClick={onClose} className={secondaryButton}>
              Close
            </button>
            <button type="submit" disabled={save.isPending} className={primaryButton}>
              {save.isPending ? "Saving…" : interview ? "Save changes" : "Schedule"}
            </button>
          </div>
        </form>
      )}
    </Modal>
  );
}

const STATUS_LABEL: Record<ApplicationStatus, string> = {
  applied: "Applied",
  screening: "Screening",
  interview: "Interview",
  offered: "Offer made",
  hired: "Hired",
  rejected: "Rejected",
  withdrawn: "Withdrawn",
};

/** One candidate: their details and the next steps open to them. */
function ApplicationDialog({
  application: a,
  interview,
  canHire,
  onSchedule,
  onClose,
}: {
  application: Application;
  interview?: Interview;
  canHire: boolean;
  onSchedule: () => void;
  onClose: () => void;
}) {
  const invalidate = useInvalidate();
  const [step, setStep] = useState<"details" | "reject" | "hire">("details");
  const [reason, setReason] = useState("");
  const move = useMutation({
    mutationFn: (body: { status: ApplicationStatus; reason?: string }) =>
      api(`/recruitment/applications/${a.id}/status`, { method: "PATCH", body: JSON.stringify(body) }),
    onSuccess: async () => {
      await invalidate();
      onClose();
    },
  });
  const next = NEXT[a.status];
  const open = OPEN_STATUSES.includes(a.status);

  if (step === "hire") return <HireDialog application={a} onClose={onClose} />;

  return (
    <Modal closeButton title={a.full_name} description={`${a.job.title} · ${STATUS_LABEL[a.status]}`} onClose={onClose} width="w-[520px]">
      {step === "details" ? (
        <>
          <dl className="m-0 grid grid-cols-[120px_1fr] gap-x-4 gap-y-2 text-sm">
            <dt className="text-gray-600">Email</dt>
            <dd className="m-0 break-all">
              <a href={`mailto:${a.email}`}>{a.email}</a>
            </dd>
            <dt className="text-gray-600">Phone</dt>
            <dd className="m-0">{a.phone ?? "—"}</dd>
            <dt className="text-gray-600">Applied</dt>
            <dd className="m-0">{dayMonth.format(new Date(a.applied_at))}</dd>
            <dt className="text-gray-600">Source</dt>
            <dd className="m-0">{a.source ?? "—"}</dd>
            <dt className="text-gray-600">CV</dt>
            <dd className="m-0">
              {a.cv_url ? (
                <a href={a.cv_url} target="_blank" rel="noopener noreferrer">
                  Open CV
                </a>
              ) : (
                "—"
              )}
            </dd>
            {interview && (
              <>
                <dt className="text-gray-600">Next interview</dt>
                <dd className="m-0">
                  {TYPES[interview.interview_type].label} · {when(interview.scheduled_at)}
                  {interview.interviewer_name ? ` with ${interview.interviewer_name}` : ""}
                </dd>
              </>
            )}
            {a.rejection_reason && (
              <>
                <dt className="text-gray-600">Reason</dt>
                <dd className="m-0">{a.rejection_reason}</dd>
              </>
            )}
          </dl>
          {move.isError && (
            <p role="alert" className="m-0 text-sm text-red-700">
              {errorMessage(move.error)}
            </p>
          )}
          <div className="flex flex-wrap justify-end gap-2">
            {open && (
              <>
                <button type="button" onClick={() => setStep("reject")} className={`${secondaryButton} mr-auto text-red-700`}>
                  Reject
                </button>
                <button type="button" disabled={move.isPending} onClick={() => move.mutate({ status: "withdrawn" })} className={secondaryButton}>
                  Withdrawn
                </button>
              </>
            )}
            {INTERVIEWABLE.includes(a.status) && (
              <button type="button" onClick={onSchedule} className={secondaryButton}>
                Schedule interview
              </button>
            )}
            {next && (
              <button type="button" disabled={move.isPending} onClick={() => move.mutate({ status: next })} className={primaryButton}>
                {move.isPending ? "Moving…" : next === "offered" ? "Make offer" : `Move to ${STATUS_LABEL[next].toLowerCase()}`}
              </button>
            )}
            {a.status === "offered" && canHire && (
              <button type="button" onClick={() => setStep("hire")} className={primaryButton}>
                Hire
              </button>
            )}
            {!open && (
              <button type="button" autoFocus onClick={onClose} className={secondaryButton}>
                Close
              </button>
            )}
          </div>
        </>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            move.mutate({ status: "rejected", reason: reason.trim() || undefined });
          }}
          className="flex flex-col gap-4"
        >
          <p className="m-0 text-sm">Rejecting closes this application and cancels any booked interviews.</p>
          <Field label="Reason (optional)">
            <input autoFocus value={reason} maxLength={255} onChange={(e) => setReason(e.target.value)} className={input} />
          </Field>
          {move.isError && (
            <p role="alert" className="m-0 text-sm text-red-700">
              {errorMessage(move.error)}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setStep("details")} className={secondaryButton}>
              Back
            </button>
            <button type="submit" disabled={move.isPending} className={dangerButton}>
              {move.isPending ? "Rejecting…" : "Reject candidate"}
            </button>
          </div>
        </form>
      )}
    </Modal>
  );
}

/** Turn a candidate with an offer into an employee. HR managers and admins only. */
function HireDialog({ application: a, onClose }: { application: Application; onClose: () => void }) {
  const invalidate = useInvalidate();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ date_of_birth: "", hire_date: localDate(new Date()), job_title: a.job.title });
  const [errors, setErrors] = useState<FieldErrors>({});
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  const hire = useMutation({
    mutationFn: () =>
      api<{ employee: EmployeeRecord }>(`/recruitment/applications/${a.id}/hire`, {
        method: "POST",
        body: JSON.stringify({ ...form, job_title: form.job_title.trim() || null }),
      }),
    onSuccess: () => Promise.all([invalidate(), queryClient.invalidateQueries({ queryKey: ["employees"] })]),
    onError: (err) => setErrors(fieldErrors(err)),
  });

  if (hire.data)
    return (
      <Modal closeButton title={`${a.full_name} is hired`} description="Their employee record has been created." onClose={onClose}>
        <p className="m-0 text-sm text-gray-600">Add their payroll and right-to-work details from their profile.</p>
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className={secondaryButton}>
            Close
          </button>
          <Link to={`/people/${hire.data.employee.id}`} autoFocus className={primaryButton}>
            View profile
          </Link>
        </div>
      </Modal>
    );

  function submit(e: FormEvent) {
    e.preventDefault();
    const found: FieldErrors = {};
    if (!form.date_of_birth) found.date_of_birth = "Enter their date of birth";
    if (!form.hire_date) found.hire_date = "Choose a start date";
    if (form.job_title.trim().length === 1) found.job_title = "Enter at least 2 characters";
    setErrors(found);
    if (!Object.keys(found).length) hire.mutate();
  }

  return (
    <Modal closeButton title={`Hire ${a.full_name}`} description="Creates their employee record. You can add the rest of their details afterwards." onClose={onClose}>
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <Field label="Date of birth *" error={errors.date_of_birth}>
          <input type="date" autoFocus value={form.date_of_birth} onChange={set("date_of_birth")} aria-invalid={!!errors.date_of_birth} className={input} />
        </Field>
        <Field label="Start date *" error={errors.hire_date}>
          <input type="date" value={form.hire_date} onChange={set("hire_date")} aria-invalid={!!errors.hire_date} className={input} />
        </Field>
        <Field label="Job title" error={errors.job_title}>
          <input value={form.job_title} onChange={set("job_title")} aria-invalid={!!errors.job_title} className={input} />
        </Field>
        {hire.isError && !Object.keys(errors).length && (
          <p role="alert" className="m-0 text-sm text-red-700">
            {errorMessage(hire.error)}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className={secondaryButton}>
            Cancel
          </button>
          <button type="submit" disabled={hire.isPending} className={primaryButton}>
            {hire.isPending ? "Hiring…" : "Hire"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
