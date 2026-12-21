import { Navigate, Outlet, useLocation } from "react-router";
import { useAuth } from "../auth";

/** Sends signed-out visitors to the login page, remembering where they were going. */
export function RequireAuth() {
  const { session } = useAuth();
  const location = useLocation();
  if (!session) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <Outlet />;
}
