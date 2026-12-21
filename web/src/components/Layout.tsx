import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { NavLink, Outlet } from "react-router";
import { api } from "../api/client";
import type { EmployeeRecord } from "../api/types";
import { useAuth, useMe, useRole } from "../auth";
import { useWorkspace, useWorkspaceTheme } from "../company";
import { ROLE_LABELS, canAccess, type Area } from "../roles";
import { Skeleton } from "./Skeleton";

interface NavItem {
  to: string;
  label: string;
  area: Area;
  icon: ReactNode;
}

const icon = "size-[18px] flex-none fill-none stroke-current stroke-2 [stroke-linecap:round] [stroke-linejoin:round]";

const MAIN_NAV: NavItem[] = [
  {
    to: "/",
    label: "Dashboard",
    area: "dashboard",
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
        <rect x="3" y="3" width="7" height="9" rx="1" />
        <rect x="14" y="3" width="7" height="5" rx="1" />
        <rect x="14" y="12" width="7" height="9" rx="1" />
        <rect x="3" y="16" width="7" height="5" rx="1" />
      </svg>
    ),
  },
  {
    to: "/people",
    label: "People",
    area: "people",
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
        <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
        <circle cx="9" cy="7" r="4" />
        <path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
      </svg>
    ),
  },
  {
    to: "/departments",
    label: "Departments",
    area: "departments",
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
        <rect x="4" y="2" width="16" height="20" rx="2" />
        <path d="M9 22v-4h6v4M8 6h.01M12 6h.01M16 6h.01M8 10h.01M12 10h.01M16 10h.01M8 14h.01M12 14h.01M16 14h.01" />
      </svg>
    ),
  },
  {
    to: "/payroll",
    label: "Payroll",
    area: "payroll",
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
        <rect x="2" y="6" width="20" height="12" rx="2" />
        <circle cx="12" cy="12" r="2" />
        <path d="M6 12h.01M18 12h.01" />
      </svg>
    ),
  },
  {
    to: "/recruitment",
    label: "Recruitment",
    area: "recruitment",
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
        <rect x="2" y="7" width="20" height="14" rx="2" />
        <path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16" />
      </svg>
    ),
  },
];

const SETTINGS_NAV: NavItem[] = [
  {
    to: "/settings/users",
    label: "Users & roles",
    area: "users",
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
        <circle cx="12" cy="10" r="2.5" />
        <path d="M8.5 16a4 4 0 0 1 7 0" />
      </svg>
    ),
  },
  {
    to: "/settings/branding",
    label: "Workspace & branding",
    area: "branding",
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
        <path d="M12 22a10 10 0 1 1 10-10c0 2.2-1.8 3-3.5 3H16a2 2 0 0 0-1.5 3.3A2 2 0 0 1 12 22z" />
        <circle cx="7.5" cy="10.5" r="1" />
        <circle cx="12" cy="7" r="1" />
        <circle cx="16.5" cy="10.5" r="1" />
      </svg>
    ),
  },
];

const navLink = ({ isActive }: { isActive: boolean }) =>
  `flex min-h-11 items-center gap-3 rounded-[10px] px-3 text-sm no-underline ${
    isActive ? "bg-brand-50 font-semibold text-brand-800" : "font-medium text-gray-700 hover:bg-gray-100 hover:text-ink"
  }`;

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

export function Layout() {
  const { logout } = useAuth();
  const workspace = useWorkspace();
  useWorkspaceTheme(workspace);
  const me = useMe();
  const role = useRole();
  // The signed-in person's own employee record, so the header can link to their profile.
  const myRecord = useQuery({
    queryKey: ["employees", "me"],
    queryFn: () => api<EmployeeRecord>("/employees/me"),
    retry: false,
    staleTime: 5 * 60_000,
  });
  const myProfile = myRecord.data ? `/people/${myRecord.data.id}` : null;

  const main = role ? MAIN_NAV.filter((item) => canAccess(role, item.area)) : [];
  const settings = role ? SETTINGS_NAV.filter((item) => canAccess(role, item.area)) : [];

  return (
    <div
      className="flex min-h-screen flex-wrap bg-mist font-display text-ink"
    >
      <nav
        aria-label="Main"
        className="box-border flex flex-[1_1_220px] flex-col gap-1 border-r border-gray-200 bg-white px-4 py-6 md:sticky md:top-0 md:h-screen md:max-w-[260px]"
      >
        <div className="mb-5 flex min-h-14 items-center gap-2.5 rounded-xl border border-gray-200 px-2.5 py-2">
          {workspace.icon ? (
            <img src={workspace.icon} alt="" className="size-9 flex-none rounded-[10px] object-contain" />
          ) : (
            <span
              aria-hidden="true"
              className="flex size-9 flex-none items-center justify-center rounded-[10px] bg-brand-600 text-base font-extrabold text-white"
            >
              {initials(workspace.company_name).charAt(0)}
            </span>
          )}
          <span className="min-w-0 truncate text-[15px] font-extrabold tracking-[-0.02em]">{workspace.company_name}</span>
        </div>

        {main.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.to === "/"} className={navLink}>
            {item.icon}
            {item.label}
          </NavLink>
        ))}

        {settings.length > 0 && (
          <>
            <div className="mx-3 mt-5 mb-1.5 text-[11px] font-bold tracking-[.08em] text-[#6b6880] uppercase">Settings</div>
            {settings.map((item) => (
              <NavLink key={item.to} to={item.to} className={navLink}>
                {item.icon}
                {item.label}
              </NavLink>
            ))}
          </>
        )}

        <button
          type="button"
          onClick={logout}
          className="mt-auto flex min-h-11 cursor-pointer items-center gap-3 rounded-[10px] px-3 text-left text-sm font-medium text-gray-700 hover:bg-gray-100 hover:text-ink max-md:mt-4"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true" className={icon}>
            <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9" />
          </svg>
          Sign out
        </button>
        <div className="flex items-center gap-1.5 px-3 pt-3 text-xs text-ink-faint">
          Powered by
          <svg width="14" height="14" viewBox="0 0 32 32" aria-hidden="true">
            <rect width="32" height="32" rx="9" fill="#6246EA" />
            <path
              d="M11 8v16M11 18.5l7.5-6.5M14.6 15.4 20.5 24"
              fill="none"
              stroke="#FFFFFF"
              strokeWidth="4"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <circle cx="22.2" cy="9.2" r="3.4" fill="#FFC857" />
          </svg>
          <strong className="font-extrabold tracking-[-0.03em] text-ink">hrkit</strong>
        </div>
      </nav>

      <div className="box-border flex min-w-0 flex-[999_1_560px] flex-col gap-6 px-5 py-6 sm:px-10 sm:py-8">
        <header className="flex items-center justify-end border-b border-line-soft pb-5">
          {!me.data && (
            <div className="flex items-center gap-2.5">
              <Skeleton className="size-10 rounded-full" />
              <span className="flex flex-col gap-1.5">
                <Skeleton className="h-3.5 w-28" />
                <Skeleton className="h-3 w-16" />
              </span>
            </div>
          )}
          {me.data &&
            (myProfile ? (
              <NavLink
                to={myProfile}
                end
                aria-label={`My profile: ${me.data.full_name}, ${ROLE_LABELS[me.data.role]}`}
                className={({ isActive }) =>
                  `-m-1.5 flex items-center gap-2.5 rounded-xl p-1.5 text-ink no-underline transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-600 ${
                    // Hover and active look the same: a purple tint that shows against the lavender page.
                    isActive ? "bg-brand-100" : "hover:bg-brand-100"
                  }`
                }
              >
                <span
                  aria-hidden="true"
                  className="flex size-10 items-center justify-center rounded-full bg-[#ffe8b3] text-sm font-bold text-[#7a4b00]"
                >
                  {initials(me.data.full_name)}
                </span>
                <span className="flex flex-col">
                  <span className="text-sm font-bold">{me.data.full_name}</span>
                  <span className="text-xs text-ink-faint">{ROLE_LABELS[me.data.role]}</span>
                </span>
              </NavLink>
            ) : (
              // No employee record matches this account's email, so there's no profile to open.
              <div className="flex items-center gap-2.5">
                <span
                  aria-hidden="true"
                  className="flex size-10 items-center justify-center rounded-full bg-[#ffe8b3] text-sm font-bold text-[#7a4b00]"
                >
                  {initials(me.data.full_name)}
                </span>
                <span className="flex flex-col">
                  <span className="text-sm font-bold">{me.data.full_name}</span>
                  <span className="text-xs text-ink-faint">{ROLE_LABELS[me.data.role]}</span>
                </span>
              </div>
            ))}
        </header>
        <main className="flex min-w-0 flex-col gap-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
