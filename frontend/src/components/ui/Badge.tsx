import type { ReactNode } from "react";

type BadgeTone = "neutral" | "brand" | "success" | "warning" | "danger";

const TONE_STYLES: Record<BadgeTone, string> = {
  neutral: "bg-subtle text-ink-muted border-border",
  brand: "bg-brand-soft text-brand border-brand/20",
  success: "bg-emerald-500/10 text-status-success border-emerald-500/25",
  warning: "bg-amber-500/10 text-status-warning border-amber-500/25",
  danger: "bg-red-500/10 text-status-danger border-red-500/25",
};

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: BadgeTone;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONE_STYLES[tone]}`}
    >
      {children}
    </span>
  );
}
