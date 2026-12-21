import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router";
import { errorMessage } from "../api/client";
import { useAuth } from "../auth";
import { headlineFor, messageFor, useWorkspace, useWorkspaceTheme, type Workspace } from "../company";
import { useTitle } from "../title";

const input =
  "min-h-12 w-full rounded-xl border border-[#d9d6e4] bg-white px-3.5 text-[15px] font-normal text-ink outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20";

export function LoginPage() {
  const workspace = useWorkspace();
  useWorkspaceTheme(workspace);
  useTitle("Sign in");
  const { session, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (session) return <Navigate to={from} replace />;

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="flex min-h-screen flex-wrap bg-white font-display text-ink"
    >
      {/* Company panel */}
      <section className="relative flex flex-[1_1_520px] flex-col justify-between gap-12 overflow-hidden bg-brand-600 px-8 py-10 text-white sm:px-14 sm:py-12 max-md:min-h-0">
        <div className="relative flex items-center gap-3">
          <CompanyBrand workspace={workspace} />
        </div>
        <div className="relative flex max-w-[520px] flex-col gap-4.5 max-md:hidden">
          <h2 className="m-0 text-[44px] leading-[1.1] font-extrabold tracking-[-0.03em]">
            {headlineFor(workspace)}
          </h2>
          <p className="m-0 text-[17px] leading-[1.55] text-white/90">{messageFor(workspace)}</p>
        </div>
        <div className="relative flex items-center gap-2 text-sm text-white/90 max-md:hidden">
          Powered by
          <svg width="20" height="20" viewBox="0 0 32 32" aria-hidden="true">
            <rect width="32" height="32" rx="9" fill="#FFFFFF" />
            <path
              d="M11 8v16M11 18.5l7.5-6.5M14.6 15.4 20.5 24"
              fill="none"
              stroke="#6246EA"
              strokeWidth="3.4"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <circle cx="22.2" cy="9.2" r="3" fill="#FFC857" />
          </svg>
          <strong className="font-extrabold tracking-[-0.03em] text-white">hrkit</strong>
        </div>
        <div
          aria-hidden="true"
          className="absolute -top-35 -right-35 size-105 rounded-full border-[60px] border-white/8"
        />
        <div aria-hidden="true" className="absolute right-15 -bottom-45 size-90 rounded-full bg-white/7" />
      </section>

      {/* Sign-in form */}
      <section className="flex flex-[1_1_480px] items-center justify-center px-6 py-12 sm:px-14">
        <form onSubmit={onSubmit} className="flex w-full max-w-[420px] flex-col gap-4.5">
          <div className="flex flex-col gap-1.5">
            <h1 className="m-0 text-[30px] font-extrabold tracking-[-0.03em]">Sign in to {workspace.company_name}.</h1>
            <p className="m-0 text-[15px] text-ink-faint">Use your {workspace.company_name} work account.</p>
          </div>

          <label className="flex flex-col gap-1.5 text-sm font-semibold">
            Work email
            <input
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={input}
            />
          </label>

          <div className="flex flex-col gap-1.5 text-sm font-semibold">
            <label htmlFor="password">Password</label>
            <div className="relative">
              <input
                id="password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={`${input} pr-21`}
              />
              <button
                type="button"
                onClick={() => setShowPassword((s) => !s)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                className="absolute top-1 right-1 min-h-10 cursor-pointer rounded-lg px-3 text-sm font-bold text-ink hover:bg-mist"
              >
                {showPassword ? "Hide" : "Show"}
              </button>
            </div>
          </div>

          {error && (
            <p role="alert" className="m-0 rounded-xl bg-red-50 px-3.5 py-3 text-sm text-red-800">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={busy}
            className="min-h-[50px] cursor-pointer rounded-xl bg-brand-600 text-base font-bold text-white hover:brightness-90 disabled:cursor-default disabled:opacity-60"
          >
            {busy ? "Signing in…" : "Sign in"}
          </button>

          <p className="mt-1 mb-0 text-center text-sm leading-normal text-ink-faint">
            No account yet? Ask {workspace.company_name} People &amp; HR for an invite.
          </p>
        </form>
      </section>
    </div>
  );
}

/**
 * The company's full logo on a white tile when there is one; otherwise its square icon (or first letter) and name.
 * Logos sit on white so dark logos stay visible on the brand colour.
 */
function CompanyBrand({ workspace: w }: { workspace: Workspace }) {
  if (w.logo)
    return (
      <span className="flex h-14 items-center rounded-xl bg-white px-3">
        <img src={w.logo} alt={w.company_name} className="max-h-10 max-w-[220px] object-contain" />
      </span>
    );
  return (
    <>
      {w.icon ? (
        <span className="flex size-11 items-center justify-center overflow-hidden rounded-[11px] bg-white">
          <img src={w.icon} alt="" className="size-full object-contain" />
        </span>
      ) : (
        <span
          aria-hidden="true"
          className="flex size-11 items-center justify-center rounded-[11px] bg-white text-xl font-extrabold text-brand-600"
        >
          {w.company_name.trim().charAt(0).toUpperCase()}
        </span>
      )}
      <span className="text-2xl font-extrabold tracking-[-0.03em]">{w.company_name}</span>
    </>
  );
}
