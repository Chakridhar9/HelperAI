import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";

export type ToastTone = "info" | "success" | "warning" | "error";

export interface ToastItem {
  id: string;
  title: string;
  description?: string;
  tone: ToastTone;
}

const TONE_ICON = {
  info: Info,
  success: CheckCircle2,
  warning: AlertCircle,
  error: AlertCircle,
};

const TONE_BORDER: Record<ToastTone, string> = {
  info: "border-brand/30",
  success: "border-emerald-500/35",
  warning: "border-amber-500/35",
  error: "border-red-500/35",
};

const TONE_COLOR: Record<ToastTone, string> = {
  info: "text-brand",
  success: "text-status-success",
  warning: "text-status-warning",
  error: "text-status-danger",
};

export function ToastViewport({
  toasts,
  onDismiss,
}: {
  toasts: ToastItem[];
  onDismiss: (id: string) => void;
}) {
  if (toasts.length === 0) return null;

  return (
    <div
      aria-live="polite"
      className="fixed right-4 top-20 z-50 flex w-[calc(100vw-2rem)] max-w-sm flex-col gap-2.5"
    >
      {toasts.map((toast) => {
        const Icon = TONE_ICON[toast.tone];
        return (
          <div
            key={toast.id}
            className={`flex items-start gap-3 rounded-2xl border bg-surface p-3.5 shadow-lg ${TONE_BORDER[toast.tone]}`}
          >
            <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${TONE_COLOR[toast.tone]}`} />
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold text-ink sm:text-sm">{toast.title}</p>
              {toast.description && (
                <p className="mt-0.5 text-xs text-ink-muted">{toast.description}</p>
              )}
            </div>
            <button
              type="button"
              onClick={() => onDismiss(toast.id)}
              aria-label="Dismiss notification"
              className="rounded-lg p-1 text-ink-muted hover:bg-subtle hover:text-ink"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
