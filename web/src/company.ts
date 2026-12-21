import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { api } from "./api/client";

/** How the company appears in hrkit, edited on Settings › Workspace & branding (GET/PUT /workspace). */
export interface Workspace {
  company_name: string;
  /** Behind white text on buttons and the sign-in panel, so it always passes WCAG AA (4.5:1). */
  brand_color: string;
  login_headline: string | null;
  login_message: string | null;
  /** data: URLs, so they work without file storage. */
  logo: string | null;
  icon: string | null;
}

export const DEFAULT_WORKSPACE: Workspace = {
  company_name: "Your Company",
  brand_color: "#0F766E",
  login_headline: null,
  login_message: null,
  logo: null,
  icon: null,
};

export const DEFAULT_MESSAGE = "Check your payslips, book leave and keep your details up to date.";
export const headlineFor = (w: Workspace) => w.login_headline || `Welcome to the ${w.company_name} people hub.`;
export const messageFor = (w: Workspace) => w.login_message || DEFAULT_MESSAGE;

// The last branding seen is kept in this browser, so the company name and colour show straight away
// on the next visit instead of flashing the defaults. It holds nothing private: the API serves it publicly.
const STORAGE_KEY = "hrkit.workspace";

function remembered(): Workspace | undefined {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? { ...DEFAULT_WORKSPACE, ...JSON.parse(raw) } : undefined;
  } catch {
    return undefined;
  }
}

export function rememberWorkspace(w: Workspace) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(w));
  } catch {
    // Storage full or blocked (e.g. large logos in private mode): the page still works, it just can't remember.
  }
}

/** The company's branding, for every page including sign-in (no account needed). */
export function useWorkspace(): Workspace {
  const query = useQuery({
    queryKey: ["workspace"],
    queryFn: async () => {
      const w = await api<Workspace>("/workspace");
      rememberWorkspace(w);
      return w;
    },
    initialData: remembered,
    initialDataUpdatedAt: 0, // always check the server once, even when something was remembered
    staleTime: 5 * 60_000,
  });
  return query.data ?? DEFAULT_WORKSPACE;
}

/** Applies the workspace branding to the whole app: the brand colour behind every brand-* shade, and the tab icon. */
export function useWorkspaceTheme(w: Workspace) {
  useEffect(() => {
    document.documentElement.style.setProperty("--brand-base", w.brand_color);
  }, [w.brand_color]);
  useFavicon(w.icon);
}

/** Uses the company's square icon as the browser tab icon, when one is set. */
function useFavicon(icon: string | null) {
  useEffect(() => {
    const link = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
    if (!link) return;
    const original = { href: "/favicon.svg", type: "image/svg+xml" };
    if (icon) {
      link.href = icon;
      link.type = icon.slice(5, icon.indexOf(";"));
    } else {
      link.href = original.href;
      link.type = original.type;
    }
  }, [icon]);
}

/** WCAG contrast ratio of white text on a #RRGGBB colour. */
export function contrastWithWhite(hex: string): number {
  const channel = (i: number) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  const luminance = 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5);
  return 1.05 / (luminance + 0.05);
}
