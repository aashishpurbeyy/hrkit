import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { UNAUTHORISED_EVENT, api, loadSession, login as apiLogin, saveSession, type Role, type Session } from "./api/client";
import type { User } from "./api/types";

interface AuthContextValue {
  session: Session | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(loadSession);
  const queryClient = useQueryClient();

  const logout = useCallback(() => {
    saveSession(null);
    setSession(null);
    queryClient.clear();
  }, [queryClient]);

  const login = useCallback(async (email: string, password: string) => {
    setSession(await apiLogin(email, password));
  }, []);

  // The API rejected the token (expired, or the account was deactivated): sign out.
  useEffect(() => {
    window.addEventListener(UNAUTHORISED_EVENT, logout);
    return () => window.removeEventListener(UNAUTHORISED_EVENT, logout);
  }, [logout]);

  // Sign out when the token runs out, even if no request is made.
  useEffect(() => {
    if (!session) return;
    const timer = window.setTimeout(logout, session.expiresAt - Date.now());
    return () => window.clearTimeout(timer);
  }, [session, logout]);

  return <AuthContext value={{ session, login, logout }}>{children}</AuthContext>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}

/** The signed-in user's profile (name, email, role) from /auth/me. */
export function useMe() {
  const { session } = useAuth();
  return useQuery({ queryKey: ["me"], queryFn: () => api<User>("/auth/me"), enabled: !!session });
}

/**
 * The signed-in user's role, available immediately: it comes from the sign-in response,
 * so pages can start loading their data without waiting for /auth/me first.
 * Once /auth/me arrives its answer wins, in case an admin changed the role since.
 */
export function useRole(): Role | null {
  const { session } = useAuth();
  const me = useMe();
  return me.data?.role ?? session?.role ?? null;
}
