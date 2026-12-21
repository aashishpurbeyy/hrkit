import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router";
import { api, errorMessage, fieldErrors, type FieldErrors } from "../api/client";
import {
  DEFAULT_MESSAGE,
  contrastWithWhite,
  headlineFor,
  messageFor,
  rememberWorkspace,
  useWorkspace,
  type Workspace,
} from "../company";
import { primaryButton, secondaryButton } from "../components/Modal";
import { useTitle } from "../title";

const SWATCHES: [string, string][] = [
  ["Teal", "#0F766E"],
  ["Blue", "#1D4ED8"],
  ["Crimson", "#B4321F"],
  ["Violet", "#6246EA"],
  ["Forest", "#166534"],
  ["Slate", "#334155"],
];
const IMAGE_TYPES = ["image/png", "image/svg+xml", "image/jpeg", "image/webp"];
const MAX_IMAGE_BYTES = 256 * 1024;
const input =
  "box-border min-h-11 w-full rounded-[10px] border border-gray-300 bg-white px-3 py-2.5 text-sm font-normal outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20 aria-invalid:border-red-600";
const HEX = /^#[0-9A-Fa-f]{6}$/;

type Form = Workspace;

const same = (a: Form, b: Form) => (Object.keys(a) as (keyof Form)[]).every((k) => (a[k] ?? "") === (b[k] ?? ""));

/** Company name, logos, colour and sign-in page text. Admins only. */
export function BrandingPage() {
  useTitle("Workspace & branding");
  const saved = useWorkspace();
  const queryClient = useQueryClient();
  const [form, setForm] = useState<Form>(saved);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [touched, setTouched] = useState(false);

  // Until the admin starts editing, keep the form in step with what the server has (it may still be loading).
  useEffect(() => {
    if (!touched) setForm(saved);
  }, [saved, touched]);

  function change(patch: Partial<Form>) {
    setTouched(true);
    setNotice(null);
    setForm((f) => ({ ...f, ...patch }));
  }

  const save = useMutation({
    mutationFn: () =>
      api<Workspace>("/workspace", {
        method: "PUT",
        body: JSON.stringify({
          ...form,
          company_name: form.company_name.trim(),
          login_headline: form.login_headline?.trim() || null,
          login_message: form.login_message?.trim() || null,
        }),
      }),
    onSuccess: (result) => {
      queryClient.setQueryData(["workspace"], result);
      rememberWorkspace(result);
      setForm(result);
      setTouched(false);
      setNotice("Changes saved. Everyone sees them the next time a page loads.");
    },
    onError: (err) => setErrors(fieldErrors(err)),
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    const found: FieldErrors = {};
    if (!form.company_name.trim()) found.company_name = "Enter your company name";
    if (!HEX.test(form.brand_color)) found.brand_color = "Enter a colour like #0F766E";
    else if (contrastWithWhite(form.brand_color) < 4.5) found.brand_color = "Too light for white text. Choose a darker colour.";
    setErrors(found);
    if (!Object.keys(found).length) save.mutate();
  }

  const dirty = !same(form, saved);
  const validHex = HEX.test(form.brand_color);
  const ratio = validHex ? contrastWithWhite(form.brand_color) : 0;

  return (
    <form noValidate onSubmit={submit} className="contents">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="m-0 text-[28px] font-bold tracking-[-0.02em]">Workspace &amp; branding</h1>
          <p className="m-0 text-sm text-gray-600">How your company appears to everyone who signs in to hrkit.</p>
        </div>
        <div className="flex items-center gap-2">
          {dirty && (
            <button
              type="button"
              onClick={() => {
                setForm(saved);
                setErrors({});
                setTouched(false);
              }}
              className={secondaryButton}
            >
              Discard
            </button>
          )}
          <button type="submit" disabled={!dirty || save.isPending} className={`${primaryButton} px-4.5`}>
            {save.isPending ? "Saving…" : "Save changes"}
          </button>
        </div>
      </div>

      {notice && (
        <p role="status" className="m-0 rounded-xl border border-[#bbe5c8] bg-[#e7f6ec] px-4 py-3 text-sm font-medium text-[#166534]">
          {notice}
        </p>
      )}
      {save.isError && !Object.keys(errors).length && (
        <p role="alert" className="m-0 text-sm text-red-700">
          {errorMessage(save.error)}
        </p>
      )}

      <div className="flex flex-wrap items-start gap-6">
        <div className="flex min-w-0 flex-[1_1_520px] flex-col gap-5">
          <Section title="Workspace">
            <Field label="Company name" error={errors.company_name}>
              <input
                value={form.company_name}
                maxLength={100}
                onChange={(e) => change({ company_name: e.target.value })}
                aria-invalid={!!errors.company_name}
                className={input}
              />
            </Field>
          </Section>

          <Section title="Logo">
            <div className="flex flex-wrap gap-5">
              <ImagePicker
                label="Full logo"
                value={form.logo}
                error={errors.logo}
                onChange={(logo) => change({ logo })}
                frame="h-[88px] w-[240px]"
                placeholder="Company logo"
              />
              <ImagePicker
                label="Square icon"
                value={form.icon}
                error={errors.icon}
                onChange={(icon) => change({ icon })}
                frame="size-[88px]"
                placeholder="Icon"
              />
            </div>
            <p className="m-0 text-[13px] leading-normal text-gray-600">
              SVG, PNG, JPEG or WebP, up to 256 KB, ideally with a transparent background. The logo is shown on the sign-in
              page; the icon is used for the browser tab and the sidebar.
            </p>
          </Section>

          <Section title="Brand colour">
            <div role="radiogroup" aria-label="Brand colour" className="flex flex-wrap items-center gap-3">
              {SWATCHES.map(([name, hex]) => {
                const on = form.brand_color.toUpperCase() === hex;
                return (
                  <button
                    key={hex}
                    type="button"
                    role="radio"
                    aria-checked={on}
                    aria-label={name}
                    onClick={() => change({ brand_color: hex })}
                    style={{ background: hex, boxShadow: on ? `0 0 0 2px ${hex}` : "0 0 0 1px #D1D5DB" }}
                    className="size-11 cursor-pointer rounded-full border-[3px] border-white"
                  />
                );
              })}
              <label className="ml-2 flex items-center gap-2 text-sm font-medium">
                <span className="sr-only">Custom colour</span>
                <input
                  type="color"
                  value={validHex ? form.brand_color : "#000000"}
                  onChange={(e) => change({ brand_color: e.target.value.toUpperCase() })}
                  className="size-11 cursor-pointer rounded-[10px] border border-gray-300 bg-white p-1"
                />
              </label>
              <label className="flex items-center">
                <span className="sr-only">Colour code</span>
                <input
                  value={form.brand_color}
                  maxLength={7}
                  onChange={(e) => change({ brand_color: e.target.value.trim().toUpperCase() })}
                  aria-invalid={!!errors.brand_color}
                  className={`${input} w-[110px] font-semibold tabular-nums`}
                />
              </label>
            </div>
            {errors.brand_color ? (
              <span className="text-[13px] text-red-700">{errors.brand_color}</span>
            ) : !validHex ? (
              <span className="text-[13px] text-gray-600">Enter a colour code like #0F766E.</span>
            ) : ratio >= 4.5 ? (
              <span className="text-[13px] font-medium text-[#166534]">
                ✓ White text on this colour is readable (contrast {ratio.toFixed(1)}:1, passes WCAG AA).
              </span>
            ) : (
              <span className="text-[13px] font-medium text-red-700">
                White text on this colour is hard to read (contrast {ratio.toFixed(1)}:1; needs 4.5:1). Choose a darker colour.
              </span>
            )}
          </Section>

          <Section title="Sign-in page">
            <Field label="Welcome headline" error={errors.login_headline}>
              <input
                value={form.login_headline ?? ""}
                maxLength={150}
                placeholder={`Welcome to the ${form.company_name || "company"} people hub.`}
                onChange={(e) => change({ login_headline: e.target.value })}
                aria-invalid={!!errors.login_headline}
                className={input}
              />
            </Field>
            <Field label="Message" error={errors.login_message} hint={`${(form.login_message ?? "").length}/500`}>
              <textarea
                rows={3}
                value={form.login_message ?? ""}
                maxLength={500}
                placeholder={DEFAULT_MESSAGE}
                onChange={(e) => change({ login_message: e.target.value })}
                aria-invalid={!!errors.login_message}
                className={`${input} resize-y`}
              />
            </Field>
            <p className="m-0 text-[13px] text-gray-600">Leave either blank to use the wording shown in grey.</p>
          </Section>
        </div>

        <aside className="flex min-w-0 flex-[1_1_380px] flex-col gap-3 md:sticky md:top-8">
          <div className="flex items-center justify-between">
            <h2 className="m-0 text-base font-bold">Sign-in preview</h2>
            <Link to="/login" target="_blank" className="text-sm font-semibold text-brand-700 no-underline hover:underline">
              Open sign-in page
            </Link>
          </div>
          <LoginPreview w={{ ...form, brand_color: validHex ? form.brand_color : saved.brand_color, company_name: form.company_name || "Your Company" }} />
          <p className="m-0 text-[13px] leading-normal text-gray-600">
            The preview shows your unsaved changes. Everyone sees them after you save.
          </p>
        </aside>
      </div>
    </form>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-4 rounded-2xl border border-gray-200 bg-white p-6">
      <h2 className="m-0 text-base font-bold">{title}</h2>
      {children}
    </section>
  );
}

function Field({ label, error, hint, children }: { label: string; error?: string; hint?: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5 text-sm font-medium">
      {label}
      {children}
      {error ? (
        <span className="text-[13px] font-normal text-red-700">{error}</span>
      ) : (
        hint && <span className="self-end text-xs font-normal text-gray-600">{hint}</span>
      )}
    </label>
  );
}

function readImage(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

function ImagePicker({
  label,
  value,
  error,
  onChange,
  frame,
  placeholder,
}: {
  label: string;
  value: string | null;
  error?: string;
  onChange: (value: string | null) => void;
  frame: string;
  placeholder: string;
}) {
  const fileInput = useRef<HTMLInputElement>(null);
  const id = useId();
  const [problem, setProblem] = useState<string | null>(null);

  async function pick(file: File | undefined) {
    if (!file) return;
    if (!IMAGE_TYPES.includes(file.type)) return setProblem("Choose an SVG, PNG, JPEG or WebP image.");
    if (file.size > MAX_IMAGE_BYTES) return setProblem(`That file is ${Math.ceil(file.size / 1024)} KB. The limit is 256 KB.`);
    setProblem(null);
    onChange(await readImage(file));
  }

  const message = problem ?? error;
  return (
    <div className="flex flex-col gap-2">
      <span id={id} className="text-[13px] font-semibold">
        {label}
      </span>
      <button
        type="button"
        aria-labelledby={id}
        aria-describedby={message ? `${id}-error` : undefined}
        onClick={() => fileInput.current?.click()}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          void pick(e.dataTransfer.files[0]);
        }}
        className={`${frame} flex cursor-pointer items-center justify-center overflow-hidden rounded-xl border border-dashed border-[#b9b5c9] bg-[#f3f2f8] p-2 text-[13px] text-gray-600 hover:border-brand-600 hover:bg-brand-50`}
      >
        {value ? <img src={value} alt="" className="max-h-full max-w-full object-contain" /> : placeholder}
      </button>
      <input
        ref={fileInput}
        type="file"
        accept={IMAGE_TYPES.join(",")}
        tabIndex={-1}
        aria-hidden="true"
        className="hidden"
        onChange={(e) => {
          void pick(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
      <span className="flex gap-3 text-[13px]">
        <button type="button" onClick={() => fileInput.current?.click()} className="cursor-pointer border-0 bg-transparent p-0 font-semibold text-brand-700 hover:underline">
          {value ? "Replace" : "Upload"}
        </button>
        {value && (
          <button
            type="button"
            onClick={() => {
              setProblem(null);
              onChange(null);
            }}
            className="cursor-pointer border-0 bg-transparent p-0 font-semibold text-red-700 hover:underline"
          >
            Remove
          </button>
        )}
      </span>
      {message && (
        <span id={`${id}-error`} className="max-w-[240px] text-[13px] text-red-700">
          {message}
        </span>
      )}
    </div>
  );
}

/** A small, non-interactive picture of the sign-in page with the current (unsaved) settings. */
function LoginPreview({ w }: { w: Workspace }) {
  return (
    <div aria-hidden="true" className="overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-[0_12px_32px_rgba(27,21,48,0.08)]">
      <div className="flex h-[30px] items-center gap-1.5 bg-[#f3f2f8] px-3">
        <span className="size-2 rounded-full bg-[#d9d6e4]" />
        <span className="size-2 rounded-full bg-[#d9d6e4]" />
        <span className="ml-2 flex h-[18px] flex-1 items-center gap-1.5 rounded-md bg-white px-2 text-[11px] text-gray-600">
          {w.icon && <img src={w.icon} alt="" className="size-3 object-contain" />}
          {window.location.host}/login
        </span>
      </div>
      <div className="flex min-h-[300px]">
        <div className="flex flex-1 flex-col justify-between gap-3 p-[18px] text-white" style={{ background: w.brand_color }}>
          <div className="flex min-w-0 items-center gap-1.5">
            {w.logo ? (
              <span className="flex h-7 items-center rounded-md bg-white px-1.5">
                <img src={w.logo} alt="" className="max-h-5 max-w-[110px] object-contain" />
              </span>
            ) : (
              <>
                <span className="flex size-5 flex-none items-center justify-center overflow-hidden rounded-[5px] bg-white text-[11px] font-extrabold" style={{ color: w.brand_color }}>
                  {w.icon ? <img src={w.icon} alt="" className="size-full object-contain" /> : w.company_name.charAt(0).toUpperCase()}
                </span>
                <span className="truncate text-[11px] font-extrabold">{w.company_name}</span>
              </>
            )}
          </div>
          <div className="flex flex-col gap-1.5">
            <span className="text-[17px] leading-[1.15] font-extrabold [overflow-wrap:anywhere]">{headlineFor(w)}</span>
            <span className="line-clamp-3 text-[10px] leading-snug opacity-90">{messageFor(w)}</span>
          </div>
          <span className="text-[9px] opacity-90">Powered by hrkit</span>
        </div>
        <div className="flex flex-1 flex-col justify-center gap-2 p-[18px]">
          <span className="truncate text-xs font-extrabold">Sign in to {w.company_name}</span>
          <span className="h-6 rounded-md border border-[#d9d6e4]" />
          <span className="h-6 rounded-md border border-[#d9d6e4]" />
          <span className="h-[26px] rounded-md" style={{ background: w.brand_color }} />
        </div>
      </div>
    </div>
  );
}
