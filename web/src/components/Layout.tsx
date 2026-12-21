import { useQuery } from "@tanstack/react-query";
import { NavLink, Outlet } from "react-router";
import { api } from "../api/client";
import type { User } from "../api/types";
import { useAuth } from "../auth";

const navLink = ({ isActive }: { isActive: boolean }) =>
  isActive ? "font-semibold text-slate-900" : "text-slate-500 hover:text-slate-900";

export function Layout() {
  const { logout } = useAuth();
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<User>("/auth/me") });

  return (
    <div className="min-h-screen">
      <header className="flex items-center gap-6 border-b border-slate-200 bg-white px-6 py-3">
        <span className="font-bold">HRKit</span>
        <nav className="flex gap-4 text-sm">
          <NavLink to="/employees" className={navLink}>
            Employees
          </NavLink>
        </nav>
        <div className="ml-auto flex items-center gap-4 text-sm">
          {me.data && (
            <span>
              {me.data.full_name} · <span className="text-slate-500 capitalize">{me.data.role.replace("_", " ")}</span>
            </span>
          )}
          <button type="button" onClick={logout} className="cursor-pointer text-blue-700 hover:underline">
            Sign out
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-6xl p-6">
        <Outlet />
      </main>
    </div>
  );
}
