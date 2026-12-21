import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { api, errorMessage } from "../api/client";
import { useTitle } from "../title";

/**
 * Confirms permanently deleting someone's record (admins only).
 * Uses <dialog> so focus is trapped and Escape closes it.
 */
export function RemovePersonDialog({
  person,
  onClose,
  onRemoved = onClose,
}: {
  person: { id: number; full_name: string };
  onClose: () => void;
  onRemoved?: () => void;
}) {
  useTitle(`Remove ${person.full_name}`);
  const ref = useRef<HTMLDialogElement>(null);
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: () => api<void>(`/employees/${person.id}`, { method: "DELETE" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["employees"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      onRemoved();
    },
  });

  useEffect(() => {
    ref.current?.showModal();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-labelledby="remove-title"
      onClose={onClose}
      className="m-auto w-[440px] max-w-[calc(100%-32px)] rounded-2xl border-0 p-6 font-display text-ink shadow-[0_20px_40px_rgba(0,0,0,0.18)] backdrop:bg-gray-900/45"
    >
      <h2 id="remove-title" className="m-0 text-lg font-bold">
        Remove {person.full_name}?
      </h2>
      <p className="mt-3 mb-0 text-sm leading-normal text-gray-600">
        This permanently deletes {person.full_name}’s record, including their payroll records and check history. It
        can’t be undone.
      </p>
      {remove.isError && (
        <p role="alert" className="mt-3 mb-0 text-sm text-red-700">
          {errorMessage(remove.error)}
        </p>
      )}
      <div className="mt-5 flex justify-end gap-2">
        <button
          type="button"
          autoFocus
          onClick={onClose}
          className="min-h-11 cursor-pointer rounded-[10px] border border-gray-300 bg-white px-4 text-sm font-medium hover:bg-gray-50"
        >
          Cancel
        </button>
        <button
          type="button"
          disabled={remove.isPending}
          onClick={() => remove.mutate()}
          className="min-h-11 cursor-pointer rounded-[10px] border-0 bg-red-700 px-4 text-sm font-semibold text-white hover:bg-red-800 disabled:cursor-default disabled:opacity-60"
        >
          {remove.isPending ? "Removing…" : "Remove permanently"}
        </button>
      </div>
    </dialog>
  );
}
