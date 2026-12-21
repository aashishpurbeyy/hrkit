import { useEffect, useRef } from "react";

const APP = "hrkit";

/** Titles of everything on screen that wants one, oldest first; the newest (e.g. an open popup) wins. */
const stack: { title: string }[] = [];

function apply() {
  const top = stack.at(-1)?.title;
  document.title = top ? `${top} · ${APP}` : APP;
}

/**
 * Sets the browser tab title while the calling component is mounted, e.g. useTitle("Helen Carter", "People")
 * gives "Helen Carter · People · hrkit". Empty parts are skipped, so a title can fill in as data loads.
 * A popup opened over a page takes over the title, and the page's comes back when it closes.
 */
export function useTitle(...parts: (string | null | undefined | false)[]) {
  const title = parts.filter(Boolean).join(" · ");
  const entry = useRef<{ title: string } | null>(null);

  useEffect(() => {
    const mine = { title };
    entry.current = mine;
    stack.push(mine);
    apply();
    return () => {
      stack.splice(stack.indexOf(mine), 1);
      entry.current = null;
      apply();
    };
    // Registers once; the effect below keeps the title current without changing its place in the stack.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!entry.current) return;
    entry.current.title = title;
    apply();
  }, [title]);
}
