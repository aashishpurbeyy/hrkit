import type { ReactNode } from "react";

/**
 * A grey placeholder block shown while data loads. Size it with classes (h-4 w-24 …).
 * It shows straight away and is replaced by the real content as soon as it arrives.
 * It pulses only when the person hasn't asked for reduced motion.
 */
export function Skeleton({ className = "" }: { className?: string }) {
  return <span aria-hidden="true" className={`block rounded-md bg-gray-200 motion-safe:animate-pulse ${className}`} />;
}

/** Wrap a group of skeletons so screen readers hear "Loading…" once. */
export function Loading({ label = "Loading…", children }: { label?: string; children: ReactNode }) {
  return (
    <div role="status" aria-live="polite">
      <span className="sr-only">{label}</span>
      {children}
    </div>
  );
}
