import { ShieldCheck, X } from "lucide-react";

export function PrivacyModal({
  open,
  privacyNotice,
  onClose,
}: {
  open: boolean;
  privacyNotice: string;
  onClose: () => void;
}) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="privacy-modal-title"
    >
      <div className="w-full max-w-lg rounded-2xl border border-border bg-surface p-6 shadow-xl">
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-soft text-brand">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <h2 id="privacy-modal-title" className="text-lg font-semibold text-ink">
              Voice Privacy & AI Disclosure
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close privacy disclosure"
            className="rounded-lg p-1.5 text-ink-muted hover:bg-subtle hover:text-ink"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-4 space-y-3 text-sm leading-relaxed text-ink-muted">
          <p>{privacyNotice}</p>
          <ul className="list-disc space-y-1.5 pl-5">
            <li>
              <strong className="text-ink">Audio retention:</strong> Voice recordings are
              validated, processed transiently for transcription, and deleted immediately
              afterward.
            </li>
            <li>
              <strong className="text-ink">Anonymity scope:</strong> Anonymous submissions
              hide your name and email from your teacher while keeping access inside your
              student account for replies and follow-ups.
            </li>
            <li>
              <strong className="text-ink">External AI providers:</strong> When third-party
              STT or LLM APIs are configured, only the required audio or question text is
              sent—never your account identity.
            </li>
          </ul>
        </div>

        <div className="mt-6 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-hover"
          >
            Got it
          </button>
        </div>
      </div>
    </div>
  );
}
