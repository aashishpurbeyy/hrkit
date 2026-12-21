import type { ReactNode } from "react";
import { useRole } from "../auth";
import { canAccess, type Area } from "../roles";
import { useTitle } from "../title";

/** Shows its children only to roles allowed into `area`; others get a short explanation. */
export function RequireRole({ area, children }: { area: Area; children: ReactNode }) {
  const role = useRole();
  if (!role) return null;
  if (!canAccess(role, area)) return <NoAccess />;
  return <>{children}</>;
}

function NoAccess() {
  useTitle("No access");
  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-8">
      <h1 className="m-0 text-xl font-bold">You don’t have access to this page</h1>
      <p className="mt-2 mb-0 text-sm text-gray-600">Ask an admin if you need it for your work.</p>
    </div>
  );
}
