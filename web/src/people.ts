import type { EmployeeStatus } from "./api/types";

export const STATUSES: Record<EmployeeStatus, { label: string; badge: string }> = {
  active: { label: "Active", badge: "bg-[#e7f6ec] text-[#166534]" },
  on_leave: { label: "On leave", badge: "bg-[#fef3c7] text-[#92400e]" },
  suspended: { label: "Suspended", badge: "bg-red-50 text-red-800" },
  terminated: { label: "Terminated", badge: "bg-gray-100 text-gray-700" },
};

// Avatar colours from the design, picked by id so a person keeps the same one.
export const AVATARS = [
  "bg-[#e9e4ff] text-[#4b32d4]",
  "bg-[#fef3c7] text-[#92400e]",
  "bg-[#ede9fe] text-[#5b21b6]",
  "bg-[#fce7f3] text-[#9d174d]",
  "bg-[#dcfce7] text-[#166534]",
  "bg-[#e0f2fe] text-[#075985]",
  "bg-[#ffedd5] text-[#9a3412]",
  "bg-gray-100 text-gray-700",
];

/** The "On leave" badge everyone can see. */
export const ON_LEAVE_BADGE = `inline-block rounded-full px-2.5 py-[3px] text-xs font-semibold whitespace-nowrap ${STATUSES.on_leave.badge}`;

/** A person keeps the same avatar colour everywhere. */
export function avatarColour(id: number): string {
  return AVATARS[id % AVATARS.length];
}

const dateFormat = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC", day: "2-digit", month: "short", year: "numeric" });

/** "2026-03-03" → "03 Mar 2026". Date-only values are read as UTC so the day never shifts. */
export function formatDate(iso: string): string {
  return dateFormat.format(new Date(iso.length === 10 ? `${iso}T00:00:00Z` : iso));
}
