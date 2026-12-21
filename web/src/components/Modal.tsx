import { useEffect, useId, useRef, type ReactNode } from "react";
import { useTitle } from "../title";

/**
 * A centred dialog built on <dialog>, so focus is trapped and Escape closes it.
 * Render it only while it should be open; it opens itself on mount.
 */
export function Modal({
  title,
  description,
  onClose,
  children,
  width = "w-[440px]",
  drawer = false,
  closeButton = false,
}: {
  title: string;
  description?: ReactNode;
  onClose: () => void;
  children: ReactNode;
  width?: string;
  /** Slide in from the right edge at full height, for longer forms. */
  drawer?: boolean;
  /** Show an × in the corner that closes the dialog. */
  closeButton?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useTitle(title);

  useEffect(() => {
    ref.current?.showModal();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onClose={onClose}
      className={`${drawer ? "my-0 mr-0 ml-auto h-dvh max-h-dvh max-w-full rounded-none p-7" : "m-auto max-w-[calc(100%-32px)] rounded-2xl p-6"} ${width} border-0 font-display text-ink shadow-[0_20px_40px_rgba(0,0,0,0.18)] backdrop:bg-gray-900/45`}
    >
      <div className="flex flex-col gap-4">
        <div className="flex items-start gap-3">
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <h2 id={titleId} className="m-0 text-lg font-bold">
              {title}
            </h2>
            {description && <p className="m-0 text-sm leading-normal text-gray-600">{description}</p>}
          </div>
          {closeButton && (
            <button
              type="button"
              aria-label="Close"
              onClick={() => ref.current?.close()}
              className="-mt-1.5 -mr-2 inline-flex size-10 flex-none cursor-pointer items-center justify-center rounded-[10px] border-0 bg-transparent text-gray-600 hover:bg-gray-100 hover:text-ink"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5 fill-none stroke-current stroke-2 [stroke-linecap:round]">
                <path d="M18 6 6 18M6 6l12 12" />
              </svg>
            </button>
          )}
        </div>
        {children}
      </div>
    </dialog>
  );
}

export const secondaryButton =
  "inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-[10px] border border-gray-300 bg-white px-4 text-sm font-medium text-ink no-underline hover:bg-gray-50 disabled:cursor-default disabled:opacity-60";
export const primaryButton =
  "inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-[10px] border-0 bg-brand-600 px-4 text-sm font-semibold text-white no-underline hover:bg-brand-800 disabled:cursor-default disabled:opacity-60";
export const dangerButton =
  "inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-[10px] border-0 bg-red-700 px-4 text-sm font-semibold text-white hover:bg-red-800 disabled:cursor-default disabled:opacity-60";
